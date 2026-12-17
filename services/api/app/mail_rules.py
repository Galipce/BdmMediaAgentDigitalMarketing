"""Spec 0014: the e-mail as it leaves the panel (R-4, G-5, G-7) and the send rules.

Plain text, UTF-8; the sender name is the company's name and the address the connected Gmail
address. Spec 0015 (CB-4, G-5): the To and Cc headers are the chosen contacts' addresses only, never
their names; no BCC and no attachment. The subject and body are the approved text, unchanged.
Nothing here is logged.
"""

from __future__ import annotations

import uuid
from typing import Any
from email import policy
from email.headerregistry import Address
from email.message import EmailMessage

from .errors import APIError

# a "sending" row older than this is read as unknown: the process stopped mid-send (plan, Known traps).
# Above the worst case of one live request: token renewal and the send call, 30 s per phase each
# (review round 1 L-1).
STALE_SENDING_SECONDS = 120

MESSAGES = {
    "GMAIL_UNAVAILABLE": "Gmail bağlantısı şu an kullanılamıyor. Lütfen daha sonra tekrar deneyin.",
    "GMAIL_NOT_LINKED": "Gmail bağlı değil. Onaylı e-postayı göndermek için şirketin Gmail hesabı bağlanmalı.",
    "GMAIL_BROKEN": "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı.",
    "GMAIL_REJECTED": "Gönderilemedi: Gmail e-postayı kabul etmedi. Taslak onaylı kaldı; hiçbir şey gönderilmedi.",
    "GMAIL_NETWORK": "Gönderilemedi: Gmail'e ulaşılamadı. Taslak onaylı kaldı; hiçbir şey gönderilmedi.",
    "GMAIL_LIMIT": "Gönderilemedi: Gmail'in gönderim sınırına ulaşıldı. Taslak onaylı kaldı; daha sonra tekrar deneyin.",
    "GMAIL_SEND_UNKNOWN": "Gönderim sonucu bilinmiyor; e-posta gitmiş olabilir. Gmail'in Gönderilenler klasörünü kontrol edin.",
    "DRAFT_NOT_APPROVED": "Yalnızca onaylı taslak gönderilebilir.",
    "DRAFT_NOT_EMAIL": "Instagram DM taslağı panelden gönderilmez.",
    "BRAND_NO_CONTACTS": "Markanın iletişim kişisi yok.",
    "RECIPIENTS_CHANGED": "Alıcılar değişti; yeniden seçin. Hiçbir şey gönderilmedi.",
    "DRAFT_ALREADY_SENT": "Bu taslak gönderildi; tekrar gönderilemez ve silinemez.",
    "DRAFT_SEND_IN_PROGRESS": "Bu taslak şu an gönderiliyor.",
    "DRAFT_SEND_UNKNOWN": "Gönderim sonucu bilinmiyor. Gmail'in Gönderilenler klasörünü kontrol edip işaretleyin ya da yine de gönderin.",
    "DRAFT_NOT_UNKNOWN": "Bu işlem yalnızca gönderim sonucu bilinmeyen taslakta yapılır.",
}

STATUS = {
    "GMAIL_UNAVAILABLE": 503,
    "GMAIL_NOT_LINKED": 409,
    "GMAIL_BROKEN": 409,
    "GMAIL_REJECTED": 502,
    "GMAIL_NETWORK": 503,
    "GMAIL_LIMIT": 429,
    "GMAIL_SEND_UNKNOWN": 504,
    "DRAFT_NOT_APPROVED": 409,
    "DRAFT_NOT_EMAIL": 409,
    "BRAND_NO_CONTACTS": 409,
    "RECIPIENTS_CHANGED": 409,
    "DRAFT_ALREADY_SENT": 409,
    "DRAFT_SEND_IN_PROGRESS": 409,
    "DRAFT_SEND_UNKNOWN": 409,
    "DRAFT_NOT_UNKNOWN": 409,
}


def mail_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


def _clean_header(value: str) -> str:
    if "\r" in value or "\n" in value or "\x00" in value:
        raise ValueError("header value with a line break")
    return value


def new_message_id() -> str:
    return f"<{uuid.uuid4().hex}@bdm-panel>"


def _address(value: str) -> Address:
    local, _, domain = value.partition("@")
    return Address(username=_clean_header(local), domain=_clean_header(domain))  # no display name (G-5)


def build_message(
    sender_name: str,
    sender_address: str,
    to: list[str],
    cc: list[str],
    subject: str,
    body: str,
    message_id: str,
    in_reply_to: str | None = None,
    references: list[str] | None = None,
) -> bytes:
    """The raw RFC 5322 message: text/plain; charset=utf-8, headers RFC 2047-encoded when needed.
    Spec 0017 R-11: a reply carries In-Reply-To (the reply it answers) and References (our first
    e-mail, then that reply), so mail programs show it in the same conversation."""
    local, _, domain = sender_address.partition("@")
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = Address(display_name=_clean_header(sender_name), username=local, domain=domain)
    msg["To"] = tuple(_address(a) for a in to)
    if cc:
        msg["Cc"] = tuple(_address(a) for a in cc)
    msg["Subject"] = _clean_header(subject)
    msg["Message-ID"] = _clean_header(message_id)
    if in_reply_to:
        msg["In-Reply-To"] = _clean_header(in_reply_to)
    refs = [r for r in (references or []) if r]
    if refs:
        msg["References"] = _clean_header(" ".join(refs))
    msg.set_content(body, subtype="plain", charset="utf-8")
    return msg.as_bytes()


def validate_send(body: Any) -> tuple[bool, list[str] | None, list[str]]:
    """Spec 0015 (C-7, CB-6): the send names its To and CC addresses, chosen from the brand's
    contacts; no BCC or attachment. `force` (only from the unknown state, G-4) may name none — `to`
    is then None and the unknown attempt's own recipients go — or the ones chosen again from the
    current list after "Alıcılar değişti" (plan A-1). Returns (force, to, cc)."""
    from .brand_rules import BRAND_IGNORED
    from .contact_rules import validate_recipients
    from .field_rules import detail, null_and_unknown_details
    from .workspace_rules import require_object, validation_failed

    data = require_object({} if body is None else body)
    errors = null_and_unknown_details(data, ("force", "to", "cc"), BRAND_IGNORED)
    force = data.get("force", False)
    if force is not None and not isinstance(force, bool):
        errors.append(detail("force", "FORCE_INVALID", "Geçersiz değer."))
        force = False
    if errors:
        raise validation_failed(errors)
    if force and "to" not in data and "cc" not in data:
        return True, None, []
    to, cc = validate_recipients(data, errors)
    if errors:
        raise validation_failed(errors)
    return bool(force), to, cc
