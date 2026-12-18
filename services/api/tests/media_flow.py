"""Shared steps for spec 0017 media tests (not a test module): a fake media store in place of R2 /
MinIO, sample file heads, and a company with members in each role, made through the real routes."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.main import app
from app.media_store import StoreFailure, get_media_store
from tests.org_flow import active_member, create_workspace, owner_client

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 52
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 56
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 48
MP4 = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 32
MOV = b"\x00\x00\x00\x14ftypqt  \x00\x00\x02\x00qt  " + b"\x00" * 44
PDF = b"%PDF-1.7\n" + b"\x00" * 55


class FakeStore:
    """Holds objects in memory; records every call; a failure can be set per operation."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.fail: dict[str, str] = {}
        self.lock = threading.Lock()
        self.delete_gate: threading.Event | None = None  # set: a delete waits here (review F-4 race test)
        self.delete_entered = threading.Event()
        self.before_copy: Callable[[], None] | None = None  # a PUT landing between check and copy (L-1)

    def _check(self, op: str, key: str) -> None:
        with self.lock:
            self.calls.append((op, key))
        if op in self.fail:
            raise StoreFailure(self.fail[op])

    def presign_put(self, key: str, content_type: str, size: int, expires: int) -> tuple[str, dict[str, str]]:
        self._check("presign_put", key)
        return f"https://store.test/put/{key}?type={content_type}&size={size}&exp={expires}", {
            "Content-Type": content_type
        }

    def presign_get(self, key: str, expires: int, *, filename: str, content_type: str, inline: bool) -> str:
        self._check("presign_get", key)
        return f"https://store.test/get/{key}?exp={expires}&inline={int(inline)}"

    def size(self, key: str) -> int | None:
        self._check("size", key)
        data = self.objects.get(key)
        return None if data is None else len(data)

    def read_start(self, key: str, length: int) -> bytes:
        self._check("read_start", key)
        return self.objects[key][:length]

    def copy(self, source: str, target: str) -> None:
        self._check("copy", source)
        if self.before_copy is not None:
            self.before_copy()
        if source not in self.objects:
            raise StoreFailure("NoSuchKey")
        self.objects[target] = self.objects[source]

    def delete(self, key: str) -> None:
        self._check("delete", key)
        if self.delete_gate is not None:
            self.delete_entered.set()
            self.delete_gate.wait(10)
        self.objects.pop(key, None)

    # what the browser does with a signed PUT
    def put(self, url: str, data: bytes) -> None:
        key = urlparse(url).path.removeprefix("/put/")
        q = parse_qs(urlparse(url).query)
        assert int(q["size"][0]) >= 1
        self.objects[key] = data


@contextmanager
def fake_store(store: FakeStore | None = None) -> Iterator[FakeStore]:
    s = store or FakeStore()
    app.dependency_overrides[get_media_store] = lambda: s
    try:
        yield s
    finally:
        app.dependency_overrides.pop(get_media_store, None)


def company(kind: str = "local_business", name: str = "Lavanta Kafe") -> dict[str, Any]:
    """The owner (manager everywhere) and a manager, an editor and a viewer of one new company."""
    owner = owner_client()
    ws = create_workspace(owner, name, kind)["id"]
    manager, _ = active_member(owner, "ayse@ornek.com", [(ws, "manager")])
    editor, _ = active_member(owner, "mert@ornek.com", [(ws, "editor")])
    viewer, _ = active_member(owner, "izleyici@ornek.com", [(ws, "viewer")])
    return {"ws": ws, "owner": owner, "manager": manager, "editor": editor, "viewer": viewer}


def media_url(ws: str, rest: str = "") -> str:
    return f"/api/workspaces/{ws}/media{rest}"


def upload(
    client: TestClient,
    store: FakeStore,
    ws: str,
    data: bytes,
    *,
    name: str = "kahvalti-tabagi.jpg",
    content_type: str = "image/jpeg",
    size: int | None = None,
    extra: dict[str, Any] | None = None,
) -> Any:
    """Start, PUT to the signed link, complete: the answer of complete (or the first refusal)."""
    body = {"name": name, "sizeBytes": size if size is not None else len(data), "contentType": content_type}
    body.update(extra or {})
    r = client.post(media_url(ws, "/uploads"), json=body)
    if r.status_code != 201:
        return r
    started = r.json()
    store.put(started["upload"]["url"], data)
    return client.post(media_url(ws, f"/{started['item']['id']}/complete"))
