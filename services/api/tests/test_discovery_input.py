"""Spec 0020 (plan step 4): what the model sees — only R-5's fields (AC-2, ADR 0012 madde 2)."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai_client import AIFailure, HttpDiscoveryAIClient
from tests.discovery_flow import discovery_world
from tests.instagram_flow import ACCOUNT_ID, APP_SECRET, BIO, LONG_TOKEN, SECRET_CAPTION
from tests.outreach_flow import EMAIL, NOTE
from tests.proposal_flow import AUDIENCE, PRODUCT, TONE, shape

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "creator-discovery-request.json"


def test_payload_carries_only_r5(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        assert d.search().status_code == 200
        payload = d.ai.payloads[0]
        assert payload == {
            "category": "Kahve",
            "market": "TR",
            "analysis": {
                "niche": "Ev yapımı kahvaltı ve hafta sonu keşifleri.",
                "topics": ["Kahvaltı tarifleri", "Mekân önerileri"],
                "audience": "Genç yetişkin, büyük şehirlerde.",
            },
        }
        dumped = json.dumps(payload, ensure_ascii=False)
        for secret in (
            NOTE,
            EMAIL,
            "Lavanta Kozmetik",  # the company's brands
            PRODUCT,
            AUDIENCE,
            TONE,
            "thedidivibe",  # the company and the account
            ACCOUNT_ID,
            LONG_TOKEN,
            APP_SECRET,
            SECRET_CAPTION,
            BIO,
            "menemen",
            "instagram.com/p/",
            "18400",  # numbers of the analysis stay out
            "mert@ornek.com",
            "ayse@ornek.com",
            "Samimi ve kısa cümleli.",  # the tone text is not R-5
        ):
            assert secret not in dumped, secret


def test_payload_matches_the_shared_contract(api_client: TestClient, db_session: Session, fixed_now):
    """services/contracts: ai-engine's test accepts the example; this pins the same structure here."""
    example = json.loads(CONTRACT.read_text(encoding="utf-8"))
    with discovery_world() as d:
        assert d.search().status_code == 200
        assert shape(d.ai.payloads[0]) == shape(example)


# --- review F-7: the real HTTP client to ai-engine ----------------------------------------------


def _discovery_client(handler, monkeypatch: pytest.MonkeyPatch) -> HttpDiscoveryAIClient:
    monkeypatch.setenv("AI_ENGINE_URL", "http://ai-engine.internal:8000/")
    monkeypatch.setenv("AI_ENGINE_TOKEN", "tok-0020-internal-token-long-enough")
    return HttpDiscoveryAIClient(transport=httpx.MockTransport(handler))


def test_http_discovery_client_maps_ai_engine_answers(monkeypatch: pytest.MonkeyPatch):
    seen: list[httpx.Request] = []

    def ok(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"brands": []})

    assert _discovery_client(ok, monkeypatch).discover({"category": "Kahve"}, 30.0) == {"brands": []}
    assert str(seen[0].url) == "http://ai-engine.internal:8000/internal/v1/creator/discovery"
    assert seen[0].headers["X-Internal-Token"] == "tok-0020-internal-token-long-enough"
    assert json.loads(seen[0].content) == {"category": "Kahve"}

    cases = [
        (lambda r: httpx.Response(504, json={"error": {"code": "AI_TIMEOUT"}}), "AI_TIMEOUT"),
        (lambda r: httpx.Response(422, json={"error": {"code": "AI_REFUSED"}}), "AI_REFUSED"),
        (lambda r: httpx.Response(422, json={"error": {"code": "INVALID_REQUEST"}}), "AI_UNAVAILABLE"),
        (lambda r: httpx.Response(502, text="<html>bad gateway</html>"), "AI_UNAVAILABLE"),
        (lambda r: httpx.Response(200, json=["liste"]), "AI_BAD_OUTPUT"),
    ]
    for handler, expected in cases:
        with pytest.raises(AIFailure) as failure:
            _discovery_client(handler, monkeypatch).discover({}, 30.0)
        assert failure.value.code == expected

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("late", request=request)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    for handler, expected in ((slow, "AI_TIMEOUT"), (down, "AI_UNAVAILABLE")):
        with pytest.raises(AIFailure) as failure:
            _discovery_client(handler, monkeypatch).discover({}, 30.0)
        assert failure.value.code == expected


def test_unconfigured_ai_engine_is_unavailable_for_discovery(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AI_ENGINE_URL", raising=False)
    monkeypatch.setenv("AI_ENGINE_TOKEN", "tok-0020-internal-token-long-enough")
    with pytest.raises(AIFailure) as failure:
        HttpDiscoveryAIClient().discover({}, 30.0)
    assert failure.value.code == "AI_UNAVAILABLE"
