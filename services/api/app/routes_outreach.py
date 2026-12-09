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
from .models import Brand, OutreachDailyUsage, OutreachDraft, Workspace, generate_uuid7
from .outreach_rules import (
    DAILY_DRAFTS,
    model_input,
    model_text,
    next_reset,
    turkey_day,
    validate_approve,
    validate_edit,
    validate_generate,
)
from .routes_brands import brand_workspace, find_brand, require_writer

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
    }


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
    channel, language, instruction = validate_generate(body)
    payload = model_input(brand, ws, channel, language, instruction)
    ws_id, b_id = ws.id, brand.id
    day = turkey_day(now_utc())
    take_slot(db, ws_id, day)  # committed: no lock is held during the model call
    # From here on, ANY failure gives the slot back and nothing is saved (AC-9, review M-1); an
    # unexpected one answers with a fixed code and is never re-raised, so no traceback (which
    # could carry the text as SQL parameters) reaches a log (AC-12).
    outcome = "error"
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
        subject, text_body = text_ok
        # the brand may have been deleted meanwhile: then nothing is saved and the slot goes back
        ws, _ = brand_workspace(db, member, workspace_id)
        brand_now = db.query(Brand).filter(Brand.id == b_id, Brand.workspace_id == ws.id).one_or_none()
        if brand_now is None:
            outcome = "brand_gone"
            raise brand_gone()
        now = now_utc()
        draft = OutreachDraft(
            id=generate_uuid7(),
            brand_id=b_id,
            workspace_id=ws_id,
            channel=channel,
            language=language,
            instruction=instruction,
            subject=subject,
            body=text_body,
            status="draft",
            version=1,
            created_by_user_id=member.user.id,
            created_by_email=member.user.email,
            created_at=now,
            updated_at=now,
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
    return {"draft": draft_view(draft), "quota": quota(db, ws)}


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
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return {"draft": draft_view(copy)}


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
