"""Brief business rules (spec 0006 transitions + spec 0009 field, visibility and
application rules). Pure functions: no database, no HTTP.

The transition check order and reason codes mirror `transitionBrief` in
packages/shared/src/schemas/collab.ts; both are pinned by the shared fixture table
packages/shared/tests/fixtures/brief-transitions.json (plan 0009 R-2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

STATUSES = (
    "draft",
    "published",
    "assigned",
    "submitted",
    "approved",
    "completed",
    "cancelled",
)

ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("published", "cancelled"),
    "published": ("assigned", "cancelled"),
    "assigned": ("submitted", "cancelled"),
    "submitted": ("approved", "assigned"),
    "approved": ("completed",),
    "completed": (),
    "cancelled": (),
}

BRAND_TARGETS = ("published", "assigned", "approved", "completed", "cancelled")


class RuleError(Exception):
    """A business rule rejected the request. `code` is a fixed reason code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class BriefState:
    status: str
    brand_id: str
    assigned_creator_id: str | None = None
    deliverable_url: str | None = None


@dataclass(frozen=True)
class TransitionResult:
    status: str
    assigned_creator_id: str | None
    deliverable_url: str | None


def can_transition(current: str, target: str) -> bool:
    if current == target:
        return False
    return target in ALLOWED_TRANSITIONS.get(current, ())


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


_FORBIDDEN_URL_CHARS = re.compile(r"[\s\x00-\x1f\x7f<>\"`{}|\\^]")


def normalize_deliverable_url(raw: str) -> str:
    """Validate an http/https URL and return its normalized form.

    Normalization follows the WHATWG URL `href` for the accepted subset: lower-case
    scheme and host, default port dropped, empty path becomes "/". Inputs the subset
    cannot represent unambiguously (whitespace, control characters) are rejected.
    """
    invalid = RuleError(
        "DELIVERABLE_INVALID_URL",
        "Teslimat linki geçerli bir http veya https URL'si olmalıdır",
    )
    if _FORBIDDEN_URL_CHARS.search(raw):
        raise invalid
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        raise invalid from None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
        raise invalid
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise RuleError(
            "DELIVERABLE_INVALID_URL", "Teslimat linki kullanıcı adı veya şifre içeremez"
        )
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    default_port = 80 if scheme == "http" else 443
    netloc = host if port is None or port == default_port else f"{host}:{port}"
    path = parts.path or "/"
    url = f"{scheme}://{netloc}{path}"
    if parts.query or raw.split("#", 1)[0].endswith("?"):
        url += f"?{parts.query}"
    if parts.fragment or raw.endswith("#"):
        url += f"#{parts.fragment}"
    return url


def apply_transition(
    brief: BriefState,
    target: str,
    *,
    actor_role: str,
    actor_id: str,
    assigned_creator_id: str | None = None,
    deliverable_url: str | None = None,
) -> TransitionResult:
    """Apply a status transition; raise RuleError with the 0006 reason code."""
    # 1. same status (0006/CB-1)
    if brief.status == target:
        raise RuleError(
            "SAME_STATUS",
            f"Aynı duruma geçiş yapılamaz: brief zaten '{target}' durumundadır",
        )
    # 2. transition matrix
    if not can_transition(brief.status, target):
        raise RuleError(
            "INVALID_TRANSITION",
            f"Geçersiz durum geçişi: '{brief.status}' -> '{target}'",
        )

    is_admin = actor_role == "admin"
    current_creator = _blank_to_none(brief.assigned_creator_id)

    # 3. role and ownership
    if target in BRAND_TARGETS:
        if actor_role != "brand" and not is_admin:
            raise RuleError(
                "UNAUTHORIZED_ROLE",
                f"Yetkisiz işlem: '{target}' durumu için 'brand' rolü zorunludur",
            )
        if not is_admin and actor_id != brief.brand_id:
            raise RuleError(
                "IDOR_VIOLATION",
                "Yetkisiz işlem: Bu brief başka bir markaya aittir (IDOR koruması)",
            )
    if target == "submitted":
        if actor_role != "creator" and not is_admin:
            raise RuleError(
                "UNAUTHORIZED_ROLE",
                "Yetkisiz işlem: İçerik teslimatı yalnızca 'creator' tarafından yapılabilir",
            )
        if not is_admin and current_creator and actor_id != current_creator:
            raise RuleError(
                "IDOR_VIOLATION",
                "Yetkisiz işlem: Bu briefe yalnızca atanan içerik üreticisi teslimat "
                "yapabilir (IDOR koruması)",
            )

    target_creator = _blank_to_none(assigned_creator_id)
    target_deliverable = _blank_to_none(deliverable_url)

    # 4. transition-specific field rules (0006/CB-2, CB-3)
    if target != "assigned" and target_creator is not None:
        raise RuleError(
            "ASSIGNEE_NOT_ALLOWED",
            "Atama bilgisi (assignedCreatorId) yalnızca 'assigned' durumuna geçişte "
            "belirlenebilir",
        )
    if target == "assigned" and not (target_creator or current_creator):
        raise RuleError(
            "ASSIGNEE_REQUIRED", "Atama işlemi için geçerli bir assignedCreatorId zorunludur"
        )
    if target != "submitted" and target_deliverable is not None:
        raise RuleError(
            "DELIVERABLE_NOT_ALLOWED",
            "Teslimat linki (deliverableUrl) yalnızca 'submitted' durumuna geçişte "
            "verilebilir",
        )
    if target == "submitted" and brief.deliverable_url:
        raise RuleError(
            "DELIVERABLE_LOCKED", "Teslimat linki temizlenmeden yeniden teslim yapılamaz"
        )

    # 5. value checks (0006/CB-3, CB-4)
    normalized: str | None = None
    if target == "submitted":
        if not current_creator:
            raise RuleError(
                "NO_ASSIGNEE",
                "Atanmış içerik üreticisi bulunmayan bir briefe teslimat yapılamaz",
            )
        if not target_deliverable:
            raise RuleError(
                "DELIVERABLE_INVALID_URL",
                "İçerik teslimatı için geçerli bir teslimat URL'si zorunludur",
            )
        normalized = normalize_deliverable_url(target_deliverable)

    # 6. revision rule (0006/CB-2, CB-5)
    if (
        brief.status == "submitted"
        and target == "assigned"
        and target_creator
        and current_creator
        and target_creator != current_creator
    ):
        raise RuleError(
            "ASSIGNEE_CHANGE_ON_REVISION",
            "Revizyon sırasında atanan içerik üreticisi değiştirilemez",
        )

    if target == "assigned":
        return TransitionResult(target, target_creator or current_creator, None)
    if target == "submitted":
        return TransitionResult(target, current_creator, normalized)
    return TransitionResult(target, current_creator, brief.deliverable_url)


# --- Spec 0009: field rules ----------------------------------------------------

CATEGORIES = ("fashion", "tech", "fitness", "saas", "beauty", "food", "lifestyle", "other")
EDITABLE_FIELDS = ("title", "description", "category", "budgetCents", "deadline", "guidelines")
# Server-owned identity/ownership/state fields: ignored when a client sends them.
IGNORED_FIELDS = (
    "id",
    "brandId",
    "ownerId",
    "status",
    "assignedCreatorId",
    "deliverableUrl",
    "createdAt",
    "updatedAt",
    "campaignId",
)
BUDGET_MIN = 100
BUDGET_MAX = 1_000_000_000
TITLE_MIN, TITLE_MAX = 3, 120
DESCRIPTION_MIN, DESCRIPTION_MAX = 10, 5000
GUIDELINES_MAX = 10
GUIDELINE_MAX = 300
DEADLINE_MIN = timedelta(hours=24)
DEADLINE_MAX = timedelta(days=365)

_BUDGET_TYPE_MSG = "Bütçe kuruş cinsinden tam sayı olmalıdır."
_DEADLINE_INVALID_MSG = "Son teslim tarihi saat dilimi içeren geçerli bir tarih olmalıdır."


def detail(field: str, code: str, message: str) -> dict[str, str]:
    return {"field": field, "code": code, "message": message}


def null_and_unknown_details(
    body: dict[str, Any], allowed: tuple[str, ...]
) -> list[dict[str, str]]:
    """FIELD_NULL for every null value; FIELD_UNKNOWN for fields outside `allowed`."""
    out: list[dict[str, str]] = []
    for key, value in body.items():
        if value is None:
            out.append(detail(key, "FIELD_NULL", f"'{key}' alanı null olamaz."))
        elif key not in allowed and key not in IGNORED_FIELDS:
            out.append(detail(key, "FIELD_UNKNOWN", f"'{key}' alanı tanınmıyor."))
    return out


def _given(body: dict[str, Any], key: str) -> bool:
    """Present, not null, and not empty text (empty text = not given, spec 0009 R-9)."""
    if key not in body or body[key] is None:
        return False
    value = body[key]
    return not (isinstance(value, str) and not value.strip())


def parse_deadline(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def deadline_in_range(deadline: datetime, now: datetime) -> bool:
    return now + DEADLINE_MIN <= deadline <= now + DEADLINE_MAX


def deadline_range_detail() -> dict[str, str]:
    return detail(
        "deadline",
        "DEADLINE_RANGE",
        "Son teslim tarihi en erken 24 saat, en geç 365 gün sonrası olabilir.",
    )


def _validate_text(
    body: dict[str, Any],
    key: str,
    bounds: tuple[int, int],
    code: str,
    label: str,
    partial: bool,
    clean: dict[str, Any],
    errors: list[dict[str, str]],
) -> None:
    lo, hi = bounds
    if not _given(body, key):
        if not partial and body.get(key, "") is not None:
            errors.append(detail(key, code, f"{label} {lo}–{hi} karakter olmalıdır."))
        return
    value = body[key]
    if not isinstance(value, str):
        errors.append(detail(key, "FIELD_TYPE", f"{label} metin olmalıdır."))
        return
    text = value.strip()
    if not lo <= len(text) <= hi:
        errors.append(
            detail(key, code, f"{label} {lo}–{hi} karakter olmalıdır (şu an {len(text)}).")
        )
        return
    clean[key] = text


def _validate_guidelines(
    value: Any, clean: dict[str, Any], errors: list[dict[str, str]]
) -> None:
    if not isinstance(value, list):
        errors.append(detail("guidelines", "FIELD_TYPE", "Yönergeler bir liste olmalıdır."))
        return
    if len(value) > GUIDELINES_MAX:
        errors.append(
            detail("guidelines", "GUIDELINES_COUNT", "En fazla 10 yönerge eklenebilir.")
        )
        return
    items: list[str] = []
    for item in value:
        if item is None:
            errors.append(detail("guidelines", "FIELD_NULL", "Yönerge null olamaz."))
            return
        if not isinstance(item, str):
            errors.append(
                detail("guidelines", "FIELD_TYPE", "Her yönerge metin olmalıdır.")
            )
            return
        text = item.strip()
        if not 1 <= len(text) <= GUIDELINE_MAX:
            errors.append(
                detail(
                    "guidelines",
                    "GUIDELINE_LENGTH",
                    "Her yönerge 1–300 karakter olmalıdır.",
                )
            )
            return
        items.append(text)
    clean["guidelines"] = items


def validate_brief_fields(
    body: dict[str, Any], now: datetime, *, partial: bool
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Validate the editable fields. Returns (clean values, error details).

    `partial` (edit): absent or empty-text fields are left out of the clean values.
    Create: a missing or empty required field is reported with that field's own code.
    Null values are reported by `null_and_unknown_details`, not here.
    """
    clean: dict[str, Any] = {}
    errors: list[dict[str, str]] = []

    _validate_text(
        body, "title", (TITLE_MIN, TITLE_MAX), "TITLE_LENGTH", "Başlık",
        partial, clean, errors,
    )
    _validate_text(
        body, "description", (DESCRIPTION_MIN, DESCRIPTION_MAX), "DESCRIPTION_LENGTH",
        "Açıklama", partial, clean, errors,
    )

    if _given(body, "category"):
        value = body["category"]
        if not isinstance(value, str):
            errors.append(detail("category", "FIELD_TYPE", "Kategori metin olmalıdır."))
        elif value.strip() not in CATEGORIES:
            errors.append(
                detail("category", "CATEGORY_INVALID", "Geçerli bir kategori seçin.")
            )
        else:
            clean["category"] = value.strip()
    elif not partial and body.get("category", "") is not None:
        errors.append(detail("category", "CATEGORY_INVALID", "Geçerli bir kategori seçin."))

    # budgetCents — strict integer, never float/bool/text (docs/conventions.md, money)
    if "budgetCents" in body and body["budgetCents"] is not None:
        value = body["budgetCents"]
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(detail("budgetCents", "BUDGET_NOT_INTEGER", _BUDGET_TYPE_MSG))
        elif not BUDGET_MIN <= value <= BUDGET_MAX:
            errors.append(
                detail(
                    "budgetCents",
                    "BUDGET_RANGE",
                    "Bütçe 1 TL ile 10.000.000 TL arasında olmalıdır.",
                )
            )
        else:
            clean["budgetCents"] = value
    elif not partial and "budgetCents" not in body:
        errors.append(detail("budgetCents", "BUDGET_NOT_INTEGER", _BUDGET_TYPE_MSG))

    # deadline — ISO 8601 with an offset
    if _given(body, "deadline"):
        value = body["deadline"]
        if not isinstance(value, str):
            errors.append(
                detail("deadline", "FIELD_TYPE", "Son teslim tarihi metin olmalıdır.")
            )
        else:
            parsed = parse_deadline(value.strip())
            if parsed is None:
                errors.append(detail("deadline", "DEADLINE_INVALID", _DEADLINE_INVALID_MSG))
            elif not deadline_in_range(parsed, now):
                errors.append(deadline_range_detail())
            else:
                clean["deadline"] = parsed
    elif not partial and body.get("deadline", "") is not None:
        errors.append(detail("deadline", "DEADLINE_INVALID", _DEADLINE_INVALID_MSG))

    # guidelines — optional, 0–10 items of 1–300 characters
    if "guidelines" in body and body["guidelines"] is not None:
        _validate_guidelines(body["guidelines"], clean, errors)
    elif not partial and "guidelines" not in body:
        clean["guidelines"] = []

    return clean, errors


# --- Spec 0009: visibility and application outcome -----------------------------


def can_view(
    *,
    role: str,
    user_id: str,
    brand_id: str,
    status: str,
    assigned_creator_id: str | None,
) -> bool:
    if role == "admin":
        return True
    if role == "brand":
        return brand_id == user_id
    if role == "creator":
        return status == "published" or assigned_creator_id == user_id
    return False


def application_outcome(
    *,
    application_status: str,
    creator_id: str,
    brief_status: str,
    assigned_creator_id: str | None,
) -> str:
    """pending · selected · not_selected · brief_cancelled · withdrawn (plan 0009 R-8)."""
    if application_status == "withdrawn":
        return "withdrawn"
    if assigned_creator_id == creator_id:
        return "selected"
    if assigned_creator_id is not None:
        return "not_selected"
    if brief_status == "cancelled":
        return "brief_cancelled"
    return "pending"
