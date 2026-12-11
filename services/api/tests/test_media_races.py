"""Spec 0017 AC-5a (G-8): two uploads at the same moment can never pass the company's 20 GB; one
file completed twice is ready once."""

import threading

from tests.media_flow import JPEG, company, fake_store, media_url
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
