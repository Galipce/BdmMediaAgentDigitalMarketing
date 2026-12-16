"""Spec 0018 / ADR 0009: the rules of the creator analysis.

Reason codes and messages (R-11; the same texts as `CREATOR_REASON_MESSAGES` in packages/shared), the
numbers the panel computes (R-9: per type counts and averages, the top 5 by likes + comments, newest
first on a tie), and the only place the model input is built (R-8: `model_input`). Nothing here logs a
caption, a number or a profile field.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .errors import APIError
from .instagram_client import Audience, IgPost, IgProfile

MESSAGES = {
    "ROLE_FORBIDDEN": "Bu işlem için yetkiniz yok.",
    "INSTAGRAM_UNAVAILABLE": "Instagram bağlantısı şu an kullanılamıyor.",
    "INSTAGRAM_NOT_LINKED": "Instagram hesabı bağlı değil.",
    "INSTAGRAM_BROKEN": "Instagram bağlantısı koptu. Yeniden bağlayın.",
    "INSTAGRAM_BUSY": "Instagram şu an yanıt vermiyor. Birkaç dakika sonra tekrar deneyin.",
    "INSTAGRAM_NO_POSTS": "Hesapta hiç gönderi yok. Analiz için en az bir gönderi gerekir.",
    "ANALYSIS_LIMIT": "Bugünkü 3 analiz hakkı doldu. Haklar gece 00:00'da (Türkiye saati) yenilenir.",
    "ANALYSIS_RUNNING": "Bu şirkette bir analiz zaten hazırlanıyor.",
    "ANALYSIS_TIMEOUT": "Analiz 90 saniye içinde tamamlanamadı.",
    "ANALYSIS_DISCARDED": "Analiz sürerken Instagram bağlantısı değişti; sonuç kaydedilmedi.",
    "AI_TIMEOUT": "AI zamanında yanıt vermedi.",
    "AI_UNAVAILABLE": "AI şu an kullanılamıyor.",
    "AI_REFUSED": "AI bu analizi hazırlamadı.",
    "AI_BAD_OUTPUT": "AI geçerli bir analiz döndürmedi.",
}

STATUS = {
    "ROLE_FORBIDDEN": 403,
    "INSTAGRAM_UNAVAILABLE": 503,
    "INSTAGRAM_NOT_LINKED": 409,
    "INSTAGRAM_BROKEN": 409,
    "INSTAGRAM_BUSY": 503,
    "INSTAGRAM_NO_POSTS": 422,
    "ANALYSIS_LIMIT": 429,
    "ANALYSIS_RUNNING": 409,
    "ANALYSIS_TIMEOUT": 504,
    "ANALYSIS_DISCARDED": 409,
    "AI_TIMEOUT": 504,
    "AI_UNAVAILABLE": 503,
    "AI_REFUSED": 422,
    "AI_BAD_OUTPUT": 502,
}


def creator_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


# ADR 0011 madde 1: what the configuration must have granted (business_management only finds the account)
REQUIRED_PERMISSIONS = frozenset({"instagram_basic", "instagram_manage_insights"})
POSTS_LIMIT = 50
INSIGHTS_DAYS = 30
CAPTION_MAX = 500
AUDIENCE_MIN_FOLLOWERS = 100
FEW_POSTS_MAX = 4
TOP_POSTS = 5
AUDIENCE_TOP = 3
GENDER_LABELS = {"F": "Kadın", "M": "Erkek", "U": "Belirtilmemiş"}
TYPE_ORDER = ("reels", "video", "carousel", "image")

# an "@name" mention: Instagram usernames are letters, digits, "." and "_" (R-8)
MENTION = re.compile(r"@[A-Za-z0-9._]+")


def post_type(post: IgPost) -> str:
    """R-9 / R-7a: reels only when Instagram says so; a video without the product type is "video"."""
    if post.media_type == "CAROUSEL_ALBUM":
        return "carousel"
    if post.media_type == "VIDEO":
        return "reels" if (post.product_type or "").upper() == "REELS" else "video"
    return "image"


def engagement(post: IgPost) -> int:
    return post.likes + post.comments


def mask_caption(caption: str) -> str:
    """R-8, G-7: other people's @names masked, then the first 500 characters (code points)."""
    return MENTION.sub("@***", caption)[:CAPTION_MAX]


@dataclass
class Computed:
    formats: list[dict[str, Any]]
    avg_engagement: int
    top: list[tuple[int, IgPost]]  # (rank, post)
    period_start: datetime
    period_end: datetime
    few_posts: bool
    captions_missing: bool


def compute(posts: list[IgPost]) -> Computed:
    """R-9, G-5, G-6: everything with a number in it is computed here, never by the model."""
    by_type: dict[str, list[int]] = {}
    for p in posts:
        by_type.setdefault(post_type(p), []).append(engagement(p))
    formats = [
        {"type": t, "posts": len(by_type[t]), "avgEngagement": round(sum(by_type[t]) / len(by_type[t]))}
        for t in TYPE_ORDER
        if t in by_type
    ]
    ranked = sorted(posts, key=lambda p: (engagement(p), p.posted_at), reverse=True)[:TOP_POSTS]
    return Computed(
        formats=formats,
        avg_engagement=round(sum(engagement(p) for p in posts) / len(posts)),
        top=[(i + 1, p) for i, p in enumerate(ranked)],
        period_start=min(p.posted_at for p in posts),
        period_end=max(p.posted_at for p in posts),
        few_posts=len(posts) <= FEW_POSTS_MAX,
        captions_missing=all(not (p.caption or "").strip() for p in posts),
    )


def audience_shares(audience: Audience | None) -> dict[str, list[dict[str, Any]]] | None:
    """Aggregate percentages only: the top 3 of each breakdown, out of that breakdown's total (R-7)."""
    if not audience:
        return None
    out: dict[str, list[dict[str, Any]]] = {}
    for key in ("age", "gender", "country", "city"):
        rows = audience.get(key) or []
        total = sum(v for _, v in rows)
        if total <= 0:
            return None
        top = sorted(rows, key=lambda r: r[1], reverse=True)[:AUDIENCE_TOP]
        out[key] = [
            {
                "label": (GENDER_LABELS.get(label, label) if key == "gender" else label)[:80],
                "percent": round(value * 100 / total, 1),
            }
            for label, value in top
        ]
    return out


def model_input(
    profile: IgProfile,
    posts: list[IgPost],
    computed: Computed,
    reach30d: int | None,
    audience: dict[str, list[dict[str, Any]]] | None,
) -> dict[str, Any]:
    """ADR 0009 madde 4 / R-8: the ONLY body sent to ai-engine. No username, no post id or link, no
    media, no token, no company or brand field; captions masked and cut; none when Instagram gave
    none (R-7a). Shape: services/contracts/creator-analysis-request.json."""
    ranks = {id(p): r for r, p in computed.top}
    return {
        "language": "tr",
        "profile": {
            "biography": MENTION.sub("@***", profile.biography)[:CAPTION_MAX],
            "followers": profile.followers,
            "follows": profile.follows,
            "mediaCount": profile.media_count,
        },
        "period": {
            "start": computed.period_start.date().isoformat(),
            "end": computed.period_end.date().isoformat(),
        },
        "posts": [
            {
                "rank": ranks.get(id(p)),
                "type": post_type(p),
                "postedAt": p.posted_at.date().isoformat(),
                "caption": mask_caption(p.caption or ""),
                "likes": p.likes,
                "comments": p.comments,
            }
            for p in posts
        ],
        "stats": {"reach30d": reach30d, "formats": computed.formats},
        "audience": audience,
    }


# --- the model's answer (LLM02): only these fields, each within the shared schema's limits ----------

TEXT_LIMITS = {"niche": 800, "tone": 800, "audience": 800}
LIST_LIMITS = {"topics": (1, 6, 40), "categories": (1, 8, 40)}
WHY_MAX = 300


def _clean(value: Any, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > limit or "\x00" in value:
        return None
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate (Known traps)
        return None
    return value


def model_text(answer: Any, ranks: list[int], has_audience: bool) -> tuple[dict[str, Any], dict[int, str]] | None:
    """The analysis texts and one "why" per top-post rank, or None when anything is off."""
    if not isinstance(answer, dict):
        return None
    text: dict[str, Any] = {}
    for key, limit in TEXT_LIMITS.items():
        if key == "audience" and not has_audience:
            text[key] = None
            continue
        cleaned = _clean(answer.get(key), limit)
        if cleaned is None:
            return None
        text[key] = cleaned
    for key, (low, high, each) in LIST_LIMITS.items():
        items = answer.get(key)
        if not isinstance(items, list) or not low <= len(items) <= high:
            return None
        cleaned_items = [_clean(i, each) for i in items]
        if any(c is None for c in cleaned_items):
            return None
        text[key] = cleaned_items
    whys: dict[int, str] = {}
    for row in answer.get("topPosts") or []:
        if isinstance(row, dict) and isinstance(row.get("rank"), int) and row["rank"] in ranks:
            why = _clean(row.get("why"), WHY_MAX)
            if why is not None:
                whys[row["rank"]] = why
    if set(whys) != set(ranks):
        return None
    return {k: text[k] for k in ("niche", "topics", "tone", "audience", "categories")}, whys
