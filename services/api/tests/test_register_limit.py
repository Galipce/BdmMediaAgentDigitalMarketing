"""0008 registration rate-limit tests, converted by spec 0010 (plan R-2). Registration is closed (R-1), so
there is nothing to rate-limit there; the client-IP rules the limit relied on (trusted proxies,
right-to-left X-Forwarded-For) are proved on the login attempts that still record the IP."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import LoginAttempt, RegisterAttempt, User


def test_register_closed_no_attempt_recorded_per_ip(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient")
    headers_target = {"X-Forwarded-For": "192.168.1.100"}

    # 11 attempts from one IP: each one is "not found", none is recorded, none creates a user
    for i in range(11):
        resp = api_client.post(
            "/api/auth/register",
            json={"email": f"user{i}@example.com", "password": "validPass123", "role": "brand"},
            headers=headers_target,
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"
        assert "Retry-After" not in resp.headers

    assert db_session.query(RegisterAttempt).count() == 0
    assert db_session.query(User).count() == 0


def _failed_login(client: TestClient, headers: dict[str, str]) -> None:
    resp = client.post(
        "/api/auth/login",
        json={"email": "proxytest@example.com", "password": "wrongPassword1"},
        headers=headers,
    )
    assert resp.status_code == 401


def test_untrusted_proxy_ignored(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    # Only 10.0.0.1 is trusted proxy
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1")

    _failed_login(api_client, {"X-Forwarded-For": "1.2.3.4"})

    # In database, the recorded attempt IP should NOT be 1.2.3.4; it should be testclient
    attempt = db_session.query(LoginAttempt).order_by(LoginAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address != "1.2.3.4"


def test_untrusted_peer_cannot_forge_xff_default_trusted_proxies(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    # Default TRUSTED_PROXIES is empty
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)

    _failed_login(api_client, {"X-Forwarded-For": "203.0.113.195"})

    # Attempt IP must NOT trust X-Forwarded-For because peer (testclient) is not trusted
    attempt = db_session.query(LoginAttempt).order_by(LoginAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address == "testclient"


def test_trusted_proxy_right_to_left_xff_parsing(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, db_session: Session
):
    # Both testclient and 10.0.0.2 are trusted proxies
    monkeypatch.setenv("TRUSTED_PROXIES", "testclient, 10.0.0.2")

    # XFF chain: forged.spoofed.ip, 198.51.100.42, 10.0.0.2
    # Right-to-left: 10.0.0.2 trusted -> skip; 198.51.100.42 untrusted -> the client IP
    _failed_login(api_client, {"X-Forwarded-For": "forged.spoofed.ip, 198.51.100.42, 10.0.0.2"})

    attempt = db_session.query(LoginAttempt).order_by(LoginAttempt.id.desc()).first()
    assert attempt is not None
    assert attempt.ip_address == "198.51.100.42"
