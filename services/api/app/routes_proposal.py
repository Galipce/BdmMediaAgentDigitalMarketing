"""Spec 0019: the collaboration proposal (iş birliği önerisi) of a creator company's brand.

Editors and managers prepare it, every role reads it (R-3, AC-10). It needs the company's creator
analysis (R-4) and is built only from R-9's fields (`proposal_rules.model_input`). One proposal per
brand at a time (`brand_proposal_runs`), at most 10 successful ones per company per Turkey-time day,
at most 60 seconds (R-8). The result is written only if the brand still exists and the Instagram
connection is still the one the analysis came from (G-7). A failure never changes the previous
proposal and never counts against the day; only the outcome is logged, never data (R-10).

Access: the workspace is read through `brand_workspace` (a company the member has no role in answers
WORKSPACE_NOT_FOUND, a local business or another company's brand BRAND_NOT_FOUND, R-14).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member
from .ai_client import AIFailure, ProposalAIClient, get_proposal_ai_client
from .clock import now_utc
from .db import get_db
from .errors import APIError
from .models import (
    Brand,
    BrandProposal,
    BrandProposalRun,
    CreatorAnalysis,
    InstagramConnection,
    ProposalDailyUsage,
    Workspace,
)
from .outreach_rules import turkey_day
from .proposal_rules import (
    DAILY_LIMIT,
    STALE_SECONDS,
    TIMEOUT_SECONDS,
    analysis_old,
    model_input,
    model_output,
    proposal_error,
    proposal_view,
)
from .routes_brands import brand_workspace, find_brand, require_writer

router = APIRouter(prefix="/api/workspaces/{workspace_id}/brands/{brand_id}/proposal", tags=["proposal"])
logger = logging.getLogger("bdm.api.proposal")

UNEXPECTED = "Beklenmeyen bir hata oluştu. Günlük hakkınızdan düşülmedi; lütfen tekrar deneyin."
SAVE_MARGIN_SECONDS = 2.0  # a little room under the 60 s budget for writing the result


def used_today(db: Session, ws_id: str) -> int:
    row = db.get(ProposalDailyUsage, (ws_id, turkey_day(now_utc())))
    return row.used if row else 0


def running(db: Session, brand_id: str) -> bool:
    run = db.get(BrandProposalRun, brand_id)
    return run is not None and now_utc() - run.started_at < timedelta(seconds=STALE_SECONDS)


def response(db: Session, ws: Workspace, brand: Brand) -> dict[str, Any]:
    analysis = db.get(CreatorAnalysis, ws.id)
    return {
        "proposal": proposal_view(db.get(BrandProposal, brand.id), analysis),
        "analysisGeneratedAt": analysis.generated_at.isoformat() if analysis else None,
        "analysisOld": analysis_old(analysis, now_utc()) if analysis else False,
        "remainingToday": max(0, DAILY_LIMIT - used_today(db, ws.id)),
        "running": running(db, brand.id),
    }


@router.get("")
def get_proposal(
    workspace_id: str, brand_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)
):
    ws, _ = brand_workspace(db, member, workspace_id)
    return response(db, ws, find_brand(db, ws, brand_id))


def claim_run(db: Session, ws_id: str, brand_id: str) -> datetime:
    """R-8: one running proposal per brand (other brands run freely); a row older than the stale limit
    is a crashed run. Returns this run's start, which names the row as ours."""
    db.execute(
        text(
            "INSERT INTO brand_proposal_runs (brand_id, workspace_id, started_at) VALUES (:b, :w, :t) "
            "ON CONFLICT (brand_id) DO NOTHING"
        ),
        {"b": brand_id, "w": ws_id, "t": now_utc() - timedelta(seconds=STALE_SECONDS + 1)},
    )
    run = db.query(BrandProposalRun).filter(BrandProposalRun.brand_id == brand_id).with_for_update().one()
    if now_utc() - run.started_at < timedelta(seconds=STALE_SECONDS):
        db.rollback()
        raise proposal_error("PROPOSAL_RUNNING")
    started = now_utc()
    run.started_at = started
    db.commit()
    return started


def _ours(db: Session, brand_id: str, started: datetime):
    """This run's row only: a run that took over a stale one is never released by the old one."""
    return db.query(BrandProposalRun).filter(
        BrandProposalRun.brand_id == brand_id, BrandProposalRun.started_at == started
    )


def release_run(db: Session, brand_id: str, started: datetime) -> None:
    _ours(db, brand_id, started).delete(synchronize_session=False)
    db.commit()


def count_success(db: Session, ws_id: str) -> None:
    """Locked like the 0013 quota row; the check constraint keeps the day at 10 at most."""
    day = turkey_day(now_utc())
    db.execute(
        text(
            "INSERT INTO proposal_daily_usage (workspace_id, day, used) VALUES (:w, :d, 0) "
            "ON CONFLICT (workspace_id, day) DO NOTHING"
        ),
        {"w": ws_id, "d": day},
    )
    row = (
        db.query(ProposalDailyUsage)
        .filter(ProposalDailyUsage.workspace_id == ws_id, ProposalDailyUsage.day == day)
        .with_for_update()
        .one()
    )
    if row.used >= DAILY_LIMIT:
        raise proposal_error("PROPOSAL_LIMIT")
    row.used += 1


class _Deadline:
    def __init__(self, seconds: float) -> None:
        self.end = time.monotonic() + seconds

    def left(self) -> float:
        left = self.end - time.monotonic()
        if left <= 0:
            raise proposal_error("AI_TIMEOUT")
        return left


@router.post("")
def prepare_proposal(
    workspace_id: str,
    brand_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ai: ProposalAIClient = Depends(get_proposal_ai_client),
):
    ws, role = brand_workspace(db, member, workspace_id)
    require_writer(role)
    brand = find_brand(db, ws, brand_id)
    ws_id, b_id = ws.id, brand.id
    analysis = db.get(CreatorAnalysis, ws_id)
    if analysis is None:
        raise proposal_error("ANALYSIS_MISSING")  # R-4: the model is not asked, no slot is used
    if used_today(db, ws_id) >= DAILY_LIMIT:
        raise proposal_error("PROPOSAL_LIMIT")
    # what the result must still match when it is written (G-7)
    conn = db.get(InstagramConnection, ws_id)
    linked_at = conn.linked_at if conn else None
    ig_user_id = analysis.ig_user_id
    analysis_at = analysis.generated_at
    payload = model_input(brand, ws, analysis)
    started = claim_run(db, ws_id, b_id)  # committed: no lock is held during the AI call
    deadline = _Deadline(TIMEOUT_SECONDS - SAVE_MARGIN_SECONDS)
    outcome = "error"
    # From here on ANY failure releases the run and saves nothing; an unexpected one answers with a
    # fixed code and is never re-raised, so no traceback (which could carry the proposal as SQL
    # parameters) reaches a log (Known traps).
    try:
        try:
            answer = ai.propose(payload, min(deadline.left(), TIMEOUT_SECONDS - SAVE_MARGIN_SECONDS))
        except AIFailure as failure:
            outcome = failure.code
            raise proposal_error(failure.code) from None
        body = model_output(answer)
        if body is None:
            outcome = "AI_BAD_OUTPUT"
            raise proposal_error("AI_BAD_OUTPUT")
        deadline.left()  # past 60 seconds nothing is saved (G-3)
        # G-7: the brand still there, the connection still the one the analysis came from?
        alive = db.query(Brand).filter(Brand.id == b_id, Brand.workspace_id == ws_id).with_for_update().one_or_none()
        now_conn = (
            db.query(InstagramConnection)
            .filter(InstagramConnection.workspace_id == ws_id)
            .with_for_update()
            .populate_existing()  # the row as it is now, never a copy the session holds (Known traps)
            .one_or_none()
        )
        now_analysis = db.get(CreatorAnalysis, ws_id)
        if (
            alive is None
            or now_conn is None
            or now_conn.linked_at != linked_at  # any reconnect, even the same account (review M-5)
            or now_conn.ig_user_id != ig_user_id
            or now_analysis is None
            or now_analysis.ig_user_id != ig_user_id
        ):
            outcome = "PROPOSAL_DISCARDED"
            raise proposal_error("PROPOSAL_DISCARDED")
        count_success(db, ws_id)
        existing = db.get(BrandProposal, b_id)
        if existing is not None:
            db.delete(existing)  # R-7: only the latest proposal of a brand
            db.flush()
        db.add(
            BrandProposal(
                brand_id=b_id,
                workspace_id=ws_id,
                ig_user_id=ig_user_id,
                analysis_generated_at=analysis_at,
                body=body,
                generated_by_user_id=member.user.id,
                generated_by_email=member.user.email,
                generated_at=now_utc(),
            )
        )
        _ours(db, b_id, started).delete(synchronize_session=False)
        try:
            db.commit()
        except IntegrityError:
            outcome = "PROPOSAL_DISCARDED"  # the brand or company went away at the last moment
            raise proposal_error("PROPOSAL_DISCARDED") from None
    except Exception as exc:
        try:
            db.rollback()
            release_run(db, b_id, started)
        except Exception as cleanup:  # noqa: BLE001 — logged by type only
            logger.error("proposal run not released: %s", type(cleanup).__name__)
        if isinstance(exc, APIError):
            if outcome == "error":
                outcome = exc.code
            logger.info("proposal outcome=%s", outcome)  # the outcome only, never data
            raise exc from None
        logger.error("proposal failed unexpectedly: %s", type(exc).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED) from None
    logger.info("proposal outcome=ok")
    return response(db, ws, find_brand(db, ws, b_id))
