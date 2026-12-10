"""Spec 0015 CB-8 (sensitive area: contact-data) and PB-3, PB-4: a contact's name and address reach no
log line, no rejection, no other company and no AI request."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.contacts_flow import EMAIL, Setup, add, brand_url, contacts, contacts_url, find
from tests.org_flow import active_member, code, create_workspace
from tests.outreach_flow import fake_ai

SECRET_NAME = "Gizli Kişi Adı-4471"
SECRET_ADDRESS = "ozel.kisi.4471@lavanta-ornek.com"


def test_contact_values_never_logged_or_echoed(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    s = Setup()
    assert add(s.editor, s, SECRET_ADDRESS, SECRET_NAME).status_code == 201
    secret = find(s, SECRET_ADDRESS)
    rejections = [
        add(s.editor, s, SECRET_ADDRESS.upper(), SECRET_NAME),  # taken
        add(s.editor, s, "ozel.kisi.4471@lavanta", SECRET_NAME),  # invalid
        add(s.editor, s, SECRET_ADDRESS, SECRET_NAME + "x" * 60),  # name too long
        s.editor.patch(f"{contacts_url(s)}/{secret['id']}", json={"email": EMAIL, "name": SECRET_NAME}),  # taken
        s.viewer.post(contacts_url(s), json={"email": SECRET_ADDRESS, "name": SECRET_NAME}),  # role
        s.editor.post(contacts_url(s), json={"email": SECRET_ADDRESS, "unknown": SECRET_NAME}),
    ]
    for i in range(3):
        add(s.editor, s, f"k{i}@ornek.com")
    rejections.append(add(s.editor, s, "ozel.kisi.4471.b@lavanta-ornek.com", SECRET_NAME))  # limit
    for resp in rejections:
        assert resp.status_code >= 400, resp.text
        for value in (SECRET_ADDRESS, "ozel.kisi.4471", SECRET_NAME, "Gizli Kişi"):
            assert value not in resp.text, (value, resp.text)
    # the brand list carries no contact at all
    listed = s.owner.get(f"/api/workspaces/{s.ws['id']}/brands").text
    assert "ozel.kisi" not in listed and EMAIL not in listed and SECRET_NAME not in listed
    for value in ("ozel.kisi.4471", SECRET_NAME, EMAIL):
        assert value not in caplog.text, value


def test_other_workspace_cannot_read(api_client: TestClient, db_session: Session, fixed_now):
    """PB-3: a member of another company only, and a local business path, never see this brand's contacts."""
    s = Setup()
    add(s.editor, s, SECRET_ADDRESS, SECRET_NAME)
    other = create_workspace(s.owner, "Başka Şirket")
    stranger, _ = active_member(s.owner, "yabanci@ornek.com", [(other["id"], "manager")])
    for resp in (
        stranger.get(brand_url(s)),
        stranger.post(contacts_url(s), json={"email": "x@y.co"}),
        stranger.get(f"/api/workspaces/{other['id']}/brands/{s.brand_id}"),
    ):
        assert resp.status_code == 404, resp.text
        assert code(resp) in ("BRAND_NOT_FOUND", "WORKSPACE_NOT_FOUND")
        assert "ozel.kisi" not in resp.text and SECRET_NAME not in resp.text
    assert len(contacts(s)) == 2


def test_ai_request_has_no_contacts(api_client: TestClient, db_session: Session, fixed_now):
    """PB-4 (0013 R-3): the draft request to the AI carries no contact name or address."""
    s = Setup()
    add(s.editor, s, SECRET_ADDRESS, SECRET_NAME)
    with fake_ai() as ai:
        assert s.generate().status_code == 201
        assert s.generate(channel="dm").status_code == 201
    assert len(ai.payloads) == 2
    for payload in ai.payloads:
        flat = repr(payload)
        for value in (SECRET_ADDRESS, "ozel.kisi", SECRET_NAME, EMAIL, "gizli.kisi"):
            assert value not in flat, value
        assert "contacts" not in payload and "email" not in payload
