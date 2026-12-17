"""Spec 0020 (plan step 4): one search per category at a time, categories in parallel, the last slot, and
a connection or analysis that changes meanwhile (AC-3, AC-5)."""

import threading
import time
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import now_utc
from app.discovery_rules import category_key
from app.models import DiscoveryDailyUsage, DiscoveryResult, DiscoveryRun
from app.outreach_rules import turkey_day
from tests.discovery_flow import discovery_world
from tests.instagram_flow import ig_url


def _in_thread(fn) -> tuple[threading.Thread, dict[str, Any]]:
    out: dict[str, Any] = {}
    t = threading.Thread(target=lambda: out.setdefault("resp", fn()))
    t.start()
    return t, out


def _nothing_saved(db: Session) -> None:
    db.expire_all()
    assert db.query(DiscoveryResult).count() == 0
    assert sum(r.used for r in db.query(DiscoveryDailyUsage).all()) == 0
    assert db.query(DiscoveryRun).count() == 0


def _wait_for(calls: list, n: int) -> None:
    end = time.monotonic() + 10
    while len(calls) < n and time.monotonic() < end:
        time.sleep(0.05)
    assert len(calls) == n


def test_same_category_twice_the_second_is_refused(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        d.ai.gate = threading.Event()
        t, out = _in_thread(lambda: d.search())
        assert d.ai.entered.wait(10)
        second = d.search(client=d.w.s.manager)
        assert second.status_code == 409
        assert second.json()["error"] == {
            "details": [],
            "code": "DISCOVERY_RUNNING",
            "message": "Bu kategoride marka araması sürüyor. Bitince sayfayı yenileyin.",
        }
        assert d.category("Kahve")["running"] is True
        assert d.category("Mutfak gereçleri")["running"] is False
        d.ai.gate.set()
        t.join(30)
        assert out["resp"].status_code == 200, out["resp"].text
        assert d.category("Kahve")["running"] is False
        assert len(d.ai.payloads) == 1


def test_different_categories_run_side_by_side(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        d.ai.gate = threading.Event()
        t, out = _in_thread(lambda: d.search())
        t2, out2 = _in_thread(lambda: d.search("Mutfak gereçleri", d.w.s.manager))
        _wait_for(d.ai.payloads, 2)  # the second category reaches the model while the first is held
        d.ai.gate.set()
        t.join(30)
        t2.join(30)
        assert out["resp"].status_code == 200 and out2["resp"].status_code == 200
        assert d.read()["remainingToday"] == 8


def test_the_last_slot_raced_by_two_categories_one_wins(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        db_session.add(DiscoveryDailyUsage(workspace_id=d.ws_id, day=turkey_day(now_utc()), used=9))
        db_session.commit()
        d.ai.gate = threading.Event()
        t, out = _in_thread(lambda: d.search())
        t2, out2 = _in_thread(lambda: d.search("Mutfak gereçleri", d.w.s.manager))
        _wait_for(d.ai.payloads, 2)  # both passed the up-front check with 9 used
        d.ai.gate.set()
        t.join(30)
        t2.join(30)
        codes = sorted([out["resp"].status_code, out2["resp"].status_code])
        assert codes == [200, 429], (out["resp"].text, out2["resp"].text)
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 1
        assert sum(r.used for r in db_session.query(DiscoveryDailyUsage).all()) == 10
        assert db_session.query(DiscoveryRun).count() == 0


def test_a_stale_run_is_taken_over(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        db_session.add(
            DiscoveryRun(workspace_id=d.ws_id, category_key=category_key("Kahve"), started_at=now_utc() - timedelta(seconds=121))
        )
        db_session.commit()
        assert d.category("Kahve")["running"] is False
        assert d.search().status_code == 200


def _discarded_when(d, change) -> None:
    d.ai.gate = threading.Event()
    t, out = _in_thread(lambda: d.search())
    assert d.ai.entered.wait(10)
    change()
    d.ai.gate.set()
    t.join(30)
    r = out["resp"]
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "DISCOVERY_DISCARDED"


def test_connection_removed_during_the_search_saves_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        _discarded_when(d, lambda: d.w.s.manager.delete(ig_url(d.ws_id)))
        _nothing_saved(db_session)


def test_category_gone_from_a_new_analysis_during_the_search_saves_nothing(
    api_client: TestClient, db_session: Session, fixed_now
):
    with discovery_world() as d:
        _discarded_when(d, lambda: d.reanalyse(["Çay", "Mutfak gereçleri"]))
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 0
        assert sum(r.used for r in db_session.query(DiscoveryDailyUsage).all()) == 0
