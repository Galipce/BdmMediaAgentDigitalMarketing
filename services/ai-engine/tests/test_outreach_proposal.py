"""Spec 0019 R-11, AC-8: a draft based on the brand's proposal carries the fit summary and the three
ideas; without `proposal` the prompt and the user message are exactly 0013's."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import outreach
from main import app, outreach_client_factory
from tests.test_outreach import TOKEN, FakeClient, post

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
PLAIN: dict[str, Any] = json.loads((CONTRACTS / "outreach-draft-request.json").read_text(encoding="utf-8"))
BASED: dict[str, Any] = json.loads((CONTRACTS / "outreach-draft-request-proposal.json").read_text(encoding="utf-8"))


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AI_ENGINE_TOKEN", TOKEN)
    fake = FakeClient()
    app.dependency_overrides[outreach_client_factory] = lambda: (lambda: fake)
    yield TestClient(app), fake
    app.dependency_overrides.clear()


def block(user: str) -> dict[str, Any]:
    return json.loads(user.split("<marka_verisi>")[1].split("</marka_verisi>")[0])


def test_the_proposal_contract_is_the_plain_one_plus_the_proposal():
    assert {k: v for k, v in BASED.items() if k != "proposal"} == PLAIN
    assert set(BASED["proposal"]) == {"fit", "ideas"}
    assert len(BASED["proposal"]["ideas"]) == 3


def test_based_on_a_proposal_the_model_sees_fit_and_ideas(api):
    client, fake = api
    assert post(client, BASED).status_code == 200
    call = fake.calls[0]
    data = block(call["user"])
    assert data["oneri"]["uyum_ozeti"] == BASED["proposal"]["fit"]
    assert [i["baslik"] for i in data["oneri"]["fikirler"]] == [i["title"] for i in BASED["proposal"]["ideas"]]
    assert call["system"] == outreach.SYSTEM_PROMPT + outreach.PROPOSAL_RULE
    assert "%46" not in call["system"]  # the proposal is data, never in the instructions


def test_without_a_proposal_prompt_and_message_are_0013s(api):
    client, fake = api
    assert post(client, PLAIN).status_code == 200
    assert post(client, {**PLAIN, "proposal": None}).status_code == 200
    first, second = fake.calls
    assert first["system"] == outreach.SYSTEM_PROMPT
    assert first == second
    assert "oneri" not in block(first["user"])
    assert set(block(first["user"])) == {"kanal", "dil", "marka", "sirket", "ek_talimat"}


@pytest.mark.parametrize(
    "proposal",
    [
        {"fit": "x", "ideas": [{"title": "a", "detail": "b"}] * 2},
        {"fit": "x", "ideas": [{"title": "a", "detail": "b"}] * 4},
        {"fit": "", "ideas": [{"title": "a", "detail": "b"}] * 3},
        {"fit": "x" * 801, "ideas": [{"title": "a", "detail": "b"}] * 3},
        {"fit": "x", "ideas": [{"title": "a", "detail": "b"}] * 3, "format": "4 Reels"},
        {"fit": "x", "ideas": [{"title": "a", "detail": "b"}] * 3, "metrics": ["Erişim", "Kayıt"]},
        {"fit": "x", "ideas": [{"title": "a", "detail": "b", "why": "c"}] * 3},
    ],
)
def test_only_fit_and_three_ideas_are_accepted(api, proposal):
    client, fake = api
    resp = post(client, {**PLAIN, "proposal": proposal})
    assert resp.status_code == 422 and resp.json() == {"error": {"code": "INVALID_REQUEST"}}
    assert fake.calls == []


def test_new_brand_fields_never_reach_a_draft(api):
    """G-6: product, audience and tone feed the proposal only."""
    client, fake = api
    for field in ("product", "audience", "tone"):
        body = json.loads(json.dumps(BASED))
        body["brand"][field] = "Vegan serum"
        resp = post(client, body)
        assert resp.status_code == 422, field
    assert fake.calls == []
