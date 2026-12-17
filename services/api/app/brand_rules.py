"""Spec 0012 field rules for brands. Pure functions: no database, no HTTP.

Every rejection is a fixed reason code with a Turkish message (R-11); a field sent as null is invalid
(FIELD_NULL), an unknown field is rejected (FIELD_UNKNOWN), a value of the wrong type is FIELD_TYPE, text
holding a NUL character is FIELD_CHARS. Workspace, role and ownership fields a client sends are ignored (AC-9). No message ever carries the
value that was sent: e-mail and note are contact data (R-10, AC-11).
"""

from __future__ import annotations

import re
from typing import Any

from .field_rules import IGNORED_FIELDS, detail, null_and_unknown_details
from .workspace_rules import name_key, require_object, validation_failed

STAGES = ("candidate", "contacted", "negotiating", "agreed", "completed", "declined")
NAME_MAX = 80
INSTAGRAM_MAX = 30
EMAIL_MAX = 254
WEBSITE_MAX = 2048
CATEGORY_MAX = 40
NOTE_MAX = 2000
# spec 0019 R-1, C-1: the three fields that feed the collaboration proposal
PROFILE_MAX = 300
PROFILE_FIELDS = (
    ("product", "Ürün/hizmet", "PRODUCT_LENGTH"),
    ("audience", "Hedef kitle", "AUDIENCE_LENGTH"),
    ("tone", "Marka tonu ve değerleri", "TONE_LENGTH"),
)

INSTAGRAM_REGEX = re.compile(r"^[A-Za-z0-9._]{1,30}$")
# Review round 1 L-1: no character that would add mailto: parameters or recipients (? & # % / , ;)
EMAIL_REGEX = re.compile(r"^[^@\s?&#%/,;]+@[^@\s?&#%/,;]+\.[^@\s?&#%/,;]+$")
WEBSITE_REGEX = re.compile(r"^https?://\S+$", re.IGNORECASE)

INFO_FIELDS = ("name", "instagram", "email", "website", "category", "note", "product", "audience", "tone")
BRAND_IGNORED = IGNORED_FIELDS + ("workspaceId", "role", "isOwner", "stageHistory", "history")


def instagram_key(handle: str) -> str | None:
    """The uniqueness key of a stored handle: null when there is none (partial unique index)."""
    return handle.lower() if handle else None


def _text(body: dict[str, Any], field: str, label: str, errors: list[dict[str, str]]) -> str | None:
    if field not in body or body[field] is None:
        return None
    raw = body[field]
    if not isinstance(raw, str):
        errors.append(detail(field, "FIELD_TYPE", f"{label} metin olmalıdır."))
        return None
    if "\x00" in raw:
        # review round 1 M-2: PostgreSQL text never holds NUL; a fixed code, never a 500
        errors.append(detail(field, "FIELD_CHARS", f"{label} geçersiz bir karakter içeriyor."))
        return None
    return raw.strip()


def _name(body: dict[str, Any], errors: list[dict[str, str]], required: bool) -> str | None:
    if "name" not in body:
        if required:
            errors.append(detail("name", "NAME_LENGTH", "Marka adı 1 ile 80 karakter arasında olmalı."))
        return None
    value = _text(body, "name", "Marka adı", errors)
    if value is None:
        return None
    if not 1 <= len(value) <= NAME_MAX:
        errors.append(
            detail("name", "NAME_LENGTH", f"Marka adı 1 ile 80 karakter arasında olmalı (şu an {len(value)}).")
        )
        return None
    return value


def _instagram(body: dict[str, Any], errors: list[dict[str, str]]) -> str | None:
    value = _text(body, "instagram", "Instagram kullanıcı adı", errors)
    if value is None or value == "":
        return value
    handle = value.removeprefix("@")
    if not INSTAGRAM_REGEX.match(handle):
        errors.append(
            detail(
                "instagram",
                "INSTAGRAM_INVALID",
                "Instagram kullanıcı adı yalnızca harf, rakam, nokta ve alt çizgi içerebilir (en fazla 30 karakter).",
            )
        )
        return None
    return handle.lower()


def _email(body: dict[str, Any], errors: list[dict[str, str]]) -> str | None:
    value = _text(body, "email", "E-posta", errors)
    if value is None or value == "":
        return value
    if len(value) > EMAIL_MAX or not EMAIL_REGEX.match(value):
        errors.append(detail("email", "EMAIL_INVALID", "Geçerli bir e-posta adresi girin (örn. ad@alanadi.com)."))
        return None
    return value


def _website(body: dict[str, Any], errors: list[dict[str, str]]) -> str | None:
    value = _text(body, "website", "Web sitesi", errors)
    if value is None or value == "":
        return value
    if len(value) > WEBSITE_MAX or not WEBSITE_REGEX.match(value):
        errors.append(
            detail("website", "WEBSITE_INVALID", "Web sitesi http:// ya da https:// ile başlayan bir adres olmalı.")
        )
        return None
    return value


def _bounded(
    body: dict[str, Any], field: str, label: str, limit: int, code: str, errors: list[dict[str, str]]
) -> str | None:
    value = _text(body, field, label, errors)
    if value is None:
        return None
    if len(value) > limit:
        errors.append(detail(field, code, f"{label} en fazla {limit} karakter olmalı (şu an {len(value)})."))
        return None
    return value


def _stage(value: Any, field: str, errors: list[dict[str, str]]) -> str | None:
    if not isinstance(value, str):
        errors.append(detail(field, "FIELD_TYPE", "Aşama metin olmalıdır."))
        return None
    if value not in STAGES:
        errors.append(detail(field, "STAGE_INVALID", "Geçerli bir aşama seçin."))
        return None
    return value


def validate_brand(body: Any, *, partial: bool) -> dict[str, str]:
    """Create (partial=False: name required, optional start stage) or edit (partial=True: info only,
    the stage is never edited here, AC-5). An empty optional text clears that field."""
    data = require_object(body)
    # spec 0015 G-2: the e-mail is taken only on creation (it becomes the primary contact); after
    # that the addresses are the brand's contacts, so an edit carrying one is an unknown field
    allowed = tuple(f for f in INFO_FIELDS if f != "email") if partial else INFO_FIELDS + ("stage",)
    errors = null_and_unknown_details(data, allowed, BRAND_IGNORED)
    values = {
        "name": _name(data, errors, required=not partial),
        "instagram": _instagram(data, errors),
        "email": _email(data, errors),
        "website": _website(data, errors),
        "category": _bounded(data, "category", "Kategori", CATEGORY_MAX, "CATEGORY_LENGTH", errors),
        "note": _bounded(data, "note", "Not", NOTE_MAX, "NOTE_LENGTH", errors),
        **{f: _bounded(data, f, label, PROFILE_MAX, code, errors) for f, label, code in PROFILE_FIELDS},
    }
    if not partial and "stage" in data and data["stage"] is not None:
        values["stage"] = _stage(data["stage"], "stage", errors)
    if errors:
        raise validation_failed(errors)
    return {k: v for k, v in values.items() if v is not None}


def validate_stage_change(body: Any) -> tuple[str, str]:
    """A stage change names the target and the stage the member last saw (R-9, AC-7)."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("to", "expectedStage"), BRAND_IGNORED)
    out: dict[str, str | None] = {}
    for field in ("to", "expectedStage"):
        if field not in data:
            errors.append(detail(field, "STAGE_INVALID", "Geçerli bir aşama seçin."))
        elif data[field] is not None:
            out[field] = _stage(data[field], field, errors)
    if errors:
        raise validation_failed(errors)
    to, expected = out["to"], out["expectedStage"]
    assert to is not None and expected is not None
    return to, expected


__all__ = ["STAGES", "instagram_key", "name_key", "validate_brand", "validate_stage_change"]
