"""Spec 0023 (plan 0023 step 3): brand voice and drafts — roles, kind ↔ media, limits on the final text,
version on every write, list and delete rules (AC-1, AC-2, AC-4, AC-10)."""

from datetime import timedelta

from app.clock import now_utc
from app.db import get_session_factory
from app.models import ContentItem, ContentPublication
from tests.content_flow import Company, draft_body, media


def _create(c: Company, client=None, **kw):
    resp = (client or c.editor).post(c.url("content"), json=draft_body(**kw))
    assert resp.status_code == 201, resp.text
    return resp.json()["item"]


def test_brand_voice_manager_edits_others_read(api_client):
    """AC-1: only the manager edits; editor and viewer read; limits hold."""
    c = Company()
    body = {"tone": "Samimi, sıcak", "avoid": "Fiyat yazma", "examples": ["Pazar sabahı serpme kahvaltı keyfi"]}
    for client in (c.editor, c.viewer):
        assert client.put(c.url("brand-voice"), json=body).status_code == 403
    saved = c.manager.put(c.url("brand-voice"), json=body)
    assert saved.status_code == 200 and saved.json()["brandVoice"]["canEdit"] is True
    for client in (c.editor, c.viewer):
        voice = client.get(c.url("brand-voice")).json()["brandVoice"]
        assert voice == {**body, "canEdit": False}
    for bad in ({**body, "examples": ["a", "b", "c", "d"]}, {**body, "tone": "x" * 1001}, {**body, "examples": ["  "]}):
        assert c.manager.put(c.url("brand-voice"), json=bad).json()["error"]["code"] == "BRAND_VOICE_INVALID"


def test_empty_brand_voice_reads_empty(api_client):
    """AC-1: an empty voice is a valid voice (the AI still prepares, test_content_ai)."""
    c = Company()
    assert c.viewer.get(c.url("brand-voice")).json()["brandVoice"] == {"tone": "", "avoid": "", "examples": [], "canEdit": False}


def test_create_draft(api_client):
    """AC-2: editor or manager creates a draft from kind, media, note and channels; a viewer cannot."""
    c = Company()
    video = media(c.id, kind="video", seconds=24.0, name="menemen-tava.mp4")
    item = _create(c, media_ids=[video], kind="reels", channels=["ig", "fb"], note="Hafta sonu menemen")
    assert (item["kind"], item["mediaIds"], item["channels"], item["note"]) == ("reels", [video], ["ig", "fb"], "Hafta sonu menemen")
    assert (item["status"], item["version"], item["captionEdited"], item["deletable"]) == ("draft", 1, False, True)
    assert item["createdByEmail"] == "editor.bademkahvalt@ornek.com"
    assert c.viewer.post(c.url("content"), json=draft_body([video], kind="reels")).status_code == 403
    _create(c, client=c.manager, media_ids=[media(c.id)])


def test_kind_media_mismatch_refused(api_client):
    """AC-2: a mismatch is refused before any draft exists."""
    c = Company()
    img, vid = media(c.id), media(c.id, kind="video", seconds=10.0)
    for kind, ids in (("reels", [img]), ("post", [vid]), ("carousel", [img]), ("carousel", [media(c.id) for _ in range(11)]),
                      ("story", [img, vid]), ("post", [img, img])):
        resp = c.editor.post(c.url("content"), json=draft_body(ids, kind=kind))
        assert resp.json()["error"]["code"] == "CONTENT_KIND_MEDIA_MISMATCH", (kind, len(ids))
    other = Company("Başka Şirket", owner=c.owner)
    resp = c.editor.post(c.url("content"), json=draft_body([media(other.id)]))  # another company's media
    assert resp.json()["error"]["code"] == "CONTENT_MEDIA_NOT_FOUND"
    pending = media(c.id, status="uploading")
    assert c.editor.post(c.url("content"), json=draft_body([pending])).json()["error"]["code"] == "CONTENT_MEDIA_NOT_FOUND"
    assert c.editor.post(c.url("content"), json=draft_body([img], channels=[])).json()["error"]["code"] == "CONTENT_CHANNEL_REQUIRED"
    with get_session_factory()() as db:
        assert db.query(ContentItem).count() == 0


def test_edit_limits_on_final_text(api_client):
    """AC-4: the limits hold on caption and hashtags together; hashtags are normalised."""
    c = Company()
    item = _create(c, media_ids=[media(c.id)])
    url = c.url(f"content/{item['id']}")
    ok = c.editor.patch(url, json={"caption": "Günaydın", "hashtags": ["menemen", "#kahvaltı", "#MENEMEN"]})
    assert ok.status_code == 200
    assert ok.json()["item"]["hashtags"] == ["#menemen", "#kahvaltı"] and ok.json()["item"]["captionEdited"] is True
    assert c.editor.patch(url, json={"caption": "a" * 2190, "hashtags": ["#bir", "#iki"]}).json()["error"]["code"] == "CONTENT_TEXT_TOO_LONG"
    assert c.editor.patch(url, json={"hashtags": [f"t{i}" for i in range(31)]}).json()["error"]["code"] == "CONTENT_TOO_MANY_HASHTAGS"
    assert c.editor.patch(url, json={"hashtags": ["iki kelime"]}).json()["error"]["code"] == "CONTENT_HASHTAG_INVALID"
    assert c.viewer.patch(url, json={"caption": "x"}).status_code == 403


def test_media_order_edit(api_client):
    """AC-4: the media order of a carousel is edited."""
    c = Company()
    a, b, v = media(c.id, name="a.jpg"), media(c.id, name="b.jpg"), media(c.id, kind="video", seconds=8.0)
    item = _create(c, media_ids=[a, b, v], kind="carousel")
    moved = c.editor.patch(c.url(f"content/{item['id']}"), json={"mediaIds": [v, a, b]})
    assert moved.json()["item"]["mediaIds"] == [v, a, b]
    assert c.editor.patch(c.url(f"content/{item['id']}"), json={"mediaIds": [a]}).json()["error"]["code"] == "CONTENT_KIND_MEDIA_MISMATCH"


def test_every_draft_mutation_bumps_version(api_client):
    """Plan N-12: caption, hashtags, channels, media/order, note and kind each raise the version."""
    c = Company()
    a, b = media(c.id), media(c.id)
    item = _create(c, media_ids=[a])
    url, version = c.url(f"content/{item['id']}"), item["version"]
    for change in ({"caption": "x"}, {"hashtags": ["#y"]}, {"channels": ["ig", "fb"]}, {"note": "not"},
                   {"kind": "carousel", "mediaIds": [a, b]}, {"mediaIds": [b, a]}):
        now = c.editor.patch(url, json=change).json()["item"]["version"]
        assert now == version + 1, change
        version = now


def test_list_and_delete_rules(api_client):
    """AC-10 (R-11): newest first for every role; a draft is deleted; an approved item only when every
    channel failed or expired, and then only by the manager."""
    c = Company()
    first = _create(c, media_ids=[media(c.id)])
    second = _create(c, media_ids=[media(c.id)])
    for client in (c.viewer, c.editor, c.manager):
        assert [i["id"] for i in client.get(c.url("content")).json()["items"]] == [second["id"], first["id"]]
    assert c.viewer.delete(c.url(f"content/{first['id']}")).status_code == 403
    assert c.editor.delete(c.url(f"content/{first['id']}")).status_code == 204
    now = now_utc()
    with get_session_factory()() as db:
        item = db.get(ContentItem, second["id"])
        item.status, item.approved_text, item.approved_at = "approved", "metin", now
        db.add(ContentPublication(content_item_id=item.id, channel="ig", state="published", window_started_at=now,
                                  target_id="178", linked_at=now, updated_at=now))
        db.add(ContentPublication(content_item_id=item.id, channel="fb", state="failed", window_started_at=now,
                                  target_id="555", linked_at=now, updated_at=now))
        db.commit()
    shown = c.viewer.get(c.url(f"content/{second['id']}")).json()["item"]
    assert shown["deletable"] is False
    assert c.manager.delete(c.url(f"content/{second['id']}")).json()["error"]["code"] == "CONTENT_NOT_DELETABLE"
    assert c.editor.patch(c.url(f"content/{second['id']}"), json={"caption": "x"}).json()["error"]["code"] == "CONTENT_NOT_EDITABLE"
    with get_session_factory()() as db:
        pub = db.query(ContentPublication).filter(ContentPublication.channel == "ig").one()
        pub.state, pub.window_started_at = "publishing", now - timedelta(minutes=31)  # shows as expired (N-8)
        db.commit()
    assert {p["state"] for p in c.viewer.get(c.url(f"content/{second['id']}")).json()["item"]["publications"]} == {"expired", "failed"}
    assert c.editor.delete(c.url(f"content/{second['id']}")).status_code == 403  # approved: manager only
    assert c.manager.delete(c.url(f"content/{second['id']}")).status_code == 204
