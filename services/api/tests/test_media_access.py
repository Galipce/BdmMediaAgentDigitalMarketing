"""Spec 0017 AC-4: a viewer sees and downloads only; only a manager deletes, the file and the record
together; a refused store delete hides the record at once and is retried (R-6a)."""

from app.db import get_session_factory
from app.models import MediaItem
from tests.media_flow import JPEG, company, fake_store, media_url, upload
from tests.org_flow import code


def test_viewer_reads_only_manager_deletes():
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        item = upload(c["editor"], store, ws, JPEG).json()["item"]
        one = media_url(ws, f"/{item['id']}")
        # the viewer reads and downloads
        assert [i["id"] for i in c["viewer"].get(media_url(ws)).json()["items"]] == [item["id"]]
        links = c["viewer"].get(one + "/download")
        assert links.status_code == 200
        assert set(links.json()) == {"downloadUrl", "viewUrl", "expiresAt"}
        # ... and nothing else
        for r in (
            c["viewer"].post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": 10, "contentType": "image/jpeg"}),
            c["viewer"].post(one + "/complete"),
            c["viewer"].patch(one, json={"name": "yeni"}),
            c["viewer"].delete(one),
            c["editor"].delete(one),  # an editor uploads and edits but never deletes
        ):
            assert (r.status_code, code(r)) == (403, "ROLE_FORBIDDEN")
        assert c["viewer"].patch(one, json={"name": "yeni"}).json()["error"]["message"] == (
            "Bu işlem için bu şirkette Editör ya da Yönetici rolü gerekir."
        )
        assert c["editor"].delete(one).json()["error"]["message"] == "Bu işlem için bu şirkette Yönetici rolü gerekir."
        assert len(store.objects) == 1
        assert c["editor"].patch(one, json={"tags": ["menü"]}).status_code == 200
        # the manager deletes: the record and the file go together
        r = c["manager"].delete(one)
        assert r.status_code == 204
        assert store.objects == {}
        assert c["viewer"].get(media_url(ws)).json()["items"] == []
        assert code(c["manager"].get(one + "/download")) == "MEDIA_NOT_FOUND"
        assert code(c["manager"].delete(one)) == "MEDIA_NOT_FOUND"
        # the owner is a manager everywhere
        other = upload(c["editor"], store, ws, JPEG).json()["item"]
        assert c["owner"].delete(media_url(ws, f"/{other['id']}")).status_code == 204
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0


def test_refused_store_delete_hidden_then_retried():
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        item = upload(c["editor"], store, ws, JPEG).json()["item"]
        one = media_url(ws, f"/{item['id']}")
        store.fail["delete"] = "EndpointConnectionError"
        assert c["manager"].delete(one).status_code == 204  # gone for everyone at once
        body = c["viewer"].get(media_url(ws)).json()
        assert body["items"] == [] and body["usage"]["usedBytes"] == 0
        gets = len([op for op, _ in store.calls if op == "presign_get"])
        assert code(c["viewer"].get(one + "/download")) == "MEDIA_NOT_FOUND"
        assert code(c["editor"].patch(one, json={"name": "x"})) == "MEDIA_NOT_FOUND"
        assert len([op for op, _ in store.calls if op == "presign_get"]) == gets  # no link for it
        with get_session_factory()() as db:
            assert [i.status for i in db.query(MediaItem).all()] == ["deleting"]
        assert len(store.objects) == 1
        store.fail.clear()
        c["viewer"].get(media_url(ws))  # the next list retries the delete
        assert store.objects == {}
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0


def test_uploader_gives_back_own_unfinished_upload_review_f3():
    """Review F-3: an editor removes its own upload that never finished (its space is free at once);
    never someone else's, and never a file that is ready."""
    c = company()
    ws = c["ws"]
    body = {"name": "buyuk.mov", "sizeBytes": 400 * 1024 * 1024, "contentType": "video/quicktime"}
    with fake_store() as store:
        mine = c["editor"].post(media_url(ws, "/uploads"), json=body).json()["item"]["id"]
        theirs = c["manager"].post(media_url(ws, "/uploads"), json=body).json()["item"]["id"]
        ready = upload(c["editor"], store, ws, JPEG).json()["item"]["id"]
        assert c["viewer"].get(media_url(ws)).json()["usage"]["usedBytes"] == 2 * body["sizeBytes"] + len(JPEG)
        for r in (
            c["editor"].delete(media_url(ws, f"/{theirs}")),  # another member's upload
            c["editor"].delete(media_url(ws, f"/{ready}")),  # its own, but finished: a manager's call
            c["viewer"].delete(media_url(ws, f"/{mine}")),
        ):
            assert (r.status_code, code(r)) == (403, "ROLE_FORBIDDEN")
        assert c["editor"].delete(media_url(ws, f"/{mine}")).status_code == 204
        assert c["viewer"].get(media_url(ws)).json()["usage"]["usedBytes"] == body["sizeBytes"] + len(JPEG)
        assert code(c["editor"].post(media_url(ws, f"/{mine}/complete"))) == "MEDIA_NOT_FOUND"
    with get_session_factory()() as db:
        assert {i.id for i in db.query(MediaItem).all()} == {theirs, ready}
