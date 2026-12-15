"""Spec 0018: the Instagram token and the account's data stay out of responses, logs and the database
(AC-3, AC-7). The analysis half is in step 6 of the plan."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import InstagramConnection
from tests.instagram_flow import APP_SECRET, LONG_TOKEN, connect, fake_instagram, ig_url
from tests.outreach_flow import Setup

SECRETS = (LONG_TOKEN, APP_SECRET)


def _all_text(db: Session) -> str:
    """Every text and binary value of the 0018 tables, as one string (bytes decoded leniently)."""
    out = []
    for table in ("instagram_connections", "creator_analyses", "oauth_states"):
        for row in db.execute(text(f"SELECT * FROM {table}")).all():  # fixed table names only
            for value in row:
                out.append(bytes(value).decode("latin-1") if isinstance(value, bytes | memoryview) else str(value))
    return "\n".join(out)


def test_token_encrypted_and_never_in_responses_or_logs(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram():
        s = Setup()
        back = connect(s.manager, s.ws["id"])
        responses = [back.text]
        for c in (s.owner, s.manager, s.editor, s.viewer):
            responses.append(c.get(ig_url(s.ws["id"])).text)
        row = db_session.query(InstagramConnection).one()
        assert row.key_id == "k1"
        assert LONG_TOKEN.encode() not in bytes(row.token_enc)
        stored = _all_text(db_session)
        responses.append(s.manager.delete(ig_url(s.ws["id"])).text)
        for secret in SECRETS:
            assert secret not in stored
            for body in responses:
                assert secret not in body
            assert secret not in caplog.text
        # only outcomes are logged
        assert "instagram connect outcome=ok" in caplog.text


def test_failed_connect_logs_no_meta_text(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram() as ig:
        s = Setup()
        ig.exchange_error = "INSTAGRAM_REJECTED"
        back = connect(s.manager, s.ws["id"], error_description="Gizli Meta aciklamasi")
        assert "instagram=failed" in back.text
        back = connect(s.manager, s.ws["id"], code="", error="access_denied", error_description="Gizli Meta aciklamasi")
        assert "instagram=denied" in back.text
        assert "Gizli Meta" not in caplog.text and "Gizli Meta" not in back.text
        for secret in SECRETS:
            assert secret not in caplog.text
