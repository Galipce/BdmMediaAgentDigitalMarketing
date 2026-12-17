"""Spec 0018 / ADR 0009 madde 4 (plan step 6): what the model receives — only R-8 (AC-6)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.instagram_flow import (
    APP_SECRET,
    BIO,
    LONG_TOKEN,
    USERNAME,
    analysis_url,
    connect,
    fake_creator_ai,
    fake_instagram,
)
from tests.outreach_flow import EMAIL, NOTE, Setup

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "creator-analysis-request.json"


def _shape(value):
    """The key structure of a JSON value (lists by their first item)."""
    if isinstance(value, dict):
        return {k: _shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shape(value[0])] if value else []
    return None


def test_payload_carries_only_r8(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        assert s.editor.post(analysis_url(s.ws["id"])).status_code == 200
        payload = ai.payloads[0]
        assert set(payload) == {"language", "profile", "period", "posts", "stats", "audience"}
        assert set(payload["profile"]) == {"biography", "followers", "follows", "mediaCount"}
        assert set(payload["posts"][0]) == {"rank", "type", "postedAt", "caption", "likes", "comments"}
        dumped = json.dumps(payload, ensure_ascii=False)
        # no username, link, post id, token, secret, company or brand data
        for absent in (USERNAME, "instagram.com", "POST1", LONG_TOKEN, APP_SECRET, "Lavanta", EMAIL, NOTE, "ayse@", "mert@"):
            assert absent not in dumped, absent
        # @names masked, in captions and in the biography
        assert "@arkadas.hesabi" not in dumped and "@menajer.hesabi" not in dumped
        assert "@***" in payload["posts"][0]["caption"] and "@***" in payload["profile"]["biography"]
        assert payload["profile"]["biography"] == BIO.replace("@menajer.hesabi", "@***")
        # every caption at most 500 characters (G-7); numbers are never cut
        assert all(len(p["caption"]) <= 500 for p in payload["posts"])
        assert max(len(p["caption"]) for p in payload["posts"]) == 500
        assert payload["posts"][0]["likes"] == 1000
        # ranks mark the top 5 only
        assert sorted(p["rank"] for p in payload["posts"] if p["rank"] is not None) == [1, 2, 3, 4, 5]
        assert ai.timeouts[0] <= 75.0


def test_payload_matches_the_shared_contract(api_client: TestClient, db_session: Session, fixed_now):
    """services/contracts: ai-engine's test accepts the example; this pins the same structure here."""
    example = json.loads(CONTRACT.read_text(encoding="utf-8"))
    with fake_instagram(), fake_creator_ai() as ai:
        s = Setup()
        connect(s.manager, s.ws["id"])
        s.editor.post(analysis_url(s.ws["id"]))
        assert _shape(ai.payloads[0]) == _shape(example)
