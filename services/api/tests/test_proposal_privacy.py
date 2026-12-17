"""Spec 0019 (plan step 5): the AI's raw answer is shown nowhere and logged nowhere; logs carry the
outcome only, never a brand field, the analysis or the proposal (AC-5, R-10)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.outreach_flow import EMAIL, NOTE
from tests.proposal_flow import AUDIENCE, GOOD, PRODUCT, TONE, world

RAW = "HAM-CEVAP-GIZLI-5521"


def test_a_bad_answer_is_neither_shown_nor_logged(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    with world() as w:
        w.ai.answer = {**GOOD, "fit": f"{RAW} 5000 TL"}
        bad = w.prepare()
        assert bad.status_code == 502 and RAW not in bad.text
        w.ai.answer = {**GOOD, "ideas": [{"title": RAW, "detail": "x"}]}
        assert RAW not in w.prepare().text
        w.ai.answer = None
        good = w.prepare()
        assert good.status_code == 200
        assert "proposal outcome=AI_BAD_OUTPUT" in caplog.text
        assert "proposal outcome=ok" in caplog.text
        for secret in (RAW, PRODUCT, AUDIENCE, TONE, NOTE, EMAIL, GOOD["fit"], "sabah rutini", "Lavanta Kozmetik"):
            assert secret not in caplog.text, secret


def test_a_model_failure_logs_its_code_only(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    with world() as w:
        w.ai.error = "AI_TIMEOUT"
        r = w.prepare()
        assert r.status_code == 504
        assert set(r.json()["error"]) == {"code", "message", "details"} and r.json()["error"]["details"] == []
        assert "proposal outcome=AI_TIMEOUT" in caplog.text
        assert PRODUCT not in caplog.text and NOTE not in caplog.text
