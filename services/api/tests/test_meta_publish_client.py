"""Spec 0023 / ADR 0015 (plan 0023 steps 3, 8, 11; review round 1 H-1): the publishing client against a
fake Meta (httpx.MockTransport).

The token travels in the Authorization header and never in a URL; every Graph answer maps to a fixed code;
a publishing call whose answer is not clear is META_UNKNOWN (ADR 0015 madde 2) while a non-publishing step
is META_BUSY; links Meta returns are accepted only as short https links; Meta's error text never leaves."""

import json
from collections.abc import Callable
from urllib.parse import parse_qs

import httpx
import pytest

from app.meta_publish_client import HttpMetaPublishClient, MetaPublishFailure

APP_ID = "1234567890"
APP_SECRET = "meta-gizli-uygulama-sirri-0023"
TOKEN = "EAAB-sistem-GIZLI-0023-abcdefghijklmnop"
PAGE_TOKEN = "EAAB-sayfa-GIZLI-0023-qrstuvwxyz"
LINK = "https://depo.test/get/abc?exp=3600&sig=GIZLI-IMZA"
IG = "17841400000000001"
PAGE = "100000000000001"

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_APP_ID", APP_ID)
    monkeypatch.setenv("INSTAGRAM_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("INSTAGRAM_REDIRECT_URI", "http://localhost:3000/api/oauth/instagram/callback")
    monkeypatch.setenv("INSTAGRAM_CONFIG_ID", "987654321012345")


def client(handler: Handler) -> tuple[HttpMetaPublishClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return handler(req)

    return HttpMetaPublishClient(transport=httpx.MockTransport(record)), seen


def answer(body: dict | list | str, status: int = 200) -> Handler:
    def handle(req: httpx.Request) -> httpx.Response:
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    return handle


def graph_error(code: int, status: int = 400) -> Handler:
    return answer({"error": {"message": "Gizli Meta hata metni", "type": "OAuthException", "code": code}}, status)


def form(req: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(req.content.decode()).items()}


def failure_code(call: Callable[[], object]) -> str:
    with pytest.raises(MetaPublishFailure) as info:
        call()
    assert "Gizli Meta" not in str(info.value)
    return info.value.code


# One non-publishing step and one publishing call of each channel, used across the mapping tests.
def step(c: HttpMetaPublishClient) -> object:
    return c.ig_container(TOKEN, IG, {"image_url": LINK})


def publish(c: HttpMetaPublishClient) -> object:
    return c.ig_publish(TOKEN, IG, "c1", 20.0)


def page_publish(c: HttpMetaPublishClient) -> object:
    return c.fb_photo(PAGE_TOKEN, PAGE, LINK, "Metin", published=True, timeout=20.0)


def test_token_only_in_the_authorization_header():
    c, seen = client(answer({"id": "c1"}))
    assert c.ig_container(TOKEN, IG, {"image_url": LINK, "caption": "Metin"}) == "c1"
    c.ig_publish(TOKEN, IG, "c1", 20.0)
    c.fb_photo(PAGE_TOKEN, PAGE, LINK, "Metin", published=True, timeout=20.0)
    for req in seen:
        assert TOKEN not in str(req.url) and PAGE_TOKEN not in str(req.url)
        assert req.headers["Authorization"] in (f"OAuth {TOKEN}", f"OAuth {PAGE_TOKEN}")
    assert str(seen[0].url).endswith(f"/{IG}/media") and form(seen[0])["caption"] == "Metin"
    assert form(seen[1]) == {"creation_id": "c1"}
    assert form(seen[2])["published"] == "true" and str(seen[2].url).endswith(f"/{PAGE}/photos")


@pytest.mark.parametrize("make", [step, publish, page_publish])
def test_token_refused_is_broken(make):
    for code in (190, 102):
        assert failure_code(lambda code=code: make(client(graph_error(code))[0])) == "META_BROKEN"
    assert failure_code(lambda: make(client(answer({}, 401))[0])) == "META_BROKEN"


@pytest.mark.parametrize("code", [10, 200, 299])
def test_permission_codes(code):
    assert failure_code(lambda: publish(client(graph_error(code))[0])) == "META_PERMISSION"
    assert failure_code(lambda: step(client(graph_error(code))[0])) == "META_PERMISSION"


@pytest.mark.parametrize("code", [9, 368])
def test_publishing_limit_codes(code):
    assert failure_code(lambda: publish(client(graph_error(code))[0])) == "META_LIMIT"
    assert failure_code(lambda: step(client(graph_error(code))[0])) == "META_LIMIT"


@pytest.mark.parametrize("code", [4, 17, 32, 341, 613, 80002])
def test_rate_limits_are_a_clear_no_on_publishing_and_busy_on_a_step(code):
    assert failure_code(lambda: publish(client(graph_error(code))[0])) == "META_LIMIT"
    assert failure_code(lambda: step(client(graph_error(code))[0])) == "META_BUSY"


def test_429():
    assert failure_code(lambda: publish(client(answer({}, 429))[0])) == "META_LIMIT"
    assert failure_code(lambda: step(client(answer({}, 429))[0])) == "META_BUSY"


@pytest.mark.parametrize("code", [1, 2])
def test_uncertain_codes_are_unknown_on_publishing(code):
    """Review round 1 M-3: Meta's "unknown error" on a publishing call may have posted."""
    assert failure_code(lambda: publish(client(graph_error(code))[0])) == "META_UNKNOWN"
    assert failure_code(lambda: page_publish(client(graph_error(code))[0])) == "META_UNKNOWN"
    assert failure_code(lambda: step(client(graph_error(code))[0])) == "META_BUSY"


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors(status):
    assert failure_code(lambda: publish(client(answer({}, status))[0])) == "META_UNKNOWN"
    assert failure_code(lambda: step(client(answer({}, status))[0])) == "META_BUSY"


def test_other_refusal():
    assert failure_code(lambda: publish(client(graph_error(100))[0])) == "META_REFUSED"
    assert failure_code(lambda: step(client(graph_error(100))[0])) == "META_REFUSED"


@pytest.mark.parametrize("exc", [httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError])
def test_no_answer(exc):
    def boom(req: httpx.Request) -> httpx.Response:
        raise exc("ağ yok", request=req)

    assert failure_code(lambda: publish(client(boom)[0])) == "META_UNKNOWN"
    assert failure_code(lambda: page_publish(client(boom)[0])) == "META_UNKNOWN"
    assert failure_code(lambda: step(client(boom)[0])) == "META_BUSY"


@pytest.mark.parametrize("body", ["<html>", [], {}, {"id": ""}, {"id": 5}])
def test_publish_without_a_clear_id_is_unknown(body):
    assert failure_code(lambda: publish(client(answer(body))[0])) == "META_UNKNOWN"
    assert failure_code(lambda: c_feed(client(answer(body))[0])) == "META_UNKNOWN"
    assert failure_code(lambda: step(client(answer(body))[0])) == "META_BUSY"


def c_feed(c: HttpMetaPublishClient) -> object:
    return c.fb_feed(PAGE_TOKEN, PAGE, "Metin", ["p1", "p2"], 20.0)


def test_feed_attaches_the_photos():
    c, seen = client(answer({"id": "post1"}))
    assert c_feed(c) == "post1"
    body = form(seen[0])
    assert body["message"] == "Metin"
    assert [json.loads(body[f"attached_media[{i}]"]) for i in (0, 1)] == [{"media_fbid": "p1"}, {"media_fbid": "p2"}]


def test_unpublished_photo_is_a_step():
    c, seen = client(answer({"id": "photo1"}))
    assert c.fb_photo(PAGE_TOKEN, PAGE, LINK, "", published=False, timeout=15.0) == "photo1"
    assert form(seen[0]) == {"url": LINK, "published": "false"}
    c, _ = client(answer({}))
    assert failure_code(lambda: c.fb_photo(PAGE_TOKEN, PAGE, LINK, "", published=False, timeout=15.0)) == "META_BUSY"


@pytest.mark.parametrize(
    ("link", "kept"),
    [
        ("https://www.instagram.com/p/abc/", True),
        ("http://www.instagram.com/p/abc/", False),
        ("javascript:alert(1)", False),
        ("https://www.instagram.com/p/" + "a" * 500, False),
        (None, False),
    ],
)
def test_permalink_only_short_https(link, kept):
    c, _ = client(answer({"permalink": link, "permalink_url": link}))
    assert c.ig_permalink(TOKEN, "m1") == (link if kept else None)
    assert c.fb_permalink(PAGE_TOKEN, "p1") == (link if kept else None)


def test_permalink_failure_is_no_link():
    c, _ = client(graph_error(100))
    assert c.ig_permalink(TOKEN, "m1") is None and c.fb_permalink(PAGE_TOKEN, "p1") is None


def test_status_reads():
    c, seen = client(answer({"status_code": "FINISHED"}))
    assert c.ig_status(TOKEN, "c1") == "FINISHED" and dict(seen[0].url.params) == {"fields": "status_code"}
    assert client(answer({}))[0].ig_status(TOKEN, "c1") == "IN_PROGRESS"
    cases = [
        ({"status": {"video_status": "error"}}, "ERROR"),
        ({"status": {"video_status": "ready"}}, "FINISHED"),
        ({"status": {"uploading_phase": {"status": "complete"}}}, "FINISHED"),
        ({"status": {"video_status": "processing"}}, "IN_PROGRESS"),
        ({}, "IN_PROGRESS"),
    ]
    for body, want in cases:
        assert client(answer(body))[0].fb_video_status(PAGE_TOKEN, "v1") == want


def test_page_token():
    c, seen = client(answer({"access_token": PAGE_TOKEN, "id": PAGE}))
    assert c.page_token(TOKEN, PAGE) == PAGE_TOKEN
    assert dict(seen[0].url.params) == {"fields": "access_token"} and TOKEN not in str(seen[0].url)
    assert failure_code(lambda: client(answer({"id": PAGE}))[0].page_token(TOKEN, PAGE)) == "META_PAGE_TOKEN"


def test_video_upload_sends_the_link_as_a_header():
    c, seen = client(answer({"success": True}))
    c.fb_video_upload(PAGE_TOKEN, "v1", LINK)
    req = seen[0]
    assert req.url.host == "rupload.facebook.com" and str(req.url).endswith("/v1")
    assert req.headers["file_url"] == LINK and req.headers["Authorization"] == f"OAuth {PAGE_TOKEN}"
    assert LINK not in str(req.url) and PAGE_TOKEN not in str(req.url)
    assert failure_code(lambda: client(answer({}, 503))[0].fb_video_upload(PAGE_TOKEN, "v1", LINK)) == "META_BUSY"


def test_video_start_and_finish():
    c, seen = client(answer({"video_id": "v1"}))
    assert c.fb_video_start(PAGE_TOKEN, PAGE, "video_reels") == "v1"
    assert form(seen[0]) == {"upload_phase": "start"}
    c, seen = client(answer({"success": True, "post_id": "post9"}))
    assert c.fb_video_finish(PAGE_TOKEN, PAGE, "video_reels", "v1", "Metin", 20.0) == "post9"
    assert form(seen[0]) == {"upload_phase": "finish", "video_id": "v1", "video_state": "PUBLISHED", "description": "Metin"}
    c, seen = client(answer({"success": True}))
    assert c.fb_video_finish(PAGE_TOKEN, PAGE, "video_stories", "v1", "Metin", 20.0) == "v1"
    assert form(seen[0]) == {"upload_phase": "finish", "video_id": "v1"}
    bad = client(answer({"success": False}))[0]
    assert failure_code(lambda: bad.fb_video_finish(PAGE_TOKEN, PAGE, "video_reels", "v1", "", 20.0)) == "META_UNKNOWN"


def test_photo_story():
    c, seen = client(answer({"success": True, "post_id": "s1"}))
    assert c.fb_photo_story(PAGE_TOKEN, PAGE, "photo1", 20.0) == "s1"
    assert form(seen[0]) == {"photo_id": "photo1"}
    bad = client(answer({"success": False}))[0]
    assert failure_code(lambda: bad.fb_photo_story(PAGE_TOKEN, PAGE, "photo1", 20.0)) == "META_UNKNOWN"


def _debug(data: dict) -> Handler:
    return answer({"data": data})


def test_permissions_live_read():
    c, seen = client(_debug({"is_valid": True, "app_id": APP_ID, "scopes": ["instagram_basic", "pages_manage_posts", 7]}))
    assert c.permissions(TOKEN) == frozenset({"instagram_basic", "pages_manage_posts"})
    params = dict(seen[0].url.params)
    assert params["input_token"] == TOKEN and str(seen[0].url).split("?")[0].endswith("/debug_token")


@pytest.mark.parametrize(
    ("handler", "code"),
    [
        (_debug({"is_valid": False, "app_id": APP_ID, "scopes": []}), "META_REFUSED"),
        (_debug({"is_valid": True, "app_id": "999", "scopes": []}), "META_REFUSED"),
        (graph_error(100), "META_REFUSED"),
        (graph_error(4), "META_BUSY"),
        (answer({}, 503), "META_BUSY"),
        (answer("<html>"), "META_BUSY"),
    ],
)
def test_permissions_failures(handler, code):
    assert failure_code(lambda: client(handler)[0].permissions(TOKEN)) == code


def test_permissions_unconfigured(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("INSTAGRAM_APP_SECRET")
    assert failure_code(lambda: client(answer({}))[0].permissions(TOKEN)) == "META_UNAVAILABLE"
