"""Spec 0016 AC-7, G-6: at most one reply check a minute per company reaches Gmail — also when two
start at the same moment; sensitive area: external-accounts."""

import threading

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.gmail_flow import fake_gmail
from tests.outreach_flow import EMAIL, fake_ai
from tests.replies_flow import T0, check, draft_of, fresh_check, message, sent_draft


def test_second_check_within_minute_no_gmail_call(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        first = check(s.editor, s)
        assert first.json() == {"repliesCheckedAt": fixed_now.isoformat(), "throttled": False}
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        again = check(s.manager, s)  # same minute: the last result, no Gmail call
        assert again.status_code == 200
        assert again.json() == {"repliesCheckedAt": fixed_now.isoformat(), "throttled": True}
        assert g.thread_calls == [thread]
        assert draft_of(s.editor, s, d["id"])["reply"]["count"] == 0
        assert fresh_check(s.editor, s).json()["throttled"] is False
        assert g.thread_calls == [thread, thread]
        assert draft_of(s.editor, s, d["id"])["reply"]["count"] == 1


def test_two_checks_at_once_one_gmail_read(api_client: TestClient, db_session: Session, fixed_now):
    """The first check is held inside Gmail; a second one started meanwhile does not go to Gmail."""
    with fake_ai(), fake_gmail() as g:
        s, _, thread = sent_draft(g)
        g.thread_gate = threading.Event()
        results: list[int] = []
        first = threading.Thread(target=lambda: results.append(check(s.editor, s).status_code))
        first.start()
        assert g.thread_entered.wait(10), "the first check must reach Gmail"
        second = check(s.manager, s)
        assert second.status_code == 200 and second.json()["throttled"] is True
        g.thread_gate.set()
        first.join(15)
        assert results == [200]
        assert g.thread_calls == [thread]


def test_two_claims_at_the_same_moment_one_wins(api_client: TestClient, db_session: Session, fixed_now, monkeypatch):
    """VERIFY round 1 F-1: two checks inside the claim at once. Each request waits for the other just
    before it decides; under the row lock the second cannot get that far until the first has committed
    its claim, so exactly one claim wins. Without the lock both would win (two Gmail reads)."""
    import app.routes_replies as rr
    from app.db import get_session_factory
    from app.models import ReplyCheck

    with fake_ai(), fake_gmail() as g:
        s, _, _ = sent_draft(g)
        db_session.add(ReplyCheck(workspace_id=s.ws["id"], started_at=None, checked_at=None))
        db_session.commit()
        barrier = threading.Barrier(2)
        real_now = rr.now_utc

        def meeting_now():
            try:
                barrier.wait(1.5)  # both meet here only when neither is held by the lock
            except threading.BrokenBarrierError:
                pass
            return real_now()

        monkeypatch.setattr(rr, "now_utc", meeting_now)
        wins: list[bool] = []

        def claim():
            with get_session_factory()() as db:
                wins.append(rr._claim(db, s.ws["id"])[0])

        threads = [threading.Thread(target=claim) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(15)
        assert sorted(wins) == [False, True], wins
