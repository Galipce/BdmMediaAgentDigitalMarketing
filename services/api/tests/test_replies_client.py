"""Spec 0016 review round 1 M-1, M-2, L-1: the real Gmail client's spec 0016 paths against Google's
answer shapes (httpx mock transport; no network) — the read permission from the token answer, the
thread id from the send answer, and the thread read's request and status mapping."""

import json

import httpx
import pytest

from app.gmail_client import THREAD_FIELDS, GmailFailure, HttpGmailClient
from tests.test_outreach_send import _id_token

SEND = "https://www.googleapis.com/auth/gmail.send"
META = "https://www.googleapis.com/auth/gmail.metadata"


def _client(handler) -> HttpGmailClient:
    return HttpGmailClient(transport=httpx.MockTransport(handler))


def test_exchange_code_reports_read_grant():
    """AC-6, G-5: header reading counts only when Google's `scope` answer names it."""
    from tests.gmail_flow import configure

    configure()
    token = _id_token({"aud": "test-client.apps.googleusercontent.com", "email": "ornek@gmail.com", "email_verified": True})

    def grant(scope: str):
        body = {"refresh_token": "rt", "scope": scope, "id_token": token}
        return _client(lambda r: httpx.Response(200, json=body)).exchange_code("c", "v")

    assert grant(f"openid email {SEND} {META}").read_granted is True
    assert grant(f"openid email {SEND}").read_granted is False  # unticked on Google's screen
    assert grant(f"openid email {SEND} {META}.extra").read_granted is False  # exact scope only
    with pytest.raises(GmailFailure):
        grant(f"openid email {META}")  # sending is still required


def test_send_returns_thread_id():
    """The thread of the sent message is taken from Google's answer; a missing or odd one is none."""
    def answer(body):
        return _client(lambda r: httpx.Response(200, json=body)).send("at", b"raw")

    assert answer({"id": "m1", "threadId": "18c0abc"}) == "18c0abc"
    assert answer({"id": "m1"}) is None
    assert answer({"id": "m1", "threadId": "../x"}) is None
    assert answer({"id": "m1", "threadId": 5}) is None
    assert _client(lambda r: httpx.Response(200, text="ok")).send("at", b"raw") is None


def test_thread_read_asks_only_listed_fields():
    """M-2: a partial answer — the snippet is never asked for."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"messages": []})

    assert _client(handler).thread_headers("at", "18c1") == []
    assert seen[0].url.params.get_list("fields") == [THREAD_FIELDS]
    assert THREAD_FIELDS == "messages(labelIds,internalDate,payload/headers)"
    assert "snippet" not in str(seen[0].url)
    assert seen[0].headers["authorization"] == "Bearer at"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(401, json={}), "GMAIL_BROKEN"),
        (httpx.Response(404, json={}), "GMAIL_THREAD_GONE"),
        (httpx.Response(429, json={}), "GMAIL_LIMIT"),
        (httpx.Response(403, json={"error": {"errors": [{"reason": "userRateLimitExceeded"}]}}), "GMAIL_LIMIT"),
        (httpx.Response(403, json={"error": {"errors": [{"reason": "insufficientPermissions"}]}}), "GMAIL_READ_NOT_GRANTED"),
        (
            httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED", "details": [{"reason": "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}]}}),
            "GMAIL_READ_NOT_GRANTED",
        ),
        # L-1: the API turned off for the project, or a policy — a refusal, not a missing permission
        (httpx.Response(403, json={"error": {"errors": [{"reason": "accessNotConfigured"}]}}), "GMAIL_REJECTED"),
        (httpx.Response(403, json={}), "GMAIL_REJECTED"),
        (httpx.Response(500, text="x"), "GMAIL_REJECTED"),
        (httpx.Response(200, text="bozuk"), "GMAIL_REJECTED"),
        (httpx.Response(200, json={"id": "t"}), "GMAIL_REJECTED"),
        (httpx.ReadTimeout("t"), "GMAIL_NETWORK"),
        (httpx.ConnectError("c"), "GMAIL_NETWORK"),
    ],
)
def test_thread_read_status_mapping(answer, expected: str):
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(answer, Exception):
            raise answer
        return answer

    with pytest.raises(GmailFailure) as caught:
        _client(handler).thread_headers("at", "18c1")
    assert caught.value.code == expected
    assert json.dumps({"code": caught.value.code}) == json.dumps({"code": str(caught.value)})
