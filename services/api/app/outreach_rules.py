"""Spec 0013 field rules for outreach drafts and the one place that chooses what the model sees.

Every rejection is a fixed reason code with a Turkish message that never carries the sent value
(R-10, R-11); `null` is FIELD_NULL, an unknown field FIELD_UNKNOWN; workspace, role and ownership
fields a client sends are ignored (0012 A-1).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

from .brand_rules import BRAND_IGNORED
from .field_rules import detail, null_and_unknown_details
from .models import Brand, Workspace
from .workspace_rules import require_object, validation_failed

CHANNELS = ("email", "dm")
LANGUAGES = ("tr", "en")
INSTRUCTION_MAX = 500
SUBJECT_MAX = 150
EMAIL_BODY_MAX = 5000
DM_BODY_MAX = 1000
DAILY_DRAFTS = 30

DRAFT_IGNORED = BRAND_IGNORED + ("version", "approvedBy", "approvedAt", "createdBy", "channel", "language")

# Turkey has kept UTC+3 all year since 2016 (no daylight saving), so the day boundary is a fixed
# offset; this avoids depending on a time-zone database that Windows Python lacks (no tzdata).
TURKEY = timezone(timedelta(hours=3), "Europe/Istanbul")


def turkey_day(now: datetime) -> date:
    return now.astimezone(TURKEY).date()


def next_reset(now: datetime) -> datetime:
    day = turkey_day(now) + timedelta(days=1)
    return datetime(day.year, day.month, day.day, tzinfo=TURKEY).astimezone(UTC)


def _text(body: dict[str, Any], field: str, label: str, errors: list[dict[str, str]]) -> str | None:
    if field not in body or body[field] is None:
        return None
    raw = body[field]
    if not isinstance(raw, str):
        errors.append(detail(field, "FIELD_TYPE", f"{label} metin olmalıdır."))
        return None
    if "\x00" in raw:  # PostgreSQL text never holds NUL (0012 review M-2)
        errors.append(detail(field, "FIELD_CHARS", f"{label} geçersiz bir karakter içeriyor."))
        return None
    return raw.strip()


def validate_generate(body: Any) -> tuple[str, str, str, bool]:
    """Channel (required), language (default Turkish), the optional instruction (R-2) and, spec 0019
    R-11, whether to base the draft on the brand's proposal (default no)."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("channel", "language", "instruction", "useProposal"), BRAND_IGNORED)
    channel = data.get("channel")
    if "channel" not in data or (channel is not None and channel not in CHANNELS):
        errors.append(detail("channel", "CHANNEL_INVALID", "Kanal seçin: E-posta ya da Instagram DM."))
    language = data.get("language", "tr")
    if language is not None and language not in LANGUAGES:
        errors.append(detail("language", "LANGUAGE_INVALID", "Dil seçin: Türkçe ya da İngilizce."))
    instruction = _text(data, "instruction", "Ek talimat", errors) or ""
    if len(instruction) > INSTRUCTION_MAX:
        errors.append(
            detail("instruction", "INSTRUCTION_LENGTH", f"Ek talimat en fazla 500 karakter olmalı (şu an {len(instruction)}).")
        )
    use_proposal = data.get("useProposal", False)
    if use_proposal is not None and not isinstance(use_proposal, bool):
        errors.append(detail("useProposal", "FIELD_TYPE", "Öneriye dayandır seçeneği doğru ya da yanlış olmalıdır."))
    if errors:
        raise validation_failed(errors)
    return str(channel), str(language), instruction, use_proposal is True


def validate_reply_draft(body: Any) -> tuple[str, str]:
    """Spec 0017 R-9: a reply draft is always an e-mail; language (default Turkish, G-5) and the
    optional instruction follow 0013's rules."""
    data = require_object({} if body is None else body)
    errors = null_and_unknown_details(data, ("language", "instruction"), BRAND_IGNORED)
    language = data.get("language", "tr")
    if language is not None and language not in LANGUAGES:
        errors.append(detail("language", "LANGUAGE_INVALID", "Dil seçin: Türkçe ya da İngilizce."))
    instruction = _text(data, "instruction", "Ek talimat", errors) or ""
    if len(instruction) > INSTRUCTION_MAX:
        errors.append(
            detail("instruction", "INSTRUCTION_LENGTH", f"Ek talimat en fazla 500 karakter olmalı (şu an {len(instruction)}).")
        )
    if errors:
        raise validation_failed(errors)
    return str(language), instruction


def reply_subject(sent_subject: str) -> str:
    """R-11: "Re: …" of the e-mail we sent, within the 150-character subject limit."""
    base = sent_subject.strip()
    if base.lower().startswith("re:"):
        return base[:150]
    return ("Re: " + base)[:150]


def text_problems(channel: str, subject: str, body: str) -> list[dict[str, str]]:
    """The channel's text limits, the same rules and messages as packages/shared `draftTextProblems`."""
    out: list[dict[str, str]] = []
    if channel == "email":
        if not 1 <= len(subject) <= SUBJECT_MAX:
            out.append(detail("subject", "SUBJECT_LENGTH", f"Konu 1 ile 150 karakter arasında olmalı (şu an {len(subject)})."))
        if not 1 <= len(body) <= EMAIL_BODY_MAX:
            out.append(detail("body", "BODY_LENGTH", f"Metin 1 ile 5000 karakter arasında olmalı (şu an {len(body)})."))
    else:
        if subject:
            out.append(detail("subject", "SUBJECT_NOT_ALLOWED", "Instagram DM taslağının konusu olmaz."))
        if not 1 <= len(body) <= DM_BODY_MAX:
            out.append(detail("body", "BODY_LENGTH", f"DM metni 1 ile 1000 karakter arasında olmalı (şu an {len(body)})."))
    return out


def validate_edit(body: Any, channel: str, current_subject: str, current_body: str) -> tuple[str, str]:
    """The text after the edit; the result must fit the channel (AC-4)."""
    data = require_object(body)
    errors = null_and_unknown_details(data, ("subject", "body"), DRAFT_IGNORED)
    subject = _text(data, "subject", "Konu", errors)
    text = _text(data, "body", "Metin", errors)
    if errors:
        raise validation_failed(errors)
    new_subject = current_subject if subject is None else subject
    new_body = current_body if text is None else text
    problems = text_problems(channel, new_subject, new_body)
    if problems:
        raise validation_failed(problems)
    return new_subject, new_body


def validate_approve(body: Any) -> int:
    data = require_object(body)
    errors = null_and_unknown_details(data, ("expectedVersion",), DRAFT_IGNORED)
    version = data.get("expectedVersion")
    if "expectedVersion" not in data or (
        version is not None and (not isinstance(version, int) or isinstance(version, bool) or version < 1)
    ):
        errors.append(detail("expectedVersion", "VERSION_INVALID", "Onaylanan sürüm belirtilmeli."))
    if errors:
        raise validation_failed(errors)
    assert isinstance(version, int)
    return version


def unstorable(value: str) -> bool:
    """NUL or a lone surrogate: PostgreSQL cannot store it (review 0013 M-1)."""
    return any(c == "\x00" or "\ud800" <= c <= "\udfff" for c in value)


def model_text(channel: str, answer: dict[str, str]) -> tuple[str, str] | None:
    """The model's answer, checked again before it is stored: it is untrusted text (review 0013
    M-1). None = the answer does not fit the channel; it is AI_BAD_OUTPUT, nothing is saved."""
    subject = answer["subject"].strip() if channel == "email" else ""
    body = answer["body"].strip()
    if unstorable(subject) or unstorable(body) or "\n" in subject or "\r" in subject:
        return None
    if text_problems(channel, subject, body):
        return None
    return subject, body


def model_input(
    brand: Brand,
    ws: Workspace,
    channel: str,
    language: str,
    instruction: str,
    reply: dict[str, str] | None = None,
) -> dict[str, Any]:
    """R-3 / ADR 0004 madde 5 — the ONLY fields the model may see. The brand's e-mail and note,
    member e-mails, person names and other brands or workspaces never appear here. Spec 0017 R-9:
    a reply draft adds `reply` — the cleaned, masked reply and our sent e-mail's subject and text;
    never the replier's name or address, the contacts or the note."""
    data: dict[str, Any] = {
        "channel": channel,
        "language": language,
        "brand": {
            "name": brand.name,
            "category": brand.category,
            "instagram": brand.instagram,
            "website": brand.website,
        },
        "company": {"name": ws.name, "description": ws.description},
        "instruction": instruction,
    }
    if reply is not None:
        data["reply"] = {
            "incoming": reply["incoming"],
            "sent_subject": reply["sent_subject"],
            "sent_body": reply["sent_body"],
        }
    return data
