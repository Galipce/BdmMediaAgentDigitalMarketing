"""Spec 0013 AC-3 (the model sees only R-3 fields) and AC-12 (no text in logs or rejections);
sensitive area: contact-data."""

import json
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.outreach_flow import EMAIL, NOTE, Setup, fake_ai


def test_model_input_has_only_allowed_fields(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        # another brand in the same workspace must never reach this brand's draft
        s.owner.post(f"/api/workspaces/{s.ws['id']}/brands", json={"name": "Rakip Marka", "email": "rakip@ornek.com", "note": "RAKIP-NOT"})
        s.draft(instruction="Yaz koleksiyonu için reels öner.")
        payload = ai.payloads[0]
        assert payload == {
            "channel": "email",
            "language": "tr",
            "brand": {
                "name": "Lavanta Kozmetik",
                "category": "Kozmetik",
                "instagram": "lavantakozmetik",
                "website": "https://lavanta-ornek.com",
            },
            "company": {"name": "thedidivibe", "description": "Günlük yaşam ve bakım rutinleri üzerine kısa videolar."},
            "instruction": "Yaz koleksiyonu için reels öner.",
        }
        sent = json.dumps(payload, ensure_ascii=False)
        for secret in (EMAIL, "GIZLI-NOT", "0555", "sahip@ornek.com", "mert@ornek.com", "ayse@ornek.com", "Rakip Marka", "rakip@ornek.com", "RAKIP-NOT"):
            assert secret not in sent, secret


def test_text_never_logged_or_echoed(api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    secret_text = "GIZLI-TASLAK-4412 Merhaba"
    secret_instruction = "GIZLI-TALIMAT-9981"
    with fake_ai() as ai:
        s = Setup()
        ai.result = {"subject": "GIZLI-KONU-5519", "body": secret_text}
        draft = s.draft(instruction=secret_instruction)
        path = f"{s.base}/{draft['id']}"
        rejections = [
            s.editor.patch(path, json={"body": secret_text + "x" * 5000}),
            s.editor.patch(path, json={"subject": "GIZLI-KONU-5519" + "k" * 150}),
            s.editor.post(s.base, json={"channel": "email", "instruction": secret_instruction + "a" * 500}),
            s.viewer.patch(path, json={"body": secret_text}),
            s.manager.post(f"{path}/approve", json={"expectedVersion": 7}),
        ]
        ai.error = "AI_BAD_OUTPUT"
        rejections.append(s.generate(instruction=secret_instruction))
        for resp in rejections:
            assert resp.status_code >= 400, resp.text
        # DRAFT_CHANGED returns the current draft to its own approver (that member may read it);
        # every other rejection carries no value
        for resp in rejections[:4] + rejections[5:]:
            for secret in (secret_text, secret_instruction, "GIZLI-KONU", EMAIL, NOTE):
                assert secret not in resp.text, (secret, resp.text)
        for secret in (secret_text, secret_instruction, "GIZLI-KONU", EMAIL, "GIZLI-NOT"):
            assert secret not in caplog.text, secret
