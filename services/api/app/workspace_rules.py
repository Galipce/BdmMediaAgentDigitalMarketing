"""Spec 0010 field rules for workspaces, members and passwords. Pure functions: no database, no HTTP.

Every rejection is a fixed reason code with a Turkish message (R-10); a field sent as null is invalid
(FIELD_NULL), an unknown field is rejected (FIELD_UNKNOWN) and a value of the wrong type is FIELD_TYPE,
the same shape as the 0009 brief rules (helpers in field_rules.py since spec 0012).
"""

from __future__ import annotations

import re
from typing import Any

from .field_rules import detail, null_and_unknown_details
from .errors import APIError

KINDS = ("creator", "local_business")
ROLES = ("manager", "editor", "viewer")
NAME_MAX = 80
DESCRIPTION_MAX = 500
PASSWORD_MIN = 10
PASSWORD_MAX = 128
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validation_failed(details: list[dict[str, str]]) -> APIError:
    return APIError(
        status_code=422,
        code="VALIDATION_FAILED",
        message="Girilen bilgiler geçersiz.",
        details=details,
    )


def require_object(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise validation_failed([detail("body", "FIELD_TYPE", "İstek gövdesi bir nesne olmalıdır.")])
    return body


_I_FOLD = str.maketrans({"İ": "i", "I": "i", "ı": "i"})


def name_key(name: str) -> str:
    """The uniqueness key: trimmed, case-folded the Turkish way (review M-1). Python's lower() maps
    "I" to "i" and expands "İ" to two code points, so every form of i is folded to one letter first:
    "IŞIK" and "ışık" clash, "Instagram" and "instagram" still clash, and the key never grows longer
    than the name (it fits the 80-character column)."""
    return name.strip().translate(_I_FOLD).lower()


def _name(body: dict[str, Any], errors: list[dict[str, str]], required: bool) -> str | None:
    if "name" not in body or body["name"] is None:
        if required and "name" not in body:
            errors.append(detail("name", "NAME_LENGTH", "Şirket adı 1 ile 80 karakter arasında olmalı."))
        return None
    raw = body["name"]
    if not isinstance(raw, str):
        errors.append(detail("name", "FIELD_TYPE", "Şirket adı metin olmalıdır."))
        return None
    value = raw.strip()
    if not 1 <= len(value) <= NAME_MAX:
        errors.append(
            detail("name", "NAME_LENGTH", f"Şirket adı 1 ile 80 karakter arasında olmalı (şu an {len(value)}).")
        )
        return None
    return value


def _kind(body: dict[str, Any], errors: list[dict[str, str]], required: bool) -> str | None:
    if "kind" not in body or body["kind"] is None:
        if required and "kind" not in body:
            errors.append(detail("kind", "KIND_INVALID", "Şirket türünü seçin."))
        return None
    raw = body["kind"]
    if not isinstance(raw, str):
        errors.append(detail("kind", "FIELD_TYPE", "Şirket türü metin olmalıdır."))
        return None
    if raw not in KINDS:
        errors.append(detail("kind", "KIND_INVALID", "Şirket türünü seçin."))
        return None
    return raw


def _description(body: dict[str, Any], errors: list[dict[str, str]]) -> str | None:
    if "description" not in body or body["description"] is None:
        return None
    raw = body["description"]
    if not isinstance(raw, str):
        errors.append(detail("description", "FIELD_TYPE", "Açıklama metin olmalıdır."))
        return None
    value = raw.strip()
    if len(value) > DESCRIPTION_MAX:
        errors.append(
            detail("description", "DESCRIPTION_LENGTH", f"Açıklama en fazla 500 karakter olmalı (şu an {len(value)}).")
        )
        return None
    return value


def validate_workspace(body: Any, *, partial: bool) -> dict[str, str]:
    """Create (partial=False: name and kind required) or edit (partial=True: any of the three)."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("name", "kind", "description"))
    out: dict[str, str] = {}
    name = _name(data, errors, required=not partial)
    kind = _kind(data, errors, required=not partial)
    description = _description(data, errors)
    if errors:
        raise validation_failed(errors)
    if name is not None:
        out["name"] = name
    if kind is not None:
        out["kind"] = kind
    if description is not None:
        out["description"] = description
    return out


def _password(value: Any, field: str, errors: list[dict[str, str]]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        errors.append(detail(field, "FIELD_TYPE", "Parola metin olmalıdır."))
        return None
    if len(value) < PASSWORD_MIN:
        errors.append(detail(field, "PASSWORD_LENGTH", f"Parola en az 10 karakter olmalı (şu an {len(value)})."))
        return None
    if len(value) > PASSWORD_MAX:
        errors.append(detail(field, "PASSWORD_LENGTH", "Parola en fazla 128 karakter olmalı."))
        return None
    return value


def _role(value: Any, field: str, errors: list[dict[str, str]]) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        errors.append(detail(field, "FIELD_TYPE", "Rol metin olmalıdır."))
        return None
    if value not in ROLES:
        errors.append(detail(field, "ROLE_INVALID", "Rolü seçin: Yönetici, Editör ya da İzleyici."))
        return None
    return value


def validate_member(body: Any) -> tuple[str, str, list[tuple[str, str]]]:
    """POST /api/org/members: email, temporaryPassword, optional workspaces [{workspaceId, role}]."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("email", "temporaryPassword", "workspaces"))
    email = ""
    raw_email = data.get("email")
    if raw_email is not None and not isinstance(raw_email, str):
        errors.append(detail("email", "FIELD_TYPE", "E-posta metin olmalıdır."))
    elif "email" not in data or isinstance(raw_email, str):  # a null email is FIELD_NULL above
        email = (raw_email or "").strip().lower()
        if len(email) > 254 or not EMAIL_REGEX.match(email):
            errors.append(detail("email", "EMAIL_INVALID", "Geçerli bir e-posta adresi girin."))
    if "temporaryPassword" not in data:
        errors.append(detail("temporaryPassword", "PASSWORD_LENGTH", "Parola en az 10 karakter olmalı (şu an 0)."))
    password = _password(data.get("temporaryPassword"), "temporaryPassword", errors)
    grants: list[tuple[str, str]] = []
    raw_ws = data.get("workspaces")
    if raw_ws is not None:
        if not isinstance(raw_ws, list):
            errors.append(detail("workspaces", "FIELD_TYPE", "Şirket rolleri bir liste olmalıdır."))
        else:
            for item in raw_ws:
                if item is None:
                    errors.append(detail("workspaces", "FIELD_NULL", "Şirket rolü null olamaz."))
                    continue
                if not isinstance(item, dict):
                    errors.append(detail("workspaces", "FIELD_TYPE", "Her şirket rolü bir nesne olmalıdır."))
                    continue
                inner = null_and_unknown_details(item, ("workspaceId", "role"))
                for d in inner:
                    errors.append(detail("workspaces", d["code"], d["message"]))
                wid = item.get("workspaceId")
                if wid is not None and not isinstance(wid, str):
                    errors.append(detail("workspaces", "FIELD_TYPE", "Şirket kimliği metin olmalıdır."))
                    continue
                role = _role(item.get("role"), "workspaces", errors) if "role" in item else None
                if "role" not in item:
                    errors.append(detail("workspaces", "ROLE_INVALID", "Rolü seçin: Yönetici, Editör ya da İzleyici."))
                if isinstance(wid, str) and role is not None:
                    grants.append((wid, role))
    if errors:
        raise validation_failed(errors)
    assert password is not None
    return email, password, grants


def validate_new_password(body: Any) -> str:
    data = require_object(body)
    errors = null_and_unknown_details(data, ("newPassword",))
    if "newPassword" not in data:
        errors.append(detail("newPassword", "PASSWORD_LENGTH", "Parola en az 10 karakter olmalı (şu an 0)."))
    password = _password(data.get("newPassword"), "newPassword", errors)
    if errors:
        raise validation_failed(errors)
    assert password is not None
    return password


def validate_role_body(body: Any) -> str:
    data = require_object(body)
    errors = null_and_unknown_details(data, ("role",))
    if "role" not in data:
        errors.append(detail("role", "ROLE_INVALID", "Rolü seçin: Yönetici, Editör ya da İzleyici."))
    role = _role(data.get("role"), "role", errors)
    if errors:
        raise validation_failed(errors)
    assert role is not None
    return role
