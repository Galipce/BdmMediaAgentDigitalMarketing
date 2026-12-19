"""Spec 0023 / ADR 0015 madde 4, docs/security.md (review round 1 M-6): sharing to Instagram uses the
connection's system-user token and a 1-hour media link, and neither the token, the link nor the post's text
ends up in the logs, an answer or the database — on success, on Meta's refusal and on an unknown result."""

from typing import Any

import pytest
from sqlalchemy import text

import app.content_publish as engine
from app.db import get_session_factory
from tests.content_flow import Company, draft_body, fake_meta_publish, media
from tests.instagram_flow import LONG_TOKEN, connect, fake_instagram
from tests.media_flow import fake_store

TEXT = "Gizli-taslak-metni-0023: tavada cızırdayan menemen."
TAG = "#gizlietiket0023"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(engine, "sleep", lambda s: None)
    with fake_instagram() as ig, fake_meta_publish() as meta, fake_store() as store:
        ig.permissions = frozenset({"instagram_basic", "instagram_manage_insights", "business_management"})
        yield ig, meta, store


def _shared(c: Company) -> dict[str, Any]:
    assert "instagram=connected" in connect(c.manager, c.id).text
    resp = c.editor.post(c.url("content"), json=draft_body([media(c.id)], kind="post", channels=["ig"],
                                                            caption=TEXT, hashtags=[TAG]))
    assert resp.status_code == 201, resp.text
    item = resp.json()["item"]
    share = c.manager.post(c.url(f"content/{item['id']}/share"), json={"expectedVersion": item["version"]})
    assert share.status_code == 200, share.text
    return item


def _db_dump() -> str:
    with get_session_factory()() as db:
        rows = db.execute(text("SELECT * FROM content_publications")).fetchall()
    return " ".join(str(r) for r in rows)


@pytest.mark.parametrize("outcome", ["published", "refused", "unknown"])
def test_token_link_and_text_stay_out_of_logs_answers_and_rows(api_client, env, caplog, outcome):
    _ig, meta, _ = env
    if outcome == "refused":
        meta.publish_error = "META_REFUSED"
    if outcome == "unknown":
        meta.publish_error = "META_UNKNOWN"
    c = Company()
    with caplog.at_level("DEBUG"):
        item = _shared(c)
        answers = [
            c.viewer.get(c.url(f"content/{item['id']}")).text,
            c.viewer.get(c.url("content")).text,
            c.editor.post(c.url(f"content/{item['id']}/advance")).text,
        ]
    state = {"published": "published", "refused": "failed", "unknown": "unknown"}[outcome]
    assert f'"state":"{state}"' in answers[0].replace(" ", "")

    # The system-user token of the connection is what Instagram received (ADR 0015 madde 4) …
    assert meta.tokens and set(meta.tokens) == {LONG_TOKEN}
    # … with a link that lives one hour.
    assert len(meta.containers) == 1
    link = meta.containers[0]["image_url"]
    assert link.startswith("https://store.test/get/") and "exp=3600" in link

    for secret in (LONG_TOKEN, link, "store.test"):
        assert secret not in caplog.text
        assert all(secret not in a for a in answers)
        assert secret not in _db_dump()
    # The post's text is the company's own: shown back in its item, never logged.
    assert TEXT not in caplog.text and TAG not in caplog.text
    assert "content publish outcome=" in caplog.text
