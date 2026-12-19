"""Spec 0023 / ADR 0015: the Meta calls content needs beyond reading (plan 0023 steps 3, 8, 11).

Slice 1: the live permission read (ADR 0015 madde 5, plan N-7): `debug_token` tells which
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
from .instagram_client import API, BUSY_CODES, DEBUG_URL, PERMISSION_CODES, TOKEN_CODES

PERMISSIONS_CACHE_SECONDS = 60.0
PERMISSIONS_TIMEOUT_SECONDS = 8.0
STEP_TIMEOUT_SECONDS = 15.0  # a non-publishing step (container, status, permalink)
PUBLISH_TIMEOUT_SECONDS = 20.0  # a publishing call gets its own fixed time (plan N-4)
LIMIT_CODES = {9, 368}  # Meta: publishing limit / temporarily blocked


class MetaPublishFailure(Exception):
    """`code`: META_BUSY (not done, try again later) · META_UNKNOWN (a publishing call whose result is not
    known: timeout, broken connection, 5xx — never retried by itself, ADR 0015 madde 2) · META_BROKEN (the
    token is refused, 190/102) · META_PERMISSION (10/200–299) · META_LIMIT (Meta's publishing limit) ·
    META_REFUSED (any other refusal) · META_UNAVAILABLE (not configured)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MetaPublishClient(Protocol):
    def permissions(self, token: str) -> frozenset[str]: ...
    def ig_container(self, token: str, ig_user_id: str, params: dict[str, str]) -> str: ...
    def ig_status(self, token: str, container_id: str) -> str: ...
    def ig_publish(self, token: str, ig_user_id: str, container_id: str, timeout: float) -> str: ...
    def ig_permalink(self, token: str, media_id: str) -> str | None: ...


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

    # --- Instagram content publishing (Meta docs 2026-12-19: container → status → media_publish) ---

    def ig_container(self, token: str, ig_user_id: str, params: dict[str, str]) -> str:
        body = _http(self, "POST", f"{API}/{ig_user_id}/media", token, STEP_TIMEOUT_SECONDS, publishing=False, data=params)
        cid = body.get("id")
        if not isinstance(cid, str) or not cid:
            raise MetaPublishFailure("META_BUSY")
        return cid

    def ig_status(self, token: str, container_id: str) -> str:
        body = _http(self, "GET", f"{API}/{container_id}", token, STEP_TIMEOUT_SECONDS, publishing=False,
                     params={"fields": "status_code"})
        status = body.get("status_code")
        return status if isinstance(status, str) else "IN_PROGRESS"

    def ig_publish(self, token: str, ig_user_id: str, container_id: str, timeout: float) -> str:
        """THE publishing call: anything but a clear answer is META_UNKNOWN."""
        body = _http(self, "POST", f"{API}/{ig_user_id}/media_publish", token, timeout, publishing=True,
                     data={"creation_id": container_id})
        mid = body.get("id")
        if not isinstance(mid, str) or not mid:
            raise MetaPublishFailure("META_UNKNOWN")
        return mid

    def ig_permalink(self, token: str, media_id: str) -> str | None:
        try:
            body = _http(self, "GET", f"{API}/{media_id}", token, STEP_TIMEOUT_SECONDS, publishing=False,
                         params={"fields": "permalink"})
        except MetaPublishFailure:
            return None  # a missing link never fails a published post (plan M-1)
        link = body.get("permalink")
        return link if isinstance(link, str) and link.startswith("https://") and len(link) <= 500 else None


def _failure(resp: httpx.Response, *, publishing: bool) -> MetaPublishFailure:
    """A Graph error mapped to a fixed code; the message is never read out."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    err = data.get("error") if isinstance(data, dict) else None
    code = err.get("code") if isinstance(err, dict) else None
    if code in TOKEN_CODES or resp.status_code == 401:
        return MetaPublishFailure("META_BROKEN")
    if code in LIMIT_CODES:
        return MetaPublishFailure("META_LIMIT")
    if code in PERMISSION_CODES:
        return MetaPublishFailure("META_PERMISSION")
    if resp.status_code >= 500:
        return MetaPublishFailure("META_UNKNOWN" if publishing else "META_BUSY")
    if resp.status_code == 429 or code in BUSY_CODES:
        return MetaPublishFailure("META_BUSY")
    return MetaPublishFailure("META_REFUSED")


def _http(client: HttpMetaPublishClient, method: str, url: str, token: str, timeout: float, *, publishing: bool,
          data: dict[str, str] | None = None, params: dict[str, str] | None = None) -> dict:
    """The token travels in the Authorization header, never in the URL (plan 0023 Files: token not in URL)."""
    try:
        with httpx.Client(timeout=timeout, transport=client.transport) as c:
            resp = c.request(method, url, data=data, params=params, headers={"Authorization": f"OAuth {token}"})
    except httpx.HTTPError:
        raise MetaPublishFailure("META_UNKNOWN" if publishing else "META_BUSY") from None
    if resp.status_code != 200:
        raise _failure(resp, publishing=publishing)
    try:
        body = resp.json()
    except ValueError:
        raise MetaPublishFailure("META_UNKNOWN" if publishing else "META_BUSY") from None
    if not isinstance(body, dict):
        raise MetaPublishFailure("META_UNKNOWN" if publishing else "META_BUSY")
    return body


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
