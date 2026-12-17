"""Spec 0013: AI e-mail / Instagram DM drafts on a brand of a creator workspace (ADR 0004).

Access follows 0012: `brand_workspace` (no role = missing workspace; not a creator account = no
brand) → the brand by id AND workspace → the draft by id AND brand. Editors and managers generate,
edit and delete unapproved drafts; only a manager approves; a viewer only reads (R-11).

Daily limit (R-8, AC-8): a slot is taken under a row lock on (workspace, Turkey-time day) and
committed BEFORE the model call, which runs outside any lock; a failed call gives the slot back.
Approval (R-5, AC-6): the draft row is locked and the approver's `expectedVersion` must match.
Privacy (R-10, AC-12): no text, instruction or model answer is ever logged or put in a rejection.
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Body, Depends, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member, require_manager_role
from .ai_client import AIClient, AIFailure, get_ai_client
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .config import REPLY_READ_TIMEOUT_SECONDS, get_google_oauth
from .gmail_client import GmailClient, GmailFailure, get_gmail_client
from .contact_rules import email_key
from .mail_rules import MESSAGES, STALE_SENDING_SECONDS, build_message, mail_error, new_message_id, validate_send
from .models import Brand, BrandProposal, GmailConnection, OutreachDailyUsage, OutreachDraft, Workspace, generate_uuid7
from .proposal_rules import draft_facts
from .outreach_rules import (
    DAILY_DRAFTS,
    model_input,
    model_text,
    next_reset,
    reply_subject,
    turkey_day,
    validate_approve,
    validate_edit,
    validate_generate,
    validate_reply_draft,
)
from .routes_brands import brand_workspace, find_brand, ordered_contacts, require_writer
from .reply_rules import display_name, latest_reply, reply_draft_error, reply_view, tracking
from .reply_text import prepare
from .routes_gmail import read_refresh_token

router = APIRouter(prefix="/api/workspaces/{workspace_id}/brands/{brand_id}/drafts", tags=["outreach"])

logger = logging.getLogger("bdm.api.outreach")

AI_FAILURE_MESSAGE = "Taslak hazırlanamadı. Günlük hakkınızdan düşülmedi; birazdan tekrar deneyin."
UNEXPECTED = "Beklenmeyen bir hata oluştu. Günlük hakkınızdan düşülmedi; lütfen tekrar deneyin."
UNEXPECTED_SLOT_KEPT = "Beklenmeyen bir hata oluştu; taslak kaydedilmedi. Lütfen biraz sonra tekrar deneyin."


def brand_gone() -> APIError:
    return APIError(status_code=404, code="BRAND_NOT_FOUND", message="Marka bulunamadı.")


def draft_not_found() -> APIError:
    return APIError(status_code=404, code="DRAFT_NOT_FOUND", message="Taslak bulunamadı.")


def draft_approved() -> APIError:
    return APIError(
        status_code=409, code="DRAFT_APPROVED", message="Onaylanan taslak değiştirilemez ve silinemez."
    )


def find_draft(db: Session, brand: Brand, draft_id: str, *, lock: bool = False) -> OutreachDraft:
    query = db.query(OutreachDraft).filter(OutreachDraft.id == draft_id, OutreachDraft.brand_id == brand.id)
    if lock:
        query = query.with_for_update()
    draft = query.one_or_none()
    if draft is None:
        raise draft_not_found()
    return draft


def draft_view(d: OutreachDraft) -> dict[str, Any]:
    return {
        "id": d.id,
        "brandId": d.brand_id,
        "channel": d.channel,
        "language": d.language,
        "instruction": d.instruction,
        "subject": d.subject,
        "body": d.body,
        "status": d.status,
        "version": d.version,
        "createdBy": d.created_by_email,
        "createdAt": d.created_at.isoformat(),
        "updatedAt": d.updated_at.isoformat(),
        "approvedBy": d.approved_by_email,
        "approvedAt": d.approved_at.isoformat() if d.approved_at else None,
        "sendState": effective_send_state(d),
        "sentBy": d.sent_by_email,
        "sentAt": d.sent_at.isoformat() if d.sent_at else None,
        # spec 0015 CB-7: the To and CC of the sent e-mail, or of the attempt whose result is unknown
        "sentTo": list(d.recipients_to) if effective_send_state(d) in ("sent", "unknown") else [],
        "sentCc": list(d.recipients_cc) if effective_send_state(d) in ("sent", "unknown") else [],
        "sentManually": d.sent_manually,
        # spec 0016: replies to the sent e-mail (count, latest sender address and time, flags)
        "reply": reply_view(d, now_utc()),
        # spec 0019 R-12: the proposal this draft was based on (its time); a record, never updated
        "basedOnProposalAt": d.proposal_generated_at.isoformat() if d.proposal_generated_at else None,
        # spec 0017 R-10: the sent draft and the reply this draft answers; never the reply's text
        "replyOf": reply_of_view(d),
    }


def reply_of_view(d: OutreachDraft) -> dict[str, Any] | None:
    if d.reply_of_draft_id is None and d.reply_to_at is None:
        return None
    from sqlalchemy.orm import object_session

    session = object_session(d)
    source = session.get(OutreachDraft, d.reply_of_draft_id) if session and d.reply_of_draft_id else None
    return {
        "draftId": d.reply_of_draft_id,
        "at": d.reply_to_at.isoformat() if d.reply_to_at else None,
        # R-11: who wrote the latest reply of the answered e-mail (0016 keeps this address); the To default
        "from": source.reply_last_from if source is not None else None,
    }


def effective_send_state(d: OutreachDraft) -> str | None:
    """A send that started over a minute ago and never finished (the process stopped) is unknown."""
    if (
        d.send_state == "sending"
        and d.send_started_at is not None
        and now_utc() - d.send_started_at > timedelta(seconds=STALE_SENDING_SECONDS)
    ):
        return "unknown"
    return d.send_state


def summary_view(d: OutreachDraft) -> dict[str, Any]:
    view = draft_view(d)
    del view["body"], view["instruction"]
    view["preview"] = d.subject or d.body[:120]
    return view


def quota(db: Session, ws: Workspace) -> dict[str, Any]:
    now = now_utc()
    row = db.get(OutreachDailyUsage, (ws.id, turkey_day(now)))
    used = row.used if row else 0
    return {
        "used": used,
        "limit": DAILY_DRAFTS,
        "remaining": max(0, DAILY_DRAFTS - used),
        "resetsAt": next_reset(now).isoformat(),
    }


def usage_row(db: Session, ws_id: str, day: Any) -> OutreachDailyUsage:
    """The day's row, created if missing, locked FOR UPDATE (concurrent requests queue here)."""
    db.execute(
        text(
            "INSERT INTO outreach_daily_usage (workspace_id, day, used) VALUES (:w, :d, 0) "
            "ON CONFLICT (workspace_id, day) DO NOTHING"
        ),
        {"w": ws_id, "d": day},
    )
    return (
        db.query(OutreachDailyUsage)
        .filter(OutreachDailyUsage.workspace_id == ws_id, OutreachDailyUsage.day == day)
        .with_for_update()
        .one()
    )


def take_slot(db: Session, ws_id: str, day: Any) -> None:
    row = usage_row(db, ws_id, day)
    if row.used >= DAILY_DRAFTS:
        db.rollback()
        message = "Bugünkü taslak hakkı doldu. Hak gece 00:00'da (Türkiye saati) yenilenir."
        raise APIError(
            status_code=429,
            code="DAILY_LIMIT_REACHED",
            message=message,
            details=[
                {
                    "field": "quota",
                    "code": "DAILY_LIMIT_REACHED",
                    "message": message,
                    "resetsAt": next_reset(now_utc()).isoformat(),
                }
            ],
        )
    row.used += 1
    db.commit()


def give_slot_back(db: Session, ws_id: str, day: Any) -> None:
    row = usage_row(db, ws_id, day)
    row.used = max(0, row.used - 1)
    db.commit()


def proposal_time(db: Session, brand_id: str) -> str | None:
    """Spec 0019 R-11: the brand's proposal time, so the form shows "Öneriye dayandır" only when one exists."""
    row = db.get(BrandProposal, brand_id)
    return row.generated_at.isoformat() if row else None


def ai_error(code: str) -> APIError:
    return APIError(status_code=504 if code == "AI_TIMEOUT" else 503, code=code, message=AI_FAILURE_MESSAGE)


@router.get("")
def list_drafts(
    workspace_id: str, brand_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, _ = brand_workspace(db, member, workspace_id)
    brand = find_brand(db, ws, brand_id)
    rows = (
        db.query(OutreachDraft)
        .filter(OutreachDraft.brand_id == brand.id)
        .order_by(OutreachDraft.created_at.desc(), OutreachDraft.id.desc())
        .all()
    )
    return {
        "drafts": [summary_view(d) for d in rows],
        "quota": quota(db, ws),
        "companyDescriptionEmpty": not ws.description.strip(),
        "proposalAt": proposal_time(db, brand.id),
    }


@router.post("", status_code=201)
def generate_draft(
    workspace_id: str,
    brand_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ai: AIClient = Depends(get_ai_client),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    brand = find_brand(db, ws, brand_id)
    channel, language, instruction, use_proposal = validate_generate(body)
    payload = model_input(brand, ws, channel, language, instruction)
    # spec 0019 R-11: the proposal's fit summary and ideas join the 0013 request only when asked for and
    # when the brand has one; otherwise the request is exactly 0013's (AC-8)
    proposal = db.get(BrandProposal, brand.id) if use_proposal else None
    proposal_at = proposal.generated_at if proposal is not None else None
    if proposal is not None:
        payload["proposal"] = draft_facts(proposal)
    draft, ws = _create_draft(
        db, member, workspace_id, ws.id, brand.id, ai, payload, channel, language, instruction, proposal_at=proposal_at
    )
    return {"draft": draft_view(draft), "quota": quota(db, ws)}


def _create_draft(
    db: Session,
    member: Member,
    workspace_id: str,
    ws_id: str,
    b_id: str,
    ai: AIClient,
    payload: dict[str, Any],
    channel: str,
    language: str,
    instruction: str,
    *,
    subject: str | None = None,
    reply_of: OutreachDraft | None = None,
    reply_message_id: str | None = None,
    reply_at: Any = None,
    proposal_at: Any = None,
) -> tuple[OutreachDraft, Workspace]:
    """One model call under a daily slot (0013, R-8): the slot is taken and committed first, the model
    runs outside any lock, and ANY failure gives the slot back and saves nothing (AC-9, review M-1).
    Spec 0017: a reply draft fixes its subject ("Re: …") and records which reply it answers.
    Spec 0019 R-12: a draft based on the brand's proposal records the proposal's time."""
    day = turkey_day(now_utc())
    take_slot(db, ws_id, day)  # committed: no lock is held during the model call
    # From here on, ANY failure gives the slot back and nothing is saved (AC-9, review M-1); an
    # unexpected one answers with a fixed code and is never re-raised, so no traceback (which
    # could carry the text as SQL parameters) reaches a log (AC-12).
    outcome = "error"
    reply_id = reply_of.id if reply_of is not None else None
    try:
        try:
            answer = ai.draft(payload)
        except AIFailure as failure:
            outcome = failure.code
            raise ai_error(failure.code) from None
        text_ok = model_text(channel, answer)
        if text_ok is None:
            outcome = "AI_BAD_OUTPUT"
            raise ai_error("AI_BAD_OUTPUT")
        model_subject, text_body = text_ok
        # the brand may have been deleted meanwhile: then nothing is saved and the slot goes back
        ws, _ = brand_workspace(db, member, workspace_id)
        brand_now = db.query(Brand).filter(Brand.id == b_id, Brand.workspace_id == ws.id).one_or_none()
        if brand_now is None:
            outcome = "brand_gone"
            raise brand_gone()
        if reply_id is not None and db.get(OutreachDraft, reply_id) is None:
            outcome = "draft_gone"  # the answered draft was deleted meanwhile
            raise draft_not_found()
        now = now_utc()
        draft = OutreachDraft(
            id=generate_uuid7(),
            brand_id=b_id,
            workspace_id=ws_id,
            channel=channel,
            language=language,
            instruction=instruction,
            subject=subject if subject is not None else model_subject,
            body=text_body,
            status="draft",
            version=1,
            created_by_user_id=member.user.id,
            created_by_email=member.user.email,
            created_at=now,
            updated_at=now,
            reply_of_draft_id=reply_id,
            reply_to_message_id=reply_message_id,
            reply_to_at=reply_at,
            proposal_generated_at=proposal_at,
        )
        db.add(draft)
        try:
            db.commit()
        except IntegrityError:
            outcome = "brand_gone"  # deleted between the check above and this commit
            raise brand_gone() from None
    except Exception as exc:
        # the clean-up may fail too (e.g. the connection is gone): its error is never re-raised, so
        # the first error (which may carry the text as SQL parameters) cannot reach a log through
        # the exception chain (review round 2 L-1); then the slot was not returned and the answer
        # makes no such promise
        returned = True
        try:
            db.rollback()
            give_slot_back(db, ws_id, day)
        except Exception as cleanup:  # noqa: BLE001 — any clean-up failure; logged by type only
            returned = False
            logger.error("outreach draft slot not returned: %s", type(cleanup).__name__)
        logger.info("outreach draft outcome=%s", outcome)  # the outcome only, never text
        if not returned:
            raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED_SLOT_KEPT) from None
        if isinstance(exc, APIError):
            raise exc from None
        logger.error("outreach draft failed unexpectedly: %s", type(exc).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED) from None
    logger.info("outreach draft outcome=ok")
    db.refresh(draft)
    return draft, ws


@router.get("/{draft_id}")
def get_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, _ = brand_workspace(db, member, workspace_id)
    return {"draft": draft_view(find_draft(db, find_brand(db, ws, brand_id), draft_id))}


@router.patch("/{draft_id}")
def edit_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    draft = find_draft(db, find_brand(db, ws, brand_id), draft_id, lock=True)
    if draft.status == "approved":
        db.rollback()
        raise draft_approved()
    subject, text_ = validate_edit(body, draft.channel, draft.subject, draft.body)
    if (subject, text_) != (draft.subject, draft.body):  # the last save wins (G-8)
        draft.subject, draft.body = subject, text_
        draft.version += 1
        draft.updated_at = now_utc()
    db.commit()
    db.refresh(draft)
    return {"draft": draft_view(draft)}


@router.post("/{draft_id}/approve")
def approve_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_manager_role(role)
    draft = find_draft(db, find_brand(db, ws, brand_id), draft_id, lock=True)
    expected = validate_approve(body)
    if draft.status == "approved":
        db.rollback()
        raise draft_approved()
    if draft.version != expected:
        current = draft_view(draft)
        db.rollback()
        message = "Onaylanmadı: taslak bu arada başka bir üye tarafından değiştirildi."
        raise APIError(
            status_code=409,
            code="DRAFT_CHANGED",
            message=message,
            details=[{"field": "expectedVersion", "code": "DRAFT_CHANGED", "message": message, "draft": current}],
        )
    now = now_utc()
    draft.status = "approved"
    draft.approved_by_user_id = member.user.id
    draft.approved_by_email = member.user.email
    draft.approved_at = now
    draft.updated_at = now
    db.commit()
    db.refresh(draft)
    return {"draft": draft_view(draft)}


@router.post("/{draft_id}/duplicate", status_code=201)
def duplicate_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    """G-3: a new draft with the same text; no model call, no daily slot."""
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    source = find_draft(db, find_brand(db, ws, brand_id), draft_id)
    now = now_utc()
    copy = OutreachDraft(
        id=generate_uuid7(),
        brand_id=source.brand_id,
        workspace_id=source.workspace_id,
        channel=source.channel,
        language=source.language,
        instruction=source.instruction,
        subject=source.subject,
        body=source.body,
        status="draft",
        version=1,
        created_by_user_id=member.user.id,
        created_by_email=member.user.email,
        created_at=now,
        updated_at=now,
        proposal_generated_at=source.proposal_generated_at,  # the same text, the same basis
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return {"draft": draft_view(copy)}


# --- Spec 0017 (ADR 0007): a draft answering the brand's reply -------------------------------------
#
# Read first, then the slot: the reply is read from Gmail at this moment (R-8) and nothing is held
# while Google answers; a read that fails costs no slot (AC-12). The text lives in local variables of
# this request only: never logged, never stored, never in an error (AC-9). Only this workspace's
# connection and the sent draft's own thread are used (AC-13).

MESSAGE_ID = re.compile(r"^<[^<>\s]{1,250}>$")


def _reply_refuse(db: Session, code: str) -> APIError:
    db.rollback()
    logger.info("outreach reply draft outcome=%s", code)
    if code in ("GMAIL_NOT_LINKED", "GMAIL_BROKEN", "GMAIL_UNAVAILABLE"):
        return mail_error(code)
    return reply_draft_error(code)


@router.post("/{draft_id}/reply-draft", status_code=201)
def reply_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ai: AIClient = Depends(get_ai_client),
    gmail: GmailClient = Depends(get_gmail_client),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)  # R-7: a viewer never prepares one
    brand = find_brand(db, ws, brand_id)
    source = find_draft(db, brand, draft_id)
    language, instruction = validate_reply_draft(body)
    conn = db.get(GmailConnection, ws.id)  # only this workspace's connection, never another's
    if source.channel != "email" or effective_send_state(source) != "sent":
        raise _reply_refuse(db, "REPLY_NOT_FOUND")
    if conn is None:
        raise _reply_refuse(db, "GMAIL_NOT_LINKED")
    if conn.status == "broken":
        raise _reply_refuse(db, "GMAIL_BROKEN")
    if not conn.text_read_granted:
        raise _reply_refuse(db, "GMAIL_READ_NOT_GRANTED")  # AC-11: no request to Gmail
    if tracking(source, conn, now_utc()) not in ("tracked", "expired") or source.gmail_thread_id is None:
        raise _reply_refuse(db, "REPLY_NOT_FOUND")  # no thread, or one in an account no longer connected
    if get_google_oauth() is None:
        raise _reply_refuse(db, "GMAIL_UNAVAILABLE")
    if quota(db, ws)["remaining"] <= 0:
        take_slot(db, ws.id, turkey_day(now_utc()))  # answers DAILY_LIMIT_REACHED; nothing read
    try:
        refresh = read_refresh_token(conn)
    except GmailFailure:
        _mark_broken(db, ws.id)
        logger.info("outreach reply draft outcome=GMAIL_BROKEN")
        raise mail_error("GMAIL_BROKEN") from None
    ws_id, b_id, address, thread_id = ws.id, brand.id, conn.address, source.gmail_thread_id
    sent_subject, sent_body = source.subject, source.body
    payload_base = model_input(brand, ws, "email", language, instruction)
    db.commit()  # nothing is held while Google answers

    try:
        access = gmail.access_token(refresh)
        messages = gmail.thread_full(access, thread_id, timeout=REPLY_READ_TIMEOUT_SECONDS)
    except GmailFailure as failure:
        if failure.code == "GMAIL_BROKEN":
            _mark_broken(db, ws_id)
            raise _reply_refuse(db, "GMAIL_BROKEN") from None
        if failure.code == "GMAIL_READ_NOT_GRANTED":
            db.rollback()
            row = db.get(GmailConnection, ws_id)
            if row is not None:
                row.text_read_granted = False  # Google says the permission is gone
            db.commit()
            raise _reply_refuse(db, "GMAIL_READ_NOT_GRANTED") from None
        if failure.code == "GMAIL_THREAD_GONE":
            raise _reply_refuse(db, "REPLY_NOT_FOUND") from None
        raise _reply_refuse(db, "REPLY_READ_FAILED") from None
    except Exception as exc:  # noqa: BLE001 — logged by type only; the message may hold the text
        logger.error("outreach reply read failed unexpectedly: %s", type(exc).__name__)
        raise _reply_refuse(db, "REPLY_READ_FAILED") from None
    kind, message = latest_reply(messages, address)
    if kind == "none" or message is None:
        raise _reply_refuse(db, "REPLY_ONLY_AUTO" if kind == "only_auto" else "REPLY_NOT_FOUND")
    incoming, truncated = prepare(message.text, display_name(message.headers.get("From", "")))
    del messages
    if not incoming:
        raise _reply_refuse(db, "REPLY_EMPTY")
    raw_id = message.headers.get("Message-ID", "").strip()
    reply_message_id = raw_id if MESSAGE_ID.match(raw_id) else None
    reply_at = datetime.fromtimestamp(message.received_ms / 1000, tz=UTC)
    del message
    payload = {**payload_base, "reply": {"incoming": incoming, "sent_subject": sent_subject, "sent_body": sent_body}}
    del incoming
    source_now = db.get(OutreachDraft, draft_id)
    if source_now is None:  # review F-5: deleted while Gmail answered — no unlinked "Re:" draft, no slot
        db.rollback()
        logger.info("outreach reply draft outcome=draft_gone")
        raise draft_not_found()
    draft, ws = _create_draft(
        db, member, workspace_id, ws_id, b_id, ai, payload, "email", language, instruction,
        subject=reply_subject(sent_subject),
        reply_of=source_now,
        reply_message_id=reply_message_id,
        reply_at=reply_at,
    )
    return {"draft": draft_view(draft), "quota": quota(db, ws), "truncated": truncated}


@router.delete("/{draft_id}", status_code=204)
def delete_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    draft = find_draft(db, find_brand(db, ws, brand_id), draft_id, lock=True)
    if draft.status == "approved":
        db.rollback()
        raise draft_approved()
    db.delete(draft)
    db.commit()
    return Response(status_code=204)


# --- Spec 0014: sending an approved e-mail draft from the company's Gmail -------------------------
#
# One send at most (R-6, AC-6): the draft row is locked, its state checked and `sending` committed
# BEFORE Google is called; the call runs outside any lock, and a second request meanwhile sees
# `sending`. A certain failure puts the state back (R-7); a timeout makes it `unknown` (R-7a). The
# connection is found only through the draft's own workspace (R-9). No text, recipient or token is
# logged: only the outcome code.


def _finish_send(db: Session, draft_id: str, apply: Any) -> OutreachDraft | None:
    """Record the outcome in a fresh transaction; None if the draft is gone meanwhile."""
    db.rollback()
    row = db.query(OutreachDraft).filter(OutreachDraft.id == draft_id).with_for_update().one_or_none()
    if row is not None:
        apply(row)
    db.commit()
    if row is not None:
        db.refresh(row)
    return row


def _mark_broken(db: Session, workspace_id: str) -> None:
    db.rollback()
    conn = db.get(GmailConnection, workspace_id)
    if conn is not None:
        conn.status = "broken"
    db.commit()


@router.post("/{draft_id}/send")
def send_draft(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    gmail: GmailClient = Depends(get_gmail_client),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_manager_role(role)
    # spec 0015: the brand row is locked first, so no contact changes while the recipients are checked;
    # a missing brand answers 404 before the request's shape is read (0014 review round 1 L-3)
    brand = find_brand(db, ws, brand_id, lock=True)
    try:
        force, asked_to, asked_cc = validate_send(body)
    except APIError:
        db.rollback()
        raise
    draft = find_draft(db, brand, draft_id, lock=True)
    state = effective_send_state(draft)

    def refuse(code: str) -> APIError:
        db.rollback()
        logger.info("outreach send outcome=%s", code)
        return mail_error(code)

    if draft.channel != "email":
        raise refuse("DRAFT_NOT_EMAIL")
    if draft.status != "approved":
        raise refuse("DRAFT_NOT_APPROVED")
    if state == "sent":
        raise refuse("DRAFT_ALREADY_SENT")
    if state == "sending":
        raise refuse("DRAFT_SEND_IN_PROGRESS")
    if force and state != "unknown":
        raise refuse("DRAFT_NOT_UNKNOWN")
    if state == "unknown" and not force:
        raise refuse("DRAFT_SEND_UNKNOWN")
    contacts = ordered_contacts(db, brand.id)
    if not contacts:
        raise refuse("BRAND_NO_CONTACTS")
    if asked_to is None:
        # G-4: "Yine de gönder" goes to the unknown attempt's own recipients, checked again (a forced
        # send may instead name the ones chosen again after "Alıcılar değişti", plan A-1)
        asked_to, asked_cc = list(draft.recipients_to), list(draft.recipients_cc)
    # C-7, CB-6: every recipient must still be a contact of this brand at send time; the contact's
    # saved address is what goes out
    by_key = {c.email_key: c.email for c in contacts}
    if not asked_to or any(email_key(a) not in by_key for a in asked_to + asked_cc):
        raise refuse("RECIPIENTS_CHANGED")
    to = [by_key[email_key(a)] for a in asked_to]
    cc = [by_key[email_key(a)] for a in asked_cc]
    conn = db.get(GmailConnection, ws.id)  # only this workspace's connection, never another's
    if conn is None:
        raise refuse("GMAIL_NOT_LINKED")
    if conn.status == "broken":
        raise refuse("GMAIL_BROKEN")
    if get_google_oauth() is None:
        raise refuse("GMAIL_UNAVAILABLE")
    try:
        refresh = read_refresh_token(conn)
    except GmailFailure:
        _mark_broken(db, ws.id)
        logger.info("outreach send outcome=GMAIL_BROKEN")
        raise mail_error("GMAIL_BROKEN") from None
    # spec 0017 R-11: a reply draft goes into the answered e-mail's thread, when that e-mail went from
    # this same account
    thread_to: str | None = None
    in_reply_to: str | None = None
    references: list[str] = []
    if draft.reply_of_draft_id is not None:
        answered = db.get(OutreachDraft, draft.reply_of_draft_id)
        if answered is not None and answered.gmail_thread_id and answered.sent_from_address == conn.address:
            thread_to = answered.gmail_thread_id
            in_reply_to = draft.reply_to_message_id
            references = [r for r in (answered.message_id, draft.reply_to_message_id) if r]
    previous = draft.send_state if draft.send_state != "sending" else "unknown"
    previous_to, previous_cc = list(draft.recipients_to), list(draft.recipients_cc)
    message_id = new_message_id()
    sender, address, subject, text_body = ws.name, conn.address, draft.subject, draft.body
    ws_id, d_id = ws.id, draft.id
    draft.send_state = "sending"
    draft.send_started_at = now_utc()
    draft.message_id = message_id
    # the addresses this attempt goes to (0014 review round 1 L-2; spec 0015 C-6)
    draft.recipients_to, draft.recipients_cc = to, cc
    db.commit()  # the claim is visible; no lock is held while Google answers

    reached_send = False
    outcome = "error"
    thread_id: str | None = None
    try:
        try:
            access = gmail.access_token(refresh)
            raw = build_message(
                sender, address, to, cc, subject, text_body, message_id,
                in_reply_to=in_reply_to, references=references,
            )
            reached_send = True
            thread_id = gmail.send(access, raw, thread_to)
            outcome = "ok"
        except GmailFailure as failure:
            outcome = failure.code
    except Exception as exc:  # noqa: BLE001 — logged by type only; the message may hold the text
        logger.error("outreach send failed unexpectedly: %s", type(exc).__name__)
        outcome = "GMAIL_SEND_UNKNOWN" if reached_send else "GMAIL_REJECTED"

    if outcome == "GMAIL_BROKEN":
        _mark_broken(db, ws_id)

    def apply(row: OutreachDraft) -> None:
        # only this attempt's own claim is settled: a manager may have marked it, or sent it again,
        # after it went stale meanwhile; that later record is never overwritten (review round 1 L-1)
        if row.send_state != "sending" or row.message_id != message_id:
            return
        if outcome == "ok":
            row.send_state = "sent"
            row.sent_at = now_utc()
            row.sent_by_user_id = member.user.id
            row.sent_by_email = member.user.email
            row.recipients_to, row.recipients_cc = to, cc
            row.sent_manually = False
            # spec 0016 (ADR 0006): the thread whose headers the reply check reads, and the account it
            # went from (G-7); no thread id from Google = not tracked
            row.gmail_thread_id = thread_id
            row.sent_from_address = address
            row.reply_count, row.reply_last_from, row.reply_last_at = 0, None, None
            row.reply_auto, row.reply_bounced, row.replies_checked_at = False, False, None
        elif outcome == "GMAIL_SEND_UNKNOWN":
            row.send_state = "unknown"
        else:
            row.send_state = previous  # certain: nothing went out this time
            row.recipients_to, row.recipients_cc = previous_to, previous_cc

    try:
        row = _finish_send(db, d_id, apply)
    except Exception as exc:  # noqa: BLE001 — logged by type only
        logger.error("outreach send record failed: %s", type(exc).__name__)

        def as_unknown(row: OutreachDraft) -> None:
            # the outcome could not be written: the draft says "unknown" now rather than "sending"
            # until the stale rule (review round 1 L-6); only this attempt's own claim
            if row.send_state == "sending" and row.message_id == message_id:
                row.send_state = "unknown"

        try:
            _finish_send(db, d_id, as_unknown)
        except Exception as again:  # noqa: BLE001 — the stale rule turns the claim into unknown later
            logger.error("outreach send unknown not recorded: %s", type(again).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=MESSAGES["GMAIL_SEND_UNKNOWN"]) from None
    logger.info("outreach send outcome=%s", outcome)
    if outcome != "ok":
        raise mail_error(outcome)
    if row is None:
        raise draft_not_found()
    return {"draft": draft_view(row)}


@router.post("/{draft_id}/mark-sent")
def mark_sent(
    workspace_id: str,
    brand_id: str,
    draft_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
):
    """R-7a: after checking Gmail's Sent folder, a manager records the unknown send as sent; no
    e-mail is sent."""
    ws, role = brand_workspace(db, member, workspace_id)
    require_manager_role(role)
    brand = find_brand(db, ws, brand_id)
    draft = find_draft(db, brand, draft_id, lock=True)
    if effective_send_state(draft) != "unknown":
        db.rollback()
        raise mail_error("DRAFT_NOT_UNKNOWN")
    draft.send_state = "sent"
    draft.sent_at = now_utc()
    draft.sent_by_user_id = member.user.id
    draft.sent_by_email = member.user.email
    # G-4: the unknown attempt's recipients, recorded as they are, not checked against today's contacts
    draft.sent_manually = True
    db.commit()
    db.refresh(draft)
    logger.info("outreach send outcome=marked_sent")
    return {"draft": draft_view(draft)}
