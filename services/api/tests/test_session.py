import pytest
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


def test_get_current_user_rejects_sid_sub_mismatch(client: TestClient, db_session: Session):
    from app.tokens import create_access_token

    # Create two users
    u1 = User(email="user1@example.com", password_hash="hash", role="creator")
    u2 = User(email="user2@example.com", password_hash="hash", role="brand")
    db_session.add_all([u1, u2])
    db_session.commit()
    db_session.refresh(u1)
    db_session.refresh(u2)

    # Session belongs to u1
    from datetime import timedelta
    from app.clock import now_utc
    s1 = SessionModel(
        user_id=u1.id,
        refresh_token_hash="dummy",
        created_at=now_utc(),
        expires_at=now_utc() + timedelta(days=7),
        is_revoked=False,
    )
    db_session.add(s1)
    db_session.commit()
    db_session.refresh(s1)

    # Token forged with sub=u2.id but sid=s1.id (mismatch!)
    bad_token = create_access_token(
        user_id=str(u2.id),
        email=str(u2.email),
        role=str(u2.role),
        session_id=str(s1.id),
    )
    client.cookies.set("access_token", bad_token, path="/")
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def test_get_current_user_rejects_bearer_token(client: TestClient, db_session: Session):
    reg = client.post(
        "/api/auth/register",
        json={"email": "bearer@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    access_token = reg.cookies.get("access_token")
    assert access_token is not None

    # Clear cookie and send Bearer in header
    client.cookies.clear()
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logout_token_reuse_does_not_revoke_other_sessions(
    client: TestClient, db_session: Session
):
    reg = client.post(
        "/api/auth/register",
        json={"email": "logoutmulti@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    refresh1 = reg.cookies.get("refresh_token")
    user = db_session.query(User).filter_by(email="logoutmulti@example.com").first()
    assert user is not None

    # Login 2nd browser
    client2 = TestClient(client.app, base_url="https://testserver")
    login2 = client2.post(
        "/api/auth/login",
        json={"email": "logoutmulti@example.com", "password": "validPass123"},
    )
    assert login2.status_code == 200
    refresh2 = login2.cookies.get("refresh_token")

    # Browser 1 logs out
    client.cookies.set("refresh_token", refresh1, path="/api/auth")
    out = client.post("/api/auth/logout")
    assert out.status_code == 200

    # Browser 2 is still active
    client2.cookies.set("refresh_token", refresh2, path="/api/auth")
    ref2 = client2.post("/api/auth/refresh")
    assert ref2.status_code == 200

    # Attacker tries to use Browser 1's logged-out refresh token
    client.cookies.set("refresh_token", refresh1, path="/api/auth")
    attacker_resp = client.post("/api/auth/refresh")
    assert attacker_resp.status_code == 401

    # Browser 2's session must STILL be alive (AC-7 revocation is ONLY for 'rotated' token reuse)
    active = db_session.query(SessionModel).filter_by(user_id=user.id, is_revoked=False).all()
    assert len(active) >= 1


def test_absolute_7_day_session_cap(client: TestClient, db_session: Session):
    reg = client.post(
        "/api/auth/register",
        json={"email": "cap7days@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    user = db_session.query(User).filter_by(email="cap7days@example.com").first()
    assert user is not None

    s1 = db_session.query(SessionModel).filter_by(user_id=user.id, is_revoked=False).first()
    assert s1 is not None
    initial_expiry = s1.expires_at

    # Advance clock by 3 days (3 * 86400s)
    advance_clock(3 * 86400)
    ref1 = client.post("/api/auth/refresh")
    assert ref1.status_code == 200

    s2 = db_session.query(SessionModel).filter_by(user_id=user.id, is_revoked=False).first()
    assert s2 is not None
    # M-4: Expiry MUST NOT slide forward; it must preserve the original 7-day cap!
    assert s2.expires_at == initial_expiry

    # Advance clock by 4 more days + 1 second (total > 7 days since login)
    advance_clock(4 * 86400 + 1)
    ref_expired = client.post("/api/auth/refresh")
    assert ref_expired.status_code == 401
    assert ref_expired.json()["error"]["code"] == "SESSION_EXPIRED"


def test_refresh_concurrency_atomic_rotation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    import concurrent.futures
    import threading
    from sqlalchemy.orm import Session as SASession

    reg = client.post(
        "/api/auth/register",
        json={"email": "concur@example.com", "password": "validPass123", "role": "brand"},
    )
    assert reg.status_code == 201
    raw_refresh = reg.cookies.get("refresh_token")
    assert raw_refresh is not None

    barrier = threading.Barrier(2)
    orig_execute = SASession.execute

    def barrier_execute(self, *args, **kwargs):
        if args and "UPDATE sessions" in str(args[0]):
            try:
                barrier.wait(timeout=5)
            except (threading.BrokenBarrierError, TimeoutError):
                pass
        return orig_execute(self, *args, **kwargs)

    monkeypatch.setattr(SASession, "execute", barrier_execute)

    def call_refresh():
        c = TestClient(client.app, base_url="https://testserver")
        c.cookies.set("refresh_token", raw_refresh, path="/api/auth")
        return c.post("/api/auth/refresh")

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(call_refresh)
        f2 = executor.submit(call_refresh)
        r1 = f1.result()
        r2 = f2.result()

    statuses = [r1.status_code, r2.status_code]
    # Exactly one must succeed with 200; the concurrent one gets 401 SESSION_REVOKED
    assert 200 in statuses
    assert statuses.count(200) == 1
    assert 401 in statuses
    assert any(r.json().get("error", {}).get("code") == "SESSION_REVOKED" for r in (r1, r2))


