"""Spec 0017 AC-5a (G-8): two uploads at the same moment can never pass the company's 20 GB; one
file completed twice is ready once."""

import threading

from app.db import get_session_factory
from app.models import MediaItem
from tests.media_flow import JPEG, company, fake_store, media_url, upload
from tests.org_flow import code
from tests.test_media import GB, seed_ready


def test_two_uploads_cannot_pass_quota():
    c = company()
    ws = c["ws"]
    seed_ready(ws, 20 * GB - 100)
    barrier = threading.Barrier(2)
    results: list = [None, None]

    def start(i: int, client) -> None:
        barrier.wait(5)
        results[i] = client.post(
            media_url(ws, "/uploads"), json={"name": f"f{i}.jpg", "sizeBytes": 60, "contentType": "image/jpeg"}
        )

    with fake_store():
        for _ in range(3):  # a few rounds, so the timing varies
            threads = [threading.Thread(target=start, args=(i, cl)) for i, cl in enumerate((c["editor"], c["manager"]))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            assert sorted(r.status_code for r in results) == [201, 409]
            assert [code(r) for r in results if r.status_code == 409] == ["MEDIA_QUOTA_FULL"]
            usage = c["owner"].get(media_url(ws)).json()["usage"]
            assert usage["usedBytes"] == 20 * GB - 40
            winner = next(r for r in results if r.status_code == 201).json()["item"]["id"]
            assert c["owner"].delete(media_url(ws, f"/{winner}")).status_code == 204
            barrier.reset()


def test_complete_twice_ready_once():
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        r = c["editor"].post(media_url(ws, "/uploads"), json={"name": "a.jpg", "sizeBytes": len(JPEG), "contentType": "image/jpeg"})
        started = r.json()
        store.put(started["upload"]["url"], JPEG)
        url = media_url(ws, f"/{started['item']['id']}/complete")
        barrier = threading.Barrier(2)
        out: list = [None, None]

        def complete(i: int, client) -> None:
            barrier.wait(5)
            out[i] = client.post(url)

        threads = [threading.Thread(target=complete, args=(i, cl)) for i, cl in enumerate((c["editor"], c["manager"]))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert [r.status_code for r in out] == [200, 200]
        assert out[0].json()["item"]["id"] == out[1].json()["item"]["id"]
        assert len(c["viewer"].get(media_url(ws)).json()["items"]) == 1


def _deletes(store) -> int:
    return len([op for op, _ in store.calls if op == "delete"])


def test_store_down_sweep_stops_at_first_failure_review_f4():
    """Review F-4: with the store not answering, a list tries one held-back delete, not every one."""
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        ids = [upload(c["editor"], store, ws, JPEG).json()["item"]["id"] for _ in range(3)]
        store.fail["delete"] = "ConnectTimeoutError"
        for item_id in ids:
            assert c["manager"].delete(media_url(ws, f"/{item_id}")).status_code == 204
        before = _deletes(store)
        body = c["viewer"].get(media_url(ws)).json()
        assert body["items"] == [] and body["usage"]["usedBytes"] == 0
        assert _deletes(store) == before + 1
        store.fail.clear()
        c["viewer"].get(media_url(ws))  # the store is back: all three go
        assert store.objects == {}
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0


def test_two_sweeps_at_once_no_error_review_f4():
    """Review F-4: a second request skips the row the first is clearing; no 500, cleared once."""
    c = company()
    ws = c["ws"]
    with fake_store() as store:
        item_id = upload(c["editor"], store, ws, JPEG).json()["item"]["id"]
        store.fail["delete"] = "ConnectTimeoutError"
        assert c["manager"].delete(media_url(ws, f"/{item_id}")).status_code == 204
        store.fail.clear()
        store.delete_gate = threading.Event()
        before = _deletes(store)
        first: list = [None]
        t = threading.Thread(target=lambda: first.__setitem__(0, c["viewer"].get(media_url(ws))))
        t.start()
        assert store.delete_entered.wait(10)  # the first list holds the row, its delete in flight
        second = c["editor"].get(media_url(ws))
        assert second.status_code == 200 and second.json()["items"] == []
        assert _deletes(store) == before + 1  # the second request skipped it
        store.delete_gate.set()
        t.join(30)
        assert first[0].status_code == 200
        assert store.objects == {}
    with get_session_factory()() as db:
        assert db.query(MediaItem).count() == 0
