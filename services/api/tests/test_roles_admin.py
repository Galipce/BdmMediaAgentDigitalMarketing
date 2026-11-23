from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


from app.models import User


def test_role_immutable_and_client_identity_ignored(client: TestClient, db_session: Session):
    # Register as creator
    reg = client.post(
        "/api/auth/register",
        json={"email": "immutable@example.com", "password": "validPass123", "role": "creator"},
    )
    assert reg.status_code == 201

    # Client tries to send spoofed role in headers or body
    me_resp = client.get(
        "/api/auth/me",
        headers={"X-User-Role": "admin", "X-Role": "admin", "Role": "admin"},
    )
    assert me_resp.status_code == 200
    # Role MUST come from server DB record (creator), not client headers
    assert me_resp.json()["role"] == "creator"


def test_admin_grant_command(client: TestClient, db_session: Session):
    email = "candidate@example.com"
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": "validPass123", "role": "brand"},
    )
    assert reg.status_code == 201

    # Check initial role is brand
    me_before = client.get("/api/auth/me")
    assert me_before.status_code == 200
    assert me_before.json()["role"] == "brand"

    # Run admin grant CLI command
    from app.admin import grant_admin

    success = grant_admin(email)
    assert success is True

    # User in DB is now admin
    user = db_session.query(User).filter_by(email=email).first()
    assert user is not None
    db_session.refresh(user)
    assert user.role == "admin"

    # me endpoint returns admin
    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["role"] == "admin"

    # Granting admin to non-existent email returns False
    ghost_success = grant_admin("ghost@example.com")
    assert ghost_success is False
