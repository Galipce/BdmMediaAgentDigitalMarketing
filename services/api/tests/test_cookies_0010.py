"""Review M-4 (spec 0010): the session cookies the production app sets on sign-in and refresh.

`test_cookies.py` reads its attributes off the closed register path, which since plan 0010 A-2 is the
test seed app; this file pins the same attributes on the real /api/auth/login and /api/auth/refresh."""

from fastapi.testclient import TestClient

from tests.conftest import create_user


def cookie_header(resp, name: str) -> str:
    headers = [h for h in resp.headers.get_list("set-cookie") if h.startswith(f"{name}=")]
    assert len(headers) == 1, (name, resp.headers.get_list("set-cookie"))
    return headers[0].lower()


def assert_session_cookies(resp) -> None:
    access = cookie_header(resp, "access_token")
    refresh = cookie_header(resp, "refresh_token")
    for header, path in ((access, "path=/;"), (refresh, "path=/api/auth")):
        assert "httponly" in header
        assert "secure" in header
        assert "samesite=strict" in header
        assert "max-age=604800" in header
        assert path in header + ";"
    assert "path=/api/auth" not in access
    for name in ("access_token", "refresh_token"):
        assert resp.cookies[name] not in resp.text
    assert "token" not in resp.text


def test_login_and_refresh_cookie_attributes(api_client: TestClient):
    create_user("cerez@ornek.com", "validPassword123")
    login = api_client.post("/api/auth/login", json={"email": "cerez@ornek.com", "password": "validPassword123"})
    assert login.status_code == 200
    assert_session_cookies(login)

    api_client.cookies.set("refresh_token", login.cookies["refresh_token"], path="/api/auth")
    refreshed = api_client.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    assert_session_cookies(refreshed)
