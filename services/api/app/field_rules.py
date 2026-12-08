"""Shared field-rule helpers (moved from the 0009 brief rules by spec 0012, behavior unchanged).

A rejection detail is a field, a fixed reason code and a Turkish message; it never carries the value
that was sent (spec 0012 R-10).
"""

from __future__ import annotations

from typing import Any

# Server-assigned fields a client may echo back; they are ignored, never applied (0009 R-9, 0010 R-6).
IGNORED_FIELDS: tuple[str, ...] = (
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


def detail(field: str, code: str, message: str) -> dict[str, str]:
    return {"field": field, "code": code, "message": message}


def null_and_unknown_details(
    body: dict[str, Any], allowed: tuple[str, ...], ignored: tuple[str, ...] = IGNORED_FIELDS
) -> list[dict[str, str]]:
    """FIELD_NULL for every null value; FIELD_UNKNOWN for fields outside `allowed` and `ignored`."""
    out: list[dict[str, str]] = []
    for key, value in body.items():
        if value is None:
            out.append(detail(key, "FIELD_NULL", f"'{key}' alanı null olamaz."))
        elif key not in allowed and key not in ignored:
            out.append(detail(key, "FIELD_UNKNOWN", f"'{key}' alanı tanınmıyor."))
    return out
