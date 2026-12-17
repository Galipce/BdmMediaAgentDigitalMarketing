"""Spec 0018 (plan step 6): one analysis at a time, a connection that changes meanwhile, the 90-second
limit (AC-8, G-4, G-8)."""

import threading
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import routes_creator
from app.clock import now_utc
from app.models import CreatorAnalysis, CreatorAnalysisDailyUsage, CreatorAnalysisRun
from tests.instagram_flow import analysis_url, connect, fake_creator_ai, fake_instagram, ig_url
from tests.outreach_flow import Setup


def _in_thread(fn) -> tuple[threading.Thread, dict[str, Any]]:
    out: dict[str, Any] = {}
    t = threading.Thread(target=lambda: out.setdefault("resp", fn()))
    t.start()
    return t, out


def _nothing_saved(db: Session) -> None:
    db.expire_all()
    assert db.query(CreatorAnalysis).count() == 0
    assert sum(r.used for r in db.query(CreatorAnalysisDailyUsage).all()) == 0
    assert db.query(CreatorAnalysisRun).count() == 0


def test_two_at_once_one_is_refused(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai():
        s = Setup()
        connect(s.manager, s.ws["id"])
        ig.gate = threading.Event()
        t, out = _in_thread(lambda: s.editor.post(analysis_url(s.ws["id"])))
        assert ig.entered.wait(10)
        second = s.manager.post(analysis_url(s.ws["id"]))
        assert second.status_code == 409 and second.json()["error"]["code"] == "ANALYSIS_RUNNING"
        assert s.viewer.get(analysis_url(s.ws["id"])).json()["running"] is True
        ig.gate.set()
        t.join(30)
        assert out["resp"].status_code == 200, out["resp"].text
        after = s.viewer.get(analysis_url(s.ws["id"])).json()
        assert after["running"] is False and after["remainingToday"] == 2


def test_stale_run_is_taken_over(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram(), fake_creator_ai():
        s = Setup()
        connect(s.manager, s.ws["id"])
        db_session.add(CreatorAnalysisRun(workspace_id=s.ws["id"], started_at=now_utc() - timedelta(seconds=121)))
        db_session.commit()
        assert s.viewer.get(analysis_url(s.ws["id"])).json()["running"] is False
        assert s.editor.post(analysis_url(s.ws["id"])).status_code == 200


def test_connection_removed_during_analysis_discards_result(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ai.gate = threading.Event()
        t, out = _in_thread(lambda: s.editor.post(analysis_url(s.ws["id"])))
        assert ai.entered.wait(10)
        assert s.manager.delete(ig_url(s.ws["id"])).status_code == 200
        ai.gate.set()
        t.join(30)
        r = out["resp"]
        assert r.status_code == 409 and r.json()["error"]["code"] == "ANALYSIS_DISCARDED"
        _nothing_saved(db_session)


def test_reconnected_to_another_account_during_analysis_discards_result(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ai.gate = threading.Event()
        t, out = _in_thread(lambda: s.editor.post(analysis_url(s.ws["id"])))
        assert ai.entered.wait(10)
        ig.account_id, ig.username = "17841400000000999", "baska.hesap"
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
        ai.gate.set()
        t.join(30)
        assert out["resp"].json()["error"]["code"] == "ANALYSIS_DISCARDED"
        _nothing_saved(db_session)


def test_past_the_time_limit_nothing_is_saved(api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch):
    """G-4: the 90 seconds are scaled down here (budget 1 s after the save margin)."""
    monkeypatch.setattr(routes_creator, "CREATOR_ANALYSIS_TIMEOUT_SECONDS", routes_creator.SAVE_MARGIN_SECONDS + 1.0)
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        ai.sleep = 1.5
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 504 and r.json()["error"]["code"] == "ANALYSIS_TIMEOUT"
        assert ai.timeouts[0] <= 1.0
        _nothing_saved(db_session)
        assert s.viewer.get(analysis_url(s.ws["id"])).json()["running"] is False


def test_reads_that_use_up_the_time_are_a_time_out(api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    """Review round 1 M-1: Instagram reads get what is left of the 90 s as one budget; when the client
    runs out of it, the answer is ANALYSIS_TIMEOUT (not "Instagram busy") and nothing is saved."""
    import logging
    import time

    from app.instagram_client import InstagramFailure

    caplog.set_level(logging.INFO)
    monkeypatch.setattr(routes_creator, "CREATOR_ANALYSIS_TIMEOUT_SECONDS", routes_creator.SAVE_MARGIN_SECONDS + 0.5)
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        budgets: list[float] = []

        def slow_posts(token: str, user_id: str, limit: int, timeout: float | None = None):
            budgets.append(timeout or 0.0)
            time.sleep(0.6)  # the client's own budget ran out on a slow page
            raise InstagramFailure("INSTAGRAM_BUSY")

        ig.recent_posts = slow_posts  # type: ignore[method-assign]
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 504 and r.json()["error"]["code"] == "ANALYSIS_TIMEOUT"
        assert 0 < budgets[0] <= 0.5
        assert ai.payloads == []
        assert "creator analysis outcome=ANALYSIS_TIMEOUT" in caplog.text  # review 2 I-1
        assert "outcome=INSTAGRAM_BUSY" not in caplog.text
        _nothing_saved(db_session)


def test_busy_instagram_within_the_time_stays_busy(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai():
        s = Setup()
        connect(s.manager, s.ws["id"])
        ig.posts_error = "INSTAGRAM_BUSY"
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.json()["error"]["code"] == "INSTAGRAM_BUSY"
        _nothing_saved(db_session)


def test_an_old_run_never_releases_the_run_that_took_over(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 M-1: a run past the stale limit was taken over; when the old one ends it removes
    only its own row, so the new one still holds the company."""
    from app.clock import advance_clock

    s = Setup()
    ws_id = s.ws["id"]
    old = routes_creator.claim_run(db_session, ws_id)
    advance_clock(routes_creator.CREATOR_ANALYSIS_STALE_SECONDS + 1)
    new = routes_creator.claim_run(db_session, ws_id)
    assert new > old
    routes_creator.release_run(db_session, ws_id, old)
    db_session.expire_all()
    run = db_session.get(CreatorAnalysisRun, ws_id)
    assert run is not None and run.started_at == new
    assert s.viewer.get(analysis_url(ws_id)).json()["running"] is True
    routes_creator.release_run(db_session, ws_id, new)
    db_session.expire_all()
    assert db_session.get(CreatorAnalysisRun, ws_id) is None
