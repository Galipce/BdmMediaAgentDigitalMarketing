"""Spec 0019 (plan step 5): what the model sees — only R-9's fields (AC-7)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.instagram_flow import ACCOUNT_ID, APP_SECRET, LONG_TOKEN, SECRET_CAPTION
from tests.outreach_flow import EMAIL, NOTE
from tests.proposal_flow import AUDIENCE, PRODUCT, TONE, shape, world

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "creator-proposal-request.json"


def test_payload_carries_only_r9(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        # the brand also has a second contact; none of it may reach the model
        w.s.manager.post(
            f"/api/workspaces/{w.ws_id}/brands/{w.s.brand_id}/contacts",
            json={"email": "ikinci.kisi@lavanta-ornek.com", "name": "Ece — PR"},
        )
        assert w.prepare().status_code == 200
        payload = w.ai.payloads[0]
        assert set(payload) == {"language", "brand", "company", "analysis"}
        assert payload["language"] == "tr"
        assert payload["brand"] == {
            "name": "Lavanta Kozmetik",
            "category": "Kozmetik",
            "instagram": "lavantakozmetik",
            "website": "https://lavanta-ornek.com",
            "product": PRODUCT,
            "audience": AUDIENCE,
            "tone": TONE,
        }
        assert payload["company"] == {"name": "thedidivibe", "description": "Günlük yaşam ve bakım rutinleri üzerine kısa videolar."}
        analysis = payload["analysis"]
        assert set(analysis) == {"period", "stats", "fewPosts", "text", "audience", "topPosts"}
        assert set(analysis["stats"]) == {"followers", "postsAnalyzed", "reach30d", "avgEngagement", "formats"}
        assert set(analysis["text"]) == {"niche", "topics", "tone", "audience", "categories"}
        assert all(set(p) == {"rank", "type", "engagement", "why"} for p in analysis["topPosts"])
        assert analysis["stats"]["followers"] == 18400
        dumped = json.dumps(payload, ensure_ascii=False)
        for secret in (
            NOTE,
            "GIZLI-NOT",
            EMAIL,
            "ikinci.kisi",
            "Ece — PR",
            "instagram.com/p/",
            "permalink",
            "postedAt",
            ACCOUNT_ID,
            LONG_TOKEN,
            APP_SECRET,  # Revision 2: no renewed token any more; the app secret must not reach the model either
            SECRET_CAPTION,
            "menemen",
            "mert@ornek.com",
            "generatedBy",
        ):
            assert secret not in dumped, secret
        assert w.ai.timeouts[0] <= 58.0


def test_payload_matches_the_shared_contract(api_client: TestClient, db_session: Session, fixed_now):
    """services/contracts: ai-engine's test accepts the example; this pins the same structure here."""
    example = json.loads(CONTRACT.read_text(encoding="utf-8"))
    with world() as w:
        assert w.prepare().status_code == 200
        assert shape(w.ai.payloads[0]) == shape(example)
