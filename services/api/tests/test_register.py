import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import SessionModel, User


def test_register_success_boundaries(client: TestClient, db_session: Session):
    # Boundary 1: 10-char password, brand role
    pwd_10 = "pass123456"
    resp1 = client.post(
        "/api/auth/register",
        json={"email": "brand@example.com", "password": pwd_10, "role": "brand"},
    )
    assert resp1.status_code == 201
    data1 = resp1.json()
    assert "user" in data1
    assert data1["user"]["email"] == "brand@example.com"
    assert data1["user"]["role"] == "brand"
    assert "password" not in data1["user"]
    assert "token" not in data1

    # Verify cookies
    assert "access_token" in resp1.cookies
    assert "refresh_token" in resp1.cookies

    # Verify DB state
    user1 = db_session.query(User).filter_by(email="brand@example.com").first()
    assert user1 is not None
    assert user1.role == "brand"
    sessions1 = db_session.query(SessionModel).filter_by(user_id=user1.id).all()
    assert len(sessions1) == 1

    # Boundary 2: 128-char password, creator role
    pwd_128 = "c" * 128
    resp2 = client.post(
        "/api/auth/register",
        json={"email": "creator@example.com", "password": pwd_128, "role": "creator"},
    )
    assert resp2.status_code == 201
    data2 = resp2.json()
    assert data2["user"]["email"] == "creator@example.com"
    assert data2["user"]["role"] == "creator"

    user2 = db_session.query(User).filter_by(email="creator@example.com").first()
    assert user2 is not None
    assert user2.role == "creator"


@pytest.mark.parametrize(
    ("payload", "expected_field", "expected_code"),
    [
        (
            {"email": "not-an-email", "password": "validPass123", "role": "brand"},
            "email",
            "EMAIL_INVALID",
        ),
        (
            {"email": "@nodomain", "password": "validPass123", "role": "brand"},
            "email",
            "EMAIL_INVALID",
        ),
        (
            {"email": "user@", "password": "validPass123", "role": "brand"},
            "email",
            "EMAIL_INVALID",
        ),
        (
            {"email": "valid@example.com", "password": "short9chr", "role": "brand"},
            "password",
            "PASSWORD_LENGTH",
        ),
        (
            {"email": "valid@example.com", "password": "a" * 129, "role": "brand"},
            "password",
            "PASSWORD_LENGTH",
        ),
        (
            {"email": "valid@example.com", "password": "validPass123", "role": ""},
            "role",
            "ROLE_INVALID",
        ),
        (
            {"email": "valid@example.com", "password": "validPass123", "role": "admin"},
            "role",
            "ROLE_INVALID",
        ),
        (
            {"email": "valid@example.com", "password": "validPass123", "role": "other"},
            "role",
            "ROLE_INVALID",
        ),
        (
            {"email": "a" * 245 + "@example.com", "password": "validPass123", "role": "brand"},
            "email",
            "EMAIL_INVALID",
        ),
    ],
)
def test_register_rejections(
    client: TestClient,
    db_session: Session,
    payload: dict,
    expected_field: str,
    expected_code: str,
):
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 422
    data = resp.json()
    assert data["error"]["code"] == "VALIDATION_FAILED"
    codes = [d["code"] for d in data["error"]["details"]]
    fields = [d["field"] for d in data["error"]["details"]]
    assert expected_code in codes
    assert expected_field in fields

    # No user or session created
    assert db_session.query(User).count() == 0
    assert db_session.query(SessionModel).count() == 0
    assert "access_token" not in resp.cookies
    assert "refresh_token" not in resp.cookies


def test_register_duplicate_normalized(client: TestClient, db_session: Session):
    resp1 = client.post(
        "/api/auth/register",
        json={"email": "first@example.com", "password": "validPass123", "role": "brand"},
    )
    assert resp1.status_code == 201

    # Try duplicate with spaces and upper case
    resp2 = client.post(
        "/api/auth/register",
        json={"email": "  FIRST@EXAMPLE.COM  ", "password": "validPass123", "role": "creator"},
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
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        with TestClient(app):
            pass


def test_startup_fails_with_short_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    from app.main import app

    monkeypatch.setenv("JWT_SECRET", "too-short-secret-less-than-32")
    with pytest.raises(ValueError, match="32"):
        with TestClient(app):
            pass


def test_startup_fails_without_database_url(monkeypatch: pytest.MonkeyPatch):
    from app.main import app

    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        with TestClient(app):
            pass


def test_turkish_route_aliases_removed(client: TestClient):
    for path in ["/api/auth/kayit", "/api/auth/giris", "/api/auth/yenile", "/api/auth/cikis"]:
        resp = client.post(path, json={})
        assert resp.status_code == 404


def test_password_short_message_includes_current_length(client: TestClient):
    resp = client.post(
        "/api/auth/register",
        json={"email": "shortpw@example.com", "password": "12345", "role": "creator"},
    )
    assert resp.status_code == 422
    details = resp.json()["error"]["details"]
    pw_detail = next(d for d in details if d["field"] == "password")
    assert pw_detail["message"] == "Parola en az 10 karakter olmalı (şu an 5)."


def test_register_db_integrity_error_returns_409(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    from sqlalchemy.orm import Query

    # Pre-create user in database
    u = User(email="integrity@example.com", password_hash="hash", role="brand")
    db_session.add(u)
    db_session.commit()

    # Mock the pre-check query to return None (simulating race condition before insert)
    orig_first = Query.first

    def mock_first(self):
        # If querying for existing user during register, simulate None to hit db.commit()
        if hasattr(self, "column_descriptions") and any(
            d.get("type") == User for d in self.column_descriptions
        ):
            return None
        return orig_first(self)

    monkeypatch.setattr(Query, "first", mock_first)

    resp = client.post(
        "/api/auth/register",
        json={"email": "integrity@example.com", "password": "validPassword123", "role": "creator"},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "EMAIL_TAKEN"
    assert "zaten kullanımda" in resp.json()["error"]["message"]


