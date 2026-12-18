"""Spec 0023 (plan 0023 step 1): migration 0015 adds the content tables on top of 0014 with their rules.

Kinds and states are closed sets, a content item has one publication per channel, the daily AI usage stays
within 30, an approved item carries its frozen text, and downgrade removes the tables again. Same
scratch-database pattern as 0013/0014; foreign keys are switched off for the seed rows (replica role),
CHECK and UNIQUE constraints still hold.
"""

import os
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import IntegrityError

from tests.test_migration_0008 import NOW, _alembic

TABLES = {"brand_voices", "content_items", "content_publications", "content_ai_runs", "content_daily_usage"}
ITEM = (
    "INSERT INTO content_items (id, workspace_id, kind, media_ids, channels, status, approved_text, approved_at,"
    " created_by_email, created_at, updated_at) VALUES (:id, 'ws1', :kind, '[\"m1\"]', '[\"ig\"]', :status, :text,"
    " :approved_at, 'a@b.co', :t, :t)"
)
PUB = (
    "INSERT INTO content_publications (id, content_item_id, channel, state, window_started_at, target_id, linked_at,"
    " updated_at) VALUES (:id, :item, :ch, :state, :t, '178', :t, :t)"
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
        command.upgrade(_alembic(), "0014_meta_pages")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def _run(engine: Engine, sql: str, **params: object) -> None:
    with engine.begin() as c:
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(text(sql), {"t": NOW, **params})


def _item(engine: Engine, item_id: str, kind: str = "post", status: str = "draft", approved: bool = False) -> None:
    _run(engine, ITEM, id=item_id, kind=kind, status=status, text="metin" if approved else None,
         approved_at=NOW if approved else None)


def test_upgrade_adds_tables_and_downgrade_removes_them(scratch: Engine):
    command.upgrade(_alembic(), "0015_content")
    assert TABLES <= set(inspect(scratch).get_table_names())
    command.downgrade(_alembic(), "0014_meta_pages")
    assert not (TABLES & set(inspect(scratch).get_table_names()))
    assert "instagram_connections" in inspect(scratch).get_table_names()  # 0014 untouched


def test_rules_held_by_the_database(scratch: Engine):
    command.upgrade(_alembic(), "0015_content")
    _item(scratch, "c1")
    _item(scratch, "c2", kind="carousel", status="approved", approved=True)
    for bad in (
        lambda: _item(scratch, "x1", kind="video"),  # a kind outside the four
        lambda: _item(scratch, "x2", status="shared"),  # a status outside draft/approved
        lambda: _item(scratch, "x3", status="approved"),  # approved without its frozen text
    ):
        with pytest.raises(IntegrityError):
            bad()
    _run(scratch, PUB, id="p1", item="c2", ch="ig", state="publishing")
    _run(scratch, PUB, id="p2", item="c2", ch="fb", state="failed")
    with pytest.raises(IntegrityError):
        _run(scratch, PUB, id="p3", item="c2", ch="ig", state="failed")  # one publication per channel
    with pytest.raises(IntegrityError):
        _run(scratch, PUB, id="p4", item="c1", ch="tw", state="failed")  # only ig/fb
    with pytest.raises(IntegrityError):
        _run(scratch, PUB, id="p5", item="c1", ch="ig", state="sent")  # a state outside the five
    _run(scratch, "INSERT INTO content_daily_usage (workspace_id, day, used) VALUES ('ws1', '2026-12-19', 30)")
    with pytest.raises(IntegrityError):
        _run(scratch, "UPDATE content_daily_usage SET used = 31")  # at most 30 a day (R-6)
    with pytest.raises(IntegrityError):
        _run(scratch, "INSERT INTO brand_voices (workspace_id, examples, updated_at) VALUES ('ws2', '[\"a\",\"b\",\"c\",\"d\"]', :t)")
