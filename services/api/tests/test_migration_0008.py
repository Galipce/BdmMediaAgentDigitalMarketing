"""Spec 0015 CB-3: the data a company has today, carried over by migration 0008 (plan R-4).

Each test builds its own scratch database on the same PostgreSQL server, migrates it to 0007, writes
data in the 0014 shape, migrates to head and reads the result; the shared test database is never
touched. Alembic runs without its ini file, so the logging setup of the other tests stays as it is.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
NOW = "2026-12-01T10:00:00+00:00"


def _alembic() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    return cfg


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
        command.upgrade(_alembic(), "0007_gmail")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _seed(engine: Engine) -> None:
    """Two brands (one with an e-mail, one without) and a sent draft, as 0014 stored them. Foreign
    keys are not enforced while seeding: no company or user rows are needed for this check."""
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        brand = (
            "INSERT INTO brands (id, workspace_id, name, name_key, instagram, email, website, category, note,"
            " stage, created_at, updated_at) VALUES (:id, 'ws', :n, :n, '', :e, '', '', '', 'candidate', :t, :t)"
        )
        c.execute(text(brand), {"id": "b-mail", "n": "lavanta", "e": " PR@lavanta-ornek.com ", "t": NOW})
        c.execute(text(brand), {"id": "b-none", "n": "kuzey", "e": "", "t": NOW})
        draft = (
            "INSERT INTO outreach_drafts (id, brand_id, workspace_id, channel, language, instruction, subject,"
            " body, status, version, created_by_email, created_at, updated_at, approved_by_email, approved_at,"
            " send_state, sent_at, sent_by_email, sent_to, sent_manually)"
            " VALUES (:id, 'b-mail', 'ws', 'email', 'tr', '', 'K', 'M', 'approved', 1, 'a@b.co', :t, :t, 'a@b.co', :t,"
            " :st, :sent_at, :by, :to, false)"
        )
        sent = {"st": "sent", "sent_at": NOW, "by": "a@b.co", "to": "PR@lavanta-ornek.com"}
        c.execute(text(draft), {"id": "d-sent", "t": NOW, **sent})
        c.execute(text(draft), {"id": "d-open", "t": NOW, "st": None, "sent_at": None, "by": None, "to": None})


def test_email_becomes_unnamed_primary(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        rows = c.execute(
            text("SELECT brand_id, email, email_key, name, is_primary FROM brand_contacts ORDER BY brand_id")
        ).all()
        cols = {r[0] for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'brands'"))}
    assert [tuple(r) for r in rows] == [("b-mail", "PR@lavanta-ornek.com", "pr@lavanta-ornek.com", "", True)]
    assert "email" not in cols


def test_empty_email_no_contact(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        assert c.execute(text("SELECT count(*) FROM brand_contacts WHERE brand_id = 'b-none'")).scalar_one() == 0


def test_sent_to_becomes_to_list(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        rows = dict(
            (r[0], (r[1], r[2]))
            for r in c.execute(text("SELECT id, recipients_to, recipients_cc FROM outreach_drafts"))
        )
        cols = {r[0] for r in c.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'outreach_drafts'"))}
    assert rows == {"d-sent": (["PR@lavanta-ornek.com"], []), "d-open": ([], [])}
    assert "sent_to" not in cols


def test_downgrade_restores(scratch: Engine):
    _seed(scratch)
    command.upgrade(_alembic(), "head")
    command.downgrade(_alembic(), "0007_gmail")
    with scratch.connect() as c:
        brands = dict(c.execute(text("SELECT id, email FROM brands")).all())
        drafts = dict(c.execute(text("SELECT id, sent_to FROM outreach_drafts")).all())
        tables = {r[0] for r in c.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"))}
    assert brands == {"b-mail": "PR@lavanta-ornek.com", "b-none": ""}
    assert drafts == {"d-sent": "PR@lavanta-ornek.com", "d-open": None}
    assert "brand_contacts" not in tables
