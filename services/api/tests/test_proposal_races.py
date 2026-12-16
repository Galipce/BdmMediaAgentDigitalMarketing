"""Spec 0019 (plan step 5): one proposal per brand at a time, brands in parallel, and a brand or
connection that changes meanwhile (AC-6, G-7)."""

import threading
import time
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import now_utc
from app.models import BrandProposal, BrandProposalRun, ProposalDailyUsage
from tests.instagram_flow import connect, ig_url
from tests.proposal_flow import world


def _in_thread(fn) -> tuple[threading.Thread, dict[str, Any]]:
    out: dict[str, Any] = {}
    t = threading.Thread(target=lambda: out.setdefault("resp", fn()))
    t.start()
    return t, out


def _nothing_saved(db: Session) -> None:
    db.expire_all()
    assert db.query(BrandProposal).count() == 0
    assert sum(r.used for r in db.query(ProposalDailyUsage).all()) == 0
    assert db.query(BrandProposalRun).count() == 0


def test_same_brand_twice_the_second_is_refused(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        w.ai.gate = threading.Event()
        t, out = _in_thread(lambda: w.prepare())
        assert w.ai.entered.wait(10)
        second = w.prepare(w.s.manager)
        assert second.status_code == 409
        assert second.json()["error"] == {"details": [], 
            "code": "PROPOSAL_RUNNING",
            "message": "Bu marka için öneri hazırlanıyor. Bitince sayfayı yenileyin.",
        }
        assert w.read()["running"] is True
        w.ai.gate.set()
        t.join(30)
        assert out["resp"].status_code == 200, out["resp"].text
        after = w.read()
        assert after["running"] is False and after["remainingToday"] == 9
        assert len(w.ai.payloads) == 1


def test_different_brands_run_side_by_side(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        other = w.add_brand("Kahve Durağı")
        w.ai.gate = threading.Event()
        t, out = _in_thread(lambda: w.prepare())
        assert w.ai.entered.wait(10)
        t2, out2 = _in_thread(lambda: w.prepare(w.s.manager, brand_id=other))
        # the second brand reaches the model while the first is still held: nothing blocks it
        end = time.monotonic() + 10
        while len(w.ai.payloads) < 2 and time.monotonic() < end:
            time.sleep(0.05)
        assert len(w.ai.payloads) == 2
        w.ai.gate.set()
        t.join(30)
        t2.join(30)
        assert out["resp"].status_code == 200, out["resp"].text
        assert out2["resp"].status_code == 200, out2["resp"].text
        assert w.read()["remainingToday"] == 8


def test_stale_run_is_taken_over(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        db_session.add(
            BrandProposalRun(brand_id=w.s.brand_id, workspace_id=w.ws_id, started_at=now_utc() - timedelta(seconds=81))
        )
        db_session.commit()
        assert w.read()["running"] is False
        assert w.prepare().status_code == 200


def _discarded_when(w, change) -> None:
    w.ai.gate = threading.Event()
    t, out = _in_thread(lambda: w.prepare())
    assert w.ai.entered.wait(10)
    change()
    w.ai.gate.set()
    t.join(30)
    r = out["resp"]
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "PROPOSAL_DISCARDED"


def test_brand_deleted_during_preparation_saves_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        _discarded_when(w, lambda: w.s.manager.delete(f"/api/workspaces/{w.ws_id}/brands/{w.s.brand_id}"))
        _nothing_saved(db_session)


def test_connection_removed_during_preparation_saves_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        _discarded_when(w, lambda: w.s.manager.delete(ig_url(w.ws_id)))
        _nothing_saved(db_session)


def test_another_account_during_preparation_saves_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:

        def other_account() -> None:
            w.ig.account_id, w.ig.username = "17841400000000999", "baska.hesap"
            assert "instagram=connected" in connect(w.s.manager, w.ws_id).text

        _discarded_when(w, other_account)
        _nothing_saved(db_session)
        assert w.read()["proposal"] is None


def test_last_slot_raced_by_two_brands_one_wins(api_client: TestClient, db_session: Session, fixed_now):
    """AC-5 with AC-6 (review M-3): one slot left, two brands reach the model together; exactly one is
    saved and counted, the other is refused with the limit and overwrites nothing."""
    from app.outreach_rules import turkey_day

    with world() as w:
        other = w.add_brand("Kahve Durağı")
        db_session.add(ProposalDailyUsage(workspace_id=w.ws_id, day=turkey_day(now_utc()), used=9))
        db_session.commit()
        w.ai.gate = threading.Event()
        t, out = _in_thread(lambda: w.prepare())
        t2, out2 = _in_thread(lambda: w.prepare(w.s.manager, brand_id=other))
        end = time.monotonic() + 10
        while len(w.ai.payloads) < 2 and time.monotonic() < end:
            time.sleep(0.05)
        assert len(w.ai.payloads) == 2  # both passed the up-front check with 9 used
        w.ai.gate.set()
        t.join(30)
        t2.join(30)
        codes = sorted([out["resp"].status_code, out2["resp"].status_code])
        assert codes == [200, 429], (out["resp"].text, out2["resp"].text)
        refused = out["resp"] if out["resp"].status_code == 429 else out2["resp"]
        assert refused.json()["error"]["code"] == "PROPOSAL_LIMIT"
        db_session.expire_all()
        assert db_session.query(BrandProposal).count() == 1
        assert sum(r.used for r in db_session.query(ProposalDailyUsage).all()) == 10
        assert db_session.query(BrandProposalRun).count() == 0


def test_same_account_reconnected_during_preparation_discards(
    api_client: TestClient, db_session: Session, fixed_now
):
    """Review M-5: deliberately stricter than "another account": any new connection (a new `linked_at`)
    meanwhile drops the result; nothing is saved or counted, and the user can simply prepare again."""
    from app.clock import set_clock

    with world() as w:

        def same_account_again() -> None:
            set_clock(fixed_now + timedelta(minutes=1))
            assert "instagram=connected" in connect(w.s.manager, w.ws_id).text

        _discarded_when(w, same_account_again)
        _nothing_saved(db_session)
        w.ai.gate = None
        assert w.prepare().status_code == 200
