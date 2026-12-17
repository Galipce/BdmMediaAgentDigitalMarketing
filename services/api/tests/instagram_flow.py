"""Shared steps for spec 0018 tests (not a test module): a fake Instagram in place of Meta, the
configuration it needs, and a creator workspace whose Instagram is connected through the real routes."""

import base64
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.ai_client import AIFailure, get_creator_ai_client
from app.clock import now_utc
from app.instagram_client import (
    Audience,
    HttpInstagramClient,
    IgGrant,
    IgPost,
    IgProfile,
    InstagramFailure,
    get_instagram_client,
)
from app.main import app

LONG_TOKEN = "EAAB-sistem-GIZLI-0018-abcdefghijklmnop"  # the business system-user token (ADR 0011)
APP_SECRET = "meta-gizli-uygulama-sirri-0018"
CONFIG_ID = "987654321012345"
TOKEN_KEY = base64.b64encode(bytes(range(32))).decode()
ACCOUNT_ID = "17841400000000001"
USERNAME = "thedidivibe"
BIO = "Ev yapımı kahvaltılar ve hafta sonu rotaları. İş birliği: @menajer.hesabi"
SECRET_CAPTION = "GIZLI-ACIKLAMA-0018"
SIXTY_DAYS = 60 * 24 * 3600


def configure() -> None:
    os.environ["INSTAGRAM_APP_ID"] = "1234567890"
    os.environ["INSTAGRAM_APP_SECRET"] = APP_SECRET
    os.environ["INSTAGRAM_REDIRECT_URI"] = "http://localhost:3000/api/oauth/instagram/callback"
    os.environ["INSTAGRAM_CONFIG_ID"] = CONFIG_ID
    os.environ["EXTERNAL_TOKEN_KEY"] = TOKEN_KEY


def make_posts(n: int, *, captions: bool = True, reels: bool = True, base: datetime | None = None) -> list[IgPost]:
    """n posts, newest first; engagement grows with the index from the oldest (post 0 is the newest)."""
    start = base or datetime(2026, 12, 14, 19, 0, tzinfo=UTC)
    kinds = [("VIDEO", "REELS"), ("CAROUSEL_ALBUM", "FEED"), ("IMAGE", "FEED"), ("VIDEO", "FEED")]
    posts = []
    for i in range(n):
        media_type, product = kinds[i % len(kinds)]
        posts.append(
            IgPost(
                media_type=media_type,
                product_type=product if reels else None,
                posted_at=start - timedelta(days=i),
                caption=(f"{SECRET_CAPTION} {i} menemen tarifi, @arkadas.hesabi ile çektik " + "x" * 600) if captions else None,
                likes=1000 - i * 10,
                comments=50 - (i % 50),
                permalink=f"https://www.instagram.com/p/POST{i}/",
            )
        )
    return posts


DEFAULT_AUDIENCE: Audience = {
    "age": [("25-34", 460), ("18-24", 280), ("35-44", 170), ("45-54", 90)],
    "gender": [("F", 710), ("M", 270), ("U", 20)],
    "country": [("TR", 880), ("DE", 40), ("NL", 30), ("FR", 10)],
    "city": [("Istanbul, Istanbul Province", 410), ("Izmir, Izmir Province", 90), ("Ankara, Ankara Province", 80)],
}


class FakeInstagram:
    """Records every call; answers like Meta (Unified Login, ADR 0011), or raises the code set for that
    call. `expires_in` None gives a token that never ends; `personal` makes the profile read fail with
    Meta's #10; `many_accounts` makes the code exchange name more than one account."""

    def __init__(self) -> None:
        self.account_id = ACCOUNT_ID
        self.username = USERNAME
        self.personal = False
        self.many_accounts = False
        self.expires_in: int | None = SIXTY_DAYS
        self.permissions = frozenset({"instagram_basic", "instagram_manage_insights", "business_management"})
        self.followers = 18400
        self.posts: list[IgPost] = make_posts(50)
        self.reach_value: int | None = 212000
        self.audience_value: Audience | None = DEFAULT_AUDIENCE
        self.exchange_error: str | None = None
        self.profile_error: str | None = None
        self.posts_error: str | None = None
        self.exchanged: list[str] = []
        self.users_read: list[str] = []
        self.tokens_used: list[str] = []
        self.posts_limits: list[int] = []
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self.lock = threading.Lock()

    def authorization_url(self, state: str) -> str:
        # the real URL: the configuration id, never a scope list (AC-1, ADR 0011)
        return HttpInstagramClient().authorization_url(state)

    def exchange_code(self, code: str) -> IgGrant:
        self.exchanged.append(code)
        if self.exchange_error:
            raise InstagramFailure(self.exchange_error)
        if self.many_accounts:
            raise InstagramFailure("INSTAGRAM_MANY_ACCOUNTS")
        ends = None if self.expires_in is None else now_utc() + timedelta(seconds=self.expires_in)
        return IgGrant(
            access_token=LONG_TOKEN,
            expires_at=ends,
            user_id=self.account_id,
            username=self.username,
            permissions=self.permissions,
        )

    def _use(self, token: str) -> None:
        with self.lock:
            self.tokens_used.append(token)

    def profile(self, token: str, user_id: str, timeout: float | None = None) -> IgProfile:
        self._use(token)
        self.users_read.append(user_id)
        if self.personal:
            raise InstagramFailure("INSTAGRAM_BROKEN", 10)
        if self.profile_error:
            raise InstagramFailure(self.profile_error)
        return IgProfile(
            user_id=user_id,
            username=self.username,
            biography=BIO,
            followers=self.followers,
            follows=310,
            media_count=len(self.posts),
        )

    def recent_posts(self, token: str, user_id: str, limit: int, timeout: float | None = None) -> list[IgPost]:
        self._use(token)
        self.users_read.append(user_id)
        self.posts_limits.append(limit)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.posts_error:
            raise InstagramFailure(self.posts_error)
        return list(self.posts[:limit])

    def reach(self, token: str, user_id: str, since: datetime, until: datetime, timeout: float | None = None) -> int | None:
        self._use(token)
        self.users_read.append(user_id)
        assert user_id == self.account_id
        assert until - since == timedelta(days=30)
        return self.reach_value

    def audience(self, token: str, user_id: str, timeout: float | None = None) -> Audience | None:
        self._use(token)
        self.users_read.append(user_id)
        return self.audience_value


@contextmanager
def fake_instagram() -> Iterator[FakeInstagram]:
    configure()
    fake = FakeInstagram()
    app.dependency_overrides[get_instagram_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_instagram_client, None)


def state_of(authorization_url: str) -> str:
    return parse_qs(urlparse(authorization_url).query)["state"][0]


def ig_url(workspace_id: str) -> str:
    return f"/api/workspaces/{workspace_id}/instagram"


def connect(client: Any, workspace_id: str, *, code: str = "kod-123", **params: str) -> Any:
    """Start the consent as `client`, then come back from Instagram WITHOUT the session cookie."""
    start = client.post(f"{ig_url(workspace_id)}/connect")
    assert start.status_code == 200, start.text
    from tests.org_flow import new_client

    query = {"state": state_of(start.json()["authorizationUrl"]), "code": code, **params}
    return new_client().get("/api/oauth/instagram/callback", params=query)


# --- the creator analysis: a fake ai-engine (plan step 6) ------------------------------------------



class FakeCreatorAI:
    """Records every payload; answers a valid analysis for the payload's ranks, or `answer` when set,
    or raises `error`; can hold a call until released, or sleep."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.timeouts: list[float] = []
        self.answer: dict[str, Any] | None = None
        self.error: str | None = None
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self.sleep = 0.0

    def analyze(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        import time

        self.payloads.append(payload)
        self.timeouts.append(timeout)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.sleep:
            time.sleep(self.sleep)
        if self.error:
            raise AIFailure(self.error)
        if self.answer is not None:
            return dict(self.answer)
        ranks = sorted(p["rank"] for p in payload["posts"] if p["rank"] is not None)
        return {
            "niche": "Ev yapımı kahvaltı ve hafta sonu keşifleri.",
            "topics": ["Kahvaltı tarifleri", "Mekân önerileri"],
            "tone": "Samimi ve kısa cümleli.",
            "audience": "Genç yetişkin, büyük şehirlerde." if payload["audience"] is not None else None,
            "categories": ["Kahvaltılık ürünler", "Kahve", "Mutfak gereçleri"],
            "topPosts": [{"rank": r, "why": f"Sıra {r}: güçlü açılış."} for r in ranks],
        }


@contextmanager
def fake_creator_ai() -> Iterator[FakeCreatorAI]:
    fake = FakeCreatorAI()
    app.dependency_overrides[get_creator_ai_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_creator_ai_client, None)


def analysis_url(workspace_id: str) -> str:
    return f"/api/workspaces/{workspace_id}/creator/analysis"
