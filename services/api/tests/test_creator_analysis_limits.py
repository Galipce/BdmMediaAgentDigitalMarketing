"""Spec 0018 (plan step 6): 3 a Turkey-time day, failures do not count, every error keeps the old
analysis (AC-8, R-11)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import set_clock
from app.models import CreatorAnalysisDailyUsage
from tests.instagram_flow import analysis_url, connect, fake_creator_ai, fake_instagram, ig_url
from tests.outreach_flow import Setup


def test_three_a_day_then_refused(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        for left in (2, 1, 0):
            r = s.editor.post(analysis_url(s.ws["id"]))
            assert r.status_code == 200 and r.json()["remainingToday"] == left
        calls = len(ai.payloads)
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 429 and r.json()["error"]["code"] == "ANALYSIS_LIMIT"
        assert "00:00" in r.json()["error"]["message"]
        assert len(ai.payloads) == calls
        assert s.viewer.get(analysis_url(s.ws["id"])).json()["remainingToday"] == 0


def test_new_turkey_day_resets(api_client: TestClient, db_session: Session, fixed_now):
    """20:59 UTC is 23:59 in Istanbul (UTC+3): the same day; 21:00 UTC is the next day there."""
    with fake_instagram(), fake_creator_ai():
        day = (fixed_now + timedelta(days=1)).date()
        set_clock(datetime(day.year, day.month, day.day, 20, 59, tzinfo=UTC))
        s = Setup()
        connect(s.manager, s.ws["id"])
        for _ in range(3):
            assert s.editor.post(analysis_url(s.ws["id"])).status_code == 200
        assert s.editor.post(analysis_url(s.ws["id"])).status_code == 429
        set_clock(datetime(day.year, day.month, day.day, 21, 0, tzinfo=UTC))
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 200 and r.json()["remainingToday"] == 2


@pytest.mark.parametrize(
    "setup,code,status",
    [
        (lambda ig, ai: setattr(ai, "error", "AI_TIMEOUT"), "AI_TIMEOUT", 504),
        (lambda ig, ai: setattr(ai, "error", "AI_REFUSED"), "AI_REFUSED", 422),
        (lambda ig, ai: setattr(ai, "error", "AI_UNAVAILABLE"), "AI_UNAVAILABLE", 503),
        (lambda ig, ai: setattr(ai, "answer", {"niche": "eksik"}), "AI_BAD_OUTPUT", 502),
        (lambda ig, ai: setattr(ig, "posts_error", "INSTAGRAM_BUSY"), "INSTAGRAM_BUSY", 503),
        (lambda ig, ai: setattr(ig, "profile_error", "INSTAGRAM_BROKEN"), "INSTAGRAM_BROKEN", 409),
        (lambda ig, ai: setattr(ig, "posts", []), "INSTAGRAM_NO_POSTS", 422),
    ],
)
def test_failures_keep_old_analysis_and_cost_nothing(api_client: TestClient, db_session: Session, fixed_now, setup, code, status):
    with fake_instagram() as ig, fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        before = s.editor.post(analysis_url(s.ws["id"])).json()
        setup(ig, ai)
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == status, r.text
        err = r.json()["error"]
        assert err["code"] == code and err["message"]
        after = s.viewer.get(analysis_url(s.ws["id"])).json()
        assert after["analysis"] == before["analysis"]
        assert after["remainingToday"] == 2 and after["running"] is False
        db_session.expire_all()
        assert db_session.query(CreatorAnalysisDailyUsage).one().used == 1


def test_not_linked_and_broken(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig, fake_creator_ai():
        s = Setup()
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 409 and r.json()["error"]["code"] == "INSTAGRAM_NOT_LINKED"
        connect(s.manager, s.ws["id"])
        ig.profile_error = "INSTAGRAM_BROKEN"
        assert s.editor.post(analysis_url(s.ws["id"])).json()["error"]["code"] == "INSTAGRAM_BROKEN"
        # the connection turned broken; the next try does not reach Instagram
        assert s.viewer.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "broken"
        used = len(ig.tokens_used)
        assert s.editor.post(analysis_url(s.ws["id"])).json()["error"]["code"] == "INSTAGRAM_BROKEN"
        assert len(ig.tokens_used) == used
