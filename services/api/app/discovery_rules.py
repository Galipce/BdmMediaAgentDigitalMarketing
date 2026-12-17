"""Spec 0020 / ADR 0012: the rules of brand discovery (marka keşfi).

Reason codes and messages (R-6; the same texts as `DISCOVERY_REASON_MESSAGES` in packages/shared), the
limits (R-4), the category key (G-1), the only place the model input is built (R-5: `model_input`), the
second check of the answer before anything is stored (LLM02: https, the Instagram rule G-3, the same
brand once G-4, at most 5 brands and 3 sources G-7), and "Markalarda var" computed when read (R-8, G-6).
Nothing here logs a category, an analysis text or a found brand.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from .errors import APIError
from .models import Brand, CreatorAnalysis, DiscoveryResult
from .outreach_rules import unstorable
from .workspace_rules import name_key

DAILY_LIMIT = 10  # R-4, per company per Turkey-time day
TIMEOUT_SECONDS = 90.0  # R-4
STALE_SECONDS = 120  # a run row older than this is a crashed run, not a running one
BRANDS_MAX = 5  # R-2
SOURCES_MAX = 3  # G-7
NAME_MAX = 80
WHY_MAX = 300
URL_MAX = 2048
CATEGORY_MAX = 40
INSTAGRAM_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")

_FAILED = "Marka araması yapılamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin."
MESSAGES = {
    "ROLE_FORBIDDEN": "Bu işlem için yetkiniz yok.",
    "ANALYSIS_MISSING": "Önce creator analizini başlatın. Kategoriler creator analiziyle gelir.",
    "CATEGORY_NOT_FOUND": "Bu kategori güncel creator analizinde yok. Sayfayı yenileyin.",
    "DISCOVERY_LIMIT": "Bugünkü 10 arama hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden arayabilirsiniz.",
    "DISCOVERY_RUNNING": "Bu kategoride marka araması sürüyor. Bitince sayfayı yenileyin.",
    "DISCOVERY_DISCARDED": (
        "Arama sürerken creator analizi ya da Instagram bağlantısı değişti; sonuç kaydedilmedi. Günlük hakkınızdan düşülmedi."
    ),
    "DISCOVERY_NO_RESULTS": "Bu kategori için kaynağıyla doğrulanan bir marka bulunamadı. Günlük hakkınızdan düşülmedi.",
    "AI_TIMEOUT": _FAILED,
    "AI_UNAVAILABLE": _FAILED,
    "AI_REFUSED": _FAILED,
    "AI_BAD_OUTPUT": _FAILED,
}
STATUS = {
    "ROLE_FORBIDDEN": 403,
    "ANALYSIS_MISSING": 409,
    "CATEGORY_NOT_FOUND": 404,
    "DISCOVERY_LIMIT": 429,
    "DISCOVERY_RUNNING": 409,
    "DISCOVERY_DISCARDED": 409,
    "DISCOVERY_NO_RESULTS": 409,
    "AI_TIMEOUT": 504,
    "AI_UNAVAILABLE": 503,
    "AI_REFUSED": 422,
    "AI_BAD_OUTPUT": 502,
}


def discovery_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


def category_key(category: str) -> str:
    """G-1: the brand-name fold (Turkish I/İ/ı, case), spaces collapsed."""
    return " ".join(name_key(category).split())


def analysis_categories(analysis: CreatorAnalysis | None) -> list[str]:
    """The analysis's categories in its order, each once by key (R-1)."""
    return body_categories(analysis.body) if analysis is not None else []


def body_categories(body: Any) -> list[str]:
    text = body.get("text") if isinstance(body, dict) else None
    raw = text.get("categories") if isinstance(text, dict) else None
    seen: set[str] = set()
    out: list[str] = []
    for c in raw if isinstance(raw, list) else []:
        if isinstance(c, str) and c.strip() and category_key(c) not in seen:
            seen.add(category_key(c))
            out.append(c.strip()[:CATEGORY_MAX])
    return out


def model_input(category: str, analysis: CreatorAnalysis) -> dict[str, Any] | None:
    """R-5, ADR 0012 madde 2: the category, the analysis's niche, topics and audience summary, the
    market. Named field by field: nothing else of the analysis (captions, numbers, posts) can pass.
    None when the stored analysis has no niche or no topic: the caller answers ANALYSIS_MISSING before
    the model is asked (review F-10)."""
    text = analysis.body.get("text") if isinstance(analysis.body, dict) else None
    text = text if isinstance(text, dict) else {}
    raw_topics = text.get("topics")
    topics = [t for t in (raw_topics if isinstance(raw_topics, list) else []) if isinstance(t, str) and t.strip()][:6]
    niche = text.get("niche")
    audience = text.get("audience")
    if not isinstance(niche, str) or not niche.strip() or not topics:
        return None
    return {
        "category": category,
        "market": "TR",
        "analysis": {
            "niche": niche,
            "topics": topics,
            "audience": audience if isinstance(audience, str) and audience.strip() else None,
        },
    }


def u16_len(value: str) -> int:
    """The length the web counts (JavaScript strings are UTF-16), so a stored text passes its schema
    (review F-5)."""
    return len(value.encode("utf-16-le", "surrogatepass")) // 2


def _control(value: str) -> bool:
    return any(unicodedata.category(c) == "Cc" for c in value)


def _ip(host: str) -> bool:
    """An IP address, also in a short or numeric form a browser accepts (`127.1`, `0x7f.1`): a site
    name never ends in a label of digits or `0x…` (re-review R2-1)."""
    last = host.rstrip(".").rsplit(".", 1)[-1].lower()
    if last.isdigit() or last.startswith("0x"):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _https(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    url = value.strip()
    if not url.startswith("https://") or u16_len(url) > URL_MAX or unstorable(url) or _control(url):
        return None
    if any(c.isspace() for c in url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError on a port that is not a number in range
    except ValueError:
        return None
    # a host name with a dot; no user part (`https://a.example@b.example`), no IP address (review F-4)
    if not host or "." not in host or "@" in parts.netloc or _ip(host):
        return None
    return url


def _text(value: Any, limit: int, *, collapse: bool = False) -> str | None:
    """Trimmed text within `limit` UTF-16 units and without control characters; a reason's line
    breaks and tabs become single spaces, a name keeps none (review F-5, F-6)."""
    if not isinstance(value, str):
        return None
    value = " ".join(value.split()) if collapse else value.strip()
    if not value or unstorable(value) or u16_len(value) > limit or _control(value):
        return None
    return value


def model_output(answer: Any) -> list[dict[str, Any]] | None:
    """The answer checked again before the database (defence in depth over ai-engine). None: the answer
    itself is malformed (AI_BAD_OUTPUT); []: no brand passed (DISCOVERY_NO_RESULTS)."""
    if not isinstance(answer, dict) or not isinstance(answer.get("brands"), list):
        return None
    brands: list[dict[str, Any]] = []
    names: set[str] = set()
    handles: set[str] = set()
    for item in answer["brands"]:
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"), NAME_MAX)
        why = _text(item.get("why"), WHY_MAX, collapse=True)
        website = _https(item.get("website"))
        raw_sources = item.get("sources")
        sources: list[str] = []
        for s in raw_sources if isinstance(raw_sources, list) else []:
            url = _https(s)
            if url is not None and url not in sources:
                sources.append(url)
        if name is None or why is None or website is None or not sources:
            continue
        raw_handle = item.get("instagram")
        handle = raw_handle.strip().removeprefix("@") if isinstance(raw_handle, str) else None
        handle = handle if handle and INSTAGRAM_RE.match(handle) else None
        if name_key(name) in names or (handle is not None and handle.lower() in handles):
            continue
        names.add(name_key(name))
        if handle is not None:
            handles.add(handle.lower())
        brands.append({"name": name, "instagram": handle, "website": website, "why": why, "sources": sources[:SOURCES_MAX]})
        if len(brands) == BRANDS_MAX:
            break
    return brands


def existing_brands(db: Session, ws_id: str) -> tuple[dict[str, str], dict[str, str]]:
    """The company's brands by name key and by Instagram key, read now (G-6)."""
    by_name: dict[str, str] = {}
    by_handle: dict[str, str] = {}
    for brand_id, key, ig_key in db.query(Brand.id, Brand.name_key, Brand.instagram_key).filter(Brand.workspace_id == ws_id):
        by_name[key] = brand_id
        if ig_key:
            by_handle[ig_key] = brand_id
    return by_name, by_handle


def result_view(row: DiscoveryResult | None, known: tuple[dict[str, str], dict[str, str]]) -> dict[str, Any] | None:
    if row is None:
        return None
    by_name, by_handle = known
    brands = []
    for b in row.brands:
        handle = b.get("instagram")
        existing = by_name.get(name_key(b["name"])) or (by_handle.get(handle.lower()) if handle else None)
        brands.append({**b, "existingBrandId": existing})
    return {"generatedAt": row.generated_at.isoformat(), "generatedBy": row.generated_by_email, "brands": brands}
