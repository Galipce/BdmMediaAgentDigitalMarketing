"""Spec 0016 (ADR 0006): checking the replies to the company's sent e-mails.

An editor or a manager of a creator workspace starts a check (the panel does on opening, and on
"Cevapları kontrol et"); a viewer only sees the last result (R-4, R-10). A local business or a
workspace the member cannot see answers as a missing workspace (0010).

At most one check a minute per company goes to Gmail (G-6): the `reply_checks` row is claimed under a
short lock and committed, no lock is held while Google answers (0014 send pattern). Only threads this
panel sent from the connected account in the last 60 days are read, newest first, at most 100, with
headers only. Results are written in one transaction; the last-check time moves only on a complete
check (plan R-5). Only the outcome and counts are logged — never an address (R-9).
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .access import Member, current_member
from .clock import now_utc
from .config import (
    REPLY_CHECK_MAX_THREADS,
    REPLY_CHECK_MIN_SECONDS,
    REPLY_CHECK_TIMEOUT_SECONDS,
    REPLY_WINDOW_DAYS,
    get_google_oauth,
)
from .db import get_db
from .gmail_client import GmailClient, GmailFailure, get_gmail_client
from .mail_rules import mail_error
from .models import GmailConnection, OutreachDraft, ReplyCheck
from .reply_rules import ReplyResult, classify, reply_error
from .routes_brands import require_writer
from .routes_gmail import gmail_workspace, read_refresh_token

router = APIRouter(tags=["gmail"])
logger = logging.getLogger("bdm.api.replies")


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _claim(db: Session, ws_id: str) -> tuple[bool, str | None]:
    """G-6: True when this request may go to Gmail; otherwise the last complete check's time."""
    db.execute(insert(ReplyCheck).values(workspace_id=ws_id).on_conflict_do_nothing())
    check = db.query(ReplyCheck).filter(ReplyCheck.workspace_id == ws_id).with_for_update().one()
    now = now_utc()
    if check.started_at is not None and now - check.started_at < timedelta(seconds=REPLY_CHECK_MIN_SECONDS):
        checked = _iso(check.checked_at)
        db.rollback()
        return False, checked
    check.started_at = now
    db.commit()
    return True, None


def _targets(db: Session, ws_id: str, address: str) -> list[tuple[str, str]]:
    since = now_utc() - timedelta(days=REPLY_WINDOW_DAYS)
    rows = (
        db.query(OutreachDraft.id, OutreachDraft.gmail_thread_id)
        .filter(
            OutreachDraft.workspace_id == ws_id,
            OutreachDraft.send_state == "sent",
            OutreachDraft.gmail_thread_id.isnot(None),
            OutreachDraft.sent_from_address == address,  # G-7: only the connected account's threads
            OutreachDraft.sent_at >= since,
        )
        .order_by(OutreachDraft.sent_at.desc(), OutreachDraft.id.desc())
        .limit(REPLY_CHECK_MAX_THREADS)
        .all()
    )
    return [(d_id, tid) for d_id, tid in rows if tid is not None]


@router.post("/api/workspaces/{workspace_id}/gmail/replies/check")
def check_replies(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    gmail: GmailClient = Depends(get_gmail_client),
):
    ws, role = gmail_workspace(db, member, workspace_id)
    require_writer(role)  # R-10: a viewer never starts a check
    conn = db.get(GmailConnection, ws.id)  # only this workspace's connection, never another's (R-9)
    if conn is None:
        raise mail_error("GMAIL_NOT_LINKED")
    if conn.status == "broken":
        raise mail_error("GMAIL_BROKEN")
    if not conn.read_granted:
        raise reply_error("GMAIL_READ_NOT_GRANTED")  # R-7: no request to Gmail
    if get_google_oauth() is None:
        raise mail_error("GMAIL_UNAVAILABLE")
    ws_id, address = ws.id, conn.address
    try:
        refresh = read_refresh_token(conn)
    except GmailFailure:
        _settle(db, ws_id, {}, "GMAIL_BROKEN")
        raise mail_error("GMAIL_BROKEN") from None
    go, checked = _claim(db, ws_id)
    if not go:
        return {"repliesCheckedAt": checked, "throttled": True}
    targets = _targets(db, ws_id, address)
    db.commit()  # nothing is held while Google answers

    results: dict[str, tuple[str, ReplyResult]] = {}
    failure: str | None = None
    deadline = time.monotonic() + REPLY_CHECK_TIMEOUT_SECONDS
    try:
        access = gmail.access_token(refresh)
        for d_id, tid in targets:
            left = deadline - time.monotonic()
            if left <= 0:
                failure = "REPLIES_CHECK_FAILED"  # the 30 s limit (AC-7)
                break
            try:
                messages = gmail.thread_headers(access, tid, timeout=left)
            except GmailFailure as f:
                if f.code == "GMAIL_THREAD_GONE":
                    continue  # plan R-6: deleted in Gmail; its last state stays
                failure = f.code
                break
            results[d_id] = (tid, classify(messages, address))
    except GmailFailure as f:
        failure = f.code
    except Exception as exc:  # noqa: BLE001 — logged by type only
        logger.error("reply check failed unexpectedly: %s", type(exc).__name__)
        failure = "REPLIES_CHECK_FAILED"

    checked = _settle(db, ws_id, results, failure)
    logger.info("reply check outcome=%s threads=%d read=%d", failure or "ok", len(targets), len(results))
    if failure == "GMAIL_BROKEN":
        raise mail_error("GMAIL_BROKEN")
    if failure == "GMAIL_READ_NOT_GRANTED":
        raise reply_error("GMAIL_READ_NOT_GRANTED")
    if failure is not None:
        raise reply_error("REPLIES_CHECK_FAILED")
    return {"repliesCheckedAt": checked, "throttled": False}


def _settle(db: Session, ws_id: str, results: dict[str, tuple[str, ReplyResult]], failure: str | None) -> str | None:
    """One transaction: each finished thread's result (if the draft still tracks that thread), the
    connection's state on a refusal, and the last-check time on a complete check only (plan R-5)."""
    db.rollback()
    now = now_utc()
    if results:
        rows = db.query(OutreachDraft).filter(OutreachDraft.id.in_(list(results))).with_for_update().all()
        for row in rows:
            tid, r = results[row.id]
            if row.workspace_id != ws_id or row.gmail_thread_id != tid:
                continue
            row.reply_count, row.reply_last_from, row.reply_last_at = r.count, r.last_from, r.last_at
            row.reply_auto, row.reply_bounced, row.replies_checked_at = r.auto, r.bounced, now
    conn = db.get(GmailConnection, ws_id)
    if conn is not None and failure == "GMAIL_BROKEN":
        conn.status = "broken"
    if conn is not None and failure == "GMAIL_READ_NOT_GRANTED":
        conn.read_granted = False  # Google says the permission is gone
    check = db.query(ReplyCheck).filter(ReplyCheck.workspace_id == ws_id).with_for_update().one_or_none()
    if check is not None:
        if failure is None:
            check.checked_at = now
        else:
            check.started_at = None  # "Tekrar dene" may go to Gmail at once
    checked = _iso(check.checked_at) if check is not None else None
    db.commit()
    return checked
