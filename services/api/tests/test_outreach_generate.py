"""Spec 0013 AC-2 (generate e-mail and DM, both languages), AC-9 (AI failures save nothing) and the
ai-engine HTTP client's mapping (ADR 0004)."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai_client import AIFailure, HttpAIClient
from app.models import OutreachDailyUsage, OutreachDraft
from tests.org_flow import code
from tests.outreach_flow import Setup, fake_ai


def test_email_and_dm_both_languages(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        email = s.draft(language="en", instruction="  Yaz koleksiyonu için reels öner.  ")
        assert (email["channel"], email["language"], email["status"], email["version"]) == ("email", "en", "draft", 1)
        assert email["subject"] == "Yaz koleksiyonu için iş birliği" and email["body"].startswith("Merhaba")
        assert email["instruction"] == "Yaz koleksiyonu için reels öner."
        assert (email["createdBy"], email["approvedBy"], email["approvedAt"]) == ("mert@ornek.com", None, None)
        ai.result = {"subject": "model wrote one anyway", "body": "Merhaba! thedidivibe'den yazıyoruz."}
        dm = s.draft(client=None, channel="dm", language="tr")
        assert (dm["channel"], dm["subject"], dm["body"]) == ("dm", "", "Merhaba! thedidivibe'den yazıyoruz.")
        managed = s.generate(s.manager, channel="dm")
        assert managed.status_code == 201
        listing = s.editor.get(s.base).json()
        assert [d["id"] for d in listing["drafts"]][1:] == [dm["id"], email["id"]]
        assert listing["drafts"][2]["preview"] == email["subject"] and "body" not in listing["drafts"][0]
        assert listing["quota"]["used"] == 3 and listing["quota"]["remaining"] == 27
        assert [p["channel"] for p in ai.payloads] == ["email", "dm", "dm"]


def test_default_language_turkish(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        assert s.draft()["language"] == "tr"
        assert ai.payloads[0]["language"] == "tr"


def test_empty_company_description_flagged(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup(description="")
        assert s.editor.get(s.base).json()["companyDescriptionEmpty"] is True
        assert s.generate().status_code == 201  # G-4: allowed, only flagged


@pytest.mark.parametrize(("error", "status"), [("AI_TIMEOUT", 504), ("AI_UNAVAILABLE", 503), ("AI_REFUSED", 503), ("AI_BAD_OUTPUT", 503)])
def test_ai_failure_saves_nothing(api_client: TestClient, db_session: Session, fixed_now, error, status):
    with fake_ai() as ai:
        s = Setup()
        ai.error = error
        resp = s.generate()
        assert (resp.status_code, code(resp)) == (status, error)
        assert resp.json()["error"]["message"] == "Taslak hazırlanamadı. Günlük hakkınızdan düşülmedi; birazdan tekrar deneyin."
        assert db_session.query(OutreachDraft).count() == 0
        assert s.editor.get(s.base).json()["quota"]["used"] == 0
        assert [u.used for u in db_session.query(OutreachDailyUsage).all()] == [0]


def test_brand_deleted_during_generation(api_client: TestClient, db_session: Session, fixed_now):
    """The brand goes while the model writes: nothing is saved and the slot goes back."""
    with fake_ai() as ai:
        s = Setup()
        original = ai.draft

        def delete_then_answer(payload):
            assert s.owner.delete(f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}").status_code == 204
            return original(payload)

        ai.draft = delete_then_answer  # type: ignore[method-assign]
        resp = s.generate()
        assert (resp.status_code, code(resp)) == (404, "BRAND_NOT_FOUND")
        db_session.expire_all()
        assert db_session.query(OutreachDraft).count() == 0
        assert [u.used for u in db_session.query(OutreachDailyUsage).all()] == [0]


def _client(handler, monkeypatch: pytest.MonkeyPatch) -> HttpAIClient:
    monkeypatch.setenv("AI_ENGINE_URL", "http://ai-engine.internal:8000/")
    monkeypatch.setenv("AI_ENGINE_TOKEN", "tok-0013-internal-token-long-enough")
    return HttpAIClient(transport=httpx.MockTransport(handler))


def test_http_client_maps_ai_engine_answers(monkeypatch: pytest.MonkeyPatch):
    seen: list[httpx.Request] = []

    def ok(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"subject": "K", "body": "M"})

    assert _client(ok, monkeypatch).draft({"channel": "email"}) == {"subject": "K", "body": "M"}
    assert str(seen[0].url) == "http://ai-engine.internal:8000/internal/v1/outreach/draft"
    assert seen[0].headers["X-Internal-Token"] == "tok-0013-internal-token-long-enough"

    cases = [
        (lambda r: httpx.Response(504, json={"error": {"code": "AI_TIMEOUT"}}), "AI_TIMEOUT"),
        (lambda r: httpx.Response(422, json={"error": {"code": "AI_REFUSED"}}), "AI_REFUSED"),
        (lambda r: httpx.Response(500, json={"error": {"code": "SOMETHING_ELSE"}}), "AI_UNAVAILABLE"),
        (lambda r: httpx.Response(502, text="<html>bad gateway</html>"), "AI_UNAVAILABLE"),
        (lambda r: httpx.Response(200, json={"subject": "K"}), "AI_BAD_OUTPUT"),
    ]
    for handler, expected in cases:
        with pytest.raises(AIFailure) as failure:
            _client(handler, monkeypatch).draft({})
        assert failure.value.code == expected

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("late", request=request)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler, expected in ((slow, "AI_TIMEOUT"), (down, "AI_UNAVAILABLE")):
        with pytest.raises(AIFailure) as failure:
            _client(handler, monkeypatch).draft({})
        assert failure.value.code == expected


def test_unconfigured_ai_engine_is_unavailable(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AI_ENGINE_URL", raising=False)
    monkeypatch.setenv("AI_ENGINE_TOKEN", "tok-0013-internal-token-long-enough")
    with pytest.raises(AIFailure) as failure:
        HttpAIClient().draft({})
    assert failure.value.code == "AI_UNAVAILABLE"
