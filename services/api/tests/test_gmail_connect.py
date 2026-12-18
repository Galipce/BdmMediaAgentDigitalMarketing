"""Spec 0014 AC-1, AC-2: connecting, replacing and removing the company's Gmail account;
sensitive areas: external-accounts, user-authentication. Spec 0016 AC-6 supersedes 0014/AC-1's
"sending only": the connection also asks for header reading (ADR 0006)."""

import base64
import hashlib
import os
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import GmailConnection, OAuthState, User
from tests.gmail_flow import ADDRESS, REFRESH_TOKEN, connect, fake_gmail, gmail_url, state_of
from tests.org_flow import code, new_client
from tests.outreach_flow import Setup


def test_manager_connects_send_and_metadata_scope(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect")
        assert start.status_code == 200, start.text
        query = parse_qs(urlparse(start.json()["authorizationUrl"]).query)
        scopes = query["scope"][0].split()
        # sending and reading, plus the account's own address (0014 plan R-2). Spec 0017 supersedes
        # 0016/AC-6: reading is gmail.readonly (ADR 0007, a reply draft reads the reply's text); never a
        # scope that changes or deletes mail. The fake builds the real URL (plan 0016 R-3).
        assert set(scopes) == {
            "openid",
            "email",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.readonly",
        }
        assert not any(x.endswith(("gmail.modify", "mail.google.com/", "gmail.compose", "gmail.insert")) for x in scopes)
        assert query["code_challenge_method"] == ["S256"]
        back = new_client().get(
            "/api/oauth/google/callback", params={"state": state_of(start.json()["authorizationUrl"]), "code": "k"}
        )
        assert back.status_code == 200
        assert f"/?gmail=connected&amp;workspace={s.ws['id']}" in back.text
        assert back.headers["cache-control"] == "no-store"
        assert back.headers["referrer-policy"] == "no-referrer"
        # PKCE: the verifier Google receives matches the challenge sent at the start
        verifier = g.exchanged[0][1]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        assert challenge == query["code_challenge"][0]
        conn = s.editor.get(gmail_url(s.ws["id"])).json()["connection"]
        assert conn["status"] == "linked"
        assert conn["address"] == ADDRESS
        assert conn["senderName"] == "thedidivibe"
        assert conn["linkedBy"] == "ayse@ornek.com"
        assert conn["linkedAt"] == fixed_now.isoformat()
        assert conn["linkedByActive"] is True
        assert conn["readGranted"] is True
        assert conn["textReadGranted"] is True  # spec 0017 R-12
        # the owner connects too (the owner is a manager in every company)
        assert "gmail=connected" in connect(s.owner, s.ws["id"]).text


def test_reconnect_replaces(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        g.address, g.refresh_token = "yeni@gmail.com", "1//rt-yeni-hesap-0014-zzzzzzzzzzzz"
        assert "gmail=connected" in connect(s.owner, s.ws["id"]).text
        conn = s.owner.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["address"], conn["linkedBy"]) == ("yeni@gmail.com", "sahip@ornek.com")
        assert db_session.query(GmailConnection).count() == 1
        assert g.revoked == [REFRESH_TOKEN]  # the replaced account's permission is withdrawn


def test_denied_saves_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        back = new_client().get(
            "/api/oauth/google/callback", params={"state": state_of(start), "error": "access_denied"}
        )
        assert "gmail=denied" in back.text
        assert g.exchanged == []
        assert s.manager.get(gmail_url(s.ws["id"])).json()["connection"]["status"] == "not_linked"
        # Google refuses the code (or a scope was left unticked): failed, nothing saved
        g.exchange_error = "GMAIL_REJECTED"
        assert "gmail=failed" in connect(s.manager, s.ws["id"]).text
        assert db_session.query(GmailConnection).count() == 0


def test_state_single_use_and_expires(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        state = state_of(start)
        assert "gmail=connected" in new_client().get("/api/oauth/google/callback", params={"state": state, "code": "k"}).text
        again = new_client().get("/api/oauth/google/callback", params={"state": state, "code": "k"})
        assert "gmail=failed" in again.text
        assert len(g.exchanged) == 1
        assert "gmail=failed" in new_client().get("/api/oauth/google/callback", params={"state": "uydurma", "code": "k"}).text
        assert "gmail=failed" in new_client().get("/api/oauth/google/callback").text
        # an expired consent (over 10 minutes)
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        row = db_session.query(OAuthState).one()
        row.expires_at = fixed_now - timedelta(seconds=1)
        db_session.commit()
        assert "gmail=failed" in new_client().get("/api/oauth/google/callback", params={"state": state_of(start), "code": "k"}).text
        assert len(g.exchanged) == 1
        assert db_session.query(OAuthState).count() == 0


def test_instagram_state_is_not_taken_on_google_return(api_client: TestClient, db_session: Session, fixed_now):
    """Spec 0018 / ADR 0009: a state belongs to one provider; the Google return neither uses nor
    deletes an Instagram one, and a Gmail state still works next to it."""
    with fake_gmail() as g:
        s = Setup()
        raw = "instagram-durumu-0018"
        db_session.add(
            OAuthState(
                state_hash=hashlib.sha256(raw.encode()).hexdigest(),
                workspace_id=s.ws["id"],
                user_id=db_session.query(User).filter(User.email == "ayse@ornek.com").one().id,
                code_verifier=None,
                expires_at=fixed_now + timedelta(minutes=10),
                provider="instagram",
            )
        )
        db_session.commit()
        assert "gmail=failed" in new_client().get("/api/oauth/google/callback", params={"state": raw, "code": "k"}).text
        assert g.exchanged == []
        assert db_session.query(OAuthState).filter(OAuthState.provider == "instagram").count() == 1
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        assert db_session.query(OAuthState).filter(OAuthState.provider == "gmail").count() == 1
        assert "gmail=connected" in new_client().get(
            "/api/oauth/google/callback", params={"state": state_of(start), "code": "k"}
        ).text


def test_role_checked_again_on_return(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        from tests.gmail_flow import user_id

        demoted = s.owner.put(f"/api/workspaces/{s.ws['id']}/members/{user_id('ayse@ornek.com')}", json={"role": "editor"})
        assert demoted.status_code == 200, demoted.text
        back = new_client().get("/api/oauth/google/callback", params={"state": state_of(start), "code": "k"})
        assert "gmail=failed" in back.text
        assert g.exchanged == []
        assert db_session.query(GmailConnection).count() == 0


def test_remove_deletes_token_then_send_not_linked(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        resp = s.manager.delete(gmail_url(s.ws["id"]))
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "connection": {
                "status": "not_linked", "address": None, "senderName": "thedidivibe",
                "linkedBy": None, "linkedAt": None, "linkedByActive": False,
                "readGranted": False, "textReadGranted": False, "repliesCheckedAt": None,  # 0016, 0017: the shape grew; exact still
            },
            "revokeFailed": False,
        }
        assert db_session.query(GmailConnection).count() == 0
        assert g.revoked == [REFRESH_TOKEN]
        # removing again is harmless
        assert s.manager.delete(gmail_url(s.ws["id"])).json()["revokeFailed"] is False


def test_revoke_failure_still_deletes(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        g.revoke_ok = False
        resp = s.owner.delete(gmail_url(s.ws["id"]))
        assert resp.json()["revokeFailed"] is True
        assert resp.json()["connection"]["status"] == "not_linked"
        assert db_session.query(GmailConnection).count() == 0


def test_unavailable_without_configuration(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail():
        s = Setup()
        saved = os.environ.pop("EXTERNAL_TOKEN_KEY")
        try:
            resp = s.manager.post(f"{gmail_url(s.ws['id'])}/connect")
            assert resp.status_code == 503 and code(resp) == "GMAIL_UNAVAILABLE"
            os.environ["EXTERNAL_TOKEN_KEY"] = base64.b64encode(b"kisa").decode()  # not 32 bytes
            assert code(s.manager.post(f"{gmail_url(s.ws['id'])}/connect")) == "GMAIL_UNAVAILABLE"
        finally:
            os.environ["EXTERNAL_TOKEN_KEY"] = saved


def test_redirect_must_be_https_or_localhost(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 I-3."""
    from app.config import get_google_oauth

    with fake_gmail():
        saved = os.environ["GOOGLE_REDIRECT_URI"]
        try:
            for bad in ("http://localhost.evil.com/cb", "http://example.com/cb", "ftp://localhost/cb", "https:///cb", ""):
                os.environ["GOOGLE_REDIRECT_URI"] = bad
                assert get_google_oauth() is None, bad
            for good in ("http://localhost:3000/api/oauth/google/callback", "https://panel.ornek.com/api/oauth/google/callback"):
                os.environ["GOOGLE_REDIRECT_URI"] = good
                assert get_google_oauth() is not None, good
        finally:
            os.environ["GOOGLE_REDIRECT_URI"] = saved


def test_read_not_granted_still_links(api_client: TestClient, db_session: Session, fixed_now):
    """Spec 0016 G-5, AC-6: header reading unticked on Google's screen — the connection is made, sending
    works, the reply side says so."""
    with fake_gmail() as g:
        g.read_granted = False
        s = Setup()
        assert "gmail=connected" in connect(s.manager, s.ws["id"]).text
        conn = s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]
        assert conn["status"] == "linked"
        assert conn["readGranted"] is False
        assert conn["repliesCheckedAt"] is None
        row = db_session.get(GmailConnection, s.ws["id"])
        assert row is not None and row.read_granted is False
