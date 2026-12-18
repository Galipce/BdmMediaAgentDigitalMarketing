"""Spec 0018 / ADR 0009: the creator analysis of a creator company's Instagram account.

Editors and managers start it, every role reads it (R-6, R-12). One analysis per company at a time
(`creator_analysis_runs`), at most 3 successful ones per Turkey-time day, at most 90 seconds (R-6, G-4).
Instagram is read at that moment; the raw profile, captions and statistics live only in this request
(R-10). The result is written only if the connection is still the same account it was read from (G-8).
A failure never changes the previous analysis and never counts against the day (R-11).

Spec 0019: `GET .../creator/brands` lists the company's brands with their proposal state for the
"Markalar ve öneriler" part of the tab (name, proposal time, "önceki analize dayanıyor"); every role.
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
from .ai_client import AIFailure, CreatorAIClient, get_creator_ai_client
from .clock import now_utc
from .config import CREATOR_ANALYSIS_DAILY_LIMIT, CREATOR_ANALYSIS_STALE_SECONDS, CREATOR_ANALYSIS_TIMEOUT_SECONDS
from .creator_rules import (
    AUDIENCE_MIN_FOLLOWERS,
    INSIGHTS_DAYS,
    POSTS_LIMIT,
    audience_shares,
    compute,
    creator_error,
    engagement,
    model_input,
    model_text,
    post_type,
)
from .db import get_db
from .errors import APIError
from .instagram_client import InstagramClient, InstagramFailure, get_instagram_client
from .models import (
    Brand,
    BrandProposal,
    CreatorAnalysis,
    CreatorAnalysisDailyUsage,
    CreatorAnalysisRun,
    DiscoveryResult,
    InstagramConnection,
    Workspace,
)
from .discovery_rules import body_categories, category_key
from .outreach_rules import turkey_day
from .proposal_rules import based_on_previous
from .routes_brands import require_writer
from .routes_instagram import creator_workspace, mark_broken, usable_token

router = APIRouter(prefix="/api/workspaces/{workspace_id}/creator/analysis", tags=["creator"])
brands_router = APIRouter(prefix="/api/workspaces/{workspace_id}/creator/brands", tags=["creator"])
logger = logging.getLogger("bdm.api.creator")

UNEXPECTED = "Beklenmeyen bir hata oluştu. Günlük hakkınızdan düşülmedi; lütfen tekrar deneyin."
# a little room under the 90 s budget for writing the result
SAVE_MARGIN_SECONDS = 2.0


def used_today(db: Session, ws_id: str) -> int:
    row = db.get(CreatorAnalysisDailyUsage, (ws_id, turkey_day(now_utc())))
    return row.used if row else 0


def running(db: Session, ws_id: str) -> bool:
    run = db.get(CreatorAnalysisRun, ws_id)
    return run is not None and now_utc() - run.started_at < timedelta(seconds=CREATOR_ANALYSIS_STALE_SECONDS)


def analysis_view(row: CreatorAnalysis | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {**row.body, "generatedAt": row.generated_at.isoformat(), "generatedBy": row.generated_by_email}


def response(db: Session, ws: Workspace) -> dict[str, Any]:
    return {
        "analysis": analysis_view(db.get(CreatorAnalysis, ws.id)),
        "remainingToday": max(0, CREATOR_ANALYSIS_DAILY_LIMIT - used_today(db, ws.id)),
        "running": running(db, ws.id),
    }


@router.get("")
def get_analysis(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = creator_workspace(db, member, workspace_id)
    return response(db, ws)


def claim_run(db: Session, ws_id: str) -> datetime:
    """R-6: one running analysis per company; a run row older than the stale limit is a crashed one.
    Returns this run's start, which names the row as ours."""
    db.execute(
        text(
            "INSERT INTO creator_analysis_runs (workspace_id, started_at) VALUES (:w, :t) "
            "ON CONFLICT (workspace_id) DO NOTHING"
        ),
        {"w": ws_id, "t": now_utc() - timedelta(seconds=CREATOR_ANALYSIS_STALE_SECONDS + 1)},
    )
    run = db.query(CreatorAnalysisRun).filter(CreatorAnalysisRun.workspace_id == ws_id).with_for_update().one()
    if now_utc() - run.started_at < timedelta(seconds=CREATOR_ANALYSIS_STALE_SECONDS):
        db.rollback()
        raise creator_error("ANALYSIS_RUNNING")
    started = now_utc()
    run.started_at = started
    db.commit()
    return started


def _ours(db: Session, ws_id: str, started: datetime):
    """This run's row only: a run that took over a stale one is never released by the old one (review M-1)."""
    return db.query(CreatorAnalysisRun).filter(
        CreatorAnalysisRun.workspace_id == ws_id, CreatorAnalysisRun.started_at == started
    )


def release_run(db: Session, ws_id: str, started: datetime) -> None:
    _ours(db, ws_id, started).delete(synchronize_session=False)
    db.commit()


def count_success(db: Session, ws_id: str) -> None:
    """Locked like the 0013 quota row; the check constraint keeps the day at 3 at most."""
    day = turkey_day(now_utc())
    db.execute(
        text(
            "INSERT INTO creator_analysis_daily_usage (workspace_id, day, used) VALUES (:w, :d, 0) "
            "ON CONFLICT (workspace_id, day) DO NOTHING"
        ),
        {"w": ws_id, "d": day},
    )
    row = (
        db.query(CreatorAnalysisDailyUsage)
        .filter(CreatorAnalysisDailyUsage.workspace_id == ws_id, CreatorAnalysisDailyUsage.day == day)
        .with_for_update()
        .one()
    )
    if row.used >= CREATOR_ANALYSIS_DAILY_LIMIT:
        raise creator_error("ANALYSIS_LIMIT")
    row.used += 1


class _Deadline:
    def __init__(self, seconds: float) -> None:
        self.end = time.monotonic() + seconds

    def left(self) -> float:
        left = self.end - time.monotonic()
        if left <= 0:
            raise creator_error("ANALYSIS_TIMEOUT")
        return left


def _ig(failure: InstagramFailure) -> APIError:
    code = failure.code if failure.code in ("INSTAGRAM_BROKEN", "INSTAGRAM_UNAVAILABLE") else "INSTAGRAM_BUSY"
    return creator_error(code)


@router.post("")
def start_analysis(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ig: InstagramClient = Depends(get_instagram_client),
    ai: CreatorAIClient = Depends(get_creator_ai_client),
):
    ws, role = creator_workspace(db, member, workspace_id)
    require_writer(role)
    ws_id = ws.id
    if used_today(db, ws_id) >= CREATOR_ANALYSIS_DAILY_LIMIT:
        raise creator_error("ANALYSIS_LIMIT")
    linked_account = (
        db.query(InstagramConnection.ig_user_id).filter(InstagramConnection.workspace_id == ws_id).scalar()
    )  # a column, not the row: no stale copy stays in the session for the save check below
    if linked_account is None:  # no connection, or (spec 0022) a page-only one: no Instagram to read
        raise creator_error("INSTAGRAM_NOT_LINKED")
    started = claim_run(db, ws_id)  # committed: no lock is held during the Instagram and AI calls
    deadline = _Deadline(CREATOR_ANALYSIS_TIMEOUT_SECONDS - SAVE_MARGIN_SECONDS)
    outcome = "error"
    linked_at: Any = None
    # From here on ANY failure releases the run and saves nothing; an unexpected one answers with a
    # fixed code and is never re-raised, so no traceback (which could carry captions as SQL parameters)
    # reaches a log (Known traps).
    try:
        token, ig_user_id, linked_at = usable_token(db, ws_id, ig)
        try:
            profile = ig.profile(token, ig_user_id, deadline.left())
            posts = ig.recent_posts(token, ig_user_id, POSTS_LIMIT, deadline.left())
            if not posts:
                outcome = "INSTAGRAM_NO_POSTS"
                raise creator_error("INSTAGRAM_NO_POSTS")
            now = now_utc()
            reach = ig.reach(token, profile.user_id, now - timedelta(days=INSIGHTS_DAYS), now, deadline.left())
            audience_raw = (
                ig.audience(token, profile.user_id, deadline.left()) if profile.followers >= AUDIENCE_MIN_FOLLOWERS else None
            )
        except InstagramFailure as failure:
            if failure.code == "INSTAGRAM_BUSY":
                deadline.left()  # the reads used up the 90 s: a time-out, not a busy Instagram (review M-1)
            outcome = failure.code  # after the time check, so the log names a time-out as one (review 2 I-1)
            if failure.code == "INSTAGRAM_BROKEN":
                mark_broken(db, ws_id, linked_at)
            raise _ig(failure) from None
        computed = compute(posts)
        audience = audience_shares(audience_raw)
        payload = model_input(profile, posts, computed, reach, audience)
        try:
            answer = ai.analyze(payload, min(deadline.left(), 75.0))
        except AIFailure as failure:
            outcome = failure.code
            raise creator_error(failure.code) from None
        ranks = [r for r, _ in computed.top]
        checked = model_text(answer, ranks, audience is not None)
        if checked is None:
            outcome = "AI_BAD_OUTPUT"
            raise creator_error("AI_BAD_OUTPUT")
        texts, whys = checked
        deadline.left()  # past 90 seconds nothing is saved (G-4)
        body = {
            "periodStart": computed.period_start.isoformat(),
            "periodEnd": computed.period_end.isoformat(),
            "stats": {
                "followers": profile.followers,
                "postsAnalyzed": len(posts),
                "reach30d": reach,
                "avgEngagement": computed.avg_engagement,
                "formats": computed.formats,
            },
            "fewPosts": computed.few_posts,
            "captionsMissing": computed.captions_missing,
            "text": texts,
            "audience": audience,
            "topPosts": [
                {
                    "rank": rank,
                    "type": post_type(p),
                    "postedAt": p.posted_at.isoformat(),
                    "engagement": engagement(p),
                    "permalink": p.permalink,
                    "why": whys[rank],
                }
                for rank, p in computed.top
            ],
        }
        # G-8: still the same connection (not removed, not replaced by another account)?
        conn = (
            db.query(InstagramConnection)
            .filter(InstagramConnection.workspace_id == ws_id)
            .with_for_update()
            .populate_existing()  # the row as it is now, never a copy the session already holds
            .one_or_none()
        )
        if conn is None or conn.linked_at != linked_at or conn.ig_user_id != ig_user_id:
            outcome = "ANALYSIS_DISCARDED"
            raise creator_error("ANALYSIS_DISCARDED")
        count_success(db, ws_id)
        existing = db.get(CreatorAnalysis, ws_id)
        if existing is not None:
            db.delete(existing)
            db.flush()
        db.add(
            CreatorAnalysis(
                workspace_id=ws_id,
                ig_user_id=ig_user_id,
                body=body,
                generated_by_user_id=member.user.id,
                generated_by_email=member.user.email,
                generated_at=now_utc(),
            )
        )
        # spec 0020 R-7: a category the new analysis no longer names loses its discovery result
        keep = [category_key(c) for c in body_categories(body)]
        db.query(DiscoveryResult).filter(
            DiscoveryResult.workspace_id == ws_id, DiscoveryResult.category_key.not_in(keep)
        ).delete(synchronize_session=False)
        _ours(db, ws_id, started).delete(synchronize_session=False)
        try:
            db.commit()
        except IntegrityError:
            outcome = "ANALYSIS_DISCARDED"  # the company or connection went away at the last moment
            raise creator_error("ANALYSIS_DISCARDED") from None
    except Exception as exc:
        try:
            db.rollback()
            release_run(db, ws_id, started)
        except Exception as cleanup:  # noqa: BLE001 — logged by type only
            logger.error("creator analysis run not released: %s", type(cleanup).__name__)
        if isinstance(exc, APIError):
            if outcome == "error":
                outcome = exc.code
            logger.info("creator analysis outcome=%s", outcome)  # the outcome only, never data
            raise exc from None
        logger.error("creator analysis failed unexpectedly: %s", type(exc).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED) from None
    logger.info("creator analysis outcome=ok")
    return response(db, ws)


@brands_router.get("")
def list_creator_brands(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    """Spec 0019 (design `CxmBrands`): the brands, most recently changed first, with their proposal
    state. Names only: no note, contact or other brand field (contact-data)."""
    ws, _ = creator_workspace(db, member, workspace_id)
    brands = (
        db.query(Brand.id, Brand.name)
        .filter(Brand.workspace_id == ws.id)
        .order_by(Brand.updated_at.desc(), Brand.id.desc())
        .all()
    )
    proposals = {p.brand_id: p for p in db.query(BrandProposal).filter(BrandProposal.workspace_id == ws.id)}
    analysis = db.get(CreatorAnalysis, ws.id)
    rows = []
    for brand_id, name in brands:
        p = proposals.get(brand_id)
        rows.append(
            {
                "id": brand_id,
                "name": name,
                "proposalAt": p.generated_at.isoformat() if p else None,
                "basedOnPreviousAnalysis": based_on_previous(p, analysis) if p else False,
            }
        )
    return {"brands": rows}
