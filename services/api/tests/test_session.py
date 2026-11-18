from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.models import SessionModel, User


def test_access_expiry_refresh_rotation(client: TestClient, db_session: Session):
    reg = client.post(
        "/api/auth/register",
        json={"email": "session@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    old_refresh = reg.cookies.get("refresh_token")
    old_access = reg.cookies.get("access_token")
    assert old_refresh is not None
    assert old_access is not None

    # Advance clock by 16 minutes (access token expired, but refresh token valid)
    advance_clock(16 * 60)

    # Calling refresh endpoint rotates tokens
    client.cookies.set("refresh_token", old_refresh, path="/api/auth")
    ref_resp = client.post("/api/auth/refresh")
    assert ref_resp.status_code == 200

    new_refresh = ref_resp.cookies.get("refresh_token")
    new_access = ref_resp.cookies.get("access_token")
    assert new_refresh is not None
    assert new_access is not None
    assert new_refresh != old_refresh
    assert new_access != old_access

    # No tokens in response body
    assert "token" not in ref_resp.text
    assert "access_token" not in ref_resp.json()


def test_refresh_expiry_7_days(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={"email": "expire7d@example.com", "password": "validPass123", "role": "brand"},
    )
    assert reg.status_code == 201
    refresh_tok = reg.cookies.get("refresh_token")
    assert refresh_tok is not None

    # Advance clock by 7 days + 1 minute
    advance_clock(7 * 24 * 3600 + 60)

    client.cookies.set("refresh_token", refresh_tok, path="/api/auth")
    resp = client.post("/api/auth/refresh")
    assert resp.status_code == 401
    data = resp.json()
    assert data["error"]["code"] == "SESSION_EXPIRED"
    assert "Oturumunuz sona erdi" in data["error"]["message"]


def test_refresh_reuse_revokes_all_sessions(client: TestClient, db_session: Session):
    # User registers and logs in on browser 2 (2 separate sessions)
    reg = client.post(
        "/api/auth/register",
        json={"email": "multi@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    user = db_session.query(User).filter_by(email="multi@example.com").first()
    assert user is not None

    login2 = client.post(
        "/api/auth/login",
        json={"email": "multi@example.com", "password": "validPass123"},
    )
    assert login2.status_code == 200

    # User now has 2 active sessions
    active_sessions = (
        db_session.query(SessionModel)
        .filter_by(user_id=user.id, is_revoked=False)
        .all()
    )
    assert len(active_sessions) == 2

    # Session 1 refreshes normally
    old_refresh1 = reg.cookies.get("refresh_token")
    assert old_refresh1 is not None
    client.cookies.set("refresh_token", old_refresh1, path="/api/auth")
    ref_resp1 = client.post("/api/auth/refresh")
    assert ref_resp1.status_code == 200

    # Now attacker or replay presents old_refresh1 a SECOND time (reuse!)
    client.cookies.set("refresh_token", old_refresh1, path="/api/auth")
    ref_reuse = client.post("/api/auth/refresh")
    assert ref_reuse.status_code == 401
    assert ref_reuse.json()["error"]["code"] == "SESSION_REVOKED"

    # AC-7: ALL sessions of this user must be revoked!
    remaining_active = (
        db_session.query(SessionModel)
        .filter_by(user_id=user.id, is_revoked=False)
        .all()
    )
    assert len(remaining_active) == 0
