"""Spec 0013 AC-8: 30 drafts per workspace per Turkey-time day."""

import threading
import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import set_clock
from app.db import get_engine
from app.models import OutreachDailyUsage, OutreachDraft
from app.outreach_rules import turkey_day
from tests.org_flow import code, create_workspace
from tests.outreach_flow import Setup, fake_ai


def _set_used(db: Session, ws_id: str, used: int) -> None:
    from app.clock import now_utc

    db.add(OutreachDailyUsage(workspace_id=ws_id, day=turkey_day(now_utc()), used=used))
    db.commit()


def test_thirty_then_rejected(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        _set_used(db_session, s.ws["id"], 29)
        assert s.generate().status_code == 201  # the 30th
        resp = s.generate()
        assert (resp.status_code, code(resp)) == (429, "DAILY_LIMIT_REACHED")
        detail = resp.json()["error"]["details"][0]
        assert detail["resetsAt"].endswith("+00:00")
        quota = s.editor.get(s.base).json()["quota"]
        assert (quota["used"], quota["remaining"], quota["limit"]) == (30, 0, 30)
        assert quota["resetsAt"] == detail["resetsAt"]
        assert len(ai.payloads) == 1  # the 31st never reached the model
        # editing, approving and duplicating still work with the limit reached
        draft = s.editor.get(s.base).json()["drafts"][0]
        assert s.editor.post(f"{s.base}/{draft['id']}/duplicate").status_code == 201


def test_failure_does_not_count(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        _set_used(db_session, s.ws["id"], 29)
        ai.error = "AI_TIMEOUT"
        assert code(s.generate()) == "AI_TIMEOUT"
        ai.error = None
        assert s.generate().status_code == 201


def test_other_workspace_unaffected(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        _set_used(db_session, s.ws["id"], 30)
        other = create_workspace(s.owner, "ikinci creator")
        brand = s.owner.post(f"/api/workspaces/{other['id']}/brands", json={"name": "Kuzey Kahve"}).json()["brand"]
        resp = s.owner.post(f"/api/workspaces/{other['id']}/brands/{brand['id']}/drafts", json={"channel": "dm"})
        assert resp.status_code == 201
        assert code(s.generate()) == "DAILY_LIMIT_REACHED"


def test_resets_at_istanbul_midnight(api_client: TestClient, db_session: Session, fixed_now):
    """20:59 UTC is 23:59 in Istanbul (UTC+3, no daylight saving): still the same day; 21:00 UTC is
    the next day there and the limit is new."""
    with fake_ai():
        day = (fixed_now + timedelta(days=1)).date()
        set_clock(datetime(day.year, day.month, day.day, 20, 59, tzinfo=UTC))
        s = Setup()
        _set_used(db_session, s.ws["id"], 30)
        resp = s.generate()
        assert code(resp) == "DAILY_LIMIT_REACHED"
        assert resp.json()["error"]["details"][0]["resetsAt"] == datetime(day.year, day.month, day.day, 21, 0, tzinfo=UTC).isoformat()
        set_clock(datetime(day.year, day.month, day.day, 21, 0, tzinfo=UTC))
        assert s.generate().status_code == 201
        assert s.editor.get(s.base).json()["quota"]["used"] == 1


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_concurrent_last_slot(api_client: TestClient, db_session: Session, fixed_now):
    """Two generations for the last slot at the same moment: one 201, one 429, never 31 drafts. The day's
    row is held on another connection until both requests wait on it."""
    with fake_ai():
        s = Setup()
        _set_used(db_session, s.ws["id"], 29)
        engine = get_engine()
        holder = engine.connect()
        tx = holder.begin()
        holder.execute(text("SELECT used FROM outreach_daily_usage WHERE workspace_id = :w FOR UPDATE"), {"w": s.ws["id"]})
        statuses: list[int] = []
        threads = [
            threading.Thread(target=lambda c=c: statuses.append(s.generate(c).status_code))
            for c in (s.editor, s.manager)
        ]
        for t in threads:
            t.start()
        watcher = engine.connect()
        deadline = time.monotonic() + 10
        while _lock_waiters(watcher) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        watcher.close()
        tx.rollback()
        holder.close()
        for t in threads:
            t.join(10)
        assert sorted(statuses) == [201, 429]
        db_session.expire_all()
        assert db_session.query(OutreachDraft).count() == 1
        assert db_session.query(OutreachDailyUsage).one().used == 30
