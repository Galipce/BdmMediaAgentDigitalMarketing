"""Spec 0022 (plan 0022 step 2): migration 0014 carries today's Instagram connection over untouched.

An existing creator connection keeps its account and gets no page (R-9, AC-3); the database holds the new
rules (account or page, at least one; an account or a page in one company only, R-3a); downgrade deletes
the page-only rows the old schema cannot hold (plan 0022 A-4). Same scratch-database pattern as 0013.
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

ROW = (
    "INSERT INTO instagram_connections (workspace_id, ig_user_id, username, page_id, page_name, token_enc,"
    " key_id, status, linked_by_email, linked_at) VALUES (:ws, :ig, :user, :page, :name, '\\x00', 'k1',"
    " 'linked', 'a@b.co', :t)"
)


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
        command.upgrade(_alembic(), "0013_media_and_reply_drafts")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _insert(engine: Engine, ws: str, ig: str | None, user: str | None, page: str | None, name: str | None) -> None:
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text(ROW), {"ws": ws, "ig": ig, "user": user, "page": page, "name": name, "t": NOW})


def _seed_old(engine: Engine) -> None:
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text(
                "INSERT INTO instagram_connections (workspace_id, ig_user_id, username, token_enc, key_id, status,"
                " linked_by_email, linked_at) VALUES ('ws1', '178', 'thedidivibe', '\\x01', 'k1', 'linked',"
                " 'a@b.co', :t)"
            ),
            {"t": NOW},
        )


def test_existing_row_kept(scratch: Engine):
    _seed_old(scratch)
    command.upgrade(_alembic(), "head")
    with scratch.connect() as c:
        row = c.execute(
            text("SELECT workspace_id, ig_user_id, username, page_id, page_name, token_enc, status FROM instagram_connections")
        ).one()
    assert (*row[:5], bytes(row[5]), row[6]) == ("ws1", "178", "thedidivibe", None, None, b"\x01", "linked")


def test_account_or_page_and_one_company_in_the_database(scratch: Engine):
    command.upgrade(_alembic(), "head")
    _insert(scratch, "ws1", "178", "thedidivibe", None, None)  # account only
    _insert(scratch, "ws2", None, None, "p1", "Badem Kahvaltı")  # page only
    _insert(scratch, "ws3", "179", "bademkahvaltievi", "p2", "Badem Kahvaltı Evi")  # both
    for bad in (
        ("ws4", None, None, None, None),  # neither
        ("ws5", "178", "baska", None, None),  # the account is in ws1 (R-3a)
        ("ws6", None, None, "p1", "Aynı sayfa"),  # the page is in ws2 (R-3a)
        ("ws7", "180", None, None, None),  # an account without its username
    ):
        with pytest.raises(IntegrityError):
            _insert(scratch, *bad)
    with scratch.connect() as c:
        assert c.execute(text("SELECT count(*) FROM instagram_connections")).scalar_one() == 3


def test_downgrade_drops_page_only_rows(scratch: Engine):
    command.upgrade(_alembic(), "head")
    _insert(scratch, "ws1", "178", "thedidivibe", "p9", "Sayfa")
    _insert(scratch, "ws2", None, None, "p1", "Badem Kahvaltı")
    command.downgrade(_alembic(), "0013_media_and_reply_drafts")
    with scratch.connect() as c:
        rows = c.execute(text("SELECT workspace_id, ig_user_id, username FROM instagram_connections")).all()
        cols = {
            r[0]
            for r in c.execute(
                text("SELECT column_name FROM information_schema.columns WHERE table_name = 'instagram_connections'")
            )
        }
    assert [tuple(r) for r in rows] == [("ws1", "178", "thedidivibe")]
    assert not cols & {"page_id", "page_name"}
