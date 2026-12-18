"""Spec 0020 / ADR 0012: brand discovery for the categories of a creator company's analysis.

Every role reads the results; editors and managers search (R-1, R-9). A search needs the company's
creator analysis and a category it names; the model gets only R-5 (`discovery_rules.model_input`). One
search per category at a time (`discovery_runs`), at most 10 successful ones per company per Turkey-time
day, at most 90 seconds (R-4). The result is written only if the Instagram connection and the analysis
are still the ones it was made for and the category is still in the analysis; an empty result is
"sonuç bulunamadı" and costs nothing (G-5). A failure never changes the previous result and never counts
against the day; only the outcome is logged, never data (R-6, AC-9).

Access: the workspace is read through `creator_workspace` (a company the member has no role in, and a
local business, answer WORKSPACE_NOT_FOUND, R-9).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member
from .ai_client import AIFailure, DiscoveryAIClient, get_discovery_ai_client
from .clock import now_utc
from .db import get_db
from .discovery_rules import (
    DAILY_LIMIT,
    STALE_SECONDS,
    TIMEOUT_SECONDS,
    analysis_categories,
    category_key,
    discovery_error,
    existing_brands,
    model_input,
    model_output,
    result_view,
)
from .errors import APIError
from .models import (
    CreatorAnalysis,
    DiscoveryDailyUsage,
    DiscoveryResult,
    DiscoveryRun,
    InstagramConnection,
    Workspace,
)
from .outreach_rules import turkey_day
from .routes_brands import require_writer
from .routes_instagram import creator_workspace

router = APIRouter(prefix="/api/workspaces/{workspace_id}/creator/discovery", tags=["creator"])
logger = logging.getLogger("bdm.api.discovery")

UNEXPECTED = "Beklenmeyen bir hata oluştu. Günlük hakkınızdan düşülmedi; lütfen tekrar deneyin."
SAVE_MARGIN_SECONDS = 2.0  # a little room under the 90 s budget for writing the result


def used_today(db: Session, ws_id: str) -> int:
    row = db.get(DiscoveryDailyUsage, (ws_id, turkey_day(now_utc())))
    return row.used if row else 0


def _running_keys(db: Session, ws_id: str) -> set[str]:
    fresh = now_utc() - timedelta(seconds=STALE_SECONDS)
    return {
        r.category_key
        for r in db.query(DiscoveryRun).filter(DiscoveryRun.workspace_id == ws_id, DiscoveryRun.started_at > fresh)
    }


def response(db: Session, ws: Workspace) -> dict[str, Any]:
    analysis = db.get(CreatorAnalysis, ws.id)
    results = {r.category_key: r for r in db.query(DiscoveryResult).filter(DiscoveryResult.workspace_id == ws.id)}
    running = _running_keys(db, ws.id)
    known = existing_brands(db, ws.id)
    categories = []
    for category in analysis_categories(analysis):
        key = category_key(category)
        categories.append(
            {"category": category, "result": result_view(results.get(key), known), "running": key in running}
        )
    return {"categories": categories, "remainingToday": max(0, DAILY_LIMIT - used_today(db, ws.id))}


@router.get("")
def get_discovery(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = creator_workspace(db, member, workspace_id)
    return response(db, ws)


def claim_run(db: Session, ws_id: str, key: str) -> datetime:
    """R-4: one running search per category (other categories run freely); a row older than the stale
    limit is a crashed run. Returns this run's start, which names the row as ours."""
    db.execute(
        text(
            "INSERT INTO discovery_runs (workspace_id, category_key, started_at) VALUES (:w, :k, :t) "
            "ON CONFLICT (workspace_id, category_key) DO NOTHING"
        ),
        {"w": ws_id, "k": key, "t": now_utc() - timedelta(seconds=STALE_SECONDS + 1)},
    )
    run = (
        db.query(DiscoveryRun)
        .filter(DiscoveryRun.workspace_id == ws_id, DiscoveryRun.category_key == key)
        .with_for_update()
        .one()
    )
    if now_utc() - run.started_at < timedelta(seconds=STALE_SECONDS):
        db.rollback()
        raise discovery_error("DISCOVERY_RUNNING")
    started = now_utc()
    run.started_at = started
    db.commit()
    return started


def _ours(db: Session, ws_id: str, key: str, started: datetime):
    """This run's row only: a run that took over a stale one is never released by the old one."""
    return db.query(DiscoveryRun).filter(
        DiscoveryRun.workspace_id == ws_id, DiscoveryRun.category_key == key, DiscoveryRun.started_at == started
    )


def release_run(db: Session, ws_id: str, key: str, started: datetime) -> None:
    _ours(db, ws_id, key, started).delete(synchronize_session=False)
    db.commit()


def count_success(db: Session, ws_id: str) -> None:
    """Locked like the 0013 quota row; the check constraint keeps the day at 10 at most."""
    day = turkey_day(now_utc())
    db.execute(
        text(
            "INSERT INTO discovery_daily_usage (workspace_id, day, used) VALUES (:w, :d, 0) "
            "ON CONFLICT (workspace_id, day) DO NOTHING"
        ),
        {"w": ws_id, "d": day},
    )
    row = (
        db.query(DiscoveryDailyUsage)
        .filter(DiscoveryDailyUsage.workspace_id == ws_id, DiscoveryDailyUsage.day == day)
        .with_for_update()
        .one()
    )
    if row.used >= DAILY_LIMIT:
        raise discovery_error("DISCOVERY_LIMIT")
    row.used += 1


class _Deadline:
    def __init__(self, seconds: float) -> None:
        self.end = time.monotonic() + seconds

    def left(self) -> float:
        left = self.end - time.monotonic()
        if left <= 0:
            raise discovery_error("AI_TIMEOUT")
        return left


def _requested_category(body: Any, analysis: CreatorAnalysis) -> str:
    """The category as the analysis names it; anything else (missing, not text, not in the analysis)
    is CATEGORY_NOT_FOUND — the model is never asked for a category the analysis did not give."""
    raw = body.get("category") if isinstance(body, dict) else None
    if not isinstance(raw, str) or not raw.strip():
        raise discovery_error("CATEGORY_NOT_FOUND")
    key = category_key(raw)
    for category in analysis_categories(analysis):
        if category_key(category) == key:
            return category
    raise discovery_error("CATEGORY_NOT_FOUND")


@router.post("")
def search_brands(
    workspace_id: str,
    body: Any = Body(default=None),
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ai: DiscoveryAIClient = Depends(get_discovery_ai_client),
):
    ws, role = creator_workspace(db, member, workspace_id)
    require_writer(role)
    ws_id = ws.id
    analysis = db.get(CreatorAnalysis, ws_id)
    if analysis is None:
        raise discovery_error("ANALYSIS_MISSING")  # R-1: the model is not asked, no slot is used
    category = _requested_category(body, analysis)
    key = category_key(category)
    if used_today(db, ws_id) >= DAILY_LIMIT:
        raise discovery_error("DISCOVERY_LIMIT")
    # what the result must still match when it is written
    conn = db.get(InstagramConnection, ws_id)
    linked_at = conn.linked_at if conn else None
    ig_user_id = analysis.ig_user_id
    payload = model_input(category, analysis)
    if payload is None:
        raise discovery_error("ANALYSIS_MISSING")  # an unusable stored analysis asks nothing (review F-10)
    started = claim_run(db, ws_id, key)  # committed: no lock is held during the AI call
    deadline = _Deadline(TIMEOUT_SECONDS - SAVE_MARGIN_SECONDS)
    outcome = "error"
    # From here on ANY failure releases the run and saves nothing; an unexpected one answers with a
    # fixed code and is never re-raised, so no traceback (which could carry the result as SQL
    # parameters) reaches a log (Known traps).
    try:
        try:
            answer = ai.discover(payload, deadline.left())
        except AIFailure as failure:
            outcome = failure.code
            raise discovery_error(failure.code) from None
        brands = model_output(answer)
        if brands is None:
            outcome = "AI_BAD_OUTPUT"
            raise discovery_error("AI_BAD_OUTPUT")
        if not brands:
            outcome = "DISCOVERY_NO_RESULTS"
            raise discovery_error("DISCOVERY_NO_RESULTS")  # G-5: nothing found costs nothing
        deadline.left()  # past 90 seconds nothing is saved (R-4)
        now_conn = (
            db.query(InstagramConnection)
            .filter(InstagramConnection.workspace_id == ws_id)
            .with_for_update()
            .populate_existing()  # the row as it is now, never a copy the session holds (Known traps)
            .one_or_none()
        )
        now_analysis = db.get(CreatorAnalysis, ws_id)
        if (
            now_conn is None
            or now_conn.linked_at != linked_at
            or now_conn.ig_user_id != ig_user_id
            or now_analysis is None
            or now_analysis.ig_user_id != ig_user_id
            or key not in {category_key(c) for c in analysis_categories(now_analysis)}
        ):
            outcome = "DISCOVERY_DISCARDED"
            raise discovery_error("DISCOVERY_DISCARDED")
        count_success(db, ws_id)
        existing = db.get(DiscoveryResult, (ws_id, key))
        if existing is not None:
            db.delete(existing)  # R-7: only the last search of a category
            db.flush()
        db.add(
            DiscoveryResult(
                workspace_id=ws_id,
                category_key=key,
                category=category,
                ig_user_id=ig_user_id,
                brands=brands,
                generated_by_user_id=member.user.id,
                generated_by_email=member.user.email,
                generated_at=now_utc(),
            )
        )
        _ours(db, ws_id, key, started).delete(synchronize_session=False)
        try:
            db.commit()
        except IntegrityError:
            outcome = "DISCOVERY_DISCARDED"  # the company went away at the last moment
            raise discovery_error("DISCOVERY_DISCARDED") from None
    except Exception as exc:
        try:
            db.rollback()
            release_run(db, ws_id, key, started)
        except Exception as cleanup:  # noqa: BLE001 — logged by type only
            logger.error("discovery run not released: %s", type(cleanup).__name__)
        if isinstance(exc, APIError):
            if outcome == "error":
                outcome = exc.code
            logger.info("discovery outcome=%s", outcome)  # the outcome only, never data
            raise exc from None
        logger.error("discovery failed unexpectedly: %s", type(exc).__name__)
        raise APIError(status_code=500, code="INTERNAL_ERROR", message=UNEXPECTED) from None
    logger.info("discovery outcome=ok")
    return response(db, ws)
