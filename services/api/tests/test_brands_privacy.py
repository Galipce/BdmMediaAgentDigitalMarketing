"""Spec 0012 AC-11 (sensitive area: contact-data): a brand's e-mail and note never reach a log line or a
rejection."""

import logging

import pytest
from fastapi.testclient import TestClient

from tests.org_flow import create_workspace, owner_client

EMAIL = "gizli.kisi@lavanta-ornek.com"
NOTE = "GIZLI-NOT-7731 telefonu 0555"


def test_contact_values_never_logged_or_echoed(
    api_client: TestClient, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    created = owner.post(base, json={"name": "Lavanta", "email": EMAIL, "note": NOTE})
    assert created.status_code == 201
    brand_id = created.json()["brand"]["id"]

    rejections = [
        owner.post(base, json={"name": "Lavanta", "email": EMAIL, "note": NOTE}),  # taken
        owner.post(base, json={"name": "", "email": "gizli.kisi@lavanta", "note": NOTE + "x" * 2000}),
        owner.patch(f"{base}/{brand_id}", json={"email": "gizli.kisi@", "note": 5}),
        owner.post(f"{base}/{brand_id}/stage", json={"to": "agreed", "expectedStage": "contacted"}),
        owner.post(base, json={"name": "B", "email": EMAIL, "unknownField": NOTE}),
    ]
    for resp in rejections:
        assert resp.status_code >= 400, resp.text
        for secret in (EMAIL, "gizli.kisi", "GIZLI-NOT", "0555"):
            assert secret not in resp.text, (secret, resp.text)
    # the list never carries contact data at all
    listed = owner.get(base).text
    assert EMAIL not in listed and "GIZLI-NOT" not in listed
    for secret in (EMAIL, "gizli.kisi", "GIZLI-NOT"):
        assert secret not in caplog.text, secret


def test_nul_rejection_logs_and_echoes_nothing(api_client: TestClient, fixed_now, caplog: pytest.LogCaptureFixture):
    """Review round 1 M-2: a NUL in a contact field is a fixed 422, no traceback, no value anywhere."""
    caplog.set_level(logging.DEBUG)
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    resp = owner.post(f"/api/workspaces/{ws['id']}/brands", json={"name": "Lavanta", "email": EMAIL, "note": NOTE + "\x00"})
    assert resp.status_code == 422, resp.text
    assert "Traceback" not in caplog.text and "INTERNAL_ERROR" not in resp.text
    for secret in (EMAIL, "gizli.kisi", "GIZLI-NOT"):
        assert secret not in resp.text and secret not in caplog.text, secret
