"""Spec 0018 / ADR 0009 (plan step 3): the HTTP client against a fake Instagram (httpx.MockTransport).

What is asked for (AC-1 permissions, AC-5 fields), how answers and errors are read, and that no token,
app secret or Meta error text leaves the client (AC-3)."""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.instagram_client import HttpInstagramClient, InstagramFailure, is_professional

APP_SECRET = "ig-gizli-uygulama-sirri-0018"
SHORT = "IGQ-kisa-GIZLI-0018"
LONG = "IGQ-uzun-GIZLI-0018-abcdefghijklmnop"
NEW_LONG = "IGQ-yeni-GIZLI-0018-qrstuvwxyz"


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_APP_ID", "1234567890")
    monkeypatch.setenv("INSTAGRAM_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("INSTAGRAM_REDIRECT_URI", "http://localhost:3000/api/oauth/instagram/callback")


Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler) -> tuple[HttpInstagramClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return handler(req)

    return HttpInstagramClient(transport=httpx.MockTransport(record)), seen


def q(req: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(str(req.url)).query).items()}


def graph_error(code: int, status: int = 400, msg: str = "Gizli Meta hata metni") -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": msg, "type": "OAuthException", "code": code}})


def test_authorization_url_asks_only_two_permissions():
    ig, _ = client(lambda r: httpx.Response(500))
    url = ig.authorization_url("durum-123")
    parts = urlparse(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://www.instagram.com/oauth/authorize"
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert set(query["scope"].split(",")) == {"instagram_business_basic", "instagram_business_manage_insights"}
    assert query["state"] == "durum-123"
    assert query["response_type"] == "code"
    assert query["client_id"] == "1234567890"
    assert query["redirect_uri"] == "http://localhost:3000/api/oauth/instagram/callback"
    assert APP_SECRET not in url


def test_unconfigured_is_unavailable(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("INSTAGRAM_APP_SECRET")
    ig, seen = client(lambda r: httpx.Response(200, json={}))
    with pytest.raises(InstagramFailure) as e:
        ig.authorization_url("s")
    assert e.value.code == "INSTAGRAM_UNAVAILABLE"
    with pytest.raises(InstagramFailure):
        ig.exchange_code("k")
    assert seen == []
    monkeypatch.setenv("INSTAGRAM_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("INSTAGRAM_REDIRECT_URI", "http://ornek.com/cb")  # plain http only on localhost
    with pytest.raises(InstagramFailure):
        ig.authorization_url("s")


def _exchange_handler(code_answer: dict, long_answer: dict | None = None) -> Handler:
    def handle(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.instagram.com":
            return httpx.Response(200, json=code_answer)
        if req.url.path == "/access_token":
            return httpx.Response(200, json=long_answer or {"access_token": LONG, "token_type": "bearer", "expires_in": 5183944})
        return httpx.Response(404)

    return handle


@pytest.mark.parametrize(
    "answer",
    [
        {"data": [{"access_token": SHORT, "user_id": "1789", "permissions": "instagram_business_basic,instagram_business_manage_insights"}]},
        {"access_token": SHORT, "user_id": 1789, "permissions": ["instagram_business_basic", "instagram_business_manage_insights"]},
    ],
)
def test_exchange_code_short_then_long(answer: dict):
    ig, seen = client(_exchange_handler(answer))
    grant = ig.exchange_code("kod-abc#_")
    assert grant.access_token == LONG and grant.expires_in == 5183944 and grant.user_id == "1789"
    assert grant.permissions == {"instagram_business_basic", "instagram_business_manage_insights"}
    form = parse_qs(seen[0].content.decode())
    assert form["code"] == ["kod-abc"]  # Instagram's trailing "#_" is not part of the code
    assert form["grant_type"] == ["authorization_code"]
    assert seen[0].method == "POST"
    long_q = q(seen[1])
    assert long_q["grant_type"] == "ig_exchange_token" and long_q["access_token"] == SHORT


def test_exchange_reports_missing_permission_as_granted():
    answer = {"data": [{"access_token": SHORT, "user_id": "1789", "permissions": "instagram_business_basic"}]}
    ig, _ = client(_exchange_handler(answer))
    assert ig.exchange_code("k").permissions == {"instagram_business_basic"}


def test_exchange_failures_carry_no_secret_or_meta_text():
    def bad_code(req: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error_type": "OAuthException", "code": 400, "error_message": "Gizli Meta hata metni"})

    ig, _ = client(bad_code)
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_REJECTED"
    for text in (str(e.value), repr(e.value)):
        assert "Gizli" not in text and APP_SECRET not in text
    ig, _ = client(_exchange_handler({"data": [{"user_id": "1"}]}))
    with pytest.raises(InstagramFailure):
        ig.exchange_code("k")
    ig, _ = client(_exchange_handler({"access_token": SHORT, "user_id": "1"}, {"access_token": LONG}))
    with pytest.raises(InstagramFailure):
        ig.exchange_code("k")  # no expiry: not stored


def test_refresh():
    def handle(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/refresh_access_token"
        assert q(req) == {"grant_type": "ig_refresh_token", "access_token": LONG}
        return httpx.Response(200, json={"access_token": NEW_LONG, "token_type": "bearer", "expires_in": 5184000})

    ig, _ = client(handle)
    assert ig.refresh(LONG) == (NEW_LONG, 5184000)
    ig, _ = client(lambda r: graph_error(190))
    with pytest.raises(InstagramFailure) as e:
        ig.refresh(LONG)
    assert e.value.code == "INSTAGRAM_BROKEN"


@pytest.mark.parametrize(
    "response,code",
    [
        (graph_error(190), "INSTAGRAM_BROKEN"),
        (graph_error(102), "INSTAGRAM_BROKEN"),
        (graph_error(10, 403), "INSTAGRAM_BROKEN"),
        (graph_error(4), "INSTAGRAM_BUSY"),
        (graph_error(17), "INSTAGRAM_BUSY"),
        (graph_error(613), "INSTAGRAM_BUSY"),
        (graph_error(2, 500), "INSTAGRAM_BUSY"),
        (httpx.Response(429), "INSTAGRAM_BUSY"),
        (httpx.Response(502, text="<html>"), "INSTAGRAM_BUSY"),
    ],
)
def test_profile_errors_map_to_fixed_codes(response: httpx.Response, code: str):
    ig, _ = client(lambda r: response)
    with pytest.raises(InstagramFailure) as e:
        ig.profile(LONG)
    assert e.value.code == code
    assert "Gizli" not in str(e.value) and LONG not in str(e.value)


def test_network_error_is_busy():
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("baglanti yok")

    ig, _ = client(boom)
    with pytest.raises(InstagramFailure) as e:
        ig.profile(LONG)
    assert e.value.code == "INSTAGRAM_BUSY"


def test_profile_fields_and_answer():
    def handle(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "user_id": "1789",
                "username": "thedidivibe",
                "account_type": "Media_Creator",
                "biography": "Kahvaltılar",
                "followers_count": 18400,
                "follows_count": 310,
                "media_count": 512,
            },
        )

    ig, seen = client(handle)
    p = ig.profile(LONG)
    assert (p.user_id, p.username, p.followers, p.follows, p.media_count) == ("1789", "thedidivibe", 18400, 310, 512)
    assert p.account_type == "Media_Creator" and p.biography == "Kahvaltılar"
    assert seen[0].url.path.endswith("/me")
    # AC-5: the profile asks only for these fields
    assert set(q(seen[0])["fields"].split(",")) == {
        "user_id", "username", "account_type", "biography", "followers_count", "follows_count", "media_count"
    }


def test_professional_account_types():
    assert is_professional("Business") and is_professional("MEDIA_CREATOR") and is_professional(None)
    assert not is_professional("PERSONAL")


def _media(i: int, **extra) -> dict:
    item = {
        "id": f"179{i}",
        "media_type": "VIDEO",
        "timestamp": f"2026-12-{(i % 28) + 1:02d}T10:00:00+0000",
        "like_count": 100 + i,
        "comments_count": i,
        "permalink": f"https://www.instagram.com/reel/A{i}/",
    }
    item.update(extra)
    return item


def test_recent_posts_fields_limit_and_paging():
    pages = [
        {"data": [_media(i, caption=f"Metin {i}", media_product_type="REELS") for i in range(25)], "paging": {"cursors": {"after": "c1"}}},
        {"data": [_media(i, caption=f"Metin {i}", media_product_type="FEED") for i in range(25, 60)], "paging": {"cursors": {"after": "c2"}}},
    ]

    def handle(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=pages[0] if "after" not in q(req) else pages[1])

    ig, seen = client(handle)
    posts = ig.recent_posts(LONG, 50)
    assert len(posts) == 50
    assert posts[0].caption == "Metin 0" and posts[0].product_type == "REELS" and posts[0].likes == 100
    assert posts[0].posted_at == datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    first, second = q(seen[0]), q(seen[1])
    assert first["limit"] == "50" and second["after"] == "c1" and second["limit"] == "25"
    # AC-5: never comments, children, media files or other people's names
    asked = set(first["fields"].split(","))
    assert asked == {"caption", "media_type", "media_product_type", "timestamp", "like_count", "comments_count", "permalink"}
    assert all("{" not in f for f in asked)


def test_recent_posts_without_caption_fields_when_refused():
    """Revision 1 / R-7a: the field list with caption is refused → read again without it."""

    def handle(req: httpx.Request) -> httpx.Response:
        if "caption" in q(req)["fields"]:
            return graph_error(100)
        return httpx.Response(200, json={"data": [_media(1), _media(2, media_type="IMAGE")]})

    ig, seen = client(handle)
    posts = ig.recent_posts(LONG, 50)
    assert [p.caption for p in posts] == [None, None]
    assert [p.product_type for p in posts] == [None, None]
    assert set(q(seen[1])["fields"].split(",")) == {"media_type", "timestamp", "like_count", "comments_count", "permalink"}


def test_recent_posts_skips_malformed_items_and_token_errors_propagate():
    bad = [{"media_type": "IMAGE"}, _media(3, permalink="http://insecure"), "x", _media(4)]
    ig, _ = client(lambda r: httpx.Response(200, json={"data": bad}))
    assert [p.permalink for p in ig.recent_posts(LONG, 50)] == ["https://www.instagram.com/reel/A4/"]
    ig, _ = client(lambda r: graph_error(190))
    with pytest.raises(InstagramFailure) as e:
        ig.recent_posts(LONG, 50)
    assert e.value.code == "INSTAGRAM_BROKEN"


def test_reach_total_value():
    def handle(req: httpx.Request) -> httpx.Response:
        query = q(req)
        assert query["metric"] == "reach" and query["metric_type"] == "total_value" and query["period"] == "day"
        assert int(query["until"]) - int(query["since"]) == 30 * 24 * 3600
        return httpx.Response(200, json={"data": [{"name": "reach", "period": "day", "total_value": {"value": 212000}}]})

    ig, seen = client(handle)
    until = datetime(2026, 12, 15, tzinfo=UTC)
    since = datetime(2026, 11, 15, tzinfo=UTC)
    assert ig.reach(LONG, "1789", since, until) == 212000
    assert seen[0].url.path.endswith("/1789/insights")
    ig, _ = client(lambda r: graph_error(100))
    assert ig.reach(LONG, "1789", since, until) is None  # R-7a: not given


def test_audience_breakdowns_and_absence():
    answers = {
        "age": [("25-34", 460), ("18-24", 280), ("35-44", 170), ("45-54", 90)],
        "gender": [("F", 710), ("M", 270), ("U", 20)],
        "country": [("TR", 880), ("DE", 40)],
        "city": [("Istanbul, Istanbul Province", 410)],
    }

    def handle(req: httpx.Request) -> httpx.Response:
        query = q(req)
        assert query["metric"] == "follower_demographics" and query["period"] == "lifetime"
        results = [{"dimension_values": [label], "value": v} for label, v in answers[query["breakdown"]]]
        return httpx.Response(
            200,
            json={"data": [{"name": "follower_demographics", "total_value": {"breakdowns": [{"dimension_keys": [query["breakdown"]], "results": results}]}}]},
        )

    ig, seen = client(handle)
    audience = ig.audience(LONG, "1789")
    assert audience is not None
    assert audience["age"][0] == ("25-34", 460) and audience["gender"][0] == ("F", 710)
    assert {q(r)["breakdown"] for r in seen} == {"age", "gender", "country", "city"}
    ig, _ = client(lambda r: graph_error(100))
    assert ig.audience(LONG, "1789") is None  # below 100 followers or not given (R-7, R-7a)
    ig, _ = client(lambda r: httpx.Response(200, json={"data": []}))
    assert ig.audience(LONG, "1789") is None
    ig, _ = client(lambda r: graph_error(4))
    with pytest.raises(InstagramFailure):
        ig.audience(LONG, "1789")


def test_no_secret_in_any_request_but_the_token_calls():
    """AC-3: the app secret only goes to the two token endpoints, never to a data read."""
    answer = {"data": [{"access_token": SHORT, "user_id": "1", "permissions": "instagram_business_basic,instagram_business_manage_insights"}]}
    ig, seen = client(_exchange_handler(answer))
    ig.exchange_code("k")
    ig2, seen2 = client(lambda r: httpx.Response(200, json={"user_id": "1", "username": "u"}))
    ig2.profile(LONG)
    assert all(APP_SECRET not in str(r.url) and APP_SECRET not in r.content.decode() for r in seen2)
    assert os.environ["INSTAGRAM_APP_SECRET"] == APP_SECRET
    assert json.dumps([str(r.url) for r in seen]).count(APP_SECRET) == 1  # the long-lived exchange


def test_one_time_budget_for_every_page():
    """Review round 1 M-1: a read's timeout is its whole budget; slow pages do not each get it again."""
    import time

    def handle(req: httpx.Request) -> httpx.Response:
        time.sleep(0.3)
        n = int(q(req).get("after", "0"))
        return httpx.Response(200, json={"data": [_media(n * 5 + i) for i in range(5)], "paging": {"cursors": {"after": str(n + 1)}}})

    ig, seen = client(handle)
    began = time.monotonic()
    with pytest.raises(InstagramFailure) as exc:
        ig.recent_posts(LONG, 50, 0.5)
    assert exc.value.code == "INSTAGRAM_BUSY"
    # without one budget all 5 pages are read (1.5 s); with it, 2 (or 3 on a slow machine: review 2 I-3)
    assert len(seen) in (2, 3)
    assert time.monotonic() - began < 1.45
    # the same budget runs through the four demographic reads
    def demographics(req: httpx.Request) -> httpx.Response:
        time.sleep(0.3)
        result = {"dimension_values": ["x"], "value": 1}
        bd = {"dimension_keys": [q(req)["breakdown"]], "results": [result]}
        return httpx.Response(200, json={"data": [{"name": "follower_demographics", "total_value": {"breakdowns": [bd]}}]})

    ig, seen = client(demographics)
    with pytest.raises(InstagramFailure):
        ig.audience(LONG, "1789", 0.5)
    assert len(seen) in (2, 3)  # never all 4


def test_http_library_never_logs_the_token_or_secret(caplog: pytest.LogCaptureFixture):
    """Review round 1 L-1: httpx writes the request URL at INFO; the token and the app secret are in the
    query, so the API keeps httpx and httpcore at WARNING whatever the root level is."""
    import logging

    import app.main  # noqa: F401 — the levels are set where the API starts

    caplog.set_level(logging.DEBUG)
    answer = {"data": [{"access_token": SHORT, "user_id": "1", "permissions": "instagram_business_basic,instagram_business_manage_insights"}]}
    ig, seen = client(_exchange_handler(answer))
    ig.exchange_code("k")
    ig2, seen2 = client(lambda r: httpx.Response(200, json={"user_id": "1", "username": "u"}))
    ig2.profile(LONG)
    assert seen and seen2
    assert LONG in str(seen2[0].url)  # the token really is in the URL that would be logged
    for secret in (SHORT, LONG, APP_SECRET):
        assert secret not in caplog.text, secret
