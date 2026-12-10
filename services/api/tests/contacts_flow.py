"""Shared steps for spec 0015 tests (not a test module): a creator workspace with members in every role
and a brand whose saved e-mail is its primary contact (the 0013 setup), plus contact requests."""

from typing import Any

from fastapi.testclient import TestClient

from tests.outreach_flow import EMAIL, Setup

AYSE = "ayse@lavanta-ornek.com"
MERT = "mert@lavanta-ornek.com"

__all__ = ["AYSE", "EMAIL", "MERT", "Setup", "add", "brand_url", "contacts", "contacts_url", "emails", "find"]


def brand_url(s: Setup) -> str:
    return f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}"


def contacts_url(s: Setup) -> str:
    return f"{brand_url(s)}/contacts"


def add(client: TestClient, s: Setup, email: str, name: str | None = None):
    body: dict[str, Any] = {"email": email}
    if name is not None:
        body["name"] = name
    return client.post(contacts_url(s), json=body)


def contacts(s: Setup, client: TestClient | None = None) -> list[dict[str, Any]]:
    resp = (client or s.owner).get(brand_url(s))
    assert resp.status_code == 200, resp.text
    return resp.json()["contacts"]


def emails(s: Setup) -> list[tuple[str, bool]]:
    return [(c["email"], c["primary"]) for c in contacts(s)]


def find(s: Setup, email: str) -> dict[str, Any]:
    return next(c for c in contacts(s) if c["email"] == email)
