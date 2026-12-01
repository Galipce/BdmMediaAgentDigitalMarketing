"""Spec 0010 AC-1 (registration closed, the rest of 0008 unchanged) and AC-9 (briefs parked)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.main import create_app
from app.models import Brief, User
from tests.conftest import create_user, make_actor, valid_brief_body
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
