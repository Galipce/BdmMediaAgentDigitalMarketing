"""0008 registration tests, converted by spec 0010 (plan R-2): open registration is closed (R-1), and the
0008 rules for e-mail and password now hold where accounts are opened, the owner's "add member"
(R-4, AC-4). Boundaries and messages are the 0008 ones, unchanged."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import SessionModel, User
from tests.org_flow import add_member, create_workspace, owner_client


def test_register_closed_and_member_password_boundaries(api_client: TestClient, db_session: Session):
    # spec 0010 AC-1: the register request creates nothing, by any path
    for role in ("brand", "creator", "admin"):
        resp = api_client.post(
            "/api/auth/register",
            json={"email": "brand@example.com", "password": "pass123456", "role": role},
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"
        assert "access_token" not in resp.cookies
        assert "refresh_token" not in resp.cookies
    assert db_session.query(User).count() == 0
    assert db_session.query(SessionModel).count() == 0

    # the 0008 password boundaries hold for accounts the owner opens: 10 and 128 characters
    owner = owner_client()
    for email, pwd in (("brand@example.com", "pass123456"), ("creator@example.com", "c" * 128)):
        resp = owner.post("/api/org/members", json={"email": email, "temporaryPassword": pwd})
        assert resp.status_code == 201
        data = resp.json()
        assert data["member"]["email"] == email
        assert "password" not in data["member"]
        assert "temporaryPassword" not in data["member"]
        assert pwd not in resp.text
        assert "token" not in data
        user = db_session.query(User).filter_by(email=email).first()
        assert user is not None
        assert user.must_change_password is True
        # opening an account signs nobody in
        assert db_session.query(SessionModel).filter_by(user_id=user.id).count() == 0


@pytest.mark.parametrize(
    ("payload", "expected_field", "expected_code"),
    [
        ({"email": "not-an-email", "temporaryPassword": "validPass123"}, "email", "EMAIL_INVALID"),
        ({"email": "@nodomain", "temporaryPassword": "validPass123"}, "email", "EMAIL_INVALID"),
        ({"email": "user@", "temporaryPassword": "validPass123"}, "email", "EMAIL_INVALID"),
        ({"email": "valid@example.com", "temporaryPassword": "short9chr"}, "temporaryPassword", "PASSWORD_LENGTH"),
        ({"email": "valid@example.com", "temporaryPassword": "a" * 129}, "temporaryPassword", "PASSWORD_LENGTH"),
        ({"email": "valid@example.com", "temporaryPassword": "validPass123", "workspaces": [{"workspaceId": "W", "role": ""}]}, "workspaces", "ROLE_INVALID"),
        ({"email": "valid@example.com", "temporaryPassword": "validPass123", "workspaces": [{"workspaceId": "W", "role": "admin"}]}, "workspaces", "ROLE_INVALID"),
        ({"email": "valid@example.com", "temporaryPassword": "validPass123", "workspaces": [{"workspaceId": "W", "role": "other"}]}, "workspaces", "ROLE_INVALID"),
        ({"email": "a" * 245 + "@example.com", "temporaryPassword": "validPass123"}, "email", "EMAIL_INVALID"),
    ],
)
def test_member_add_rejections(
    api_client: TestClient,
    db_session: Session,
    payload: dict,
    expected_field: str,
    expected_code: str,
):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    for grant in payload.get("workspaces", []):
        grant["workspaceId"] = ws["id"]
    sessions_before = db_session.query(SessionModel).count()

    resp = owner.post("/api/org/members", json=payload)
    assert resp.status_code == 422
    data = resp.json()
    assert data["error"]["code"] == "VALIDATION_FAILED"
    codes = [d["code"] for d in data["error"]["details"]]
    fields = [d["field"] for d in data["error"]["details"]]
    assert expected_code in codes
    assert expected_field in fields

    # No user or session created (the owner is the only account)
    assert db_session.query(User).count() == 1
    assert db_session.query(SessionModel).count() == sessions_before


def test_member_add_duplicate_normalized(api_client: TestClient, db_session: Session):
    owner = owner_client()
    resp1 = add_member(owner, "first@example.com")
    assert resp1.status_code == 201

    # Try duplicate with spaces and upper case
    resp2 = owner.post(
        "/api/org/members",
        json={"email": "  FIRST@EXAMPLE.COM  ", "temporaryPassword": "validPass123"},
    )
    assert resp2.status_code == 409
    data2 = resp2.json()
    assert data2["error"]["code"] == "EMAIL_TAKEN"
    assert "zaten kullanımda" in data2["error"]["message"]

    # Only 1 user exists
    assert db_session.query(User).filter_by(email="first@example.com").count() == 1


def test_startup_fails_without_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    from app.main import app

    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"), TestClient(app):
        pass


def test_startup_fails_with_short_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    from app.main import app

    monkeypatch.setenv("JWT_SECRET", "too-short-secret-less-than-32")
    with pytest.raises(ValueError, match="32"), TestClient(app):
        pass


def test_startup_fails_without_database_url(monkeypatch: pytest.MonkeyPatch):
    from app.main import app

    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"), TestClient(app):
        pass


def test_turkish_route_aliases_removed(client: TestClient):
    for path in ["/api/auth/kayit", "/api/auth/giris", "/api/auth/yenile", "/api/auth/cikis"]:
        resp = client.post(path, json={})
        assert resp.status_code == 404


def test_password_short_message_includes_current_length(api_client: TestClient):
    owner = owner_client()
    resp = owner.post(
        "/api/org/members",
        json={"email": "shortpw@example.com", "temporaryPassword": "12345"},
    )
    assert resp.status_code == 422
    details = resp.json()["error"]["details"]
    pw_detail = next(d for d in details if d["field"] == "temporaryPassword")
    assert pw_detail["message"] == "Parola en az 10 karakter olmalı (şu an 5)."


def test_member_add_db_integrity_error_returns_409(
    api_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    owner = owner_client()

    # Pre-create user in database
    u = User(email="integrity@example.com", password_hash="hash", role="brand")
    db_session.add(u)
    db_session.commit()

    # The duplicate pre-check misses (a race before the insert): the unique index still answers 409
    from app import routes_org

    monkeypatch.setattr(routes_org, "find_user_by_email", lambda db, email: None)

    resp = owner.post(
        "/api/org/members",
        json={"email": "integrity@example.com", "temporaryPassword": "validPassword123"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "EMAIL_TAKEN"
    assert "zaten kullanımda" in resp.json()["error"]["message"]
