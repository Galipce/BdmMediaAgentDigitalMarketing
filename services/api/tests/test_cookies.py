from fastapi.testclient import TestClient


def test_cookie_attributes_and_no_token_in_body(client: TestClient):
    # Test on register
    resp_reg = client.post(
        "/api/auth/register",
        json={"email": "cookies@example.com", "password": "validPassword123", "role": "brand"},
    )
    assert resp_reg.status_code == 201

    # Check Set-Cookie headers
    set_cookie_headers = resp_reg.headers.get_list("set-cookie")
    assert len(set_cookie_headers) >= 2

    access_cookie_header = next((h for h in set_cookie_headers if h.startswith("access_token=")), None)
    refresh_cookie_header = next((h for h in set_cookie_headers if h.startswith("refresh_token=")), None)

    assert access_cookie_header is not None
    assert refresh_cookie_header is not None

    # Verify access_token attributes: HttpOnly, Path=/, SameSite=Strict, Secure, Max-Age 7 days (H-4)
    access_lower = access_cookie_header.lower()
    assert "httponly" in access_lower
    assert "path=/" in access_lower
    assert "samesite=strict" in access_lower
    assert "secure" in access_lower
    assert "max-age=604800" in access_lower

    # Verify refresh_token attributes: HttpOnly, Path=/api/auth, SameSite=Strict, Secure, Max-Age 7 days
    refresh_lower = refresh_cookie_header.lower()
    assert "httponly" in refresh_lower
    assert "path=/api/auth" in refresh_lower
    assert "samesite=strict" in refresh_lower
    assert "secure" in refresh_lower
    assert "max-age=604800" in refresh_lower

    # AC-9: No tokens in response body
    reg_access_val = resp_reg.cookies["access_token"]
    reg_refresh_val = resp_reg.cookies["refresh_token"]
    assert reg_access_val not in resp_reg.text
    assert reg_refresh_val not in resp_reg.text
    assert "token" not in resp_reg.text

    # Test on login
    resp_login = client.post(
        "/api/auth/login",
        json={"email": "cookies@example.com", "password": "validPassword123"},
    )
    assert resp_login.status_code == 200
    login_access_val = resp_login.cookies["access_token"]
    login_refresh_val = resp_login.cookies["refresh_token"]
    assert login_access_val not in resp_login.text
    assert login_refresh_val not in resp_login.text
    assert "token" not in resp_login.text

    # Test on refresh
    client.cookies.set("refresh_token", login_refresh_val, path="/api/auth")
    resp_ref = client.post("/api/auth/refresh")
    assert resp_ref.status_code == 200
    ref_access_val = resp_ref.cookies["access_token"]
    ref_refresh_val = resp_ref.cookies["refresh_token"]
    assert ref_access_val not in resp_ref.text
    assert ref_refresh_val not in resp_ref.text
    assert "token" not in resp_ref.text
