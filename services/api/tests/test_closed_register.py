"""Spec 0010 AC-1 (registration closed, the rest of 0008 unchanged) and AC-9 (briefs parked)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.main import create_app
from app.models import Brief, User
from tests.conftest import create_user, make_actor, make_owner, valid_brief_body
from tests.org_flow import new_client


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


def test_briefs_404_by_default_data_kept(monkeypatch: pytest.MonkeyPatch, db_session: Session, fixed_now):
    # a brief written while the flag was on (0009 data)
    brand = make_actor("marka-a@ornek.com", "brand")
    created = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now))
    assert created.status_code == 201
    brief_id = created.json()["brief"]["id"]

    # the app as it ships: BRIEFS_ENABLED unset
    monkeypatch.delenv("BRIEFS_ENABLED", raising=False)
    shipped = TestClient(create_app(), base_url="https://testserver")
    shipped.cookies.update(brand.client.cookies)
    for method, path in (
        ("get", "/api/briefs"),
        ("post", "/api/briefs"),
        ("get", f"/api/briefs/{brief_id}"),
        ("post", f"/api/briefs/{brief_id}/applications"),
        ("get", "/api/me/applications"),
    ):
        resp = getattr(shipped, method)(path)
        assert resp.status_code == 404, (method, path)
        assert resp.json()["error"]["code"] == "NOT_FOUND"

    # the records are kept
    assert db_session.query(Brief).filter_by(id=brief_id).count() == 1
    assert db_session.execute(text("select count(*) from briefs")).scalar_one() == 1


def test_old_admin_value_reaches_no_brief(db_session: Session, fixed_now):
    """Review M-3: an account the 0008 grant command made admin keeps users.role='admin'; with the
    briefs flag on it must reach nothing (the owner alone holds the old admin's reach)."""
    brand = make_actor("marka-a@ornek.com", "brand")
    draft = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now))
    assert draft.status_code == 201
    published = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now, title="Yayındaki brief"))
    assert published.status_code == 201
    pub_id = published.json()["brief"]["id"]
    assert brand.client.post(f"/api/briefs/{pub_id}/transitions", json={"to": "published", "expectedStatus": "draft"}).status_code == 200

    owner = create_user("sahip@ornek.com", "sahipSifresi123")
    create_user("eski.admin@ornek.com", "validPass123", role="admin")
    make_owner(owner.id)
    old_admin = new_client()
    assert old_admin.post("/api/auth/login", json={"email": "eski.admin@ornek.com", "password": "validPass123"}).status_code == 200

    assert old_admin.get("/api/briefs").json() == {"briefs": []}
    for brief_id in (draft.json()["brief"]["id"], pub_id):
        resp = old_admin.get(f"/api/briefs/{brief_id}")
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "BRIEF_NOT_FOUND"
        resp = old_admin.get(f"/api/briefs/{brief_id}/applications")
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "BRIEF_NOT_FOUND"
    created = old_admin.post("/api/briefs", json=valid_brief_body(fixed_now))
    assert created.status_code == 403 and created.json()["error"]["code"] == "UNAUTHORIZED_ROLE"

    # the owner still reads every brief (R-5a)
    owner_c = new_client()
    assert owner_c.post("/api/auth/login", json={"email": "sahip@ornek.com", "password": "sahipSifresi123"}).status_code == 200
    assert len(owner_c.get("/api/briefs").json()["briefs"]) == 2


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
