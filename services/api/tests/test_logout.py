from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_logout_kills_access_and_refresh(client: TestClient, db_session: Session):
    reg = client.post(
        "/api/auth/register",
        json={"email": "logout@example.com", "password": "validPass123", "role": "brand"},
    )
    assert reg.status_code == 201
    access_tok = reg.cookies.get("access_token")
    refresh_tok = reg.cookies.get("refresh_token")

    # Logout
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200

    # Cookies cleared
    assert logout_resp.cookies.get("access_token") in (None, "")
    assert logout_resp.cookies.get("refresh_token") in (None, "")

    # Re-using the old refresh token fails
    client.cookies.set("refresh_token", refresh_tok, path="/api/auth")
    ref_fail = client.post("/api/auth/refresh")
    assert ref_fail.status_code == 401

    # Protected me endpoint with old access token fails
    client.cookies.set("access_token", access_tok, path="/")
    me_fail = client.get("/api/auth/me")
    assert me_fail.status_code == 401


def test_other_browser_session_survives(client: TestClient, db_session: Session):
    # Session 1 (Browser 1)
    reg = client.post(
        "/api/auth/register",
        json={"email": "twobrowsers@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201
    s1_refresh = reg.cookies.get("refresh_token")
    s1_access = reg.cookies.get("access_token")

    # Session 2 (Browser 2)
    login2 = client.post(
        "/api/auth/login",
        json={"email": "twobrowsers@example.com", "password": "validPass123"},
    )
    assert login2.status_code == 200
    s2_refresh = login2.cookies.get("refresh_token")
    s2_access = login2.cookies.get("access_token")

    # Logout on Browser 1 (send session 1 cookies)
    client.cookies.set("refresh_token", s1_refresh, path="/api/auth")
    client.cookies.set("access_token", s1_access, path="/")
    logout1 = client.post("/api/auth/logout")
    assert logout1.status_code == 200

    # Session 1 is dead
    client.cookies.set("access_token", s1_access, path="/")
    me_s1 = client.get("/api/auth/me")
    assert me_s1.status_code == 401

    # AC-8: Session 2 is ALIVE and can call me and refresh!
    client.cookies.set("access_token", s2_access, path="/")
    me_s2 = client.get("/api/auth/me")
    assert me_s2.status_code == 200
    assert me_s2.json()["email"] == "twobrowsers@example.com"

    client.cookies.set("refresh_token", s2_refresh, path="/api/auth")
    ref_s2 = client.post("/api/auth/refresh")
    assert ref_s2.status_code == 200
