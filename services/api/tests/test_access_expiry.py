from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.clock import advance_clock, set_clock

ACCESS_TTL_SECONDS = 15 * 60
# A whole-second instant: the token's exp (rounded down to the second) is then exactly T0 + 900.
T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_access_token_expires_after_15_minutes(client: TestClient):
    """AC-6: the access token alone is valid just under 15 min and rejected just after (no refresh in between)."""
    set_clock(T0)
    reg = client.post(
        "/api/auth/register",
        json={"email": "expiry@example.com", "password": "validPass123", "role": "brand"},
    )
    assert reg.status_code == 201

    advance_clock(ACCESS_TTL_SECONDS - 1)
    me_before = client.get("/api/auth/me")
    assert me_before.status_code == 200
    assert me_before.json()["email"] == "expiry@example.com"

    advance_clock(2)
    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 401
    assert me_after.json()["error"]["code"] == "SESSION_EXPIRED"
