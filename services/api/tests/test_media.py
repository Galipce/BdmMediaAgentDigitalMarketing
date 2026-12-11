"""Spec 0017 media library: upload, type from content, limits, name/tags, search (AC-1, AC-2, AC-3,
AC-5a). No test reaches a real store: `fake_store` stands in for R2 / MinIO."""

from datetime import timedelta

from app.clock import now_utc, set_clock
from app.db import get_session_factory
from app.media_rules import sniff
from app.models import MediaItem, generate_uuid7
from tests.media_flow import JPEG, MOV, MP4, PDF, PNG, WEBP, company, fake_store, media_url, upload
from tests.org_flow import code

MB = 1024 * 1024
GB = 1024 * MB


def _list(client, ws, **params):
    r = client.get(media_url(ws), params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _nothing_kept(c, store):
    body = _list(c["owner"], c["ws"])
    assert body["items"] == []
    assert body["usage"]["usedBytes"] == 0
    assert store.objects == {}
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0


def seed_ready(ws: str, size: int, name: str = "eski.mp4") -> str:
    """A ready file written straight to the database (space tests); its object is not needed."""
    with get_session_factory()() as db:
        item = MediaItem(
            id=generate_uuid7(), workspace_id=ws, status="ready", kind="video", mime="video/mp4",
            size_bytes=size, name=name, tags=[], search_key=name, storage_key=f"{ws}/{generate_uuid7()}",
            uploaded_by_email="sahip@ornek.com", created_at=now_utc(), ready_at=now_utc(),
        )
        db.add(item)
        db.commit()
        return item.id


def _age(item_id: str, age: timedelta) -> None:
    """Started `age` ago (moving the clock instead would end the test sessions)."""
    with get_session_factory()() as db:
        item = db.get(MediaItem, item_id)
        assert item is not None
        item.created_at = now_utc() - age
        db.commit()


def test_upload_image_and_video_listed_first():
    c = company()
    with fake_store() as store:
        r = upload(c["editor"], store, c["ws"], JPEG, extra={"width": 1920, "height": 1440})
        assert r.status_code == 200, r.text
        img = r.json()["item"]
        set_clock(now_utc() + timedelta(seconds=5))
        r = upload(
            c["manager"], store, c["ws"], MP4, name="gozleme-hazirlik.mp4", content_type="video/mp4",
            extra={"durationSeconds": 42.4},
        )
        assert r.status_code == 200, r.text
        body = _list(c["viewer"], c["ws"])
    names = [i["name"] for i in body["items"]]
    assert names == ["gozleme-hazirlik.mp4", "kahvalti-tabagi.jpg"]  # newest first
    video, image = body["items"]
    assert image["id"] == img["id"]
    assert (image["kind"], image["mime"], image["sizeBytes"], image["uploadedBy"]) == (
        "image", "image/jpeg", len(JPEG), "mert@ornek.com",
    )
    assert (image["width"], image["height"], image["durationSeconds"]) == (1920, 1440, None)
    assert image["previewUrl"].startswith("https://store.test/get/") and "inline=1" in image["previewUrl"]
    assert image["uploadedAt"].endswith("Z")
    assert (video["kind"], video["mime"], video["durationSeconds"], video["uploadedBy"]) == (
        "video", "video/mp4", 42.4, "ayse@ornek.com",
    )
    assert video["previewUrl"] is None  # a video plays from its own link (detail)
    assert body["usage"] == {"usedBytes": len(JPEG) + len(MP4), "limitBytes": 20 * GB}


def test_type_from_content_not_name():
    assert [sniff(h) for h in (JPEG, PNG, WEBP, MP4, MOV, PDF, b"")] == [
        "image/jpeg", "image/png", "image/webp", "video/mp4", "video/quicktime", None, None,
    ]
    assert sniff(b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00M4A isom") == "video/mp4"  # compatible brand
    assert sniff(b"\x00\x00\x00\x14ftyp3gp5\x00\x00\x00\x003gp5") is None
    assert sniff(b"\x00\x00\x00\x08wide\x00\x00\x00\x00mdat") == "video/quicktime"
    c = company()
    with fake_store() as store:
        # a PNG renamed to .jpg: the browser says image/jpeg, the content says PNG
        r = upload(c["editor"], store, c["ws"], PNG, name="gorsel.jpg", content_type="image/jpeg")
        assert (r.status_code, code(r)) == (422, "MEDIA_TYPE_MISMATCH")
        assert r.json()["error"]["message"] == "Dosyanın içeriği uzantısıyla uyuşmuyor."
        _nothing_kept(c, store)
        # a MOV named .mp4
        r = upload(c["editor"], store, c["ws"], MOV, name="klip.mp4", content_type="video/mp4")
        assert code(r) == "MEDIA_TYPE_MISMATCH"
        # a PDF with an image name and type
        r = upload(c["editor"], store, c["ws"], PDF, name="menu.jpg", content_type="image/jpeg")
        assert (r.status_code, code(r)) == (415, "MEDIA_TYPE_UNSUPPORTED")
        _nothing_kept(c, store)
        # an unsupported declared type never gets a record or a link
        links = len(store.calls)
        for ctype in ("application/pdf", "image/gif", "", "IMAGE/JPEG"):
            r = c["editor"].post(media_url(c["ws"], "/uploads"), json={"name": "x", "sizeBytes": 10, "contentType": ctype})
            assert (r.status_code, code(r)) == (415, "MEDIA_TYPE_UNSUPPORTED"), ctype
            assert r.json()["error"]["message"].startswith("Bu dosya türü desteklenmiyor.")
        assert len(store.calls) == links
        _nothing_kept(c, store)
        # the right ones pass
        for data, ctype in ((WEBP, "image/webp"), (MOV, "video/quicktime"), (PNG, "image/png")):
            assert upload(c["editor"], store, c["ws"], data, content_type=ctype).status_code == 200


def test_size_and_quota_refused_nothing_kept():
    c = company()
    with fake_store() as store:
        start = lambda size, ctype: c["editor"].post(  # noqa: E731
            media_url(c["ws"], "/uploads"), json={"name": "x", "sizeBytes": size, "contentType": ctype}
        )
        assert start(20 * MB, "image/jpeg").status_code == 201
        r = start(20 * MB + 1, "image/png")
        assert (r.status_code, code(r)) == (413, "MEDIA_TOO_LARGE")
        assert r.json()["error"]["message"] == "Görsel en fazla 20 MB olabilir (bu dosya 20 MB)."
        assert start(500 * MB, "video/mp4").status_code == 201
        r = start(int(1.2 * GB), "video/quicktime")
        assert r.json()["error"]["message"] == "Video en fazla 500 MB olabilir (bu dosya 1,2 GB)."
        # a file bigger in the store than declared is refused and removed (the signed size)
        r = upload(c["editor"], store, c["ws"], JPEG + b"x", size=len(JPEG))
        assert (r.status_code, code(r)) == (409, "MEDIA_UPLOAD_INCOMPLETE")
    with get_session_factory()() as db:
        db.query(MediaItem).delete()
        db.commit()
    with fake_store() as store:
        _nothing_kept(c, store)
        seed_ready(c["ws"], 20 * GB - 100)
        r = upload(c["editor"], store, c["ws"], JPEG, size=101)
        assert (r.status_code, code(r)) == (409, "MEDIA_QUOTA_FULL")
        assert r.json()["error"]["message"] == "Şirketin 20 GB alanı doldu; yeni dosya için önce dosya silin."
        assert len(_list(c["owner"], c["ws"])["items"]) == 1
        assert _list(c["owner"], c["ws"])["usage"] == {"usedBytes": 20 * GB - 100, "limitBytes": 20 * GB}
        assert upload(c["editor"], store, c["ws"], JPEG).status_code == 200  # 64 bytes still fit


def test_name_and_tags_rules_search_filter():
    c = company()
    with fake_store() as store:
        a = upload(c["editor"], store, c["ws"], JPEG, name="kahvalti-tabagi.jpg").json()["item"]
        b = upload(c["editor"], store, c["ws"], MP4, name="gozleme.mp4", content_type="video/mp4").json()["item"]
        edit = lambda body, cl=c["editor"]: cl.patch(media_url(c["ws"], f"/{a['id']}"), json=body)  # noqa: E731
        r = edit({"name": "n" * 120, "tags": ["menü", "yaz", "IŞIK", "t" * 30, "e", "MENÜ"]})
        assert r.status_code == 200, r.text
        assert r.json()["item"]["tags"] == ["menü", "yaz", "IŞIK", "t" * 30, "e"]  # the same tag once
        for body, field, reason in (
            ({"name": "n" * 121}, "name", "MEDIA_NAME_LENGTH"),
            ({"name": "   "}, "name", "MEDIA_NAME_EMPTY"),
            ({"name": "a\x00b"}, "name", "FIELD_CHARS"),
            ({"tags": ["a", "b", "c", "d", "e", "f"]}, "tags", "MEDIA_TAGS_LIMIT"),
            ({"tags": ["t" * 31]}, "tags", "MEDIA_TAGS_LIMIT"),
            ({"tags": [""]}, "tags", "MEDIA_TAG_EMPTY"),
            ({"tags": "menü"}, "tags", "FIELD_TYPE"),
            ({"name": None}, "name", "FIELD_NULL"),
            ({"kind": "video", "storageKey": "x"}, "storageKey", "FIELD_UNKNOWN"),
        ):
            r = edit(body)
            assert (r.status_code, code(r)) == (422, "VALIDATION_FAILED"), body
            assert {(d["field"], d["code"]) for d in r.json()["error"]["details"]} >= {(field, reason)}, body
            assert r.json()["error"]["details"][0]["message"]
        r = edit({"tags": ["a", "b", "c", "d", "e", "f"]})
        assert r.json()["error"]["details"][0]["message"] == (
            "En fazla 5 etiket olabilir (şu an 6). Her etiket en fazla 30 karakter."
        )
        assert edit({"name": "Kahvaltı Tabağı.jpg"}).status_code == 200
        names = lambda **p: [i["name"] for i in _list(c["viewer"], c["ws"], **p)["items"]]  # noqa: E731
        assert names(q="tabağı") == ["Kahvaltı Tabağı.jpg"]
        assert names(q="KAHVALTI") == ["Kahvaltı Tabağı.jpg"]  # I / ı fold to one letter
        assert names(q="ışık") == ["Kahvaltı Tabağı.jpg"]  # a tag
        assert names(q="gözleme") == []
        assert names(q="gozleme") == ["gozleme.mp4"]
        assert names(q="%") == [] and names(q="_") == []  # no wildcard
        assert names(kind="video") == ["gozleme.mp4"]
        assert names(kind="image") == ["Kahvaltı Tabağı.jpg"]
        assert names(kind="video", q="menü") == []
        assert set(names()) == {"gozleme.mp4", "Kahvaltı Tabağı.jpg"}
        assert edit({"name": "x"}, c["editor"]).json()["item"]["id"] == a["id"]
        assert b["id"] != a["id"]


def test_same_name_new_record():
    c = company()
    with fake_store() as store:
        first = upload(c["editor"], store, c["ws"], JPEG).json()["item"]
        second = upload(c["manager"], store, c["ws"], PNG, content_type="image/png").json()["item"]
    assert first["id"] != second["id"]
    assert first["name"] == second["name"] == "kahvalti-tabagi.jpg"
    assert len(store.objects) == 2  # never overwritten: each upload has its own key
    with get_session_factory()() as db:
        keys = {i.storage_key for i in db.query(MediaItem).all()}
    assert len(keys) == 2 and all(k.startswith(c["ws"] + "/") for k in keys)
    assert set(store.objects) == keys


def test_unfinished_hidden_and_cleaned():
    c = company()
    with fake_store() as store:
        r = c["editor"].post(media_url(c["ws"], "/uploads"), json={"name": "yarim.jpg", "sizeBytes": len(JPEG), "contentType": "image/jpeg"})
        assert r.status_code == 201
        started = r.json()
        assert started["upload"]["headers"] == {"Content-Type": "image/jpeg"}
        item_id = started["item"]["id"]
        # not listed and no link while uploading; the space is reserved
        body = _list(c["owner"], c["ws"])
        assert body["items"] == [] and body["usage"]["usedBytes"] == len(JPEG)
        assert code(c["owner"].get(media_url(c["ws"], f"/{item_id}/download"))) == "MEDIA_NOT_FOUND"
        assert code(c["editor"].patch(media_url(c["ws"], f"/{item_id}"), json={"name": "x"})) == "MEDIA_NOT_FOUND"
        # complete before the file arrived: refused, the record waits
        r = c["editor"].post(media_url(c["ws"], f"/{item_id}/complete"))
        assert (r.status_code, code(r)) == (409, "MEDIA_UPLOAD_INCOMPLETE")
        store.put(started["upload"]["url"], JPEG)
        _age(item_id, timedelta(hours=23, minutes=59))
        assert _list(c["owner"], c["ws"])["usage"]["usedBytes"] == len(JPEG)
        assert len(store.objects) == 1
        _age(item_id, timedelta(hours=24, minutes=1))  # past 24 hours: cleaned on the next list
        body = _list(c["owner"], c["ws"])
        assert body["items"] == [] and body["usage"]["usedBytes"] == 0
        assert store.objects == {}
        assert code(c["editor"].post(media_url(c["ws"], f"/{item_id}/complete"))) == "MEDIA_NOT_FOUND"
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0
