"""Spec 0018 / ADR 0009, ADR 0011 (plan step 3, Revision 2 D-2): the HTTP client against a fake Meta
(httpx.MockTransport).

What is asked for (AC-1 configuration and permissions, AC-5 fields), how answers and errors are read,
and that no token, app secret, app access token or Meta error text leaves the client (AC-3)."""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.instagram_client import HttpInstagramClient, InstagramFailure

APP_ID = "1234567890"
APP_SECRET = "meta-gizli-uygulama-sirri-0018"
CONFIG_ID = "987654321012345"
LONG = "EAAB-sistem-GIZLI-0018-abcdefghijklmnop"
ACCOUNT = "17841400000000001"
GRAPH = "graph.facebook.com"


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_APP_ID", APP_ID)
    monkeypatch.setenv("INSTAGRAM_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("INSTAGRAM_REDIRECT_URI", "http://localhost:3000/api/oauth/instagram/callback")
    monkeypatch.setenv("INSTAGRAM_CONFIG_ID", CONFIG_ID)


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


def test_authorization_url_carries_the_configuration_and_no_scope():
    """AC-1, ADR 0011 madde 1: the permissions come from the Meta configuration; a scope list is never
    sent (Meta refuses one for new apps)."""
    ig, _ = client(lambda r: httpx.Response(500))
    url = ig.authorization_url("durum-123")
    parts = urlparse(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == "https://www.facebook.com/dialog/oauth"
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert query == {
        "client_id": APP_ID,
        "config_id": CONFIG_ID,
        "redirect_uri": "http://localhost:3000/api/oauth/instagram/callback",
        "response_type": "code",
        "override_default_response_type": "true",  # as in Meta's own login URL (O-6, A-9)
        "state": "durum-123",
    }
    assert APP_SECRET not in url
    # VERIFY F-2: the address the web follows only with this exact prefix
    # (apps/web/src/lib/creator-client.ts META_CONSENT_PREFIX)
    assert url.startswith("https://www.facebook.com/dialog/oauth?")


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
    monkeypatch.delenv("INSTAGRAM_CONFIG_ID")  # no configuration → no connection (ADR 0011)
    with pytest.raises(InstagramFailure) as e:
        ig.authorization_url("s")
    assert e.value.code == "INSTAGRAM_UNAVAILABLE"
    monkeypatch.setenv("INSTAGRAM_CONFIG_ID", CONFIG_ID)
    monkeypatch.setenv("INSTAGRAM_REDIRECT_URI", "http://ornek.com/cb")  # plain http only on localhost
    with pytest.raises(InstagramFailure):
        ig.authorization_url("s")


GOOD_DEBUG = {
    "data": {
        "app_id": APP_ID,
        "type": "SYSTEM_USER",
        "is_valid": True,
        "expires_at": 1797000000,
        "scopes": ["instagram_basic", "instagram_manage_insights", "business_management"],
    }
}
ONE_ACCOUNT = {"data": [{"id": ACCOUNT, "username": "thedidivibe"}]}


def _exchange_handler(code_answer: dict | None = None, debug: dict | None = None, accounts: dict | None = None) -> Handler:
    def handle(req: httpx.Request) -> httpx.Response:
        assert req.url.host == GRAPH and req.method == "GET"
        if req.url.path.endswith("/oauth/access_token"):
            return httpx.Response(200, json=code_answer if code_answer is not None else {"access_token": LONG, "token_type": "bearer"})
        if req.url.path.endswith("/debug_token"):
            return httpx.Response(200, json=debug if debug is not None else GOOD_DEBUG)
        if req.url.path.endswith("/me/assigned_instagram_accounts"):
            return httpx.Response(200, json=accounts if accounts is not None else ONE_ACCOUNT)
        return httpx.Response(404)

    return handle


def test_exchange_code_token_permissions_end_and_account():
    """ADR 0011 madde 1–3: code → token; `debug_token` (app access token, this call only) gives the
    permissions and the end; the assigned accounts give the one account."""
    ig, seen = client(_exchange_handler())
    grant = ig.exchange_code("kod-abc#_")
    assert grant.access_token == LONG and grant.user_id == ACCOUNT and grant.username == "thedidivibe"
    assert grant.permissions == {"instagram_basic", "instagram_manage_insights", "business_management"}
    assert grant.expires_at == datetime.fromtimestamp(1797000000, UTC)
    paths = [r.url.path for r in seen]
    assert paths == ["/v27.0/oauth/access_token", "/v27.0/debug_token", "/v27.0/me/assigned_instagram_accounts"]
    code_q = q(seen[0])
    assert code_q == {
        "client_id": APP_ID,
        "client_secret": APP_SECRET,
        "redirect_uri": "http://localhost:3000/api/oauth/instagram/callback",
        "code": "kod-abc",  # a trailing "#_" is not part of the code
    }
    assert q(seen[1]) == {"input_token": LONG, "access_token": f"{APP_ID}|{APP_SECRET}"}
    assert q(seen[2]) == {"fields": "id,username", "access_token": LONG}


def test_a_token_that_never_ends_and_missing_permissions_are_reported():
    never = {"data": {**GOOD_DEBUG["data"], "expires_at": 0, "scopes": ["instagram_basic"]}}
    ig, _ = client(_exchange_handler(debug=never))
    grant = ig.exchange_code("k")
    assert grant.expires_at is None  # R-4a
    assert grant.permissions == {"instagram_basic"}  # the route refuses it (R-3)


def test_more_than_one_account_is_its_own_refusal():
    two = {"data": [{"id": ACCOUNT, "username": "thedidivibe"}, {"id": "17841400000000999", "username": "baska"}]}
    ig, _ = client(_exchange_handler(accounts=two))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_MANY_ACCOUNTS"
    # NIT-6: counted before they are checked; one malformed row does not let the other through
    one_bad = {"data": [{"id": ACCOUNT, "username": "thedidivibe"}, {"id": "17841400000000999"}]}
    ig, _ = client(_exchange_handler(accounts=one_bad))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_MANY_ACCOUNTS"


@pytest.mark.parametrize(
    "kw",
    [
        {"code_answer": {"token_type": "bearer"}},  # no token
        {"debug": {"data": {**GOOD_DEBUG["data"], "is_valid": False}}},
        {"debug": {"data": {**GOOD_DEBUG["data"], "app_id": "999"}}},  # a token of another app
        {"debug": {"data": {**GOOD_DEBUG["data"], "expires_at": "yarin"}}},
        {"debug": {"data": {**GOOD_DEBUG["data"], "expires_at": -1}}},
        {"debug": {"data": {**GOOD_DEBUG["data"], "expires_at": 10**13}}},  # no clock holds it (MINOR-2)
        {"debug": {"data": {**GOOD_DEBUG["data"], "expires_at": True}}},
        {"accounts": {"data": "yok"}},  # a list in an unexpected shape (plan 0022 R-1)
        {"accounts": {"data": [{"id": ACCOUNT}]}},  # no username
    ],
)
def test_exchange_refusals_store_nothing(kw: dict):
    ig, _ = client(_exchange_handler(**kw))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_REJECTED"


def test_exchange_failures_carry_no_secret_or_meta_text():
    ig, _ = client(lambda r: graph_error(100))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_REJECTED"
    for text in (str(e.value), repr(e.value)):
        assert "Gizli" not in text and APP_SECRET not in text


@pytest.mark.parametrize(
    "response,code",
    [
        (graph_error(190), "INSTAGRAM_BROKEN"),
        (graph_error(102), "INSTAGRAM_BROKEN"),
        (graph_error(10, 403), "INSTAGRAM_BROKEN"),  # the route reads #10 on connect as not professional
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
        ig.profile(LONG, ACCOUNT)
    assert e.value.code == code
    assert "Gizli" not in str(e.value) and LONG not in str(e.value)


def test_a_personal_account_keeps_meta_s_code_10():
    """ADR 0011 madde 2: Meta refuses a personal account with #10; the code is kept (never the text)."""
    ig, _ = client(lambda r: graph_error(10, 400, "Access is denied because the instagram account type is not business or creator"))
    with pytest.raises(InstagramFailure) as e:
        ig.profile(LONG, ACCOUNT)
    assert e.value.graph_code == 10
    assert "denied" not in str(e.value)


def test_network_error_is_busy():
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("baglanti yok")

    ig, _ = client(boom)
    with pytest.raises(InstagramFailure) as e:
        ig.profile(LONG, ACCOUNT)
    assert e.value.code == "INSTAGRAM_BUSY"


def test_profile_fields_and_answer():
    def handle(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": ACCOUNT,
                "username": "thedidivibe",
                "biography": "Kahvaltılar",
                "followers_count": 18400,
                "follows_count": 310,
                "media_count": 512,
            },
        )

    ig, seen = client(handle)
    p = ig.profile(LONG, ACCOUNT)
    assert (p.user_id, p.username, p.followers, p.follows, p.media_count) == (ACCOUNT, "thedidivibe", 18400, 310, 512)
    assert p.biography == "Kahvaltılar"
    assert seen[0].url.host == GRAPH and seen[0].url.path == f"/v27.0/{ACCOUNT}"
    # AC-5: the profile asks only for these fields
    assert set(q(seen[0])["fields"].split(",")) == {
        "id", "username", "biography", "followers_count", "follows_count", "media_count"
    }
    # another account's answer is not taken for this one
    ig, _ = client(lambda r: httpx.Response(200, json={"id": "999", "username": "baska"}))
    with pytest.raises(InstagramFailure):
        ig.profile(LONG, ACCOUNT)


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
    posts = ig.recent_posts(LONG, ACCOUNT, 50)
    assert len(posts) == 50
    assert posts[0].caption == "Metin 0" and posts[0].product_type == "REELS" and posts[0].likes == 100
    assert posts[0].posted_at == datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    assert seen[0].url.host == GRAPH and seen[0].url.path == f"/v27.0/{ACCOUNT}/media"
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
    posts = ig.recent_posts(LONG, ACCOUNT, 50)
    assert [p.caption for p in posts] == [None, None]
    assert [p.product_type for p in posts] == [None, None]
    assert set(q(seen[1])["fields"].split(",")) == {"media_type", "timestamp", "like_count", "comments_count", "permalink"}


def test_recent_posts_skips_malformed_items_and_token_errors_propagate():
    bad = [{"media_type": "IMAGE"}, _media(3, permalink="http://insecure"), "x", _media(4)]
    ig, _ = client(lambda r: httpx.Response(200, json={"data": bad}))
    assert [p.permalink for p in ig.recent_posts(LONG, ACCOUNT, 50)] == ["https://www.instagram.com/reel/A4/"]
    ig, _ = client(lambda r: graph_error(190))
    with pytest.raises(InstagramFailure) as e:
        ig.recent_posts(LONG, ACCOUNT, 50)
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
    assert seen[0].url.host == GRAPH and seen[0].url.path == "/v27.0/1789/insights"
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
    """AC-3: the app secret only goes to the code exchange and (as the app access token) to
    `debug_token`, never to a data read."""
    ig, seen = client(_exchange_handler())
    ig.exchange_code("k")
    ig2, seen2 = client(lambda r: httpx.Response(200, json={"id": ACCOUNT, "username": "u"}))
    ig2.profile(LONG, ACCOUNT)
    assert all(APP_SECRET not in str(r.url) and APP_SECRET not in r.content.decode() for r in seen2)
    assert os.environ["INSTAGRAM_APP_SECRET"] == APP_SECRET
    with_secret = [r.url.path for r in seen if APP_SECRET in str(r.url)]
    assert with_secret == ["/v27.0/oauth/access_token", "/v27.0/debug_token"]
    assert json.dumps(str(seen[2].url)).count(APP_SECRET) == 0  # the account read carries only the token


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
        ig.recent_posts(LONG, ACCOUNT, 50, 0.5)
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
    ig, seen = client(_exchange_handler())
    ig.exchange_code("k")
    ig2, seen2 = client(lambda r: httpx.Response(200, json={"id": ACCOUNT, "username": "u"}))
    ig2.profile(LONG, ACCOUNT)
    assert seen and seen2
    assert LONG in str(seen2[0].url)  # the token really is in the URL that would be logged
    for secret in (LONG, APP_SECRET, f"{APP_ID}|{APP_SECRET}"):
        assert secret not in caplog.text, secret


# --- spec 0022 / ADR 0014: the Facebook page --------------------------------------------------------

PAGE = "102030405060708"
PAGE_SCOPES = ["pages_show_list", "pages_read_engagement"]


def _meta_handler(scopes: list[str], accounts: dict | None = None, pages: dict | None = None, debug_status: int = 200) -> Handler:
    debug = {"data": {**GOOD_DEBUG["data"], "scopes": scopes}}

    def handle(req: httpx.Request) -> httpx.Response:
        assert req.url.host == GRAPH and req.method == "GET"
        if req.url.path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": LONG, "token_type": "bearer"})
        if req.url.path.endswith("/debug_token"):
            return httpx.Response(debug_status, json=debug)
        if req.url.path.endswith("/me/assigned_instagram_accounts"):
            return httpx.Response(200, json=accounts if accounts is not None else ONE_ACCOUNT)
        if req.url.path.endswith("/me/assigned_pages"):
            return httpx.Response(200, json=pages if pages is not None else {"data": [{"id": PAGE, "name": "Badem Kahvaltı Evi"}]})
        return httpx.Response(404)

    return handle


def test_exchange_gives_account_and_page():
    """ADR 0014 madde 3: the page comes from `/me/assigned_pages` (id and name only)."""
    ig, seen = client(_meta_handler(["instagram_basic", "instagram_manage_insights", *PAGE_SCOPES]))
    grant = ig.exchange_code("k")
    assert (grant.user_id, grant.username, grant.page_id, grant.page_name) == (ACCOUNT, "thedidivibe", PAGE, "Badem Kahvaltı Evi")
    assert [r.url.path for r in seen][-2:] == ["/v27.0/me/assigned_instagram_accounts", "/v27.0/me/assigned_pages"]
    assert q(seen[-1]) == {"fields": "id,name", "access_token": LONG}


def test_assets_are_read_only_with_their_permission():
    ig, seen = client(_meta_handler(PAGE_SCOPES))
    grant = ig.exchange_code("k")
    assert (grant.user_id, grant.username, grant.page_id) == (None, None, PAGE)  # page only
    assert "/v27.0/me/assigned_instagram_accounts" not in [r.url.path for r in seen]
    ig, seen = client(_meta_handler(["instagram_basic", "instagram_manage_insights"]))
    grant = ig.exchange_code("k")
    assert (grant.user_id, grant.page_id, grant.page_name) == (ACCOUNT, None, None)  # account only
    assert "/v27.0/me/assigned_pages" not in [r.url.path for r in seen]


def test_no_account_and_no_page_is_left_to_the_route():
    """Spec 0022 R-3: none chosen is `none_selected`, decided by the route; the client gives None."""
    ig, _ = client(_meta_handler(["instagram_basic", *PAGE_SCOPES], accounts={"data": []}, pages={"data": []}))
    grant = ig.exchange_code("k")
    assert (grant.user_id, grant.username, grant.page_id, grant.page_name) == (None, None, None, None)


@pytest.mark.parametrize(
    "pages,code",
    [
        ({"data": [{"id": PAGE, "name": "A"}, {"id": "999", "name": "B"}]}, "INSTAGRAM_MANY_PAGES"),
        ({"data": [{"id": PAGE, "name": "A"}, {"id": "999"}]}, "INSTAGRAM_MANY_PAGES"),  # counted first
        ({"data": [{"id": PAGE}]}, "INSTAGRAM_REJECTED"),  # no name
        ({"data": "yok"}, "INSTAGRAM_REJECTED"),  # not a list
    ],
)
def test_page_list_refusals(pages: dict, code: str):
    ig, _ = client(_meta_handler(PAGE_SCOPES, pages=pages))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == code


def test_temporary_failure_on_connect_stays_busy():
    """R-12: "Meta şu an yanıt vermiyor" is its own result; a refusal stays INSTAGRAM_REJECTED."""
    ig, _ = client(_meta_handler(PAGE_SCOPES, debug_status=503))
    with pytest.raises(InstagramFailure) as e:
        ig.exchange_code("k")
    assert e.value.code == "INSTAGRAM_BUSY"


def test_page_followers_read_and_missing_field():
    answers = [{"followers_count": 2350, "id": PAGE}, {"id": PAGE}]
    ig, seen = client(lambda r: httpx.Response(200, json=answers.pop(0)))
    assert ig.page_followers(LONG, PAGE, 5) == 2350
    assert ig.page_followers(LONG, PAGE, 5) is None  # ADR 0014 madde 4: shown as "—"
    assert seen[0].url.path == f"/v27.0/{PAGE}"
    assert q(seen[0]) == {"fields": "followers_count", "access_token": LONG}
    ig, _ = client(lambda r: graph_error(190))
    with pytest.raises(InstagramFailure) as e:
        ig.page_followers(LONG, PAGE, 5)
    assert (e.value.code, e.value.graph_code) == ("INSTAGRAM_BROKEN", 190)
