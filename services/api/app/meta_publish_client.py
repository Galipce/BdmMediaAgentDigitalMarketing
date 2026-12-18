"""Spec 0023 / ADR 0015: the Meta calls content needs beyond reading (plan 0023 steps 3, 8, 11).

Slice 1 holds only the live permission read (ADR 0015 madde 5, plan N-7): `debug_token` tells which
permissions the connection's token holds, so the panel knows whether a channel may publish. It lives here,
not in `instagram_client.py`, so the read-only Instagram client keeps its pinned method set (spec 0022
AC-5 test; plan 0023 A-1). The token travels in the query of `debug_token` exactly as on connect; httpx
never logs below WARNING (main.py), and a failure carries a fixed code only.
"""

from __future__ import annotations

import threading
import time
from typing import Protocol

import httpx

from .config import INSTAGRAM_TIMEOUT_SECONDS, get_instagram_oauth
from .instagram_client import DEBUG_URL, BUSY_CODES

PERMISSIONS_CACHE_SECONDS = 60.0
PERMISSIONS_TIMEOUT_SECONDS = 8.0


class MetaPublishFailure(Exception):
    """`code`: META_BUSY (try again later) · META_REFUSED (the token is not usable) · META_UNAVAILABLE."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MetaPublishClient(Protocol):
    def permissions(self, token: str) -> frozenset[str]: ...


class HttpMetaPublishClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def permissions(self, token: str) -> frozenset[str]:
        oauth = get_instagram_oauth()
        if oauth is None:
            raise MetaPublishFailure("META_UNAVAILABLE")
        try:
            with httpx.Client(timeout=min(PERMISSIONS_TIMEOUT_SECONDS, INSTAGRAM_TIMEOUT_SECONDS), transport=self.transport) as c:
                resp = c.get(DEBUG_URL, params={"input_token": token, "access_token": f"{oauth.app_id}|{oauth.app_secret}"})
        except httpx.HTTPError:
            raise MetaPublishFailure("META_BUSY") from None
        try:
            data = resp.json()
        except ValueError:
            raise MetaPublishFailure("META_BUSY") from None
        if resp.status_code != 200:
            err = data.get("error") if isinstance(data, dict) else None
            code = err.get("code") if isinstance(err, dict) else None
            busy = resp.status_code == 429 or resp.status_code >= 500 or code in BUSY_CODES
            raise MetaPublishFailure("META_BUSY" if busy else "META_REFUSED")
        info = data.get("data") if isinstance(data, dict) else None
        if not isinstance(info, dict) or info.get("is_valid") is not True or str(info.get("app_id")) != oauth.app_id:
            raise MetaPublishFailure("META_REFUSED")
        scopes = info.get("scopes")
        return frozenset(p for p in scopes if isinstance(p, str)) if isinstance(scopes, list) else frozenset()


class PermissionCache:
    """Plan N-7: at most one `debug_token` per company and connection every 60 s, in this process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[tuple[str, str], tuple[float, frozenset[str]]] = {}

    def get(self, key: tuple[str, str]) -> frozenset[str] | None:
        with self._lock:
            hit = self._items.get(key)
            if hit is None or time.monotonic() - hit[0] > PERMISSIONS_CACHE_SECONDS:
                return None
            return hit[1]

    def put(self, key: tuple[str, str], value: frozenset[str]) -> None:
        with self._lock:
            self._items[key] = (time.monotonic(), value)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


permission_cache = PermissionCache()


def get_meta_publish_client() -> MetaPublishClient:
    return HttpMetaPublishClient()
