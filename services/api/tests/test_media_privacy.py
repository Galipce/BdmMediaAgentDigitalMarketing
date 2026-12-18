"""Spec 0017 AC-5: a company's media never shows in another company's requests; files open only
through short-lived links of a ready record; the store's secret never leaks; media never goes to the AI
or any other service (G-7, G-9)."""

import json
import logging
from urllib.parse import parse_qs, urlparse

import pytest

from app.clock import now_utc
from app.db import get_session_factory
from app.media_store import S3MediaStore, content_disposition, get_media_store
from app.config import get_media_s3
from app.models import MediaItem, generate_uuid7
from tests.media_flow import JPEG, PNG, company, fake_store, media_url, upload
from tests.org_flow import active_member, code, create_workspace
from tests.outreach_flow import Setup, fake_ai

SECRET = "GIZLI-MEDYA-SIRRI-0017-abcdefghijklmnopqrstuvwx"
KEY_ID = "medya-anahtar-0017"
ENDPOINT = "http://localhost:9"


@pytest.fixture
def real_store_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MEDIA_S3_ENDPOINT", ENDPOINT)
    monkeypatch.setenv("MEDIA_S3_BUCKET", "bdm-medya-test")
    monkeypatch.setenv("MEDIA_S3_ACCESS_KEY_ID", KEY_ID)
    monkeypatch.setenv("MEDIA_S3_SECRET_ACCESS_KEY", SECRET)


def test_other_workspace_never_sees():
    c = company()
    ws = c["ws"]
    other_ws = create_workspace(c["owner"], "Diğer Şirket", "creator")["id"]
    outsider, _ = active_member(c["owner"], "baska@ornek.com", [(other_ws, "manager")])
    with fake_store() as store:
        item = upload(c["editor"], store, ws, JPEG).json()["item"]
        mine = upload(outsider, store, other_ws, JPEG, name="baska.jpg").json()["item"]
        one = media_url(ws, f"/{item['id']}")
        for r in (
            outsider.get(media_url(ws)),
            outsider.get(media_url(ws), params={"q": "kahvalti"}),
            outsider.post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": 10, "contentType": "image/jpeg"}),
            outsider.post(one + "/complete"),
            outsider.patch(one, json={"name": "x"}),
            outsider.get(one + "/download"),
            outsider.delete(one),
        ):
            assert (r.status_code, code(r)) == (404, "WORKSPACE_NOT_FOUND")  # as if it did not exist
        # its own company never lists or opens the other's file, even by id
        assert [i["name"] for i in outsider.get(media_url(other_ws)).json()["items"]] == ["baska.jpg"]
        for r in (
            outsider.get(media_url(other_ws, f"/{item['id']}/download")),
            outsider.patch(media_url(other_ws, f"/{item['id']}"), json={"name": "x"}),
            outsider.delete(media_url(other_ws, f"/{item['id']}")),
            outsider.post(media_url(other_ws, f"/{item['id']}/complete")),
            c["owner"].get(media_url(ws, f"/{mine['id']}/download")),
        ):
            assert (r.status_code, code(r)) == (404, "MEDIA_NOT_FOUND")
        assert [i["name"] for i in c["owner"].get(media_url(ws)).json()["items"]] == ["kahvalti-tabagi.jpg"]
        assert c["owner"].get(media_url(ws)).json()["usage"]["usedBytes"] == len(JPEG)
        assert len(store.objects) == 2


def test_links_short_lived_only_when_ready(real_store_env):
    # the real signer (no network): five minutes for a view or download, ten for an upload
    conf = get_media_s3()
    assert conf is not None and repr(conf) == "MediaS3(<hidden>)"
    s3 = S3MediaStore(conf)
    get = s3.presign_get("ws/k", 300, filename='a"b\r\n.jpg', content_type="image/jpeg", inline=False)
    q = parse_qs(urlparse(get).query)
    assert q["X-Amz-Expires"] == ["300"] and q["X-Amz-Signature"]
    assert q["response-content-disposition"][0].startswith('attachment; filename="a_b__.jpg"')
    put, headers = s3.presign_put("ws/k", "image/png", 10, 600)
    assert parse_qs(urlparse(put).query)["X-Amz-Expires"] == ["600"] and headers == {"Content-Type": "image/png"}
    assert content_disposition("ü.jpg", True) == "inline; filename=\"_.jpg\"; filename*=UTF-8''%C3%BC.jpg"
    # through the API: links only for a ready record
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        r = c["editor"].post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": len(JPEG), "contentType": "image/jpeg"})
        assert "exp=600" in r.json()["upload"]["url"]
        pending = r.json()["item"]["id"]
        assert code(c["editor"].get(media_url(ws, f"/{pending}/download"))) == "MEDIA_NOT_FOUND"
        ready = upload(c["editor"], store, ws, JPEG).json()["item"]
        links = c["viewer"].get(media_url(ws, f"/{ready['id']}/download")).json()
        assert "exp=300" in links["downloadUrl"] and "inline=0" in links["downloadUrl"]
        assert "exp=300" in links["viewUrl"] and "inline=1" in links["viewUrl"]
        assert links["expiresAt"].endswith("Z")
        assert "exp=300" in c["viewer"].get(media_url(ws)).json()["items"][0]["previewUrl"]
        assert c["manager"].delete(media_url(ws, f"/{ready['id']}")).status_code == 204
        assert code(c["viewer"].get(media_url(ws, f"/{ready['id']}/download"))) == "MEDIA_NOT_FOUND"


def test_store_secret_never_leaks(real_store_env, caplog: pytest.LogCaptureFixture):
    caplog.set_level(logging.DEBUG, logger="bdm")
    c = company()
    ws = c["ws"]
    bodies: list[str] = []
    r = c["editor"].post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": 64, "contentType": "image/jpeg"})
    assert r.status_code == 201, r.text
    bodies.append(r.text)
    # the store cannot be reached: a fixed code, no endpoint, no key
    r = c["editor"].post(media_url(ws, f"/{r.json()['item']['id']}/complete"))
    assert (r.status_code, code(r)) == (503, "MEDIA_STORE_UNAVAILABLE")
    bodies.append(r.text)
    with get_session_factory()() as db:
        item = MediaItem(
            id=generate_uuid7(), workspace_id=ws, status="ready", kind="image", mime="image/jpeg", size_bytes=64,
            name="hazir.jpg", tags=[], search_key="hazir.jpg", storage_key=f"{ws}/{generate_uuid7()}",
            uploaded_by_email="a@b.co", created_at=now_utc(), ready_at=now_utc(),
        )
        db.add(item)
        db.commit()
        ready_id = item.id
    for r in (
        c["viewer"].get(media_url(ws)),
        c["viewer"].get(media_url(ws, f"/{ready_id}/download")),
        c["manager"].delete(media_url(ws, f"/{ready_id}")),  # the store refuses: kept for a retry
    ):
        assert r.status_code in (200, 204), r.text
        bodies.append(r.text)
    text = "\n".join(bodies) + "\n" + caplog.text
    assert SECRET not in text
    # errors and logs never name the store; only a signed link (which the browser needs) does
    assert ENDPOINT not in caplog.text and "bdm-medya-test" not in caplog.text
    assert ENDPOINT not in bodies[1]
    assert "MEDIA_S3" not in text
    assert "EndpointConnectionError" in caplog.text or "ConnectTimeoutError" in caplog.text


def test_media_store_missing_is_a_fixed_code(monkeypatch: pytest.MonkeyPatch):
    for name in ("ENDPOINT", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY"):
        monkeypatch.delenv(f"MEDIA_S3_{name}", raising=False)
    assert get_media_store() is None
    c = company()
    r = c["editor"].post(media_url(c["ws"], "/uploads"), json={"name": "a.jpg", "sizeBytes": 10, "contentType": "image/jpeg"})
    assert (r.status_code, code(r)) == (503, "MEDIA_STORE_UNAVAILABLE")
    assert c["viewer"].get(media_url(c["ws"])).json() == {"items": [], "usage": {"usedBytes": 0, "limitBytes": 20 * 1024**3}}


def test_media_never_sent_out():
    s = Setup()
    with fake_store() as store, fake_ai() as ai:
        item = upload(s.editor, store, s.ws["id"], JPEG, name="GIZLI-MEDYA-dosyasi.jpg").json()["item"]
        s.editor.patch(media_url(s.ws["id"], f"/{item['id']}"), json={"tags": ["GIZLI-ETIKET"]})
        assert s.draft()["subject"]
        with get_session_factory()() as db:
            key = db.get(MediaItem, item["id"]).storage_key  # type: ignore[union-attr]
    sent = json.dumps(ai.payloads, ensure_ascii=False)
    for secret in ("GIZLI-MEDYA", "GIZLI-ETIKET", key, item["id"], "store.test"):
        assert secret not in sent
    # the store saw only its own calls; nothing of the AI exchange reached it
    assert {op for op, _ in store.calls} <= {"presign_put", "presign_get", "size", "read_start", "copy", "delete"}  # copy: F-2


def _start(client, ws: str) -> dict:
    r = client.post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": len(JPEG), "contentType": "image/jpeg"})
    assert r.status_code == 201, r.text
    return r.json()


def test_upload_link_never_reaches_a_library_file_review_f2(caplog: pytest.LogCaptureFixture):
    """Review F-2: the signed PUT (alive 10 minutes) writes only under `uploads/`; `complete` copies the
    checked file to the company's own key, which no link may write to. A PUT made after `complete`,
    or after the record is gone, changes no library file and is not in the library or the space."""
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        started = _start(c["editor"], ws)
        url, item_id = started["upload"]["url"], started["item"]["id"]
        upload_key = urlparse(url).path.removeprefix("/put/")
        assert upload_key.startswith(f"uploads/{ws}/")
        store.put(url, JPEG)
        assert c["editor"].post(media_url(ws, f"/{item_id}/complete")).status_code == 200
        with get_session_factory()() as db:
            assert db.get(MediaItem, item_id).storage_key == f"{ws}/{item_id}"  # type: ignore[union-attr]
        assert set(store.objects) == {f"{ws}/{item_id}"}  # the upload key is gone
        # the same link again, other bytes: the library file stays as it was checked
        store.put(url, PNG)
        assert store.objects[f"{ws}/{item_id}"] == JPEG
        links = c["viewer"].get(media_url(ws, f"/{item_id}/download")).json()
        assert urlparse(links["downloadUrl"]).path == f"/get/{ws}/{item_id}"
        used = c["viewer"].get(media_url(ws)).json()["usage"]["usedBytes"]
        assert used == len(JPEG)
        # a record given back, then its link used: nothing in the library or the space
        gone = _start(c["editor"], ws)
        assert c["editor"].delete(media_url(ws, f"/{gone['item']['id']}")).status_code == 204
        store.put(gone["upload"]["url"], JPEG)
        body = c["viewer"].get(media_url(ws)).json()
        assert [i["id"] for i in body["items"]] == [item_id] and body["usage"]["usedBytes"] == used
        assert all(k.startswith("uploads/") for k in set(store.objects) - {f"{ws}/{item_id}"})
        # the copy fails: not ready, a later complete finishes it
        late = _start(c["editor"], ws)
        store.put(late["upload"]["url"], JPEG)
        store.fail["copy"] = "ReadTimeoutError"
        r = c["editor"].post(media_url(ws, f"/{late['item']['id']}/complete"))
        assert (r.status_code, code(r)) == (503, "MEDIA_STORE_UNAVAILABLE")
        assert len(c["viewer"].get(media_url(ws)).json()["items"]) == 1
        store.fail = {"delete": "ConnectTimeoutError"}  # copied, but the upload key stays: still ready
        with caplog.at_level(logging.WARNING, logger="bdm.api.media"):
            assert c["editor"].post(media_url(ws, f"/{late['item']['id']}/complete")).status_code == 200
        assert "media upload object delete failed: ConnectTimeoutError" in caplog.text
        assert len(c["viewer"].get(media_url(ws)).json()["items"]) == 2
    with get_session_factory()() as db:
        assert not any(i.storage_key.startswith("uploads/") for i in db.query(MediaItem).filter(MediaItem.status == "ready"))


def test_bytes_swapped_before_the_copy_are_refused_review_r2_l1():
    """Review round 2 L-1: the upload link still lives while `complete` checks and copies; bytes PUT in
    between (same size, other type) are caught on the copy itself. Nothing is kept: no record, no
    library file, no space, and the copy is removed."""
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        started = _start(c["editor"], ws)
        url, item_id = started["upload"]["url"], started["item"]["id"]
        store.put(url, JPEG)
        store.before_copy = lambda: store.put(url, PNG[: len(JPEG)])  # same size, PNG content
        r = c["editor"].post(media_url(ws, f"/{item_id}/complete"))
        assert (r.status_code, code(r)) == (422, "MEDIA_TYPE_MISMATCH"), r.text
        assert ("size", f"{ws}/{item_id}") in store.calls  # the copy was checked, not the upload key only
        assert f"{ws}/{item_id}" not in store.objects
        body = c["viewer"].get(media_url(ws)).json()
        assert body["items"] == [] and body["usage"]["usedBytes"] == 0
        assert c["editor"].post(media_url(ws, f"/{item_id}/complete")).status_code == 404
        # the same swap with the size changed: refused as incomplete, nothing kept
        late = _start(c["editor"], ws)
        store.put(late["upload"]["url"], JPEG)
        store.before_copy = lambda: store.put(late["upload"]["url"], JPEG + b"\x00")
        r = c["editor"].post(media_url(ws, f"/{late['item']['id']}/complete"))
        assert (r.status_code, code(r)) == (409, "MEDIA_UPLOAD_INCOMPLETE"), r.text
        assert f"{ws}/{late['item']['id']}" not in store.objects
        # an untouched upload still completes (copy checked, ready)
        store.before_copy = None
        ok = _start(c["editor"], ws)
        store.put(ok["upload"]["url"], JPEG)
        assert c["editor"].post(media_url(ws, f"/{ok['item']['id']}/complete")).status_code == 200
        assert [i["id"] for i in c["viewer"].get(media_url(ws)).json()["items"]] == [ok["item"]["id"]]
