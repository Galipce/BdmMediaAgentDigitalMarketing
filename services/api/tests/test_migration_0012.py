"""Spec 0020 (plan 0020 step 2): migration 0012 adds the discovery tables, bounds the daily count, keeps
a result per category of a company, lets it go with the company, and its downgrade removes only what
0012 added. Same scratch-database pattern as test_migration_0011."""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError

from tests.test_migration_0008 import NOW, _alembic

TABLES_0012 = {"discovery_results", "discovery_runs", "discovery_daily_usage"}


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
        command.upgrade(_alembic(), "0011_brand_proposals")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _tables(c) -> set[str]:
    return {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}


def _result(c, key: str = "spor giyim") -> None:
    c.execute(
        text(
            "INSERT INTO discovery_results (workspace_id, category_key, category, ig_user_id, brands,"
            " generated_by_email, generated_at) VALUES ('ws', :k, 'Spor giyim', '1', '[]', 'a@ornek.com', :t)"
        ),
        {"k": key, "t": NOW},
    )


def test_tables_and_one_result_per_category(scratch: Engine):
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        assert TABLES_0012 <= _tables(c)
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        _result(c)
        _result(c, "kahve")
    with pytest.raises(IntegrityError), scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        _result(c)


def test_daily_usage_bounded_at_10(scratch: Engine):
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("INSERT INTO discovery_daily_usage (workspace_id, day, used) VALUES ('ws', '2026-12-17', 10)"))
    with pytest.raises(IntegrityError), scratch.begin() as c:
        c.execute(text("UPDATE discovery_daily_usage SET used = 11"))


def test_results_go_with_the_company(scratch: Engine):
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO workspaces (id, name, name_key, kind, created_at, updated_at)"
                " VALUES ('ws', 'thedidivibe', 'thedidivibe', 'creator', :t, :t)"
            ),
            {"t": NOW},
        )
        _result(c)
    with scratch.begin() as c:
        c.execute(text("DELETE FROM workspaces WHERE id = 'ws'"))
    with scratch.connect() as c:
        assert c.execute(text("SELECT count(*) FROM discovery_results")).scalar_one() == 0


def test_downgrade_removes_only_0012(scratch: Engine):
    command.upgrade(_alembic(), "head")
    command.downgrade(_alembic(), "0011_brand_proposals")
    with scratch.connect() as c:
        tables = _tables(c)
    assert not TABLES_0012 & tables
    assert {"brand_proposals", "brand_proposal_runs", "proposal_daily_usage"} <= tables
