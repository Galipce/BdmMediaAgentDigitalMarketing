"""Spec 0023 / ADR 0015: the Meta calls content needs beyond reading (plan 0023 steps 3, 8, 11).

Slice 1: the live permission read (ADR 0015 madde 5, plan N-7): `debug_token` tells which
permissions the connection's token holds, so the panel knows whether a channel may publish. It lives here,
not in `instagram_client.py`, so the read-only Instagram client keeps its pinned method set (spec 0022
AC-5 test; plan 0023 A-1). The token travels in the query of `debug_token` exactly as on connect; httpx
never logs below WARNING (main.py), and a failure carries a fixed code only.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Protocol

import httpx

from .config import INSTAGRAM_GRAPH_VERSION, INSTAGRAM_TIMEOUT_SECONDS, get_instagram_oauth
from .instagram_client import API, BUSY_CODES, DEBUG_URL, PERMISSION_CODES, TOKEN_CODES

PERMISSIONS_CACHE_SECONDS = 60.0
PERMISSIONS_TIMEOUT_SECONDS = 8.0
STEP_TIMEOUT_SECONDS = 15.0  # a non-publishing step (container, status, permalink)
PUBLISH_TIMEOUT_SECONDS = 20.0  # a publishing call gets its own fixed time (plan N-4)
RUPLOAD = f"https://rupload.facebook.com/video-upload/{INSTAGRAM_GRAPH_VERSION}"
LIMIT_CODES = {9, 368}  # Meta: publishing limit / temporarily blocked
PUBLISH_LIMIT_CODES = {4, 17, 32, 341, 613, 80002}  # rate limits: a clear refusal on a publishing call
UNCERTAIN_CODES = {1, 2}  # Meta: unknown error, service temporarily unavailable


class MetaPublishFailure(Exception):
    """`code`: META_BUSY (not done, try again later) · META_UNKNOWN (a publishing call whose result is not
    known: timeout, broken connection, 5xx — never retried by itself, ADR 0015 madde 2) · META_BROKEN (the
    token is refused, 190/102) · META_PERMISSION (10/200–299) · META_LIMIT (Meta's publishing limit) ·
    META_REFUSED (any other refusal) · META_UNAVAILABLE (not configured) · META_PAGE_TOKEN (no page token)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class MetaPublishClient(Protocol):
    def permissions(self, token: str) -> frozenset[str]: ...
    def ig_container(self, token: str, ig_user_id: str, params: dict[str, str]) -> str: ...
    def ig_status(self, token: str, container_id: str) -> str: ...
    def ig_publish(self, token: str, ig_user_id: str, container_id: str, timeout: float) -> str: ...
    def ig_permalink(self, token: str, media_id: str) -> str | None: ...
    def page_token(self, token: str, page_id: str) -> str: ...
    def fb_photo(self, page_token: str, page_id: str, url: str, caption: str, *, published: bool, timeout: float) -> str: ...
    def fb_feed(self, page_token: str, page_id: str, message: str, photo_ids: list[str], timeout: float) -> str: ...
    def fb_video_start(self, page_token: str, page_id: str, edge: str) -> str: ...
    def fb_video_upload(self, page_token: str, video_id: str, file_url: str) -> None: ...
    def fb_video_status(self, page_token: str, video_id: str) -> str: ...
    def fb_video_finish(self, page_token: str, page_id: str, edge: str, video_id: str, description: str, timeout: float) -> str: ...
    def fb_photo_story(self, page_token: str, page_id: str, photo_id: str, timeout: float) -> str: ...
    def fb_permalink(self, page_token: str, post_id: str) -> str | None: ...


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

    # --- Facebook page publishing (Meta docs 2026-12-19: pages-api/posts, reels-publishing, page-stories) ---
    # A page token is fetched with the system-user token for every step and never stored (ADR 0015 madde 4).

    def page_token(self, token: str, page_id: str) -> str:
        body = _http(self, "GET", f"{API}/{page_id}", token, STEP_TIMEOUT_SECONDS, publishing=False,
                     params={"fields": "access_token"})
        value = body.get("access_token")
        if not isinstance(value, str) or not value:
            raise MetaPublishFailure("META_PAGE_TOKEN")
        return value

    def fb_photo(self, page_token: str, page_id: str, url: str, caption: str, *, published: bool, timeout: float) -> str:
        """`published=True` is a publishing call (a post); False only uploads a photo for a story or a multi-photo post."""
        data = {"url": url, "published": "true" if published else "false"}
        if caption:
            data["caption"] = caption
        body = _http(self, "POST", f"{API}/{page_id}/photos", page_token, timeout, publishing=published, data=data)
        pid = body.get("post_id") if published else body.get("id")
        pid = pid or body.get("id")
        if not isinstance(pid, str) or not pid:
            raise MetaPublishFailure("META_UNKNOWN" if published else "META_BUSY")
        return pid

    def fb_feed(self, page_token: str, page_id: str, message: str, photo_ids: list[str], timeout: float) -> str:
        data = {"message": message}
        for i, pid in enumerate(photo_ids):
            data[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
        body = _http(self, "POST", f"{API}/{page_id}/feed", page_token, timeout, publishing=True, data=data)
        post = body.get("id")
        if not isinstance(post, str) or not post:
            raise MetaPublishFailure("META_UNKNOWN")
        return post

    def fb_video_start(self, page_token: str, page_id: str, edge: str) -> str:
        """`edge`: video_reels or video_stories; returns the video id."""
        body = _http(self, "POST", f"{API}/{page_id}/{edge}", page_token, STEP_TIMEOUT_SECONDS, publishing=False,
                     data={"upload_phase": "start"})
        vid = body.get("video_id")
        if not isinstance(vid, str) or not vid:
            raise MetaPublishFailure("META_BUSY")
        return vid

    def fb_video_upload(self, page_token: str, video_id: str, file_url: str) -> None:
        """Meta fetches the file from our 1-hour link (`file_url`); the link is a header, never logged."""
        url = f"{RUPLOAD}/{video_id}"
        try:
            with httpx.Client(timeout=STEP_TIMEOUT_SECONDS, transport=self.transport) as c:
                resp = c.post(url, headers={"Authorization": f"OAuth {page_token}", "file_url": file_url})
        except httpx.HTTPError:
            raise MetaPublishFailure("META_BUSY") from None
        if resp.status_code != 200:
            raise _failure(resp, publishing=False)

    def fb_video_status(self, page_token: str, video_id: str) -> str:
        """FINISHED when Meta has the whole file, ERROR when it gave up, else IN_PROGRESS (plan O-3 checks the fields)."""
        body = _http(self, "GET", f"{API}/{video_id}", page_token, STEP_TIMEOUT_SECONDS, publishing=False,
                     params={"fields": "status"})
        status = body.get("status")
        if not isinstance(status, dict):
            return "IN_PROGRESS"
        if status.get("video_status") == "error":
            return "ERROR"
        uploading = status.get("uploading_phase")
        done = isinstance(uploading, dict) and uploading.get("status") == "complete"
        return "FINISHED" if done or status.get("video_status") in ("ready", "upload_complete") else "IN_PROGRESS"

    def fb_video_finish(self, page_token: str, page_id: str, edge: str, video_id: str, description: str, timeout: float) -> str:
        """THE publishing call of a page reel or video story."""
        data = {"upload_phase": "finish", "video_id": video_id}
        if edge == "video_reels":
            data["video_state"] = "PUBLISHED"
            if description:
                data["description"] = description
        body = _http(self, "POST", f"{API}/{page_id}/{edge}", page_token, timeout, publishing=True, data=data)
        if body.get("success") is not True and not body.get("post_id"):
            raise MetaPublishFailure("META_UNKNOWN")
        post = body.get("post_id")
        return post if isinstance(post, str) and post else video_id

    def fb_photo_story(self, page_token: str, page_id: str, photo_id: str, timeout: float) -> str:
        body = _http(self, "POST", f"{API}/{page_id}/photo_stories", page_token, timeout, publishing=True,
                     data={"photo_id": photo_id})
        post = body.get("post_id") or body.get("id")
        if body.get("success") is not True and not post:
            raise MetaPublishFailure("META_UNKNOWN")
        return post if isinstance(post, str) and post else photo_id

    def fb_permalink(self, page_token: str, post_id: str) -> str | None:
        try:
            body = _http(self, "GET", f"{API}/{post_id}", page_token, STEP_TIMEOUT_SECONDS, publishing=False,
                         params={"fields": "permalink_url"})
        except MetaPublishFailure:
            return None
        link = body.get("permalink_url")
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
    if code in PERMISSION_CODES:
        return MetaPublishFailure("META_PERMISSION")
    if code in LIMIT_CODES or (publishing and (resp.status_code == 429 or code in PUBLISH_LIMIT_CODES)):
        return MetaPublishFailure("META_LIMIT")  # Meta said no because of a limit: nothing was posted
    if resp.status_code >= 500 or code in UNCERTAIN_CODES:
        # review round 1 M-3: "unknown error" / "service unavailable" on a publishing call may have posted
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
