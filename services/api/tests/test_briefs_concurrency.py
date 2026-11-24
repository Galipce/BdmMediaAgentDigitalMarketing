"""Spec 0009 AC-9 — conflicting operations on one brief at the same time: only one
result survives, the other is rejected, never a mix (plan 0009 R-4).

Deterministic setup: the test holds the brief's row lock on its own connection, starts
both requests, waits until both are blocked on that lock, then releases it."""

import sys
import threading
import time
import traceback

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import get_engine
from app.main import app
from tests.brief_flow import apply, assigned_brief, create, get, submitted_brief, transition
from tests.conftest import Actor


def _second_session(actor) -> Actor:
    c = TestClient(app, base_url="https://testserver")
    resp = c.post("/api/auth/login", json={"email": actor.email, "password": "validPass123"})
    assert resp.status_code == 200
    return Actor(c, actor.id, actor.email, actor.role)


def _waiting_on_lock(conn) -> int:
    # pg_locks is the lock manager's live state; pg_stat_activity is a per-transaction
    # cached snapshot and missed the second waiter under CI load (plan 0009 A-6). The
    # first waiter queues on the holder's transactionid, the second on the row's tuple
    # lock: both show as an ungranted lock.
    waiting = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()  # end the watcher's transaction so every poll reads fresh state
    return waiting


def _lock_wait_report(conn, threads, results) -> str:
    """Diagnostics only (plan 0009 A-5): what the requests did instead of waiting."""
    locks = conn.execute(
        text("SELECT pid, locktype, mode, granted FROM pg_locks WHERE pid <> pg_backend_pid() AND locktype <> 'virtualxid'")
    ).all()
    activity = conn.execute(
        text(
            "SELECT pid, pg_blocking_pids(pid), backend_xid, state, wait_event_type, wait_event, left(query, 400) "
            "FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )
    ).all()
    finished = [None if r is None else (r.status_code, r.text[:200]) for r in results]
    alive = [t.is_alive() for t in threads]
    frames = sys._current_frames()
    # Every thread in the process: the app runs the requests on TestClient portal threads.
    names = {t.ident: t.name for t in threading.enumerate()}
    stacks = [
        f"[{names.get(ident, ident)}] " + "".join(traceback.format_stack(frame, limit=12))
        for ident, frame in frames.items()
    ]
    return (
        f"requests never blocked on the row lock; results={finished} alive={alive} "
        f"locks={locks} activity={activity} pool={get_engine().pool.status()} stacks={stacks}"
    )


def race(brief_id: str, calls):
    engine = get_engine()
    results: list = [None] * len(calls)
    holder = engine.connect()
    tx = holder.begin()
    holder.execute(text("SELECT id FROM briefs WHERE id = :id FOR UPDATE"), {"id": brief_id})

    def run(i, fn):
        results[i] = fn()

    # Daemon threads and a finally-released lock: a failed wait below fails the test
    # instead of leaving the requests blocked and the process hung (plan 0009 A-4).
    threads = [threading.Thread(target=run, args=(i, fn), daemon=True) for i, fn in enumerate(calls)]
    try:
        for t in threads:
            t.start()
        with engine.connect() as watcher:
            deadline = time.monotonic() + 20
            while _waiting_on_lock(watcher) < len(calls):
                assert time.monotonic() < deadline, _lock_wait_report(watcher, threads, results)
                time.sleep(0.05)
    finally:
        tx.rollback()
        holder.close()
    for t in threads:
        t.join(30)
        assert not t.is_alive()
    return results


def _one_wins(results):
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409], [r.text for r in results]
    winner = next(i for i, r in enumerate(results) if r.status_code == 200)
    loser = results[1 - winner]
    assert loser.json()["error"]["code"] == "BRIEF_CHANGED"
    return winner


def test_cancel_vs_submit(brand, creator, fixed_now):
    a = assigned_brief(brand, creator, fixed_now, title="İptal ve teslim yarışı")
    results = race(
        a["id"],
        [
            lambda: transition(brand, a["id"], "cancelled", "assigned"),
            lambda: transition(creator, a["id"], "submitted", "assigned", deliverableUrl="https://example.com/r"),
        ],
    )
    winner = _one_wins(results)
    stored = get(brand, a["id"]).json()["brief"]
    if winner == 0:
        assert stored["status"] == "cancelled"
        assert "deliverableUrl" not in stored
    else:
        assert stored["status"] == "submitted"
        assert stored["deliverableUrl"] == "https://example.com/r"


def test_approve_vs_revision(brand, creator, fixed_now):
    s = submitted_brief(brand, creator, fixed_now, title="Onay ve revizyon yarışı")
    other_tab = _second_session(brand)
    results = race(
        s["id"],
        [
            lambda: transition(brand, s["id"], "approved", "submitted"),
            lambda: transition(other_tab, s["id"], "assigned", "submitted"),
        ],
    )
    winner = _one_wins(results)
    stored = get(brand, s["id"]).json()["brief"]
    if winner == 0:
        assert stored["status"] == "approved"
        assert stored["deliverableUrl"] == "https://example.com/v1"
    else:
        assert stored["status"] == "assigned"
        assert "deliverableUrl" not in stored


def test_two_assignments(brand, creator, creator_b, fixed_now):
    p = create(brand, fixed_now, publish=True, title="İki atama yarışı")
    assert apply(creator, p["id"]).status_code == 201
    assert apply(creator_b, p["id"]).status_code == 201
    other_tab = _second_session(brand)
    results = race(
        p["id"],
        [
            lambda: transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id),
            lambda: transition(other_tab, p["id"], "assigned", "published", assignedCreatorId=creator_b.id),
        ],
    )
    winner = _one_wins(results)
    stored = get(brand, p["id"]).json()["brief"]
    assert stored["status"] == "assigned"
    assert stored["assignedCreatorId"] == (creator.id if winner == 0 else creator_b.id)
