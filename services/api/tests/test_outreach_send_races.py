"""Spec 0014 AC-6: one approved draft is e-mailed at most once, even with two requests at the same
moment; a sent draft is never sent again or deleted; sensitive area: external-accounts."""

import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_engine
from tests.gmail_flow import approved_email, connect, fake_gmail, send
from tests.org_flow import code
from tests.outreach_flow import Setup, fake_ai


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_two_concurrent_sends_one_email(api_client: TestClient, db_session: Session, fixed_now):
    """Both requests queue on the draft row (held on another connection) and then race: one sends,
    the other is refused. Never two e-mails."""
    with fake_ai(), fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        d = approved_email(s)
        engine = get_engine()
        holder = engine.connect()
        tx = holder.begin()
        holder.execute(text("SELECT id FROM outreach_drafts WHERE id = :d FOR UPDATE"), {"d": d["id"]})
        results: list[tuple[int, str]] = []

        def run(c):
            r = send(c, s, d["id"])
            results.append((r.status_code, r.json().get("error", {}).get("code", "ok")))

        threads = [threading.Thread(target=run, args=(c,)) for c in (s.manager, s.owner)]
        for t in threads:
            t.start()
        watcher = engine.connect()
        deadline = time.monotonic() + 10
        waiters = 0
        while waiters < 2 and time.monotonic() < deadline:
            waiters = _lock_waiters(watcher)
            time.sleep(0.02)
        watcher.close()
        assert waiters >= 2, "both send requests must be waiting on the draft row"
        tx.rollback()
        holder.close()
        for t in threads:
            t.join(15)
        assert sorted(results) == [(200, "ok"), (409, "DRAFT_SEND_IN_PROGRESS")] or sorted(results) == [
            (200, "ok"),
            (409, "DRAFT_ALREADY_SENT"),
        ], results
        assert len(g.sent) == 1


def test_second_send_while_first_in_flight(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        d = approved_email(s)
        g.gate = threading.Event()
        first: list[int] = []
        t = threading.Thread(target=lambda: first.append(send(s.manager, s, d["id"]).status_code))
        t.start()
        assert g.entered.wait(10)
        second = send(s.owner, s, d["id"])
        assert second.status_code == 409 and code(second) == "DRAFT_SEND_IN_PROGRESS"
        assert s.viewer.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "sending"
        g.gate.set()
        t.join(15)
        assert first == [200]
        assert len(g.sent) == 1


def test_sent_cannot_resend_or_delete(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        d = approved_email(s)
        assert send(s.manager, s, d["id"]).status_code == 200
        assert code(send(s.owner, s, d["id"])) == "DRAFT_ALREADY_SENT"
        assert code(send(s.owner, s, d["id"], force=True)) == "DRAFT_ALREADY_SENT"
        deleted = s.manager.delete(f"{s.base}/{d['id']}")
        assert deleted.status_code == 409
        assert s.manager.get(f"{s.base}/{d['id']}").status_code == 200
        copy = s.editor.post(f"{s.base}/{d['id']}/duplicate").json()["draft"]  # "Taslak olarak çoğalt"
        assert (copy["status"], copy["sendState"], copy["sentBy"], copy["subject"]) == ("draft", None, None, d["subject"])
        assert code(send(s.manager, s, copy["id"])) == "DRAFT_NOT_APPROVED"  # the copy goes through approval
        assert len(g.sent) == 1


def test_stale_claim_never_overwrites_a_later_record(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 L-1: a request that outlives the stale threshold finishes after a manager marked
    the draft; the manual record stays."""
    from datetime import timedelta

    from app.models import OutreachDraft

    with fake_ai(), fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        d = approved_email(s)
        g.gate = threading.Event()
        first: list[int] = []
        t = threading.Thread(target=lambda: first.append(send(s.manager, s, d["id"]).status_code))
        t.start()
        assert g.entered.wait(10)
        row = db_session.get(OutreachDraft, d["id"])
        row.send_started_at = fixed_now - timedelta(seconds=121)
        db_session.commit()
        marked = s.owner.post(f"{s.base}/{d['id']}/mark-sent")
        assert marked.status_code == 200, marked.text
        g.gate.set()
        t.join(15)
        assert first == [200]
        after = s.viewer.get(f"{s.base}/{d['id']}").json()["draft"]
        assert (after["sendState"], after["sentManually"], after["sentBy"]) == ("sent", True, "sahip@ornek.com")
