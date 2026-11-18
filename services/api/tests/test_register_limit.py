import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.models import User


def test_register_rate_limit_per_ip(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    # testclient is configured as trusted proxy for this test
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")

    ip_target = "192.168.1.100"
    headers_target = {"X-Forwarded-For": ip_target}

    # 10 attempts are processed
    for i in range(10):
        resp = client.post(
            "/api/auth/register",
            json={"email": f"user{i}@example.com", "password": "validPass123", "role": "brand"},
            headers=headers_target,
        )
        assert resp.status_code == 201

    # 11th attempt from the same IP is rejected with 429
    resp11 = client.post(
        "/api/auth/register",
        json={"email": "user11@example.com", "password": "validPass123", "role": "brand"},
        headers=headers_target,
    )
    assert resp11.status_code == 429
    assert "Retry-After" in resp11.headers
    retry_after = int(resp11.headers["Retry-After"])
    assert retry_after > 0

    data11 = resp11.json()
    assert data11["error"]["code"] == "REGISTER_RATE_LIMITED"
    assert "çok fazla kayıt denemesi" in data11["error"]["message"].lower()

    # User 11 was not created
    assert db_session.query(User).filter_by(email="user11@example.com").first() is None

    # Another IP is NOT rate limited
    headers_other = {"X-Forwarded-For": "192.168.1.200"}
    resp_other = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "validPass123", "role": "creator"},
        headers=headers_other,
    )
    assert resp_other.status_code == 201
    assert db_session.query(User).filter_by(email="other@example.com").first() is not None

    # Advance clock by 3601 seconds (1 hour window passed)
    advance_clock(3601)

    # Now the original IP can register again
    resp_after = client.post(
        "/api/auth/register",
        json={"email": "user11@example.com", "password": "validPass123", "role": "brand"},
        headers=headers_target,
    )
    assert resp_after.status_code == 201
    assert db_session.query(User).filter_by(email="user11@example.com").first() is not None


def test_untrusted_proxy_ignored(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    from app.models import RegisterAttempt

    # Only 10.0.0.1 is trusted proxy
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")

    client.post(
        "/api/auth/register",
        json={"email": "proxytest@example.com", "password": "validPass123", "role": "brand"},
        headers={"X-Forwarded-For": "1.2.3.4"},
    )

    # In database, the recorded attempt IP should NOT be 1.2.3.4; it should be testclient
    attempt = db_session.query(RegisterAttempt).order_by(RegisterAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address != "1.2.3.4"


def test_untrusted_peer_cannot_forge_xff_default_trusted_proxies(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    from app.models import RegisterAttempt

    # Default TRUSTED_PROXIES is empty
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)

    client.post(
        "/api/auth/register",
        json={"email": "forged1@example.com", "password": "validPass123", "role": "brand"},
        headers={"X-Forwarded-For": "203.0.113.195"},
    )

    # Attempt IP must NOT trust X-Forwarded-For because peer (testclient) is not trusted
    attempt = db_session.query(RegisterAttempt).order_by(RegisterAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address == "testclient"


def test_trusted_proxy_right_to_left_xff_parsing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    from app.models import RegisterAttempt

    # Both testclient and 10.0.0.2 are trusted proxies
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient, 10.0.0.2")

    # XFF chain: forged.spoofed.ip, 198.51.100.42, 10.0.0.2
    # Right-to-left:
    # 10.0.0.2 is in TRUSTED_PROXIES -> skip
    # 198.51.100.42 is NOT in TRUSTED_PROXIES -> select as client IP!
    # forged.spoofed.ip is ignored
    client.post(
        "/api/auth/register",
        json={"email": "righttoleft@example.com", "password": "validPass123", "role": "brand"},
        headers={"X-Forwarded-For": "forged.spoofed.ip, 198.51.100.42, 10.0.0.2"},
    )

    attempt = db_session.query(RegisterAttempt).order_by(RegisterAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address == "198.51.100.42"


