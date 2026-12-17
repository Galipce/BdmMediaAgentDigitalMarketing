"""Spec 0019: the rules of the collaboration proposal (iş birliği önerisi).

Reason codes and messages (R-10; the same texts as `PROPOSAL_REASON_MESSAGES` in packages/shared), the
limits (R-8), the only place the model input is built (R-9: `model_input`) and the check of the model's
answer before anything is stored (R-5, Known traps "Güvenilmeyen metin"). Nothing here logs a brand
field, an analysis text or the proposal.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .errors import APIError
from .models import Brand, BrandProposal, CreatorAnalysis, Workspace
from .outreach_rules import unstorable

DAILY_LIMIT = 10  # R-8, per company per Turkey-time day
TIMEOUT_SECONDS = 60.0  # R-8, G-3
STALE_SECONDS = 80  # a run row older than this is a crashed run, not a running one
ANALYSIS_OLD_DAYS = 30  # R-6, C-3

FIT_MAX = 800
IDEAS = 3
IDEA_TITLE_MAX = 80
IDEA_DETAIL_MAX = 300
FORMAT_MAX = 200
METRICS_MIN, METRICS_MAX = 2, 4
METRIC_MAX = 60

DIGIT = re.compile(r"\d")
# R-5: the same patterns as ai-engine/proposal.py; checked again here before the database (defence in depth)
PRICE = re.compile(r"[₺$€£]|\b(?:tl|usd|eur|euro|dolar|lira)\b|\b(?:ücret|bütçe|fiyat)\w*", re.IGNORECASE)

_FAILED = "Öneri hazırlanamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin."
MESSAGES = {
    "ROLE_FORBIDDEN": "Bu işlem için yetkiniz yok.",
    "ANALYSIS_MISSING": "Önce creator analizini başlatın. Öneri, creator analizindeki sayılara dayanır.",
    "PROPOSAL_LIMIT": "Bugünkü 10 öneri hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden hazırlayabilirsiniz.",
    "PROPOSAL_RUNNING": "Bu marka için öneri hazırlanıyor. Bitince sayfayı yenileyin.",
    "PROPOSAL_DISCARDED": (
        "Öneri hazırlanırken marka ya da Instagram bağlantısı değişti; sonuç kaydedilmedi. Günlük hakkınızdan düşülmedi."
    ),
    "AI_TIMEOUT": _FAILED,
    "AI_UNAVAILABLE": _FAILED,
    "AI_REFUSED": _FAILED,
    "AI_BAD_OUTPUT": _FAILED,
}
STATUS = {
    "ROLE_FORBIDDEN": 403,
    "ANALYSIS_MISSING": 409,
    "PROPOSAL_LIMIT": 429,
    "PROPOSAL_RUNNING": 409,
    "PROPOSAL_DISCARDED": 409,
    "AI_TIMEOUT": 504,
    "AI_UNAVAILABLE": 503,
    "AI_REFUSED": 422,
    "AI_BAD_OUTPUT": 502,
}


def proposal_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


def analysis_old(analysis: CreatorAnalysis, now: datetime) -> bool:
    """R-6: older than 30 days warns (29 days: no warning, 31 days: warning); it never blocks."""
    return now - analysis.generated_at > timedelta(days=ANALYSIS_OLD_DAYS)


def based_on_previous(row: BrandProposal, analysis: CreatorAnalysis | None) -> bool:
    """G-2: the analysis was refreshed with the same account since this proposal was prepared."""
    return analysis is None or analysis.generated_at != row.analysis_generated_at


def proposal_view(row: BrandProposal | None, analysis: CreatorAnalysis | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        **row.body,
        "generatedAt": row.generated_at.isoformat(),
        "generatedBy": row.generated_by_email,
        "analysisGeneratedAt": row.analysis_generated_at.isoformat(),
        "basedOnPreviousAnalysis": based_on_previous(row, analysis),
    }


def _day(iso: str) -> str:
    return iso[:10]


def model_input(brand: Brand, ws: Workspace, analysis: CreatorAnalysis) -> dict[str, Any]:
    """R-9 — the ONLY fields the model may see. Every field is picked by name: the brand's note, its
    contacts and e-mails, send and reply records, the Instagram token and account id, raw posts,
    captions and the top posts' links and dates never appear here (AC-7)."""
    body = analysis.body
    stats = body["stats"]
    text = body["text"]
    return {
        "language": "tr",
        "brand": {
            "name": brand.name,
            "category": brand.category,
            "instagram": brand.instagram,
            "website": brand.website,
            "product": brand.product,
            "audience": brand.audience,
            "tone": brand.tone,
        },
        "company": {"name": ws.name, "description": ws.description},
        "analysis": {
            "period": {"start": _day(body["periodStart"]), "end": _day(body["periodEnd"])},
            "stats": {
                "followers": stats["followers"],
                "postsAnalyzed": stats["postsAnalyzed"],
                "reach30d": stats["reach30d"],
                "avgEngagement": stats["avgEngagement"],
                "formats": [
                    {"type": f["type"], "posts": f["posts"], "avgEngagement": f["avgEngagement"]}
                    for f in stats["formats"]
                ],
            },
            "fewPosts": body["fewPosts"],
            "text": {
                "niche": text["niche"],
                "topics": list(text["topics"]),
                "tone": text["tone"],
                "audience": text["audience"],
                "categories": list(text["categories"]),
            },
            "audience": body["audience"],
            "topPosts": [
                {"rank": p["rank"], "type": p["type"], "engagement": p["engagement"], "why": p["why"]}
                for p in body["topPosts"]
            ],
        },
    }


def _ok(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > limit or unstorable(value) or PRICE.search(value):
        return None
    return value


def model_output(answer: Any) -> dict[str, Any] | None:
    """The four sections as they will be stored, or None when the answer breaks a rule (AI_BAD_OUTPUT):
    exactly 3 ideas, 2–4 metrics, a digit in the fit summary and the format line, no price anywhere,
    no NUL or lone surrogate, no field beyond the four."""
    if not isinstance(answer, dict) or set(answer) != {"fit", "ideas", "format", "metrics"}:
        return None
    fit, fmt = _ok(answer["fit"], FIT_MAX), _ok(answer["format"], FORMAT_MAX)
    ideas_in, metrics_in = answer["ideas"], answer["metrics"]
    if fit is None or fmt is None or not DIGIT.search(fit) or not DIGIT.search(fmt):
        return None
    if not isinstance(ideas_in, list) or len(ideas_in) != IDEAS:
        return None
    if not isinstance(metrics_in, list) or not METRICS_MIN <= len(metrics_in) <= METRICS_MAX:
        return None
    ideas = []
    for idea in ideas_in:
        if not isinstance(idea, dict) or set(idea) != {"title", "detail"}:
            return None
        title, detail = _ok(idea["title"], IDEA_TITLE_MAX), _ok(idea["detail"], IDEA_DETAIL_MAX)
        if title is None or detail is None:
            return None
        ideas.append({"title": title, "detail": detail})
    metrics = [_ok(m, METRIC_MAX) for m in metrics_in]
    if any(m is None for m in metrics):
        return None
    return {"fit": fit, "ideas": ideas, "format": fmt, "metrics": metrics}


def draft_facts(row: BrandProposal) -> dict[str, Any]:
    """Spec 0019 R-11: what a proposal-based draft sends — the fit summary and the three ideas only."""
    return {
        "fit": row.body["fit"],
        "ideas": [{"title": i["title"], "detail": i["detail"]} for i in row.body["ideas"]],
    }
