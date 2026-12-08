"""Shared steps for spec 0010 tests (not a test module). Every client here talks to the production app
alone: no seed path (conftest, plan 0010 R-2)."""

from typing import Any

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import create_user, make_owner

OWNER_EMAIL = "sahip@ornek.com"
OWNER_PASSWORD = "sahipSifresi123"
TEMP_PASSWORD = "geciciSifre123"
NEW_PASSWORD = "yeniSifrem12345"


def new_client() -> TestClient:
    return TestClient(app, base_url="https://testserver")


def login(email: str, password: str) -> TestClient:
    c = new_client()
    resp = c.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return c


def owner_client(name: str = "BDM Media") -> TestClient:
    user = create_user(OWNER_EMAIL, OWNER_PASSWORD)
    make_owner(user.id, name)
    return login(OWNER_EMAIL, OWNER_PASSWORD)


def create_workspace(owner: TestClient, name: str, kind: str = "creator", **extra: Any) -> dict[str, Any]:
    resp = owner.post("/api/workspaces", json={"name": name, "kind": kind, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()["workspace"]


def add_member(owner: TestClient, email: str, grants: list[tuple[str, str]] | None = None):
    body: dict[str, Any] = {"email": email, "temporaryPassword": TEMP_PASSWORD}
    if grants:
        body["workspaces"] = [{"workspaceId": w, "role": r} for w, r in grants]
    return owner.post("/api/org/members", json=body)


def active_member(owner: TestClient, email: str, grants: list[tuple[str, str]] | None = None) -> tuple[TestClient, str]:
    """A member who signed in with the temporary password and set their own; (client, user id)."""
    resp = add_member(owner, email, grants)
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["member"]["id"]
    c = login(email, TEMP_PASSWORD)
    assert c.post("/api/me/password", json={"newPassword": NEW_PASSWORD}).status_code == 204
    return c, user_id


def code(resp) -> str:
    return resp.json()["error"]["code"]
