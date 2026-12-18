"""Spec 0022 (plan step 4): the follower counts are never stored (AC-6); the token stays out of logs,
error messages and the browser (AC-10)."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import InstagramConnection
from tests.instagram_flow import APP_SECRET, LONG_TOKEN, PAGE_ID, PAGE_PERMISSIONS, connect, fake_instagram, ig_url
from tests.outreach_flow import Setup

BOTH = frozenset({"instagram_basic", "instagram_manage_insights"}) | PAGE_PERMISSIONS
IG_FOLLOWERS, PAGE_FOLLOWERS = 918273, 564738  # numbers no other value in the database holds


def _database_text(db: Session) -> str:
    """Every row of every table in the schema, as JSON text (fixed table names from the catalog)."""
    tables = [r[0] for r in db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))]
    out = []
    for table in tables:
        out.extend(str(r[0]) for r in db.execute(text(f'SELECT row_to_json(t)::text FROM "{table}" t')))
    return "\n".join(out)


def test_counts_never_stored(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        ig.followers, ig.page_followers_value = IG_FOLLOWERS, PAGE_FOLLOWERS
        s = Setup()
        connect(s.manager, s.ws["id"])
        conn = s.manager.get(ig_url(s.ws["id"]) + "?counts=1").json()["connection"]
        assert conn["followers"] == {"instagram": IG_FOLLOWERS, "page": PAGE_FOLLOWERS}
        stored = _database_text(db_session)
        assert "instagram_connections" in "".join(  # the scan reached the connection table
            r[0] for r in db_session.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        )
        assert PAGE_ID in stored  # the page itself is stored, its count is not
        for number in (IG_FOLLOWERS, PAGE_FOLLOWERS):
            assert str(number) not in stored
            assert str(number) not in caplog.text


def test_token_not_in_logs_errors_or_responses(api_client: TestClient, db_session: Session, fixed_now, caplog):
    caplog.set_level(logging.DEBUG)
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        bodies = [connect(s.manager, s.ws["id"]).text]
        for c in (s.owner, s.manager, s.editor, s.viewer):
            bodies.append(c.get(ig_url(s.ws["id"]) + "?counts=1").text)
        for failure in (("INSTAGRAM_BUSY", None), ("INSTAGRAM_BROKEN", 190)):
            ig.counts_error = failure
            bodies.append(s.manager.get(ig_url(s.ws["id"]) + "?counts=1").text)
        ig.counts_error = None
        ig.permissions = BOTH | {"pages_manage_posts"}
        bodies.append(connect(s.manager, s.ws["id"]).text)  # an extra permission: accepted, logged by name (Revision 2)
        row = db_session.query(InstagramConnection).one()
        assert LONG_TOKEN.encode() not in bytes(row.token_enc)
        bodies.append(s.manager.delete(ig_url(s.ws["id"])).text)
        stored = _database_text(db_session)
        for secret in (LONG_TOKEN, APP_SECRET):
            assert secret not in stored and secret not in caplog.text
            for body in bodies:
                assert secret not in body
        assert "instagram connect outcome=ok extra_permissions=pages_manage_posts" in caplog.text
