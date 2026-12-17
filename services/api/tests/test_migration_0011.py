"""Spec 0019 (plan 0019 step 2): migration 0011 keeps existing brands and drafts readable (the new
fields start empty, no draft is based on a proposal), bounds the daily count, and its downgrade removes
only what 0011 added. Same scratch-database pattern as test_migration_0010."""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import DataError, IntegrityError

from tests.test_migration_0008 import NOW, _alembic

TABLES_0011 = {"brand_proposals", "brand_proposal_runs", "proposal_daily_usage"}
BRAND_FIELDS = {"product", "audience", "tone"}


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
        command.upgrade(_alembic(), "0010_instagram")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _seed(engine: Engine) -> None:
    """One brand and one draft as they were before 0011 (foreign keys off: only these rows matter)."""
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO brands (id, workspace_id, name, name_key, instagram, website, category, note, stage,"
                " created_at, updated_at) VALUES ('b1', 'ws', 'Lumen', 'lumen', '', '', '', 'not', 'candidate', :t, :t)"
            ),
            {"t": NOW},
        )
        c.execute(
            text(
                "INSERT INTO outreach_drafts (id, brand_id, workspace_id, channel, language, instruction, subject,"
                " body, status, version, created_by_email, created_at, updated_at, recipients_to, recipients_cc,"
                " sent_manually, reply_count, reply_auto, reply_bounced) VALUES ('d1', 'b1', 'ws', 'email', 'tr', '',"
                " 'K', 'M', 'draft', 1, 'a@ornek.com', :t, :t, '[]', '[]', false, 0, false, false)"
            ),
            {"t": NOW},
        )


def _columns(c, table: str) -> set[str]:
    return {
        r[0]
        for r in c.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"), {"t": table}
        )
    }


def _tables(c) -> set[str]:
    return {r[0] for r in c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))}


def test_existing_rows_read_with_empty_fields_and_no_proposal(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        brand = c.execute(text("SELECT name, note, product, audience, tone FROM brands")).one()
        draft = c.execute(text("SELECT body, proposal_generated_at FROM outreach_drafts")).one()
        tables = _tables(c)
    assert tuple(brand) == ("Lumen", "not", "", "", "")
    assert tuple(draft) == ("M", None)
    assert TABLES_0011 <= tables


def test_brand_fields_hold_300_characters_and_not_301(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("UPDATE brands SET product = :v"), {"v": "ü" * 300})
    with pytest.raises(DataError), scratch.begin() as c:
        c.execute(text("UPDATE brands SET tone = :v"), {"v": "ü" * 301})


def test_daily_usage_bounded_at_10(scratch: Engine):
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text("INSERT INTO proposal_daily_usage (workspace_id, day, used) VALUES ('ws', '2026-12-16', 10)"))
    with pytest.raises(IntegrityError), scratch.begin() as c:
        c.execute(text("UPDATE proposal_daily_usage SET used = 11"))


def test_proposal_goes_with_its_brand(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO brand_proposals (brand_id, workspace_id, ig_user_id, analysis_generated_at, body,"
                " generated_by_email, generated_at) VALUES ('b1', 'ws', '1', :t, '{}', 'a@ornek.com', :t)"
            ),
            {"t": NOW},
        )
    with scratch.begin() as c:
        c.execute(text("DELETE FROM brands WHERE id = 'b1'"))
    with scratch.connect() as c:
        assert c.execute(text("SELECT count(*) FROM brand_proposals")).scalar_one() == 0


def test_downgrade_removes_only_0011(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    command.downgrade(_alembic(), "0010_instagram")
    with scratch.connect() as c:
        tables = _tables(c)
        brand_cols = _columns(c, "brands")
        draft_cols = _columns(c, "outreach_drafts")
        brand = c.execute(text("SELECT name, note FROM brands")).one()
        draft = c.execute(text("SELECT body FROM outreach_drafts")).one()
    assert not TABLES_0011 & tables
    assert not BRAND_FIELDS & brand_cols
    assert "proposal_generated_at" not in draft_cols
    assert tuple(brand) == ("Lumen", "not")
    assert tuple(draft) == ("M",)
