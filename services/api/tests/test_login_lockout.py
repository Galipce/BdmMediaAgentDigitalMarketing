from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.models import SessionModel, User


def test_login_success_and_uniform_failure(client: TestClient, db_session: Session):
    # Setup user
    reg_resp = client.post(
        "/api/auth/register",
        json={"email": "loginuser@example.com", "password": "validPassword123", "role": "creator"},
    )
    assert reg_resp.status_code == 201

    # 1. Login success with exact email
    resp1 = client.post(
        "/api/auth/login",
        json={"email": "loginuser@example.com", "password": "validPassword123"},
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["user"]["email"] == "loginuser@example.com"
    assert data1["user"]["role"] == "creator"
    assert "access_token" in resp1.cookies
    assert "refresh_token" in resp1.cookies

    # 2. Login success with whitespace and upper case email
    resp2 = client.post(
        "/api/auth/login",
        json={"email": "  LOGINUSER@EXAMPLE.COM  ", "password": "validPassword123"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["user"]["email"] == "loginuser@example.com"

    # 3. Wrong password failure
    resp_wrong = client.post(
        "/api/auth/login",
        json={"email": "loginuser@example.com", "password": "wrongPassword999"},
    )
    assert resp_wrong.status_code == 401
    data_wrong = resp_wrong.json()

    # 4. Non-existent email failure
    resp_unknown = client.post(
        "/api/auth/login",
        json={"email": "nonexistent@example.com", "password": "anyPassword123"},
    )
    assert resp_unknown.status_code == 401
    data_unknown = resp_unknown.json()

    # Uniform failure: same status, same error code, same message
    assert data_wrong["error"]["code"] == "INVALID_CREDENTIALS"
    assert data_unknown["error"]["code"] == "INVALID_CREDENTIALS"
    assert data_wrong["error"]["message"] == data_unknown["error"]["message"]
    assert "E-posta ya da parola hatalı" in data_wrong["error"]["message"]


def test_lockout_after_5_failures_and_recovery(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"email": "locked@example.com", "password": "correctPassword123", "role": "brand"},
    )

    # 4 failed attempts -> 401
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"email": "locked@example.com", "password": "wrongPassword"},
        )
        assert r.status_code == 401

    # 5th failed attempt -> 429 ACCOUNT_LOCKED
    r5 = client.post(
        "/api/auth/login",
        json={"email": "locked@example.com", "password": "wrongPassword"},
    )
    assert r5.status_code == 429
    assert r5.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert "Retry-After" in r5.headers
    retry_after = int(r5.headers["Retry-After"])
    assert retry_after > 0
    assert "15 dakika kilitlendi" in r5.json()["error"]["message"]

    # While locked, even correct password is rejected with 429
    r_locked_correct = client.post(
        "/api/auth/login",
        json={"email": "locked@example.com", "password": "correctPassword123"},
    )
    assert r_locked_correct.status_code == 429
    assert r_locked_correct.json()["error"]["code"] == "ACCOUNT_LOCKED"

    # Advance clock by 901 seconds (15 minutes + 1 second)
    advance_clock(901)

    # Correct password succeeds after lockout expires
    r_after = client.post(
        "/api/auth/login",
        json={"email": "locked@example.com", "password": "correctPassword123"},
    )
    assert r_after.status_code == 200


def test_lockout_success_resets_counter(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"email": "reset@example.com", "password": "correctPassword123", "role": "brand"},
    )

    # 4 failed attempts
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "wrongPassword"},
        )
        assert r.status_code == 401

    # Successful login resets the counter
    r_success = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "correctPassword123"},
    )
    assert r_success.status_code == 200

    # Next failure should be attempt 1, returning 401 (not locked)
    r_next_fail = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "wrongPassword"},
    )
    assert r_next_fail.status_code == 401


def test_lockout_unregistered_email(client: TestClient):
    # 4 failed attempts on non-existent email
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"email": "ghost@example.com", "password": "anyPassword"},
        )
        assert r.status_code == 401

    # 5th attempt on non-existent email locks the email
    r5 = client.post(
        "/api/auth/login",
        json={"email": "ghost@example.com", "password": "anyPassword"},
    )
    assert r5.status_code == 429
    assert r5.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_lockout_does_not_revoke_existing_sessions(
    client: TestClient, db_session: Session
):
    reg = client.post(
        "/api/auth/register",
        json={"email": "active@example.com", "password": "correctPassword123", "role": "creator"},
    )
    assert reg.status_code == 201
    user = db_session.query(User).filter_by(email="active@example.com").first()
    assert user is not None

    # Get active session count
    sessions_before = db_session.query(SessionModel).filter_by(user_id=user.id, is_revoked=False).all()
    assert len(sessions_before) == 1

    # Trigger lockout with 5 failed attempts
    for _ in range(5):
        client.post(
            "/api/auth/login",
            json={"email": "active@example.com", "password": "wrongPassword"},
        )

    # Check that existing session is still NOT revoked
    sessions_after = db_session.query(SessionModel).filter_by(user_id=user.id, is_revoked=False).all()
    assert len(sessions_after) == 1
    assert sessions_after[0].id == sessions_before[0].id


def test_lockout_scattered_attempts_and_exact_duration(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"email": "scattered@example.com", "password": "correctPassword123", "role": "creator"},
    )

    # 4 attempts spread over 14 minutes:
    # t=0, t=3m (180s), t=7m (420s), t=11m (660s)
    client.post("/api/auth/login", json={"email": "scattered@example.com", "password": "wrong"})
    advance_clock(180)
    client.post("/api/auth/login", json={"email": "scattered@example.com", "password": "wrong"})
    advance_clock(240)
    client.post("/api/auth/login", json={"email": "scattered@example.com", "password": "wrong"})
    advance_clock(240)
    client.post("/api/auth/login", json={"email": "scattered@example.com", "password": "wrong"})
    advance_clock(180)

    # 5th attempt at t=14m (840s total): this triggers lockout
    r5 = client.post("/api/auth/login", json={"email": "scattered@example.com", "password": "wrong"})
    assert r5.status_code == 429
    assert r5.json()["error"]["code"] == "ACCOUNT_LOCKED"
    retry_after_initial = int(r5.headers["Retry-After"])
    assert 895 <= retry_after_initial <= 900

    # Advance 14 minutes and 59 seconds (899s):
    # Attempt 1 (t=0) is now 840 + 899 = 1739s ago (> 15 minutes).
    # BUT the lockout was triggered at t=840s and lasts 15 min, so at +899s it MUST STILL BE LOCKED!
    advance_clock(899)
    r_still_locked = client.post(
        "/api/auth/login",
        json={"email": "scattered@example.com", "password": "correctPassword123"},
    )
    assert r_still_locked.status_code == 429
    assert r_still_locked.json()["error"]["code"] == "ACCOUNT_LOCKED"
    retry_after_remaining = int(r_still_locked.headers["Retry-After"])
    assert retry_after_remaining == 1

    # Advance 2 seconds (now 15 minutes and 1 second since lockout began)
    advance_clock(2)
    r_unlocked = client.post(
        "/api/auth/login",
        json={"email": "scattered@example.com", "password": "correctPassword123"},
    )
    assert r_unlocked.status_code == 200


def test_lockout_after_unlock_requires_five_new_failures(client: TestClient):
    client.post(
        "/api/auth/register",
        json={"email": "relock@example.com", "password": "correctPassword123", "role": "creator"},
    )
    # 5 failed attempts trigger lockout
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "relock@example.com", "password": "wrong"})

    r_locked = client.post("/api/auth/login", json={"email": "relock@example.com", "password": "wrong"})
    assert r_locked.status_code == 429
    assert r_locked.json()["error"]["code"] == "ACCOUNT_LOCKED"

    # Advance clock past lockout duration (901 seconds = 15m 1s)
    advance_clock(901)

    # 4 failed attempts should return 401, NOT locked
    for i in range(4):
        r_fail = client.post("/api/auth/login", json={"email": "relock@example.com", "password": "wrong"})
        assert r_fail.status_code == 401, f"Attempt {i+1} after unlock should be 401, got {r_fail.status_code}"

    # 5th failed attempt triggers lockout again
    r5 = client.post("/api/auth/login", json={"email": "relock@example.com", "password": "wrong"})
    assert r5.status_code == 429
    assert r5.json()["error"]["code"] == "ACCOUNT_LOCKED"


