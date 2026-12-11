"""Spec 0016 (plan 0016 step 3): migration 0009 carries today's data over untouched.

A 0015 connection may not read (R-7, AC-6); a 0015 sent draft has no Gmail thread, so it is not
tracked (C-5, AC-4). Same scratch-database pattern as test_migration_0008.
"""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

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
        command.upgrade(_alembic(), "0008_brand_contacts")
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
                " linked_by_email, linked_at) VALUES ('ws', 'ornek@gmail.com', '\\x00', 'k1', 'linked', 'a@b.co', :t)"
            ),
            {"t": NOW},
        )
        c.execute(
            text(
                "INSERT INTO outreach_drafts (id, brand_id, workspace_id, channel, language, instruction, subject,"
                " body, status, version, created_by_email, created_at, updated_at, approved_by_email, approved_at,"
                " send_state, sent_at, sent_by_email, recipients_to, recipients_cc, sent_manually)"
                " VALUES ('d-sent', 'b', 'ws', 'email', 'tr', '', 'K', 'M', 'approved', 1, 'a@b.co', :t, :t,"
                " 'a@b.co', :t, 'sent', :t, 'a@b.co', '[\"pr@lavanta-ornek.com\"]', '[]', false)"
            ),
            {"t": NOW},
        )


def test_existing_rows_not_tracked_and_cannot_read(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        conn = c.execute(text("SELECT read_granted FROM gmail_connections")).one()
        draft = c.execute(
            text(
                "SELECT gmail_thread_id, sent_from_address, reply_count, reply_last_from, reply_last_at,"
                " reply_auto, reply_bounced, replies_checked_at, recipients_to FROM outreach_drafts"
            )
        ).one()
        checks = c.execute(text("SELECT count(*) FROM reply_checks")).scalar_one()
    assert conn[0] is False
    assert tuple(draft[:8]) == (None, None, 0, None, None, False, False, None)
    assert draft[8] == ["pr@lavanta-ornek.com"]  # the 0015 record is kept as it is
    assert checks == 0


def test_downgrade_removes_only_0009(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    command.downgrade(_alembic(), "0008_brand_contacts")
    with scratch.connect() as c:
        draft_cols = {
            r[0]
            for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'outreach_drafts'"))
        }
        conn_cols = {
            r[0]
            for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'gmail_connections'"))
        }
        tables = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}
        kept = c.execute(text("SELECT id, recipients_to FROM outreach_drafts")).one()
        constraints = {r[0] for r in c.execute(text("SELECT conname FROM pg_constraint"))}
    # review round 1 L-4: every column 0009 added is gone, and its check constraint
    assert not draft_cols & {
        "gmail_thread_id", "sent_from_address", "reply_count", "reply_last_from", "reply_last_at",
        "reply_auto", "reply_bounced", "replies_checked_at",
    }
    assert "ck_outreach_drafts_reply_count" not in constraints
    assert "read_granted" not in conn_cols
    assert "reply_checks" not in tables
    assert tuple(kept) == ("d-sent", ["pr@lavanta-ornek.com"])
