"""Spec 0016 (ADR 0006): what a sent e-mail's Gmail thread says about replies, and how a draft shows it.

Only the headers in gmail_client.REPLY_HEADERS are ever read. From them the panel keeps a count, the
latest reply's sender address (no display name) and time, and two flags (R-3). Nothing here is logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import object_session

from .config import REPLY_WINDOW_DAYS
from .errors import APIError
from .gmail_client import ThreadMessage
from .models import GmailConnection, OutreachDraft

MESSAGES = {
    "GMAIL_READ_NOT_GRANTED": "Cevapları görmek için Gmail'i yeniden bağlayın.",
    "REPLIES_CHECK_FAILED": "Cevaplar kontrol edilemedi. Son bilinen durum gösteriliyor; tekrar deneyin.",
}
STATUS = {"GMAIL_READ_NOT_GRANTED": 409, "REPLIES_CHECK_FAILED": 502}

BOUNCE_SENDERS = ("mailer-daemon", "postmaster")


def reply_error(code: str) -> APIError:
    return APIError(status_code=STATUS[code], code=code, message=MESSAGES[code])


@dataclass
class ReplyResult:
    count: int
    last_from: str | None
    last_at: datetime | None
    auto: bool
    bounced: bool


def _address(header: str) -> str:
    """The bare address of a From header; the display name is dropped here and never kept (R-3)."""
    return parseaddr(header)[1].strip().lower()


def _is_bounce(m: ThreadMessage, sender: str) -> bool:
    local = sender.split("@", 1)[0]
    content_type = m.headers.get("Content-Type", "").lower()
    return local in BOUNCE_SENDERS or content_type.startswith("multipart/report")


def _is_auto(m: ThreadMessage) -> bool:
    auto_submitted = m.headers.get("Auto-Submitted", "").strip().lower()
    precedence = m.headers.get("Precedence", "").strip().lower()
    return (auto_submitted not in ("", "no")) or "X-Autoreply" in m.headers or precedence == "auto_reply"


def classify(messages: list[ThreadMessage], own_address: str) -> ReplyResult:
    """R-2: a reply is a message in the thread that is not ours — neither labelled SENT nor from the
    connected address. A delivery failure notice is not a reply (G-4); an automatic one is, marked (G-3)."""
    own = own_address.strip().lower()
    replies: list[tuple[int, str, bool]] = []
    bounced = False
    for m in messages:
        sender = _address(m.headers.get("From", ""))
        if "SENT" in m.labels or sender == own or not sender:
            continue
        if _is_bounce(m, sender):
            bounced = True
            continue
        replies.append((m.received_ms, sender, _is_auto(m)))
    if not replies:
        return ReplyResult(0, None, None, False, bounced)
    at_ms, sender, _ = max(replies, key=lambda r: r[0])  # the latest one (AC-1)
    return ReplyResult(
        count=len(replies),
        last_from=sender,
        last_at=datetime.fromtimestamp(at_ms / 1000, tz=UTC),
        auto=all(r[2] for r in replies),
        bounced=bounced,
    )


def tracking(d: OutreachDraft, conn: GmailConnection | None, now: datetime) -> str:
    """G-2, G-6, G-7: untracked (no thread: sent before 0016 or marked by hand), expired (60 days),
    other_account (sent from an account no longer connected), else tracked. With no connection at all
    the record stays as it is (G-8)."""
    if d.gmail_thread_id is None or d.sent_at is None:
        return "untracked"
    if now - d.sent_at > timedelta(days=REPLY_WINDOW_DAYS):
        return "expired"
    if conn is not None and d.sent_from_address is not None and conn.address != d.sent_from_address:
        return "other_account"
    return "tracked"


def gmail_url(d: OutreachDraft) -> str | None:
    if d.gmail_thread_id is None or d.sent_from_address is None:
        return None
    return f"https://mail.google.com/mail/?authuser={quote(d.sent_from_address, safe='')}#all/{d.gmail_thread_id}"


def reply_view(d: OutreachDraft, now: datetime) -> dict[str, Any] | None:
    """The `reply` of a draft view; null until the draft is sent."""
    if d.send_state != "sent":
        return None
    session = object_session(d)
    conn = session.get(GmailConnection, d.workspace_id) if session is not None else None
    return {
        "tracking": tracking(d, conn, now),
        "count": d.reply_count,
        "lastFrom": d.reply_last_from,
        "lastAt": d.reply_last_at.isoformat() if d.reply_last_at else None,
        "auto": d.reply_auto,
        "bounced": d.reply_bounced,
        "gmailUrl": gmail_url(d),
    }


# --- Spec 0017 (ADR 0007): the reply a reply draft answers -------------------------------------------

REPLY_DRAFT_MESSAGES = {
    "REPLY_NOT_FOUND": "Cevap Gmail'de bulunamadı (silinmiş olabilir). Hak düşmedi.",
    "REPLY_ONLY_AUTO": "Yalnızca otomatik yanıt var; yanıtlanacak bir cevap yok. Hak düşmedi.",
    "REPLY_EMPTY": "Cevabın metni boş; yanıtlanacak bir şey yok. Hak düşmedi.",
    "REPLY_READ_FAILED": "Cevap Gmail'den okunamadı. Hak düşmedi; birazdan tekrar deneyin.",
    "GMAIL_READ_NOT_GRANTED": "Cevap taslağı için Gmail'i yeniden bağlayın.",
}
REPLY_DRAFT_STATUS = {
    "REPLY_NOT_FOUND": 404,
    "REPLY_ONLY_AUTO": 409,
    "REPLY_EMPTY": 409,
    "REPLY_READ_FAILED": 502,
    "GMAIL_READ_NOT_GRANTED": 409,
}


def reply_draft_error(code: str) -> APIError:
    return APIError(status_code=REPLY_DRAFT_STATUS[code], code=code, message=REPLY_DRAFT_MESSAGES[code])


def latest_reply(messages: list[Any], own_address: str) -> tuple[str, Any | None]:
    """G-6: the latest reply that is not ours, not a delivery failure and not automatic (the 0016
    rules). Returns ("ok", message), ("only_auto", None) or ("none", None)."""
    own = own_address.strip().lower()
    replies = []
    for m in messages:
        sender = _address(m.headers.get("From", ""))
        if "SENT" in m.labels or sender == own or not sender or _is_bounce(m, sender):
            continue
        replies.append(m)
    if not replies:
        return "none", None
    real = [m for m in replies if not _is_auto(m)]
    if not real:
        return "only_auto", None
    return "ok", max(real, key=lambda m: m.received_ms)


def display_name(from_header: str) -> str:
    """The replier's display name, kept in memory only to mask it (R-9); never stored."""
    return parseaddr(from_header)[0].strip()
