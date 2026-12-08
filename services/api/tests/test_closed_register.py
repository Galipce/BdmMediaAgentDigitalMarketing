"""Spec 0010 AC-1 (registration closed, the rest of 0008 unchanged); AC-9 (briefs parked) converted by
spec 0012 AC-13 (plan T-3): the briefs are removed, not parked."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.main import create_app
from app.models import User
from tests.conftest import create_user
from tests.org_flow import create_workspace, login, new_client, owner_client


def test_register_route_gone(api_client: TestClient, db_session: Session):
    for method in ("post", "get", "put"):
        resp = getattr(api_client, method)("/api/auth/register")
        assert resp.status_code in (404, 405)
    resp = api_client.post(
        "/api/auth/register",
        json={"email": "yeni@ornek.com", "password": "validPass123", "role": "creator"},
    )
    assert resp.status_code == 404
    assert resp.json() == {"error": {"code": "NOT_FOUND", "message": "Bulunamadı.", "details": []}}
    assert db_session.query(User).count() == 0
    # no route anywhere on the app opens an account
    paths = {getattr(r, "path", "") for r in api_client.app.routes}  # type: ignore[attr-defined]
    assert not any("register" in p or "kayit" in p for p in paths)


def test_login_refresh_logout_lock_unchanged(api_client: TestClient, fixed_now):
    create_user("eski@ornek.com", "eskiSifresi123")
    c = new_client()
    ok = c.post("/api/auth/login", json={"email": "eski@ornek.com", "password": "eskiSifresi123"})
    assert ok.status_code == 200
    assert c.post("/api/auth/refresh").status_code == 200
    assert c.get("/api/auth/me").status_code == 200
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/me").status_code == 401

    # lockout after five failures, 429 with the 0008 code
    for _ in range(5):
        c.post("/api/auth/login", json={"email": "eski@ornek.com", "password": "yanlisSifre1"})
    locked = c.post("/api/auth/login", json={"email": "eski@ornek.com", "password": "eskiSifresi123"})
    assert locked.status_code == 429
    advance_clock(15 * 60 + 1)
    assert c.post("/api/auth/login", json={"email": "eski@ornek.com", "password": "eskiSifresi123"}).status_code == 200


def test_briefs_gone_even_with_flag(monkeypatch: pytest.MonkeyPatch, db_session: Session, fixed_now):
    """Plan 0012 T-3 (was test_briefs_404_by_default_data_kept): with the old BRIEFS_ENABLED flag set,
    no brief path is served and the brief tables no longer exist (spec 0012 AC-13)."""
    owner = owner_client()
    monkeypatch.setenv("BRIEFS_ENABLED", "1")
    flagged = TestClient(create_app(), base_url="https://testserver")
    flagged.cookies.update(owner.cookies)
    for method, path in (
        ("get", "/api/briefs"),
        ("post", "/api/briefs"),
        ("get", "/api/briefs/00000000-0000-7000-8000-000000000000"),
        ("post", "/api/briefs/00000000-0000-7000-8000-000000000000/applications"),
        ("get", "/api/me/applications"),
    ):
        resp = getattr(flagged, method)(path)
        assert resp.status_code == 404, (method, path)
        assert resp.json()["error"]["code"] == "NOT_FOUND"

    # the records are gone with their tables
    for table in ("briefs", "brief_applications"):
        assert db_session.execute(text("select to_regclass(:t)"), {"t": table}).scalar_one() is None


def test_old_admin_value_reaches_nothing(db_session: Session, fixed_now):
    """Review M-3 (0010), converted by plan 0012 T-3 (was test_old_admin_value_reaches_no_brief): an
    account the 0008 grant command made admin keeps users.role='admin'; it must reach no workspace and
    nothing inside one (the owner alone holds the old admin's reach, R-5a)."""
    # the old account exists before the organization, so it joins as a member (0010 R-9 migration)
    create_user("eski.admin@ornek.com", "validPass123", role="admin")
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    old_admin = login("eski.admin@ornek.com", "validPass123")

    assert old_admin.get("/api/workspaces").json() == {"workspaces": []}
    for path in (f"/api/workspaces/{ws['id']}", f"/api/workspaces/{ws['id']}/members"):
        resp = old_admin.get(path)
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
    assert old_admin.get("/api/org/members").json()["error"]["code"] == "OWNER_ONLY"

    # review round 1 I-3: nor any brand inside it, read or write
    brand = owner.post(f"/api/workspaces/{ws['id']}/brands", json={"name": "Lavanta"}).json()["brand"]
    for method, path, body in (
        ("get", f"/api/workspaces/{ws['id']}/brands", None),
        ("get", f"/api/workspaces/{ws['id']}/brands/{brand['id']}", None),
        ("post", f"/api/workspaces/{ws['id']}/brands", {"name": "Kuzey"}),
        ("patch", f"/api/workspaces/{ws['id']}/brands/{brand['id']}", {"note": "x"}),
        ("delete", f"/api/workspaces/{ws['id']}/brands/{brand['id']}", None),
    ):
        resp = getattr(old_admin, method)(path, **({"json": body} if body is not None else {}))
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "WORKSPACE_NOT_FOUND", (method, path)

    # the owner still reads every workspace (R-5a)
    assert [w["id"] for w in owner.get("/api/workspaces").json()["workspaces"]] == [ws["id"]]


def test_method_not_allowed_and_unexpected_error_have_fixed_codes(api_client: TestClient):
    """Review L-7: every rejection carries a fixed code and a Turkish message, never framework text."""
    resp = api_client.delete("/api/workspaces")
    assert resp.status_code == 405
    assert resp.json() == {"error": {"code": "METHOD_NOT_ALLOWED", "message": "Bu işlem bu adreste yapılamaz.", "details": []}}

    app = create_app()

    @app.get("/api/__boom")
    def boom():
        raise RuntimeError("iç ayrıntı: gizli-sql")

    resp = TestClient(app, raise_server_exceptions=False).get("/api/__boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "gizli-sql" not in resp.text
