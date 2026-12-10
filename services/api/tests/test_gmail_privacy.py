"""Spec 0014 AC-10 (no access information anywhere but encrypted at rest) and the company binding of
the encryption (AC-9); sensitive area: external-accounts."""

import base64
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import GmailConnection
from app.token_crypto import TokenCryptoError, decrypt_token, encrypt_token
from tests.gmail_flow import ACCESS_TOKEN, CLIENT_SECRET, REFRESH_TOKEN, TOKEN_KEY, connect, fake_gmail, gmail_url
from tests.org_flow import create_workspace
from tests.outreach_flow import Setup

SECRETS = (REFRESH_TOKEN, ACCESS_TOKEN, CLIENT_SECRET, TOKEN_KEY)


def test_token_encrypted_at_rest_and_aad_bound(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail():
        s = Setup()
        connect(s.manager, s.ws["id"])
        row = db_session.query(GmailConnection).one()
        blob = bytes(row.refresh_token_enc)
        assert REFRESH_TOKEN.encode() not in blob
        assert b"GIZLI" not in blob
        key = base64.b64decode(TOKEN_KEY)
        assert decrypt_token(key, "gmail", s.ws["id"], blob) == REFRESH_TOKEN
        other = create_workspace(s.owner, "Başka Creator")
        with pytest.raises(TokenCryptoError):
            decrypt_token(key, "gmail", other["id"], blob)  # another company cannot read it
        with pytest.raises(TokenCryptoError):
            decrypt_token(bytes(32), "gmail", s.ws["id"], blob)  # another key cannot read it
        # two encryptions of the same value differ (fresh nonce)
        assert encrypt_token(key, "gmail", s.ws["id"], "x") != encrypt_token(key, "gmail", s.ws["id"], "x")


def test_no_token_in_responses_or_logs(api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG)
    with fake_gmail() as g:
        s = Setup()
        bodies: list[str] = []
        start = s.manager.post(f"{gmail_url(s.ws['id'])}/connect")
        bodies.append(start.text)
        bodies.append(connect(s.manager, s.ws["id"]).text)
        for c in (s.owner, s.manager, s.editor, s.viewer):
            bodies.append(c.get(gmail_url(s.ws["id"])).text)
        g.exchange_error = "GMAIL_REJECTED"
        bodies.append(connect(s.manager, s.ws["id"]).text)
        g.revoke_ok = False
        bodies.append(s.manager.delete(gmail_url(s.ws["id"])).text)
        for text in bodies + [caplog.text]:
            for secret in SECRETS:
                assert secret not in text, secret
        # the answer's shape has no token field at all
        assert "token" not in s.manager.get(gmail_url(s.ws["id"])).text.lower()


def test_text_and_recipient_never_logged(api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture):
    from tests.gmail_flow import approved_email, send
    from tests.outreach_flow import EMAIL, fake_ai

    caplog.set_level(logging.DEBUG)
    subject, body = "GIZLI-KONU-0014 iş birliği", "GIZLI-GOVDE-0014 Merhaba"
    with fake_ai() as ai, fake_gmail() as g:
        ai.result = {"subject": subject, "body": body}
        s = Setup()
        connect(s.manager, s.ws["id"])
        bodies = []
        for failure in ("GMAIL_REJECTED", "GMAIL_SEND_UNKNOWN"):
            g.send_error = failure
            bodies.append(send(s.manager, s, approved_email(s)["id"]).text)
        g.send_error = None
        bodies.append(send(s.manager, s, approved_email(s)["id"]).text)
        g.token_error = "GMAIL_BROKEN"
        bodies.append(send(s.manager, s, approved_email(s)["id"]).text)
        for secret in (subject, body, EMAIL, "GIZLI", *SECRETS):
            assert secret not in caplog.text, secret
        for text in bodies:
            for secret in SECRETS:
                assert secret not in text, secret
        assert "outreach send outcome=ok" in caplog.text
        assert "outreach send outcome=GMAIL_SEND_UNKNOWN" in caplog.text
