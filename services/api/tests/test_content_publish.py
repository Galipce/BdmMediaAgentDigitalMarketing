"""Spec 0023 slice 2a (plan 0023 steps 7–10, ADR 0015): sharing to Instagram — only the manager, the approved
version frozen, nothing leaves without approval, each kind's containers, the background task and the
`advance` fallback, single flight, "unknown" never retried by itself, the 30-minute window, retries
(AC-6…AC-9)."""

from datetime import timedelta
from typing import Any

import pytest

import app.content_publish as engine
from app.clock import now_utc
from app.db import get_session_factory
from app.models import ContentItem, ContentPublication
from tests.content_flow import Company, draft_body, fake_meta_publish, media
from tests.instagram_flow import ACCOUNT_ID, LONG_TOKEN, connect, fake_instagram
from tests.media_flow import fake_store

TEXT = "Sabahın en güzel sesi: tavada cızırdayan menemen."


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setattr(engine, "sleep", lambda s: None)
    with fake_instagram() as ig, fake_meta_publish() as meta, fake_store() as store:
        yield ig, meta, store


def _linked(c: Company, ig) -> None:
    ig.permissions = frozenset({"instagram_basic", "instagram_manage_insights", "business_management"})
    assert "instagram=connected" in connect(c.manager, c.id).text


def _draft(c: Company, kind: str = "post", ids: list[str] | None = None, channels=None, **extra: Any) -> dict[str, Any]:
    if ids is None:
        ids = [media(c.id, kind="video", seconds=20.0)] if kind == "reels" else [media(c.id)]
    resp = c.editor.post(c.url("content"), json=draft_body(ids, kind=kind, channels=channels or ["ig"],
                                                            caption=TEXT if kind != "story" else "", hashtags=["#menemen"] if kind != "story" else [], **extra))
    assert resp.status_code == 201, resp.text
    return resp.json()["item"]


def _share(c: Company, item: dict[str, Any], client=None, version=None):
    return (client or c.manager).post(c.url(f"content/{item['id']}/share"),
                                      json={"expectedVersion": item["version"] if version is None else version})


def _pub(item_id: str, channel: str = "ig") -> ContentPublication:
    with get_session_factory()() as db:
        pub = db.query(ContentPublication).filter_by(content_item_id=item_id, channel=channel).one()
        db.expunge(pub)
        return pub


def _set(item_id: str, **fields: Any) -> None:
    with get_session_factory()() as db:
        pub = db.query(ContentPublication).filter_by(content_item_id=item_id, channel="ig").one()
        for k, v in fields.items():
            setattr(pub, k, v)
        db.commit()


def test_only_manager_shares_retries_marks(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    for client in (c.editor, c.viewer):
        assert _share(c, item, client=client).status_code == 403
        for path in ("publications/ig/retry", "publications/ig/mark-published"):
            assert client.post(c.url(f"content/{item['id']}/{path}"), json={}).status_code == 403
    assert meta.containers == []


def test_share_refuses_changed_version(api_client, env):
    """H-1: the approval screen's version must still be the draft's."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    c.editor.patch(c.url(f"content/{item['id']}"), json={"caption": "Bu arada değişti"})
    resp = _share(c, item)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "CONTENT_CHANGED"
    assert meta.containers == [] and _item_status(item["id"]) == "draft"


def _item_status(item_id: str) -> str:
    with get_session_factory()() as db:
        return db.get(ContentItem, item_id).status


def test_nothing_leaves_without_approval(api_client, env):
    """BR-5: creating, editing, reading, listing, advancing and retrying a draft never call Meta's publishing."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    c.editor.patch(c.url(f"content/{item['id']}"), json={"caption": "x"})
    c.viewer.get(c.url("content"))
    c.viewer.get(c.url(f"content/{item['id']}"))
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={"confirmChecked": True})
    assert meta.containers == [] and meta.published == []


def test_publish_each_kind_each_channel(api_client, env):
    """AC-7 (Instagram): post, carousel (children + parent), reels and story; the sent caption is the approved text."""
    ig, meta, _store = env
    c = Company()
    _linked(c, ig)
    a, b, v = media(c.id), media(c.id), media(c.id, kind="video", seconds=12.0)
    for kind, ids in (("post", [a]), ("carousel", [a, v, b]), ("reels", [v]), ("story", [b])):
        meta.containers.clear()
        item = _draft(c, kind=kind, ids=ids)
        resp = _share(c, item)
        assert resp.status_code == 200, resp.text
        shown = c.viewer.get(c.url(f"content/{item['id']}")).json()["item"]
        assert shown["status"] == "approved" and shown["approvedByEmail"] == "yonetici.bademkahvalt@ornek.com"
        assert shown["publications"] == [{"channel": "ig", "state": "published", "permalink": meta.permalink, "reason": None}]
        last = meta.containers[-1]
        assert last["ig"] == ACCOUNT_ID
        if kind == "carousel":
            assert [x.get("is_carousel_item") for x in meta.containers[:3]] == ["true"] * 3
            assert meta.containers[1]["media_type"] == "VIDEO" and "caption" not in meta.containers[0]
            assert last["media_type"] == "CAROUSEL" and last["children"] == "cont1,cont2,cont3"
        if kind == "reels":
            assert last["media_type"] == "REELS" and last["video_url"].startswith("https://store.test/get/")
        if kind == "story":
            assert last["media_type"] == "STORIES" and "caption" not in last
        if kind != "story":
            assert last["caption"] == f"{TEXT}\n\n#menemen" == shown["approvedText"]
        assert "exp=3600" in (last.get("image_url") or last.get("video_url") or meta.containers[0].get("image_url"))
    assert set(meta.tokens) == {LONG_TOKEN}


def test_sent_caption_equals_approved_text(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    with get_session_factory()() as db:
        assert db.get(ContentItem, item["id"]).approved_text == meta.containers[0]["caption"]


def test_approved_is_immutable(api_client, env):
    ig, _, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    assert c.editor.patch(c.url(f"content/{item['id']}"), json={"caption": "x"}).json()["error"]["code"] == "CONTENT_NOT_EDITABLE"
    again = _share(c, item, version=item["version"])
    assert again.status_code == 409 and again.json()["error"]["code"] == "CONTENT_NOT_EDITABLE"  # a double click


def test_background_then_advance_publishes(api_client, env, monkeypatch):
    """ADR 0015 madde 3: if the background task stops while Meta processes, the detail's advance finishes it."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)  # the task is gone (process restarted)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    assert _pub(item["id"]).phase == "start"
    for _ in range(3):
        _set(item["id"], last_polled_at=None)
        c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "published" and meta.published == ["cont1"]
    assert c.viewer.post(c.url(f"content/{item['id']}/advance")).status_code == 403  # M-3: not a viewer


def test_background_and_advance_do_not_double_create(api_client, env):
    """N-2: while one worker holds the row, another advance does nothing."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    seen: list[int] = []
    meta.during_container = lambda: seen.append(c.editor.post(c.url(f"content/{item['id']}/advance")).status_code)
    _share(c, item)
    assert seen == [200]
    assert len(meta.containers) == 1 and meta.published == ["cont1"]


def test_concurrent_advance_single_container(api_client, env, monkeypatch):
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    meta.during_container = lambda: c.manager.post(c.url(f"content/{item['id']}/advance"))
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert len(meta.containers) == 1


def test_channel_failure_independent(api_client, env):
    """A refused channel is failed with a fixed reason; Meta's text is never kept."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_REFUSED"
    _share(c, item)
    pub = c.viewer.get(c.url(f"content/{item['id']}")).json()["item"]["publications"][0]
    assert pub == {"channel": "ig", "state": "failed", "permalink": None, "reason": "meta_rejected"}


def test_retry_only_failed(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_BUSY"
    _share(c, item)
    assert _pub(item["id"]).state == "failed"
    meta.publish_error = None
    resp = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    assert resp.status_code == 200, resp.text
    assert _pub(item["id"]).state == "published"
    again = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    assert again.json()["error"]["code"] == "CONTENT_NOT_RETRYABLE"  # published: never twice


def test_unknown_on_every_publishing_call_timeout(api_client, env):
    """H-2: the publishing call's timeout / 5xx is "unknown", not failed, and not retried by itself."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_UNKNOWN"
    _share(c, item)
    pub = _pub(item["id"])
    assert (pub.state, pub.reason, pub.attempt_at) == ("unknown", "no_answer", None)
    meta.publish_error = None
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert meta.published == [] and _pub(item["id"]).state == "unknown"


def test_unknown_retry_needs_confirm(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_UNKNOWN"
    _share(c, item)
    meta.publish_error = None
    resp = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    assert resp.json()["error"]["code"] == "CONTENT_RETRY_CONFIRM"
    meta.statuses = ["IN_PROGRESS", "FINISHED"]
    ok = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={"confirmChecked": True})
    assert ok.status_code == 200
    pub = _pub(item["id"])
    assert pub.attempt == 2 and pub.state == "published"


def test_unknown_ig_resolves_when_container_published(api_client, env):
    """N-6: the container says PUBLISHED — settled without a second post."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_UNKNOWN"
    _share(c, item)
    meta.publish_error, meta.statuses = None, ["PUBLISHED"]
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "published" and meta.published == []


def test_unknown_retry_checks_container_first(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_UNKNOWN"
    _share(c, item)
    meta.publish_error, meta.statuses = None, ["PUBLISHED"]
    c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={"confirmChecked": True})
    pub = _pub(item["id"])
    assert pub.state == "published" and pub.attempt == 1 and meta.published == [] and len(meta.containers) == 1


def test_mark_published(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.publish_error = "META_UNKNOWN"
    _share(c, item)
    meta.statuses = ["IN_PROGRESS"]
    resp = c.manager.post(c.url(f"content/{item['id']}/publications/ig/mark-published"))
    assert resp.status_code == 200 and _pub(item["id"]).state == "published"


def test_stale_attempt_is_unknown(api_client, env, monkeypatch):
    """A publishing mark older than 2 minutes (the process died mid-call) is unknown, never retried."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], phase="publish", container_id="cont9", attempt_at=now_utc() - timedelta(minutes=3))
    assert c.viewer.get(c.url(f"content/{item['id']}")).json()["item"]["publications"][0]["state"] == "unknown"
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "unknown" and meta.published == []


def test_polling_longer_than_two_minutes_is_not_unknown(api_client, env, monkeypatch):
    """N-3: waiting for Meta's processing is bound only by the 30-minute window."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c, kind="reels")
    _share(c, item)
    meta.statuses = ["IN_PROGRESS"]
    c.editor.post(c.url(f"content/{item['id']}/advance"))  # start → polling
    _set(item["id"], window_started_at=now_utc() - timedelta(minutes=10), last_polled_at=None)
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert c.viewer.get(c.url(f"content/{item['id']}")).json()["item"]["publications"][0]["state"] == "publishing"


def test_expired_after_30_minutes(api_client, env, monkeypatch):
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], window_started_at=now_utc() - timedelta(minutes=31))
    assert c.viewer.get(c.url("content")).json()["items"][0]["publications"][0]["state"] == "expired"  # N-8, read only
    assert _pub(item["id"]).state == "publishing"
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "expired" and meta.containers == []


def test_expired_not_applied_while_publish_in_flight(api_client, env, monkeypatch):
    """N-5: a fresh publishing mark keeps the row out of "expired"."""
    ig, _meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], window_started_at=now_utc() - timedelta(minutes=31), attempt_at=now_utc() - timedelta(seconds=10), phase="publish")
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "publishing"


def test_late_success_resolves_unknown_same_attempt(api_client, env, monkeypatch):
    """N-5: a result of the same attempt is accepted even after the row turned unknown meanwhile."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], phase="publish", container_id="cont1")
    meta.during_publish = lambda: _set(item["id"], state="unknown")
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "published"


def test_retry_after_expiry_gets_fresh_window(api_client, env, monkeypatch):
    ig, _meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], state="expired", reason="expired", window_started_at=now_utc() - timedelta(minutes=40))
    c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    pub = _pub(item["id"])
    assert pub.state == "publishing" and pub.attempt == 2 and now_utc() - pub.window_started_at < timedelta(minutes=1)


def test_retry_after_expiry_uses_new_container(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.statuses = ["ERROR"]
    _share(c, item)
    assert _pub(item["id"]).state == "failed"
    meta.statuses = ["FINISHED"]
    c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    assert len(meta.containers) == 2 and meta.published == ["cont2"]


def test_concurrent_share_and_retry_publish_once(api_client, env):
    """A second share while the first runs is refused; nothing is posted twice."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    codes: list[int] = []
    meta.during_publish = lambda: codes.append(_share(c, item).status_code)
    _share(c, item)
    assert codes == [409] and meta.published == ["cont1"]


def test_publish_call_not_started_without_budget(api_client, env, monkeypatch):
    """N-4: a publishing call never starts with less than its full time left."""
    ig, meta, _ = env
    import app.routes_content as routes

    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    monkeypatch.setattr(routes, "ADVANCE_BUDGET_SECONDS", 5.0)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], phase="publish", container_id="cont1")
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert meta.published == [] and _pub(item["id"]).attempt_at is None


def test_connection_changed_fails(api_client, env, monkeypatch):
    """L-6: the connection changed between share and publish."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], linked_at=now_utc() - timedelta(days=1))
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    pub = _pub(item["id"])
    assert (pub.state, pub.reason) == ("failed", "connection_changed") and meta.containers == []


def test_channel_unavailable_reasons(api_client, env):
    """AC-9: a channel without permission, a PNG for Instagram, and (slice 2a) the page are refused before sharing."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    meta.granted = frozenset({"instagram_basic"})
    item = _draft(c)
    assert _share(c, item).json()["error"]["message"] == "Instagram'a paylaşım için yeniden bağlayın."
    meta.granted = frozenset({"instagram_basic", "instagram_content_publish"})
    png = _draft(c, ids=[media(c.id, mime="image/png", name="ekran.png")])
    assert _share(c, png).json()["error"]["message"] == "Instagram yalnızca JPEG görsel kabul ediyor."
    meta.permissions_error = "META_BUSY"
    other = _draft(c)
    assert _share(c, other).json()["error"]["code"] == "CONTENT_CHANNEL_UNAVAILABLE"  # never shared on an unread permission
    assert meta.containers == []


def test_meta_limits_refused_before_share(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    long_story = _draft(c, kind="story", ids=[media(c.id, kind="video", seconds=75.0)])
    assert _share(c, long_story).json()["error"]["message"] == "Video süresi bu kanalın sınırı dışında."
    assert meta.containers == []


def test_media_link_is_timed(api_client, env):
    ig, meta, _store = env
    c = Company()
    _linked(c, ig)
    _share(c, _draft(c))
    assert "exp=3600" in meta.containers[0]["image_url"]
    with get_session_factory()() as db:
        assert all("store.test" not in (p.permalink or "") for p in db.query(ContentPublication))


# --- review round 1 (fix-1) ------------------------------------------------------------------------


def test_retry_after_reconnect_same_account(api_client, env):
    """M-1: "yeniden bağlayın" → reconnect → Yeniden dene publishes (same account carries over)."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.container_error = "META_BROKEN"
    _share(c, item)
    assert (_pub(item["id"]).state, _pub(item["id"]).reason) == ("failed", "connection_broken")
    assert "instagram=connected" in connect(c.manager, c.id).text  # same account, a new linked_at
    meta.container_error = None
    assert c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={}).status_code == 200
    assert _pub(item["id"]).state == "published"


def test_stale_mark_resolves_from_container(api_client, env, monkeypatch):
    """M-2: the process died mid-call and Meta did post — the stale mark settles as published, never a second post."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], phase="publish", container_id="cont9", attempt_at=now_utc() - timedelta(minutes=3))
    meta.statuses = ["PUBLISHED"]
    c.editor.post(c.url(f"content/{item['id']}/advance"))
    assert _pub(item["id"]).state == "published" and meta.published == []


def test_stale_mark_retry_checks_container(api_client, env, monkeypatch):
    """M-2: a retry of a stale mark reads the container first; unreadable → refused, not re-posted."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    _share(c, item)
    _set(item["id"], phase="publish", container_id="cont9", attempt_at=now_utc() - timedelta(minutes=3))
    meta.status_error = "META_BUSY"
    resp = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={"confirmChecked": True})
    assert resp.json()["error"]["code"] == "CONTENT_RETRY_UNVERIFIED"
    assert meta.published == [] and len(meta.containers) == 0


def test_concurrent_retry_runs_once(api_client, env, monkeypatch):
    """M-4: a second retry landing while the first reads the container is refused under the lock."""
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    meta.statuses = ["ERROR"]
    _share(c, item)
    monkeypatch.setattr(engine, "run", lambda *a, **k: None)  # the retries' own tasks stay out of the way
    codes: list[Any] = []
    meta.statuses = ["FINISHED"]
    meta.during_status = lambda: codes.append(c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={}).status_code)
    resp = c.manager.post(c.url(f"content/{item['id']}/publications/ig/retry"), json={})
    assert sorted([resp.status_code, *codes]) == [200, 409]
    assert _pub(item["id"]).attempt == 2


def test_carousel_children_processed_first(api_client, env, monkeypatch):
    """M-5: with a video, the children are polled until FINISHED before the carousel container is made."""
    ig, meta, _ = env
    monkeypatch.setattr(engine, "POLL_EVERY", timedelta(0))
    c = Company()
    _linked(c, ig)
    a, v = media(c.id), media(c.id, kind="video", seconds=8.0)
    item = _draft(c, kind="carousel", ids=[a, v])
    meta.statuses = ["IN_PROGRESS", "FINISHED", "FINISHED", "FINISHED"]
    _share(c, item)
    assert [x.get("media_type") for x in meta.containers] == [None, "VIDEO", "CAROUSEL"]
    assert _pub(item["id"]).state == "published" and meta.published == ["cont3"]


def test_carousel_child_error_fails(api_client, env):
    ig, meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c, kind="carousel", ids=[media(c.id), media(c.id, kind="video", seconds=8.0)])
    meta.statuses = ["ERROR"]
    _share(c, item)
    pub = _pub(item["id"])
    assert (pub.state, pub.reason) == ("failed", "meta_processing") and len(meta.containers) == 2


def test_background_survives_one_channel_failure(api_client, env, monkeypatch):
    """L-5: an unexpected error on one channel never stops the other; its lease is freed."""
    ig, _meta, _ = env
    c = Company()
    _linked(c, ig)
    item = _draft(c)
    real = engine.advance
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return real(*a, **k)

    monkeypatch.setattr(engine, "advance", flaky)
    _share(c, item)
    assert _pub(item["id"]).state == "published"
