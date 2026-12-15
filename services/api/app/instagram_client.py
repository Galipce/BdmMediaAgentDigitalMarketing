"""Spec 0018 / ADR 0009: the calls from services/api to Instagram for the creator's own account.

Instagram API with Instagram Login: the consent URL, code → short-lived → long-lived token, renewal,
and four reads (profile, the latest posts, 30-day reach, follower demographics). Only the fields of
spec R-7 are ever asked for; comments, follower names, messages and media files never are.

Every failure becomes a fixed reason code: INSTAGRAM_UNAVAILABLE (not configured), INSTAGRAM_BROKEN
(the token is invalid, expired or lacks a permission: a manager reconnects), INSTAGRAM_BUSY (rate
limit, temporary error, network, timeout), INSTAGRAM_REJECTED (anything else on connect). No token,
app secret, Meta error body, caption or statistic reaches a log, a response or an exception message.

Revision 1 (R-7a): Meta's reference marks `caption` and `media_product_type` as Facebook-Login only.
They are asked for; when Instagram refuses the field list, the posts are read again without them, and
a post without them is still a post. Follower demographics that Instagram does not give are `None`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from .config import INSTAGRAM_GRAPH_VERSION, INSTAGRAM_SCOPES, INSTAGRAM_TIMEOUT_SECONDS, get_instagram_oauth

AUTH_URL = "https://www.instagram.com/oauth/authorize"
CODE_URL = "https://api.instagram.com/oauth/access_token"
GRAPH = "https://graph.instagram.com"
LONG_TOKEN_URL = f"{GRAPH}/access_token"
REFRESH_URL = f"{GRAPH}/refresh_access_token"
API = f"{GRAPH}/{INSTAGRAM_GRAPH_VERSION}"

PROFILE_FIELDS = "user_id,username,account_type,biography,followers_count,follows_count,media_count"
POST_FIELDS_FULL = "caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink"
POST_FIELDS_BASE = "media_type,timestamp,like_count,comments_count,permalink"
PROFESSIONAL = {"business", "media_creator", "creator"}
DEMOGRAPHIC_BREAKDOWNS = ("age", "gender", "country", "city")

# Graph error codes (developers.facebook.com/docs/graph-api/guides/error-handling, rate-limiting)
TOKEN_CODES = {102, 190}
PERMISSION_CODES = {10, *range(200, 300)}
BUSY_CODES = {1, 2, 4, 17, 32, 341, 368, 613, 80002}
FIELD_CODES = {100}


class InstagramFailure(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class IgGrant:
    """The long-lived token and what Instagram granted (the code exchange's own answer)."""

    access_token: str
    expires_in: int
    user_id: str
    permissions: frozenset[str]


@dataclass
class IgProfile:
    user_id: str
    username: str
    account_type: str | None
    biography: str
    followers: int
    follows: int
    media_count: int


@dataclass
class IgPost:
    media_type: str  # IMAGE | VIDEO | CAROUSEL_ALBUM
    product_type: str | None  # FEED | REELS | ...; None when Instagram does not give it (R-7a)
    posted_at: datetime
    caption: str | None  # None when Instagram does not give it (R-7a)
    likes: int
    comments: int
    permalink: str


Audience = dict[str, list[tuple[str, int]]]  # breakdown → [(label, count)], largest first


class InstagramClient(Protocol):
    def authorization_url(self, state: str) -> str: ...
    def exchange_code(self, code: str) -> IgGrant: ...
    def refresh(self, token: str) -> tuple[str, int]: ...
    def profile(self, token: str, timeout: float | None = None) -> IgProfile: ...
    def recent_posts(self, token: str, limit: int, timeout: float | None = None) -> list[IgPost]: ...
    def reach(self, token: str, user_id: str, since: datetime, until: datetime, timeout: float | None = None) -> int | None: ...
    def audience(self, token: str, user_id: str, timeout: float | None = None) -> Audience | None: ...


def is_professional(account_type: str | None) -> bool:
    """Instagram Login serves professional accounts only; an account type it names that is not one
    of them is refused (R-3). No type in the answer counts as professional (Instagram let it in)."""
    return account_type is None or account_type.strip().lower() in PROFESSIONAL


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _graph_error(resp: httpx.Response) -> tuple[int | None, str]:
    """The Graph error code and the reason code it maps to; the message is never read out."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    err = data.get("error") if isinstance(data, dict) else None
    code = err.get("code") if isinstance(err, dict) else None
    code = code if isinstance(code, int) else None
    if resp.status_code == 429 or resp.status_code >= 500 or code in BUSY_CODES:
        return code, "INSTAGRAM_BUSY"
    if code in TOKEN_CODES or code in PERMISSION_CODES or resp.status_code == 401:
        return code, "INSTAGRAM_BROKEN"
    if isinstance(err, dict) and err.get("type") == "OAuthException" and code is None:
        return code, "INSTAGRAM_BROKEN"
    return code, "INSTAGRAM_REJECTED"


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        # Instagram: "2026-12-14T19:00:00+0000"
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None


def _budget(timeout: float | None) -> float | None:
    """A read's `timeout` is its whole budget (review round 1 M-1): every request in it, pages and the
    field fallback included, shares one end time instead of each getting the full amount."""
    return None if timeout is None else time.monotonic() + timeout


def _left(end: float | None) -> float | None:
    if end is None:
        return None
    left = end - time.monotonic()
    if left <= 0:
        raise InstagramFailure("INSTAGRAM_BUSY")  # the caller's 90 s turns this into ANALYSIS_TIMEOUT
    return left


class HttpInstagramClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def _oauth(self):
        oauth = get_instagram_oauth()
        if oauth is None:
            raise InstagramFailure("INSTAGRAM_UNAVAILABLE")
        return oauth

    def _send(self, method: str, url: str, timeout: float | None, **kw: Any) -> httpx.Response:
        limit = INSTAGRAM_TIMEOUT_SECONDS if timeout is None else max(0.1, min(timeout, INSTAGRAM_TIMEOUT_SECONDS))
        try:
            with httpx.Client(timeout=limit, transport=self.transport) as client:
                return client.request(method, url, **kw)
        except httpx.HTTPError:
            raise InstagramFailure("INSTAGRAM_BUSY") from None

    def _get(self, url: str, params: dict[str, str], end: float | None = None) -> dict[str, Any]:
        resp = self._send("GET", url, _left(end), params=params)
        if resp.status_code != 200:
            raise InstagramFailure(_graph_error(resp)[1])
        try:
            data = resp.json()
        except ValueError:
            raise InstagramFailure("INSTAGRAM_BUSY") from None
        if not isinstance(data, dict):
            raise InstagramFailure("INSTAGRAM_BUSY")
        return data

    def authorization_url(self, state: str) -> str:
        oauth = self._oauth()
        query = urlencode(
            {
                "client_id": oauth.app_id,
                "redirect_uri": oauth.redirect_uri,
                "response_type": "code",
                "scope": ",".join(INSTAGRAM_SCOPES),
                "state": state,
                "enable_fb_login": "false",
                "force_reauth": "true",
            }
        )
        return f"{AUTH_URL}?{query}"

    def exchange_code(self, code: str) -> IgGrant:
        oauth = self._oauth()
        code = code.removesuffix("#_")
        resp = self._send(
            "POST",
            CODE_URL,
            None,
            data={
                "client_id": oauth.app_id,
                "client_secret": oauth.app_secret,
                "grant_type": "authorization_code",
                "redirect_uri": oauth.redirect_uri,
                "code": code,
            },
        )
        if resp.status_code != 200:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        try:
            data = resp.json()
        except ValueError:
            raise InstagramFailure("INSTAGRAM_REJECTED") from None
        # the documented answer is wrapped in "data": [...]; a flat answer is read the same way
        if isinstance(data, dict) and isinstance(data.get("data"), list) and data["data"]:
            data = data["data"][0]
        if not isinstance(data, dict):
            raise InstagramFailure("INSTAGRAM_REJECTED")
        short, user_id = _str(data.get("access_token")), data.get("user_id")
        raw_perms = data.get("permissions")
        if isinstance(raw_perms, str):
            perms = frozenset(p.strip() for p in raw_perms.split(",") if p.strip())
        elif isinstance(raw_perms, list):
            perms = frozenset(p for p in raw_perms if isinstance(p, str))
        else:
            perms = frozenset()
        if not short or user_id is None:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        long = self._get(
            LONG_TOKEN_URL,
            {"grant_type": "ig_exchange_token", "client_secret": oauth.app_secret, "access_token": short},
        )
        token, expires = _str(long.get("access_token")), long.get("expires_in")
        if not token or not isinstance(expires, int) or expires <= 0:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        return IgGrant(access_token=token, expires_in=expires, user_id=str(user_id), permissions=perms)

    def refresh(self, token: str) -> tuple[str, int]:
        self._oauth()
        data = self._get(REFRESH_URL, {"grant_type": "ig_refresh_token", "access_token": token})
        new, expires = _str(data.get("access_token")), data.get("expires_in")
        if not new or not isinstance(expires, int) or expires <= 0:
            raise InstagramFailure("INSTAGRAM_BROKEN")
        return new, expires

    def profile(self, token: str, timeout: float | None = None) -> IgProfile:
        data = self._get(f"{API}/me", {"fields": PROFILE_FIELDS, "access_token": token}, _budget(timeout))
        if isinstance(data.get("data"), list) and data["data"] and isinstance(data["data"][0], dict):
            data = data["data"][0]
        user_id = data.get("user_id") or data.get("id")
        username = _str(data.get("username"))
        if user_id is None or not username:
            raise InstagramFailure("INSTAGRAM_BUSY")
        return IgProfile(
            user_id=str(user_id),
            username=username,
            account_type=_str(data.get("account_type")),
            biography=_str(data.get("biography")) or "",
            followers=_int(data.get("followers_count")),
            follows=_int(data.get("follows_count")),
            media_count=_int(data.get("media_count")),
        )

    def recent_posts(self, token: str, limit: int, timeout: float | None = None) -> list[IgPost]:
        end = _budget(timeout)
        try:
            return self._posts(token, limit, POST_FIELDS_FULL, end)
        except InstagramFailure as failure:
            if failure.code != "INSTAGRAM_REJECTED":
                raise
        # R-7a: the field list itself was refused (caption / media_product_type); read without them
        try:
            return self._posts(token, limit, POST_FIELDS_BASE, end)
        except InstagramFailure as failure:
            raise InstagramFailure("INSTAGRAM_BUSY" if failure.code == "INSTAGRAM_REJECTED" else failure.code) from None

    def _posts(self, token: str, limit: int, fields: str, end: float | None) -> list[IgPost]:
        posts: list[IgPost] = []
        params = {"fields": fields, "limit": str(limit), "access_token": token}
        url: str | None = f"{API}/me/media"
        pages = 0
        while url is not None and len(posts) < limit and pages < 5:
            data = self._get(url, params, end)
            pages += 1
            for item in data.get("data") or []:
                post = self._post(item)
                if post is not None and len(posts) < limit:
                    posts.append(post)
            paging = data.get("paging")
            cursors = paging.get("cursors") if isinstance(paging, dict) else None
            after = cursors.get("after") if isinstance(cursors, dict) else None
            if isinstance(after, str) and after and len(data.get("data") or []) > 0:
                params = {"fields": fields, "limit": str(limit - len(posts)), "access_token": token, "after": after}
            else:
                url = None
        return posts

    @staticmethod
    def _post(item: Any) -> IgPost | None:
        if not isinstance(item, dict):
            return None
        media_type, posted, permalink = _str(item.get("media_type")), _parse_time(item.get("timestamp")), _str(item.get("permalink"))
        if media_type is None or posted is None or permalink is None or not permalink.startswith("https://"):
            return None
        return IgPost(
            media_type=media_type,
            product_type=_str(item.get("media_product_type")),
            posted_at=posted,
            caption=_str(item.get("caption")),
            likes=_int(item.get("like_count")),
            comments=_int(item.get("comments_count")),
            permalink=permalink,
        )

    def reach(self, token: str, user_id: str, since: datetime, until: datetime, timeout: float | None = None) -> int | None:
        try:
            data = self._get(
                f"{API}/{user_id}/insights",
                {
                    "metric": "reach",
                    "period": "day",
                    "metric_type": "total_value",
                    "since": str(int(since.timestamp())),
                    "until": str(int(until.timestamp())),
                    "access_token": token,
                },
                _budget(timeout),
            )
        except InstagramFailure as failure:
            if failure.code == "INSTAGRAM_REJECTED":
                return None  # the metric is not given for this account (R-7a)
            raise
        for row in data.get("data") or []:
            if isinstance(row, dict) and row.get("name") == "reach":
                total = row.get("total_value")
                if isinstance(total, dict) and isinstance(total.get("value"), int):
                    return _int(total["value"])
        return None

    def audience(self, token: str, user_id: str, timeout: float | None = None) -> Audience | None:
        result: Audience = {}
        end = _budget(timeout)
        for breakdown in DEMOGRAPHIC_BREAKDOWNS:
            try:
                data = self._get(
                    f"{API}/{user_id}/insights",
                    {
                        "metric": "follower_demographics",
                        "period": "lifetime",
                        "timeframe": "last_30_days",
                        "breakdown": breakdown,
                        "metric_type": "total_value",
                        "access_token": token,
                    },
                    end,
                )
            except InstagramFailure as failure:
                if failure.code == "INSTAGRAM_REJECTED":
                    return None  # not given with Instagram Login or below 100 followers (R-7, R-7a)
                raise
            counts = _breakdown_counts(data)
            if not counts:
                return None
            result[breakdown] = sorted(counts, key=lambda c: c[1], reverse=True)
        return result


def _breakdown_counts(data: dict[str, Any]) -> list[tuple[str, int]]:
    """[(label, count)] from a total_value answer with one breakdown; the label is the last dimension
    value (the first may be the timeframe)."""
    counts: list[tuple[str, int]] = []
    for row in data.get("data") or []:
        total = row.get("total_value") if isinstance(row, dict) else None
        breakdowns = total.get("breakdowns") if isinstance(total, dict) else None
        for bd in breakdowns if isinstance(breakdowns, list) else []:
            results = bd.get("results") if isinstance(bd, dict) else None
            for res in results if isinstance(results, list) else []:
                values = res.get("dimension_values") if isinstance(res, dict) else None
                if isinstance(values, list) and values and isinstance(values[-1], str):
                    counts.append((values[-1], _int(res.get("value"))))
    return counts


def get_instagram_client() -> InstagramClient:
    """FastAPI dependency; tests override it with a fake, so no test calls Instagram."""
    return HttpInstagramClient()

