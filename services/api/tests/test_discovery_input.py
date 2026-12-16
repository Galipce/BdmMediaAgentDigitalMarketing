"""Spec 0020 (plan step 4): what the model sees — only R-5's fields (AC-2, ADR 0012 madde 2)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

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
