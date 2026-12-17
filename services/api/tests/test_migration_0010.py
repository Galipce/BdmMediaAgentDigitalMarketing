"""Spec 0018 (plan 0018 step 2): migration 0010 keeps a pending Gmail consent working and its
downgrade removes only what 0010 added. Same scratch-database pattern as test_migration_0009."""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError

from tests.test_migration_0008 import NOW, _alembic

TABLES_0010 = {"instagram_connections", "creator_analyses", "creator_analysis_runs", "creator_analysis_daily_usage"}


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
        command.upgrade(_alembic(), "0009_gmail_replies")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _seed_gmail_state(engine: Engine) -> None:
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO oauth_states (state_hash, workspace_id, user_id, code_verifier, expires_at)"
                " VALUES ('h-gmail', 'ws', 'u', 'dogrulayici', :t)"
            ),
            {"t": NOW},
        )


def test_pending_gmail_state_becomes_gmail(scratch: Engine):
    _seed_gmail_state(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        row = c.execute(text("SELECT provider, code_verifier FROM oauth_states")).one()
        tables = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}
    assert tuple(row) == ("gmail", "dogrulayici")
    assert TABLES_0010 <= tables


def test_daily_usage_bounded(scratch: Engine):
    command.upgrade(_alembic(), "head")
    with pytest.raises(IntegrityError), scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text("INSERT INTO creator_analysis_daily_usage (workspace_id, day, used) VALUES ('ws', '2026-12-15', 4)")
        )


def test_downgrade_removes_only_0010(scratch: Engine):
    _seed_gmail_state(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO oauth_states (state_hash, workspace_id, user_id, code_verifier, expires_at, provider)"
                " VALUES ('h-ig', 'ws', 'u', NULL, :t, 'instagram')"
            ),
            {"t": NOW},
        )
    command.downgrade(_alembic(), "0009_gmail_replies")
    with scratch.connect() as c:
        tables = {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}
        cols = {
            r[0]
            for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'oauth_states'"))
        }
        kept = c.execute(text("SELECT state_hash, code_verifier FROM oauth_states")).all()
    assert not TABLES_0010 & tables
    assert "provider" not in cols
    assert [tuple(r) for r in kept] == [("h-gmail", "dogrulayici")]
