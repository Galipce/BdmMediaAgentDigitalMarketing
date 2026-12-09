"""Spec 0013 review round 1 (fix-1): the model's answer is untrusted text (M-1, AC-9, AC-12) and a
draft is only reachable under its own brand (AC-1). Sensitive area: contact-data."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import routes_outreach
from app.ai_client import AIFailure, HttpAIClient
from app.config import get_ai_engine_token
from app.models import OutreachDailyUsage, OutreachDraft
from tests.org_flow import code
from tests.outreach_flow import EMAIL, NOTE, Setup, fake_ai

SECRET = "GIZLI-CEVAP-6620"


def nothing_saved(db_session: Session, s: Setup) -> None:
    db_session.expire_all()
    assert db_session.query(OutreachDraft).count() == 0
    assert [u.used for u in db_session.query(OutreachDailyUsage).all()] == [0]
    assert s.editor.get(s.base).json()["quota"]["used"] == 0


@pytest.mark.parametrize(
    ("channel", "answer"),
    [
        ("email", {"subject": "Konu", "body": SECRET + " \x00 sonu"}),
        ("email", {"subject": "Konu", "body": SECRET + " \ud800 sonu"}),
        ("email", {"subject": SECRET + "\x00", "body": "Merhaba"}),
        ("email", {"subject": SECRET + "\nBcc: x", "body": "Merhaba"}),
        ("email", {"subject": "", "body": SECRET}),
        ("email", {"subject": "Konu", "body": "   "}),
        ("email", {"subject": "k" * 151, "body": SECRET}),
        ("email", {"subject": "Konu", "body": SECRET + "x" * 5000}),
        ("dm", {"subject": "", "body": SECRET + "x" * 1000}),
        ("dm", {"subject": "", "body": SECRET + "\x00"}),
    ],
)
def test_bad_model_text_is_bad_output_and_slot_returns(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture, channel, answer
):
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai:
        s = Setup()
        ai.result = answer
        resp = s.generate(channel=channel)
        assert (resp.status_code, code(resp)) == (503, "AI_BAD_OUTPUT"), resp.text
        assert SECRET not in resp.text
        nothing_saved(db_session, s)
    assert SECRET not in caplog.text
    assert "outcome=AI_BAD_OUTPUT" in caplog.text


def test_unexpected_failure_returns_slot_and_hides_detail(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai:
        s = Setup()

        def broken(payload):
            raise RuntimeError(SECRET + " " + payload["instruction"])

        ai.draft = broken  # type: ignore[method-assign]
        resp = s.generate(instruction="GIZLI-TALIMAT-3310")
        assert (resp.status_code, code(resp)) == (500, "INTERNAL_ERROR")
        assert "Günlük hakkınızdan düşülmedi" in resp.json()["error"]["message"]
        nothing_saved(db_session, s)
    for secret in (SECRET, "GIZLI-TALIMAT-3310"):
        assert secret not in resp.text and secret not in caplog.text, secret


def test_brand_deleted_at_commit_returns_slot_and_logs_no_text(
    api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    """The brand goes after the re-check, just before the draft row is written (the FK fails)."""
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai:
        s = Setup()
        ai.result = {"subject": "GIZLI-KONU-8841", "body": SECRET}
        real_now = routes_outreach.now_utc
        deleted: list[bool] = []

        def now_then_delete():
            if ai.payloads and not deleted:
                deleted.append(True)
                assert s.owner.delete(f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}").status_code == 204
            return real_now()

        monkeypatch.setattr(routes_outreach, "now_utc", now_then_delete)
        resp = s.generate(instruction="GIZLI-TALIMAT-2207")
        assert deleted == [True]
        assert (resp.status_code, code(resp)) == (404, "BRAND_NOT_FOUND")
        db_session.expire_all()
        assert db_session.query(OutreachDraft).count() == 0
        assert [u.used for u in db_session.query(OutreachDailyUsage).all()] == [0]
    for secret in (SECRET, "GIZLI-KONU-8841", "GIZLI-TALIMAT-2207", EMAIL, "GIZLI-NOT"):
        assert secret not in resp.text and secret not in caplog.text, secret
    assert NOTE not in caplog.text


def test_draft_only_under_its_own_brand(api_client: TestClient, db_session: Session, fixed_now):
    """AC-1: another brand of the SAME workspace cannot reach this brand's draft by its id."""
    with fake_ai():
        s = Setup()
        draft = s.draft()
        other = s.owner.post(f"/api/workspaces/{s.ws['id']}/brands", json={"name": "Başka Marka"}).json()["brand"]
        wrong = f"/api/workspaces/{s.ws['id']}/brands/{other['id']}/drafts/{draft['id']}"
        for resp in (
            s.editor.get(wrong),
            s.editor.patch(wrong, json={"body": "Yeni"}),
            s.manager.post(f"{wrong}/approve", json={"expectedVersion": 1}),
            s.editor.post(f"{wrong}/duplicate"),
            s.editor.delete(wrong),
        ):
            assert (resp.status_code, code(resp)) == (404, "DRAFT_NOT_FOUND"), resp.text
        assert [d["id"] for d in s.editor.get(f"/api/workspaces/{s.ws['id']}/brands/{other['id']}/drafts").json()["drafts"]] == []
        assert s.editor.get(f"{s.base}/{draft['id']}").json()["draft"]["version"] == 1


CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "outreach-draft-request.json"


def test_contract_request_matches_ai_engine_fixture(api_client: TestClient, db_session: Session, fixed_now):
    """Review L-4: the body sent to ai-engine is the shared fixture that ai-engine's own test accepts."""
    with fake_ai() as ai:
        s = Setup()
        s.draft(instruction="Yaz koleksiyonu için reels öner.")
        assert ai.payloads[0] == json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_ai_engine_token_trimmed_and_at_least_32(monkeypatch: pytest.MonkeyPatch):
    """Review L-3: the same rule as ai-engine — trimmed, shorter than 32 characters = not set."""
    long_token = "tok-0013-internal-token-long-enough"
    monkeypatch.setenv("AI_ENGINE_TOKEN", f"  {long_token}\n")
    assert get_ai_engine_token() == long_token
    for short in ("", "   ", "short-token-0013"):
        monkeypatch.setenv("AI_ENGINE_TOKEN", short)
        assert get_ai_engine_token() is None
    monkeypatch.setenv("AI_ENGINE_URL", "http://ai-engine.internal:8000")
    with pytest.raises(AIFailure) as failure:
        HttpAIClient().draft({})
    assert failure.value.code == "AI_UNAVAILABLE"


@pytest.mark.parametrize("first", ["unexpected", "ai_failure"])
def test_cleanup_failure_keeps_text_out_of_logs(
    api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, first
):
    """Review round 2 L-1: the slot cannot be returned either (connection gone): a fixed answer that
    promises nothing about the slot, and no part of the first error's text in any log."""
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai:
        s = Setup()
        if first == "unexpected":
            def broken(payload):
                raise RuntimeError(SECRET + " " + payload["instruction"])

            ai.draft = broken  # type: ignore[method-assign]
        else:
            ai.error = "AI_UNAVAILABLE"

        def cannot_return(db, ws_id, day):
            raise RuntimeError("GIZLI-TEMIZLIK-5150 " + SECRET)

        monkeypatch.setattr(routes_outreach, "give_slot_back", cannot_return)
        resp = s.generate(instruction="GIZLI-TALIMAT-4471")
        assert (resp.status_code, code(resp)) == (500, "INTERNAL_ERROR")
        assert "düşülmedi" not in resp.json()["error"]["message"]
        assert "slot not returned: RuntimeError" in caplog.text
    for secret in (SECRET, "GIZLI-TALIMAT-4471", "GIZLI-TEMIZLIK-5150"):
        assert secret not in resp.text and secret not in caplog.text, secret
