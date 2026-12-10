"""Spec 0015 field rules for a brand's contacts. Pure functions: no database, no HTTP.

The e-mail follows 0012's rule (brand_rules.EMAIL_REGEX, at most 254); the name is optional, at most
60. Every rejection is a fixed reason code with a Turkish message; no message ever carries the value
that was sent (contact data, CB-8).
"""

from __future__ import annotations

from typing import Any

from .brand_rules import BRAND_IGNORED, EMAIL_MAX, EMAIL_REGEX, _text
from .errors import APIError
from .field_rules import detail, null_and_unknown_details
from .workspace_rules import require_object, validation_failed

NAME_MAX = 60
PER_BRAND = 5  # C-4
RECIPIENTS_MAX = 5  # C-4: To + CC of one e-mail

EMAIL_MESSAGE = "Geçerli bir e-posta adresi girin (örn. ad@alanadi.com)."

MESSAGES = {
    "CONTACT_NOT_FOUND": "İletişim kişisi bulunamadı.",
    "CONTACT_EMAIL_TAKEN": "Bu adres bu markanın kişilerinde zaten kayıtlı.",
    "CONTACT_LIMIT": "Bir markada en fazla 5 iletişim kişisi olabilir. Yeni kişi için önce birini silin.",
}
STATUS = {"CONTACT_NOT_FOUND": 404, "CONTACT_EMAIL_TAKEN": 409, "CONTACT_LIMIT": 409}


def contact_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


def email_key(address: str) -> str:
    """The duplicate key (CB-2): case and surrounding spaces do not count."""
    return address.strip().lower()


def _email(data: dict[str, Any], errors: list[dict[str, str]], required: bool) -> str | None:
    if "email" not in data:
        if required:
            errors.append(detail("email", "EMAIL_INVALID", EMAIL_MESSAGE))
        return None
    value = _text(data, "email", "E-posta", errors)
    if value is None:
        return None
    if not value or len(value) > EMAIL_MAX or not EMAIL_REGEX.match(value):
        errors.append(detail("email", "EMAIL_INVALID", EMAIL_MESSAGE))
        return None
    return value


def _name(data: dict[str, Any], errors: list[dict[str, str]]) -> str | None:
    value = _text(data, "name", "Ad", errors)
    if value is None:
        return None
    if len(value) > NAME_MAX:
        errors.append(detail("name", "CONTACT_NAME_LENGTH", f"Ad en fazla {NAME_MAX} karakter olabilir (şu an {len(value)})."))
        return None
    return value


def validate_contact(body: Any, *, partial: bool) -> dict[str, str]:
    """Add (partial=False: e-mail required) or edit (partial=True: a field left out stays)."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("email", "name"), BRAND_IGNORED + ("primary", "isPrimary"))
    values = {"email": _email(data, errors, required=not partial), "name": _name(data, errors)}
    if errors:
        raise validation_failed(errors)
    return {k: v for k, v in values.items() if v is not None}


def validate_recipients(data: dict[str, Any], errors: list[dict[str, str]]) -> tuple[list[str], list[str]]:
    """CB-6, the shape of a send's recipients: To and CC lists of addresses, at least one To, at most
    five in all, no address twice. Whether each one is still a contact is checked under the lock."""
    out: dict[str, list[str]] = {}
    for field in ("to", "cc"):
        raw = data.get(field)
        if not isinstance(raw, list) or not all(isinstance(a, str) and "\x00" not in a for a in raw):
            errors.append(detail(field, "RECIPIENTS_INVALID", "Alıcılar markanın kişilerinden seçilmelidir."))
            out[field] = []
            continue
        out[field] = [a.strip() for a in raw]
    to, cc = out["to"], out["cc"]
    if errors:
        return to, cc
    if not to:
        errors.append(detail("to", "RECIPIENTS_TO_REQUIRED", "En az bir kişiyi Kime olarak seçin."))
    elif len(to) + len(cc) > RECIPIENTS_MAX:
        errors.append(detail("to", "RECIPIENTS_TOO_MANY", "Bir e-postada en fazla 5 alıcı olabilir."))
    else:
        keys = [email_key(a) for a in to + cc]
        if len(set(keys)) != len(keys):
            errors.append(detail("to", "RECIPIENTS_DUPLICATE", "Aynı adres iki kez seçilemez."))
    return to, cc


__all__ = [
    "NAME_MAX",
    "PER_BRAND",
    "RECIPIENTS_MAX",
    "contact_error",
    "email_key",
    "validate_contact",
    "validate_recipients",
]
