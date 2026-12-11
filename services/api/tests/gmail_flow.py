"""Shared steps for spec 0014 tests (not a test module): a fake Gmail client in place of Google, the
configuration it needs, and a creator workspace whose Gmail is connected through the real routes."""

import base64
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from email import message_from_bytes, policy
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.gmail_client import FullMessage, Grant, GmailFailure, HttpGmailClient, ThreadMessage, get_gmail_client
from app.main import app

REFRESH_TOKEN = "1//rt-GIZLI-REFRESH-0014-abcdefghijklmnop"
ACCESS_TOKEN = "ya29.at-GIZLI-ACCESS-0014-qrstuvwxyz"
CLIENT_SECRET = "GOCSPX-gizli-istemci-sirri-0014"
TOKEN_KEY = base64.b64encode(bytes(range(32))).decode()
ADDRESS = "ornek@gmail.com"


def configure() -> None:
    os.environ["GOOGLE_CLIENT_ID"] = "test-client.apps.googleusercontent.com"
    os.environ["GOOGLE_CLIENT_SECRET"] = CLIENT_SECRET
    os.environ["GOOGLE_REDIRECT_URI"] = "http://localhost:3000/api/oauth/google/callback"
    os.environ["EXTERNAL_TOKEN_KEY"] = TOKEN_KEY


class FakeGmail:
    """Records every call; answers like Google, or raises the code set for that call."""

    def __init__(self) -> None:
        self.address = ADDRESS
        self.refresh_token = REFRESH_TOKEN
        self.exchange_error: str | None = None
        self.token_error: str | None = None
        self.send_error: str | None = None
        self.revoke_ok = True
        # spec 0016: whether Google grants header reading too (G-5), the thread of each send, and
        # the headers each thread answers with; every thread read is recorded
        self.read_granted = True
        # spec 0017: whether Google grants gmail.readonly (text reading); each full read and the
        # thread each send went into are recorded
        self.text_read_granted = True
        self.full_threads: dict[str, list[FullMessage]] = {}
        self.full_calls: list[str] = []
        self.send_threads: list[str | None] = []
        self.next_thread = 0
        self.sent_threads: list[str] = []
        self.threads: dict[str, list[ThreadMessage]] = {}
        self.thread_errors: dict[str, str] = {}
        self.thread_calls: list[str] = []
        self.thread_gate: threading.Event | None = None
        self.thread_entered = threading.Event()
        self.exchanged: list[tuple[str, str]] = []
        self.refreshed: list[str] = []
        self.sent: list[bytes] = []
        self.revoked: list[str] = []
        self.gate: threading.Event | None = None
        self.exchange_barrier: threading.Barrier | None = None
        self.entered = threading.Event()
        self.lock = threading.Lock()

    def authorization_url(self, state: str, code_challenge: str) -> str:
        # spec 0016 plan R-3 (B-049): the real URL, so the scopes asked for are config.GMAIL_SCOPES
        return HttpGmailClient().authorization_url(state, code_challenge)

    def exchange_code(self, code: str, code_verifier: str) -> Grant:
        self.exchanged.append((code, code_verifier))
        if self.exchange_barrier is not None:
            self.exchange_barrier.wait(5)  # both returns are past the state check before either saves
        if self.exchange_error:
            raise GmailFailure(self.exchange_error)
        return Grant(
            refresh_token=self.refresh_token,
            address=self.address,
            read_granted=self.read_granted,
            text_read_granted=self.text_read_granted,
        )

    def access_token(self, refresh_token: str) -> str:
        self.refreshed.append(refresh_token)
        if self.token_error:
            raise GmailFailure(self.token_error)
        return ACCESS_TOKEN

    def send(self, access_token: str, raw_message: bytes, thread_id: str | None = None) -> str | None:
        assert access_token == ACCESS_TOKEN
        self.send_threads.append(thread_id)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.send_error:
            raise GmailFailure(self.send_error)
        with self.lock:
            self.sent.append(raw_message)
            self.next_thread += 1
            # a reply sent into a thread stays in it (spec 0017), as Gmail answers
            new_thread = thread_id or f"{0x18C0000000000000 + self.next_thread:x}"
            self.sent_threads.append(new_thread)
            return new_thread

    def thread_headers(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[ThreadMessage]:
        assert access_token == ACCESS_TOKEN
        with self.lock:
            self.thread_calls.append(thread_id)
        self.thread_entered.set()
        if self.thread_gate is not None:
            self.thread_gate.wait(10)
        if thread_id in self.thread_errors:
            raise GmailFailure(self.thread_errors[thread_id])
        return list(self.threads.get(thread_id, []))

    def thread_full(self, access_token: str, thread_id: str, timeout: float | None = None) -> list[FullMessage]:
        assert access_token == ACCESS_TOKEN
        with self.lock:
            self.full_calls.append(thread_id)
        if thread_id in self.thread_errors:
            raise GmailFailure(self.thread_errors[thread_id])
        return list(self.full_threads.get(thread_id, []))

    def revoke(self, token: str) -> bool:
        self.revoked.append(token)
        return self.revoke_ok


@contextmanager
def fake_gmail() -> Iterator[FakeGmail]:
    configure()
    fake = FakeGmail()
    app.dependency_overrides[get_gmail_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_gmail_client, None)


def state_of(authorization_url: str) -> str:
    return parse_qs(urlparse(authorization_url).query)["state"][0]


def connect(client: Any, workspace_id: str, *, code: str = "kod-123") -> Any:
    """Start the consent as `client`, then come back from Google WITHOUT the session cookie."""
    start = client.post(f"/api/workspaces/{workspace_id}/gmail/connect")
    assert start.status_code == 200, start.text
    from tests.org_flow import new_client

    return new_client().get(
        "/api/oauth/google/callback", params={"state": state_of(start.json()["authorizationUrl"]), "code": code}
    )


def parsed(raw: bytes):
    return message_from_bytes(raw, policy=policy.default)


def user_id(email: str) -> str:
    from app.db import get_session_factory
    from app.models import User

    with get_session_factory()() as db:
        user = db.query(User).filter(User.email == email).one()
        return user.id


def gmail_url(workspace_id: str) -> str:
    return f"/api/workspaces/{workspace_id}/gmail"


def approved_email(s: Any, **body: Any) -> dict[str, Any]:
    """An approved e-mail draft on the setup's brand (spec 0013 flow, the fake AI in place)."""
    d = s.draft(**body)
    resp = s.manager.post(f"{s.base}/{d['id']}/approve", json={"expectedVersion": d["version"]})
    assert resp.status_code == 200, resp.text
    return resp.json()["draft"]


def primary_contact(s: Any) -> str:
    """The brand's primary contact address, as the confirmation step shows it (spec 0015 C-3)."""
    brand_url = s.base.rsplit("/drafts", 1)[0]
    contacts = s.owner.get(brand_url).json()["contacts"]
    return next(c["email"] for c in contacts if c["primary"])


def send(client: Any, s: Any, draft_id: str, **body: Any) -> Any:
    """Spec 0015: a send names its recipients; left out, the confirmation step's default is used —
    the brand's primary contact as the only To (C-3). A forced resend names none (G-4)."""
    if "force" not in body and "to" not in body and "cc" not in body:
        body = {"to": [primary_contact(s)], "cc": [], **body}
    return client.post(f"{s.base}/{draft_id}/send", json=body)


def text_of(msg: Any) -> str:
    """The body as the reader sees it: the wire form uses CRLF line ends (RFC 5322)."""
    return msg.get_content().replace("\r\n", "\n").rstrip("\n")
