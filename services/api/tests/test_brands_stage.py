"""Spec 0012 AC-6 (any stage to any stage, history) and AC-7 (a stale or concurrent change)."""

import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.db import get_engine
from app.models import Brand, BrandStageEvent
from tests.org_flow import active_member, code, create_workspace, owner_client

STAGES = ("candidate", "contacted", "negotiating", "agreed", "completed", "declined")


def setup():
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    ayse, _ = active_member(owner, "ayse@ornek.com", [(ws["id"], "editor")])
    mert, _ = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    base = f"/api/workspaces/{ws['id']}/brands"
    brand = ayse.post(base, json={"name": "Lavanta Kozmetik"}).json()["brand"]
    return ayse, mert, f"{base}/{brand['id']}"


def test_any_to_any_with_history(api_client: TestClient, db_session: Session, fixed_now):
    ayse, mert, path = setup()
    # every stage reaches every other one, Olumsuz back to an open stage included
    order = ["declined", "candidate", "agreed", "contacted", "completed", "negotiating", "declined", "contacted"]
    current = "candidate"
    for i, to in enumerate(order):
        advance_clock(60)
        actor = ayse if i % 2 == 0 else mert
        resp = actor.post(f"{path}/stage", json={"to": to, "expectedStage": current})
        assert resp.status_code == 200, (current, to, resp.text)
        assert resp.json()["brand"]["stage"] == to
        current = to
    history = mert.get(path).json()["history"]
    # newest first; who, when, from -> to; the "Eklendi" line last
    assert [(h["from"], h["to"]) for h in history] == list(
        reversed(list(zip(["candidate", *order[:-1]], order, strict=True)))
    ) + [(None, "candidate")]
    assert history[0]["by"] == "mert@ornek.com" and history[1]["by"] == "ayse@ornek.com"
    assert history[0]["at"] > history[1]["at"]
    pairs = {(h["from"], h["to"]) for h in history}
    assert ("declined", "candidate") in pairs and ("declined", "contacted") in pairs


def test_same_stage_no_event(api_client: TestClient, db_session: Session, fixed_now):
    ayse, _, path = setup()
    before = ayse.get(path).json()["brand"]["updatedAt"]
    advance_clock(60)
    resp = ayse.post(f"{path}/stage", json={"to": "candidate", "expectedStage": "candidate"})
    assert resp.status_code == 200
    assert resp.json()["brand"]["updatedAt"] == before
    assert len(resp.json()["history"]) == 1
    assert db_session.query(BrandStageEvent).count() == 1


def test_stale_expected_stage_rejected(api_client: TestClient, db_session: Session, fixed_now):
    ayse, mert, path = setup()
    # both opened the page at Aday; Ayşe saves first
    assert ayse.post(f"{path}/stage", json={"to": "contacted", "expectedStage": "candidate"}).status_code == 200
    stale = mert.post(f"{path}/stage", json={"to": "declined", "expectedStage": "candidate"})
    assert stale.status_code == 409 and code(stale) == "BRAND_STAGE_CHANGED"
    assert stale.json()["error"]["details"][0]["currentStage"] == "contacted"
    db_session.expire_all()
    assert db_session.query(Brand).one().stage == "contacted"
    assert db_session.query(BrandStageEvent).count() == 2
    for bad in ({"to": "contacted"}, {"to": "won", "expectedStage": "contacted"}, {"to": None, "expectedStage": "contacted"}):
        resp = mert.post(f"{path}/stage", json=bad)
        assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", bad


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_concurrent_stage_changes_one_applies(api_client: TestClient, db_session: Session, fixed_now):
    """Two changes sent at the same moment from the same stage: the row lock queues them, one applies and
    the other sees the new stage (409). The brand row is held FOR UPDATE on another connection until both
    requests wait on it."""
    ayse, mert, path = setup()
    brand_id = path.rsplit("/", 1)[1]
    engine = get_engine()
    holder = engine.connect()
    tx = holder.begin()
    holder.execute(text("SELECT id FROM brands WHERE id = :b FOR UPDATE"), {"b": brand_id})
    results: list = [None, None]
    calls = [
        lambda: ayse.post(f"{path}/stage", json={"to": "contacted", "expectedStage": "candidate"}),
        lambda: mert.post(f"{path}/stage", json={"to": "declined", "expectedStage": "candidate"}),
    ]

    def run(i: int) -> None:
        results[i] = calls[i]()

    threads = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(2)]
    watcher = engine.connect()
    try:
        for t in threads:
            t.start()
        deadline = time.monotonic() + 20
        while _lock_waiters(watcher) < 2:
            assert time.monotonic() < deadline, f"requests never blocked; results={results}"
            time.sleep(0.05)
    finally:
        tx.rollback()
        holder.close()
        watcher.close()
    for t in threads:
        t.join(timeout=20)
        assert not t.is_alive()

    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
    winner = next(r for r in results if r.status_code == 200).json()["brand"]["stage"]
    db_session.expire_all()
    assert db_session.query(Brand).one().stage == winner
    assert db_session.query(BrandStageEvent).count() == 2


def test_history_keeps_email_of_removed_member(api_client: TestClient, db_session: Session, fixed_now):
    """Spec 0012 R-4 / G-2 (review round 1 I-8): a member removed from the organization stays in the
    brand's history under their e-mail."""
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    mert, mert_id = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    base = f"/api/workspaces/{ws['id']}/brands"
    brand = mert.post(base, json={"name": "Lavanta Kozmetik"}).json()["brand"]
    path = f"{base}/{brand['id']}"
    assert mert.post(f"{path}/stage", json={"to": "contacted", "expectedStage": "candidate"}).status_code == 200
    assert owner.delete(f"/api/org/members/{mert_id}").status_code == 204
    history = owner.get(path).json()["history"]
    assert [h["by"] for h in history] == ["mert@ornek.com", "mert@ornek.com"]
