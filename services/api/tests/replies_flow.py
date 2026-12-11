"""Shared steps for spec 0016 tests (not a test module): a sent, tracked e-mail draft on a connected
company, thread messages as the fake Gmail answers them, and the reply check request."""

from typing import Any

from app.clock import advance_clock
from app.gmail_client import ThreadMessage
from tests.gmail_flow import ADDRESS, FakeGmail, approved_email, connect, gmail_url, send
from tests.outreach_flow import EMAIL, Setup

# a reply address that is not a contact of the brand, used to prove it is never logged (R-9)
STRANGER = "baska.kisi@lavanta-ornek.com"
T0 = 1_765_000_000_000  # an internalDate in ms


def message(sender: str, at_ms: int, *, labels: tuple[str, ...] = ("INBOX",), **headers: str) -> ThreadMessage:
    """One thread message; `headers` keys use _ for - (Auto_Submitted → Auto-Submitted)."""
    hs = {"From": sender, **{k.replace("_", "-"): v for k, v in headers.items()}}
    return ThreadMessage(labels=list(labels), received_ms=at_ms, headers=hs)


def ours(at_ms: int = T0) -> ThreadMessage:
    return message(f"thedidivibe <{ADDRESS}>", at_ms, labels=("SENT",))


def sent_draft(g: FakeGmail, s: Setup | None = None) -> tuple[Setup, dict[str, Any], str]:
    """A connected company with one e-mail sent from the panel; returns its Gmail thread id."""
    s = s or Setup()
    connect(s.manager, s.ws["id"])
    d = approved_email(s)
    resp = send(s.manager, s, d["id"])
    assert resp.status_code == 200, resp.text
    thread = g.sent_threads[-1]
    g.threads[thread] = [ours()]
    return s, d, thread


def check(client: Any, s: Setup) -> Any:
    return client.post(f"{gmail_url(s.ws['id'])}/replies/check")


def fresh_check(client: Any, s: Setup) -> Any:
    """A check past the once-a-minute limit (G-6)."""
    advance_clock(61)
    return check(client, s)


def draft_of(client: Any, s: Setup, draft_id: str) -> dict[str, Any]:
    resp = client.get(f"{s.base}/{draft_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["draft"]


def brand_row(client: Any, s: Setup) -> dict[str, Any]:
    rows = client.get(f"/api/workspaces/{s.ws['id']}/brands").json()["brands"]
    return next(b for b in rows if b["id"] == s.brand_id)


__all__ = ["EMAIL", "STRANGER", "T0", "brand_row", "check", "draft_of", "fresh_check", "message", "ours", "sent_draft"]
