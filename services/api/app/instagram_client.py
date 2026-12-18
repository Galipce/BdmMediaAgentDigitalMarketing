"""Spec 0018 / ADR 0009, ADR 0011: the calls from services/api to Meta for the creator's own Instagram.

Instagram API with Unified Login (Revision 2): the consent URL carries the Meta configuration id (no
scope list), the code becomes a business system-user token (never renewed), Meta's `debug_token` says
which permissions and which end it has, `/me/assigned_instagram_accounts` names the one account, and
four reads (profile, the latest posts, 30-day reach, follower demographics) go to graph.facebook.com
with that account's id. Only the fields of spec R-7 are ever asked for; comments, follower names,
messages and media files never are.

Every failure becomes a fixed reason code: INSTAGRAM_UNAVAILABLE (not configured), INSTAGRAM_BROKEN
(the token is invalid, expired or lacks a permission: a manager reconnects), INSTAGRAM_BUSY (rate
limit, temporary error, network, timeout), INSTAGRAM_REJECTED (anything else on connect),
INSTAGRAM_MANY_ACCOUNTS (more than one account given on connect), INSTAGRAM_MANY_PAGES (more than one
Facebook page, spec 0022 R-3). No token, app secret, app access
token, Meta error body, caption or statistic reaches a log, a response or an exception message.

Revision 1 (R-7a): `caption` and `media_product_type` are asked for; when Meta refuses the field list,
the posts are read again without them, and a post without them is still a post. Follower demographics
that Meta does not give are `None`.

Spec 0022 / ADR 0014: the same login may give a Facebook page as well, or only a page. The account is
read only when `instagram_basic` was granted and the page (`/me/assigned_pages`) only when
`pages_show_list` was; none at all is not a refusal here, the route decides (R-3). A temporary failure
on the way stays INSTAGRAM_BUSY so the panel can say "Meta şu an yanıt vermiyor" (R-12).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from .config import INSTAGRAM_GRAPH_VERSION, INSTAGRAM_TIMEOUT_SECONDS, InstagramOAuth, get_instagram_oauth

AUTH_URL = "https://www.facebook.com/dialog/oauth"
API = f"https://graph.facebook.com/{INSTAGRAM_GRAPH_VERSION}"
CODE_URL = f"{API}/oauth/access_token"
DEBUG_URL = f"{API}/debug_token"
ACCOUNTS_URL = f"{API}/me/assigned_instagram_accounts"
PAGES_URL = f"{API}/me/assigned_pages"  # ADR 0014 madde 3; VERIFY O-2

PROFILE_FIELDS = "id,username,biography,followers_count,follows_count,media_count"
POST_FIELDS_FULL = "caption,media_type,media_product_type,timestamp,like_count,comments_count,permalink"
POST_FIELDS_BASE = "media_type,timestamp,like_count,comments_count,permalink"
DEMOGRAPHIC_BREAKDOWNS = ("age", "gender", "country", "city")

# Graph error codes (developers.facebook.com/docs/graph-api/guides/error-handling, rate-limiting)
TOKEN_CODES = {102, 190}
PERMISSION_CODES = {10, *range(200, 300)}
BUSY_CODES = {1, 2, 4, 17, 32, 341, 368, 613, 80002}
FIELD_CODES = {100}
# "(#10) Access is denied because the instagram account type is not business or creator" (ADR 0011)
NOT_PROFESSIONAL_CODE = 10


class InstagramFailure(Exception):
    """`graph_code` is Meta's numeric error code when there was one (never its message)."""

    def __init__(self, code: str, graph_code: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.graph_code = graph_code


@dataclass
class IgGrant:
    """The token, what Meta says it grants and when it ends (None: never), and the one account and/or
    the one page it was given for (ADR 0011 madde 1–3, ADR 0014); None where none was given."""

    access_token: str
    expires_at: datetime | None
    user_id: str | None
    username: str | None
    permissions: frozenset[str]
    page_id: str | None = None
    page_name: str | None = None


@dataclass
class IgProfile:
    user_id: str
    username: str
    biography: str
    followers: int
    follows: int
    media_count: int


@dataclass
class IgPost:
    media_type: str  # IMAGE | VIDEO | CAROUSEL_ALBUM
    product_type: str | None  # FEED | REELS | ...; None when Meta does not give it (R-7a)
    posted_at: datetime
    caption: str | None  # None when Meta does not give it (R-7a)
    likes: int
    comments: int
    permalink: str


Audience = dict[str, list[tuple[str, int]]]  # breakdown → [(label, count)], largest first


class InstagramClient(Protocol):
    def authorization_url(self, state: str) -> str: ...
    def exchange_code(self, code: str) -> IgGrant: ...
    def profile(self, token: str, user_id: str, timeout: float | None = None) -> IgProfile: ...
    def recent_posts(self, token: str, user_id: str, limit: int, timeout: float | None = None) -> list[IgPost]: ...
    def reach(self, token: str, user_id: str, since: datetime, until: datetime, timeout: float | None = None) -> int | None: ...
    def audience(self, token: str, user_id: str, timeout: float | None = None) -> Audience | None: ...
    def page_followers(self, token: str, page_id: str, timeout: float | None = None) -> int | None: ...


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
        # Meta: "2026-12-14T19:00:00+0000"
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

    def _oauth(self) -> InstagramOAuth:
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
            graph_code, reason = _graph_error(resp)
            raise InstagramFailure(reason, graph_code)
        try:
            data = resp.json()
        except ValueError:
            raise InstagramFailure("INSTAGRAM_BUSY") from None
        if not isinstance(data, dict):
            raise InstagramFailure("INSTAGRAM_BUSY")
        return data

    def authorization_url(self, state: str) -> str:
        """ADR 0011 madde 1: the permissions come from the configuration; no `scope` is sent (Meta
        refuses a scope list for new apps). `override_default_response_type=true` is in the login URL
        Meta itself builds for the configuration, so the return carries `code` (plan O-6, A-9)."""
        oauth = self._oauth()
        query = urlencode(
            {
                "client_id": oauth.app_id,
                "config_id": oauth.config_id,
                "redirect_uri": oauth.redirect_uri,
                "response_type": "code",
                "override_default_response_type": "true",
                "state": state,
            }
        )
        return f"{AUTH_URL}?{query}"

    def exchange_code(self, code: str) -> IgGrant:
        """Code → token → what Meta says about it → the one account and/or the one page. Any refusal on
        the way is INSTAGRAM_REJECTED, so are a token of another app and an invalid one; a temporary
        failure is INSTAGRAM_BUSY; more than one account is INSTAGRAM_MANY_ACCOUNTS, more than one page
        INSTAGRAM_MANY_PAGES (R-3). Neither an account nor a page is not a failure here (spec 0022)."""
        oauth = self._oauth()
        code = code.removesuffix("#_")
        try:
            data = self._get(
                CODE_URL,
                {
                    "client_id": oauth.app_id,
                    "client_secret": oauth.app_secret,
                    "redirect_uri": oauth.redirect_uri,
                    "code": code,
                },
            )
        except InstagramFailure as failure:
            raise _on_connect(failure) from None
        token = _str(data.get("access_token"))
        if not token:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        permissions, expires_at = self._inspect(token, oauth)
        user_id, username = self._account(token) if "instagram_basic" in permissions else (None, None)
        page_id, page_name = self._page(token) if "pages_show_list" in permissions else (None, None)
        return IgGrant(
            access_token=token,
            expires_at=expires_at,
            user_id=user_id,
            username=username,
            permissions=permissions,
            page_id=page_id,
            page_name=page_name,
        )

    def _inspect(self, token: str, oauth: InstagramOAuth) -> tuple[frozenset[str], datetime | None]:
        """`debug_token` with the app access token (`id|secret`, this call only): the permissions and
        the end (0 = never). A token of another app or one that is not valid is refused."""
        try:
            data = self._get(DEBUG_URL, {"input_token": token, "access_token": f"{oauth.app_id}|{oauth.app_secret}"})
        except InstagramFailure as failure:
            raise _on_connect(failure) from None
        info = data.get("data")
        if not isinstance(info, dict) or info.get("is_valid") is not True or str(info.get("app_id")) != oauth.app_id:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        scopes = info.get("scopes")
        permissions = frozenset(p for p in scopes if isinstance(p, str)) if isinstance(scopes, list) else frozenset()
        raw_end = info.get("expires_at")
        if not isinstance(raw_end, int) or isinstance(raw_end, bool) or raw_end < 0:
            raise InstagramFailure("INSTAGRAM_REJECTED")
        if raw_end == 0:
            return permissions, None
        try:
            return permissions, datetime.fromtimestamp(raw_end, UTC)
        except (OverflowError, OSError, ValueError):  # an end no clock can hold (review Revision 2 MINOR-2)
            raise InstagramFailure("INSTAGRAM_REJECTED") from None

    def _account(self, token: str) -> tuple[str | None, str | None]:
        return self._one(ACCOUNTS_URL, "username", token, "INSTAGRAM_MANY_ACCOUNTS")

    def _page(self, token: str) -> tuple[str | None, str | None]:
        return self._one(PAGES_URL, "name", token, "INSTAGRAM_MANY_PAGES")

    def _one(self, url: str, name_field: str, token: str, many: str) -> tuple[str | None, str | None]:
        """The one asset of a list (id and its name), or (None, None) when the list is empty. A list in
        an unexpected shape is INSTAGRAM_REJECTED (plan 0022 R-1: nothing is stored)."""
        try:
            data = self._get(url, {"fields": f"id,{name_field}", "access_token": token})
        except InstagramFailure as failure:
            raise _on_connect(failure) from None
        rows = data.get("data")
        if not isinstance(rows, list):
            raise InstagramFailure("INSTAGRAM_REJECTED")
        # counted before they are checked: two are two, even when one is malformed (NIT-6)
        if len(rows) > 1:
            raise InstagramFailure(many)
        if not rows:
            return None, None
        row = rows[0]
        if not isinstance(row, dict) or row.get("id") is None or not _str(row.get(name_field)):
            raise InstagramFailure("INSTAGRAM_REJECTED")
        return str(row["id"]), str(row[name_field])

    def page_followers(self, token: str, page_id: str, timeout: float | None = None) -> int | None:
        """The page's follower count, read when the screen opens and never stored (spec 0022 R-7);
        None when Meta does not give the field (ADR 0014 madde 4, VERIFY O-3)."""
        data = self._get(f"{API}/{page_id}", {"fields": "followers_count", "access_token": token}, _budget(timeout))
        value = data.get("followers_count")
        return _int(value) if isinstance(value, int) and not isinstance(value, bool) else None

    def profile(self, token: str, user_id: str, timeout: float | None = None) -> IgProfile:
        """A personal account is refused by Meta with #10; the caller decides what that means
        (`graph_code` on the failure)."""
        data = self._get(f"{API}/{user_id}", {"fields": PROFILE_FIELDS, "access_token": token}, _budget(timeout))
        got_id = data.get("id")
        username = _str(data.get("username"))
        if got_id is None or str(got_id) != user_id or not username:
            raise InstagramFailure("INSTAGRAM_BUSY")
        return IgProfile(
            user_id=user_id,
            username=username,
            biography=_str(data.get("biography")) or "",
            followers=_int(data.get("followers_count")),
            follows=_int(data.get("follows_count")),
            media_count=_int(data.get("media_count")),
        )

    def recent_posts(self, token: str, user_id: str, limit: int, timeout: float | None = None) -> list[IgPost]:
        end = _budget(timeout)
        try:
            return self._posts(token, user_id, limit, POST_FIELDS_FULL, end)
        except InstagramFailure as failure:
            if failure.code != "INSTAGRAM_REJECTED":
                raise
        # R-7a: the field list itself was refused (caption / media_product_type); read without them
        try:
            return self._posts(token, user_id, limit, POST_FIELDS_BASE, end)
        except InstagramFailure as failure:
            raise InstagramFailure("INSTAGRAM_BUSY" if failure.code == "INSTAGRAM_REJECTED" else failure.code) from None

    def _posts(self, token: str, user_id: str, limit: int, fields: str, end: float | None) -> list[IgPost]:
        posts: list[IgPost] = []
        params = {"fields": fields, "limit": str(limit), "access_token": token}
        url: str | None = f"{API}/{user_id}/media"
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
                    return None  # not given for this account or below 100 followers (R-7, R-7a)
                raise
            counts = _breakdown_counts(data)
            if not counts:
                return None
            result[breakdown] = sorted(counts, key=lambda c: c[1], reverse=True)
        return result


def _on_connect(failure: InstagramFailure) -> InstagramFailure:
    """On connect a temporary failure stays INSTAGRAM_BUSY (R-12); any other is a refusal."""
    return InstagramFailure("INSTAGRAM_BUSY" if failure.code == "INSTAGRAM_BUSY" else "INSTAGRAM_REJECTED")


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
    """FastAPI dependency; tests override it with a fake, so no test calls Meta."""
    return HttpInstagramClient()
