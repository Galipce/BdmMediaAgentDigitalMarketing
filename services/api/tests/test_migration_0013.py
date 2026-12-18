"""Spec 0017 (plan 0017 step 3): migration 0013 carries today's data over untouched.

Every existing connection reads headers only until it is reconnected (R-12, AC-11); no existing draft
is a reply draft; the media library starts empty. Same scratch-database pattern as 0008/0009.
"""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError

from tests.test_migration_0008 import NOW, _alembic


@pytest.fixture
def scratch(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    base = make_url(os.environ["DATABASE_URL"])
    name = f"bdm_mig_{uuid.uuid4().hex[:12]}"
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    url = base.set(database=name)
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    engine = create_engine(url)
    try:
        command.upgrade(_alembic(), "0012_brand_discovery")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _seed(engine: Engine) -> None:
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO gmail_connections (workspace_id, address, refresh_token_enc, key_id, status,"
                " linked_by_email, linked_at, read_granted)"
                " VALUES ('ws', 'ornek@gmail.com', '\\x00', 'k1', 'linked', 'a@b.co', :t, true)"
            ),
            {"t": NOW},
        )
        c.execute(
            text(
                "INSERT INTO outreach_drafts (id, brand_id, workspace_id, channel, language, instruction, subject,"
                " body, status, version, created_by_email, created_at, updated_at, recipients_to, recipients_cc,"
                " sent_manually) VALUES ('d1', 'b', 'ws', 'email', 'tr', '', 'K', 'M', 'draft', 1, 'a@b.co', :t,"
                " :t, '[]', '[]', false)"
            ),
            {"t": NOW},
        )


def test_existing_rows_kept_headers_only_no_reply_drafts(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        conn = c.execute(text("SELECT read_granted, text_read_granted FROM gmail_connections")).one()
        draft = c.execute(
            text("SELECT id, body, reply_of_draft_id, reply_to_message_id, reply_to_at FROM outreach_drafts")
        ).one()
        media = c.execute(text("SELECT count(*) FROM media_items")).scalar_one()
    assert tuple(conn) == (True, False)  # 0016 reply tracking goes on; no text until reconnected
    assert tuple(draft) == ("d1", "M", None, None, None)
    assert media == 0


def test_media_rules_in_the_database(scratch: Engine):
    command.upgrade(_alembic(), "head")
    row = (
        "INSERT INTO media_items (id, workspace_id, status, kind, mime, size_bytes, name, search_key,"
        " storage_key, uploaded_by_email, created_at) VALUES (:id, 'ws', :status, 'image', 'image/png', 1,"
        " 'a', 'a', :key, 'a@b.co', :t)"
    )
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text(row), {"id": "m1", "status": "ready", "key": "ws/k1", "t": NOW})
    for values in ({"id": "m2", "status": "ready", "key": "ws/k1"}, {"id": "m3", "status": "gone", "key": "ws/k3"}):
        with pytest.raises(IntegrityError), scratch.begin() as c:  # a key is never reused; status is closed
            c.execute(text("SET LOCAL session_replication_role = replica"))
            c.execute(text(row), {**values, "t": NOW})


def test_downgrade_removes_only_0013(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    command.downgrade(_alembic(), "0012_brand_discovery")
    with scratch.connect() as c:
        draft_cols = {
            r[0]
            for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'outreach_drafts'"))
        }
        conn = c.execute(text("SELECT read_granted FROM gmail_connections")).one()
        conn_cols = {
            r[0]
            for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'gmail_connections'"))
        }
        tables = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}
        kept = c.execute(text("SELECT id, body FROM outreach_drafts")).one()
    assert not draft_cols & {"reply_of_draft_id", "reply_to_message_id", "reply_to_at"}
    assert "text_read_granted" not in conn_cols
    assert conn[0] is True
    assert "media_items" not in tables
    assert tuple(kept) == ("d1", "M")
