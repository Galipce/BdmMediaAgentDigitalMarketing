"""Spec 0019 (plan step 5): 10 a day per company on Turkey time, the 60-second limit, and failures that
cost nothing and keep the previous proposal (AC-5). The answer check itself is pure and tested apart."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import routes_proposal
from app.clock import now_utc, set_clock
from app.models import BrandProposal, BrandProposalRun, ProposalDailyUsage
from app.outreach_rules import turkey_day
from app.proposal_rules import model_output
from tests.proposal_flow import GOOD, json_copy, world

FAILED = "Öneri hazırlanamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin."


def _set_used(db: Session, ws_id: str, used: int, day=None) -> None:
    db.add(ProposalDailyUsage(workspace_id=ws_id, day=day or turkey_day(now_utc()), used=used))
    db.commit()


def test_ten_a_day_then_refused(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        _set_used(db_session, w.ws_id, 9)
        ok = w.prepare()
        assert ok.status_code == 200 and ok.json()["remainingToday"] == 0
        calls = len(w.ai.payloads)
        refused = w.prepare()
        assert refused.status_code == 429
        assert refused.json()["error"] == {"details": [], 
            "code": "PROPOSAL_LIMIT",
            "message": "Bugünkü 10 öneri hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden hazırlayabilirsiniz.",
        }
        assert len(w.ai.payloads) == calls  # the model is not asked
        assert w.read()["remainingToday"] == 0


def test_the_day_turns_at_istanbul_midnight(api_client: TestClient, db_session: Session, fixed_now):
    """20:59 UTC is 23:59 in Istanbul (UTC+3): the same day; 21:00 UTC is the next day there."""
    day = (fixed_now + timedelta(days=1)).date()
    set_clock(datetime(day.year, day.month, day.day, 20, 59, tzinfo=UTC))
    with world() as w:
        _set_used(db_session, w.ws_id, 10)
        assert w.prepare().json()["error"]["code"] == "PROPOSAL_LIMIT"
        set_clock(datetime(day.year, day.month, day.day, 21, 0, tzinfo=UTC))
        assert w.read()["remainingToday"] == 10
        r = w.prepare()
        assert r.status_code == 200 and r.json()["remainingToday"] == 9


@pytest.mark.parametrize(
    "error,answer,status,code",
    [
        ("AI_TIMEOUT", None, 504, "AI_TIMEOUT"),
        ("AI_UNAVAILABLE", None, 503, "AI_UNAVAILABLE"),
        ("AI_REFUSED", None, 422, "AI_REFUSED"),
        (None, {**GOOD, "ideas": GOOD["ideas"][:2]}, 502, "AI_BAD_OUTPUT"),
        (None, {**GOOD, "fit": "Kitle uyumlu; paket 5000 TL."}, 502, "AI_BAD_OUTPUT"),
    ],
)
def test_failures_cost_nothing_and_keep_the_previous_proposal(
    api_client: TestClient, db_session: Session, fixed_now, error, answer, status, code
):
    with world() as w:
        before = w.prepare().json()["proposal"]
        w.ai.error, w.ai.answer = error, answer
        r = w.prepare()
        assert r.status_code == status
        assert r.json()["error"] == {"details": [], "code": code, "message": FAILED}
        after = w.read()
        assert after["proposal"] == before and after["remainingToday"] == 9 and after["running"] is False
        db_session.expire_all()
        assert db_session.query(BrandProposalRun).count() == 0


def test_over_60_seconds_is_a_time_out_and_saves_nothing(
    api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(routes_proposal, "TIMEOUT_SECONDS", 2.4)  # 0.4 s after the 2 s save margin
    with world() as w:
        w.ai.sleep = 0.8
        r = w.prepare()
        assert r.status_code == 504 and r.json()["error"]["code"] == "AI_TIMEOUT"
        assert w.read()["remainingToday"] == 10
        db_session.expire_all()
        assert db_session.query(BrandProposal).count() == 0
        assert db_session.query(BrandProposalRun).count() == 0


def test_the_model_gets_at_most_58_seconds(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        w.prepare()
        assert 0 < w.ai.timeouts[0] <= 58.0


# --- the answer check (pure; no database) -----------------------------------------------------------


def _with(**over):
    out = json_copy(GOOD)
    out.update(over)
    return out


def test_a_good_answer_is_stored_trimmed():
    out = model_output(_with(fit="  " + GOOD["fit"] + "  ", metrics=[" Erişim ", "Kaydetme"]))
    assert out is not None
    assert out["fit"] == GOOD["fit"] and out["metrics"] == ["Erişim", "Kaydetme"]


@pytest.mark.parametrize(
    "answer",
    [
        None,
        "metin",
        _with(ideas=GOOD["ideas"][:2]),
        _with(ideas=GOOD["ideas"] + GOOD["ideas"][:1]),
        _with(ideas=[*GOOD["ideas"][:2], {"title": "x", "detail": "y", "price": "1"}]),
        _with(ideas=[*GOOD["ideas"][:2], {"title": " ", "detail": "y"}]),
        _with(ideas=[*GOOD["ideas"][:2], {"title": "x" * 81, "detail": "y"}]),
        _with(ideas=[*GOOD["ideas"][:2], {"title": "x", "detail": "y" * 301}]),
        _with(metrics=["Erişim"]),
        _with(metrics=["a", "b", "c", "d", "e"]),
        _with(metrics=["Erişim", "x" * 61]),
        _with(metrics=["Erişim", 5]),
        _with(fit="Kitle markayla örtüşüyor."),
        _with(fit="1" + "x" * 800),
        _with(fit="Kitle %46 \x00"),
        _with(fit="Kitle %46 \ud800"),
        _with(format="Her hafta Reels"),
        _with(format="3 Reels" + "x" * 200),
        _with(fit="Kitle %46; ücreti 5000"),
        _with(format="3 Reels, BÜTÇESİ esnek"),
        _with(metrics=["Fiyat başına erişim", "Kaydetme"]),
        _with(ideas=[*GOOD["ideas"][:2], {"title": "Ücretsiz deneme", "detail": "y"}]),
        _with(fit="Kitle %46; 400 €"),
        _with(fit="Kitle %46; 2000 tl"),
        _with(price="5000 TL"),
    ],
)
def test_an_answer_breaking_a_rule_is_not_stored(answer):
    assert model_output(answer) is None
