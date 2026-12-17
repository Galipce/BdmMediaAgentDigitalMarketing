"""Spec 0020 (plan step 4): the AI's answer and web content are shown nowhere but the stored result and
logged nowhere; logs carry the outcome only (AC-9, R-6)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import routes_discovery
from tests.discovery_flow import FOUND, discovery_world

RAW = "HAM-CEVAP-GIZLI-2020"


def _secrets() -> tuple[str, ...]:
    b = FOUND["brands"][0]
    return (RAW, "Kahve", b["name"], b["why"], b["website"], b["sources"][0], "Ev yapımı kahvaltı", "Mekân önerileri")


def test_success_and_failures_log_the_outcome_only(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    with discovery_world() as d:
        assert d.search().status_code == 200
        d.ai.answer = {"brands": [{"name": RAW, "website": "http://x.example", "why": RAW, "sources": []}]}
        bad = d.search()
        assert bad.status_code == 409 and RAW not in bad.text
        d.ai.answer = {"liste": RAW}
        bad = d.search()
        assert bad.status_code == 502 and RAW not in bad.text
        d.ai.answer, d.ai.error = None, "AI_TIMEOUT"
        assert d.search().status_code == 504
        for line in ("discovery outcome=ok", "discovery outcome=DISCOVERY_NO_RESULTS", "discovery outcome=AI_BAD_OUTPUT",
                     "discovery outcome=AI_TIMEOUT"):
            assert line in caplog.text, line
        for secret in _secrets():
            assert secret not in caplog.text, secret


def test_an_unexpected_failure_logs_its_type_only(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
):
    caplog.set_level(logging.DEBUG)

    def boom(_db, _ws_id):
        raise RuntimeError(RAW)

    monkeypatch.setattr(routes_discovery, "count_success", boom)
    with discovery_world() as d:
        r = d.search()
        assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
        assert RAW not in r.text
        assert "discovery failed unexpectedly: RuntimeError" in caplog.text
        for secret in _secrets():
            assert secret not in caplog.text, secret
        assert d.read()["remainingToday"] == 10
        assert all(c["running"] is False for c in d.read()["categories"])
