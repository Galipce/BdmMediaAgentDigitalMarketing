"""Spec 0023 slice 2b (plan 0023 step 11, ADR 0015 madde 4): sharing to the Facebook page — each kind's calls,
the page token fetched per step and never stored or logged, a page failure never touching Instagram,
the publishing calls' unknown result (AC-7, AC-8, AC-11)."""

from typing import Any

import pytest

import app.content_publish as engine
from app.db import get_session_factory
from app.models import ContentPublication
from tests.content_flow import Company, draft_body, fake_meta_publish, media
from tests.instagram_flow import PAGE_ID, PAGE_PERMISSIONS, connect, fake_instagram
from tests.media_flow import fake_store

TEXT = "Sabahın en güzel sesi: tavada cızırdayan menemen."
PAGE_TOKEN = "PAGE-TOKEN-GIZLI-0023"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(engine, "sleep", lambda s: None)
    with fake_instagram() as ig, fake_meta_publish() as meta, fake_store() as store:
        ig.permissions = frozenset({"instagram_basic", "instagram_manage_insights"}) | PAGE_PERMISSIONS
        ig.page_id = PAGE_ID
        yield ig, meta, store


def _draft(c: Company, kind: str, ids: list[str], channels: list[str]) -> dict[str, Any]:
    body = draft_body(ids, kind=kind, channels=channels, caption=TEXT if kind != "story" else "",
                      hashtags=["#menemen"] if kind != "story" else [])
    resp = c.editor.post(c.url("content"), json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["item"]


def _share(c: Company, item: dict[str, Any]):
    return c.manager.post(c.url(f"content/{item['id']}/share"), json={"expectedVersion": item["version"]})


def _pubs(item_id: str) -> dict[str, ContentPublication]:
    with get_session_factory()() as db:
        rows = db.query(ContentPublication).filter_by(content_item_id=item_id).all()
        for r in rows:
            db.expunge(r)
        return {r.channel: r for r in rows}


def test_page_each_kind(api_client, env):
    """AC-7 (page): post, images-only carousel, reels (start → upload → status → finish) and both stories."""
    _ig, meta, _ = env
    c = Company()
    assert "instagram=connected" in connect(c.manager, c.id).text
    a, b, v = media(c.id), media(c.id), media(c.id, kind="video", seconds=20.0)
    cases = (("post", [a]), ("carousel", [a, b]), ("reels", [v]), ("story", [b]), ("story", [v]))
    for kind, ids in cases:
        meta.fb_calls.clear()
        item = _draft(c, kind, ids, ["fb"])
        assert _share(c, item).status_code == 200
        pub = _pubs(item["id"])["fb"]
        assert (pub.state, pub.permalink, pub.target_id) == ("published", meta.fb_link, PAGE_ID), kind
        names = [n for n, _ in meta.fb_calls]
        if kind == "post":
            assert names == ["photo"] and meta.fb_calls[0][1]["published"] is True
            assert meta.fb_calls[0][1]["caption"] == f"{TEXT}\n\n#menemen"
        if kind == "carousel":
            assert names == ["photo", "photo", "feed"]
            assert [kw["published"] for n, kw in meta.fb_calls if n == "photo"] == [False, False]
            assert meta.fb_calls[-1][1]["photos"] == ["photo1", "photo2"]
        if kind == "reels":
            assert names == ["video_start", "video_upload", "video_status", "video_finish"]
            assert meta.fb_calls[1][1]["file_url"].startswith("https://store.test/get/") and "exp=3600" in meta.fb_calls[1][1]["file_url"]
            assert meta.fb_calls[-1][1]["description"] == f"{TEXT}\n\n#menemen"
        if kind == "story" and ids == [b]:
            assert names == ["photo", "photo_story"] and meta.fb_calls[0][1]["published"] is False
        if kind == "story" and ids == [v]:
            assert names == ["video_start", "video_upload", "video_status", "video_finish"]
            assert meta.fb_calls[-1][1]["edge"] == "video_stories"
    assert set(meta.page_tokens_used) == {PAGE_TOKEN}


def test_both_channels_independent(api_client, env):
    """R-8: the page fails, Instagram is published; the page's retry never posts to Instagram again."""
    _ig, meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    item = _draft(c, "post", [media(c.id)], ["ig", "fb"])
    meta.fb_publish_error = "META_REFUSED"
    _share(c, item)
    pubs = _pubs(item["id"])
    assert (pubs["ig"].state, pubs["fb"].state, pubs["fb"].reason) == ("published", "failed", "meta_rejected")
    meta.fb_publish_error = None
    ig_posts = list(meta.published)
    c.manager.post(c.url(f"content/{item['id']}/publications/fb/retry"), json={})
    assert _pubs(item["id"])["fb"].state == "published" and meta.published == ig_posts


def test_page_token_unavailable(api_client, env):
    _ig, meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    item = _draft(c, "post", [media(c.id)], ["fb"])
    meta.page_token_error = "META_PAGE_TOKEN"
    _share(c, item)
    pub = _pubs(item["id"])["fb"]
    assert (pub.state, pub.reason) == ("failed", "page_token_unavailable")
    msg = c.viewer.get(c.url(f"content/{item['id']}")).json()["item"]["publications"][0]
    assert msg["reason"] == "page_token_unavailable"


def test_page_publishing_call_unknown(api_client, env):
    """H-2: a page post whose answer never came is unknown and never retried by itself."""
    _ig, meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    item = _draft(c, "post", [media(c.id)], ["fb"])
    meta.fb_publish_error = "META_UNKNOWN"
    _share(c, item)
    assert _pubs(item["id"])["fb"].state == "unknown"
    meta.fb_publish_error = None
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert [n for n, _ in meta.fb_calls].count("photo") == 1 and _pubs(item["id"])["fb"].state == "unknown"


def test_page_video_error(api_client, env):
    _ig, meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    meta.fb_video_statuses = ["ERROR"]
    item = _draft(c, "reels", [media(c.id, kind="video", seconds=30.0)], ["fb"])
    _share(c, item)
    pub = _pubs(item["id"])["fb"]
    assert (pub.state, pub.reason) == ("failed", "meta_processing")


def test_page_token_never_stored_or_logged(api_client, env, caplog):
    """ADR 0015 madde 4: the page token lives for one step only."""
    _ig, _meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    item = _draft(c, "carousel", [media(c.id), media(c.id)], ["fb"])
    with caplog.at_level("INFO"):
        _share(c, item)
        body = c.viewer.get(c.url(f"content/{item['id']}")).text
    assert PAGE_TOKEN not in caplog.text and PAGE_TOKEN not in body
    with get_session_factory()() as db:
        from sqlalchemy import text

        dump = " ".join(str(r) for r in db.execute(text("SELECT * FROM content_publications")).fetchall())
        dump += " ".join(str(r) for r in db.execute(text("SELECT * FROM content_items")).fetchall())
    assert PAGE_TOKEN not in dump and "store.test" not in dump


def test_page_carousel_with_video_refused(api_client, env):
    """AC-9: a page carousel takes images only — refused before sharing."""
    _ig, meta, _ = env
    c = Company()
    connect(c.manager, c.id)
    item = _draft(c, "carousel", [media(c.id), media(c.id, kind="video", seconds=8.0)], ["fb"])
    resp = _share(c, item)
    assert resp.json()["error"]["message"] == "Facebook sayfasında carousel yalnızca görsellerden oluşabilir."
    assert meta.fb_calls == []
