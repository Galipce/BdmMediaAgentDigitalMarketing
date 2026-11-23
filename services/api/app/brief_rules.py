"""Brief business rules (spec 0006 transitions + spec 0009 field, visibility and
application rules). Pure functions: no database, no HTTP.

The transition check order and reason codes mirror `transitionBrief` in
packages/shared/src/schemas/collab.ts; both are pinned by the shared fixture table
packages/shared/tests/fixtures/brief-transitions.json (plan 0009 R-2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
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
