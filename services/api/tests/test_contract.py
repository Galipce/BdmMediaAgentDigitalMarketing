from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_contract_register_and_login_payload_shapes(
    client: TestClient, db_session: Session
) -> None:
    # 1. Register with exact contract payload
    reg_payload = {
        "email": "contract.user@example.com",
        "password": "validContractPassword123",
        "role": "creator",
    }
    reg_resp = client.post("/api/auth/register", json=reg_payload)
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()

    # Verify response schema contract
    assert "user" in reg_data
    user = reg_data["user"]
    assert "id" in user
    assert user["email"] == "contract.user@example.com"
    assert user["role"] == "creator"
    assert "createdAt" in user

    # 2. Login with exact contract payload
    login_payload = {
        "email": "contract.user@example.com",
        "password": "validContractPassword123",
    }
    login_resp = client.post("/api/auth/login", json=login_payload)
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "user" in login_data
    assert login_data["user"]["email"] == "contract.user@example.com"

    # 3. GET /api/auth/me returns User schema
    me_resp = client.get("/api/auth/me")
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["id"] == user["id"]
    assert me_data["email"] == user["email"]
    assert me_data["role"] == "creator"


def test_contract_error_response_shape(client: TestClient) -> None:
    # Invalid registration triggering validation failure
    resp = client.post(
        "/api/auth/register",
        json={"email": "bad", "password": "short", "role": "invalid"},
    )
    assert resp.status_code == 422
    err_data = resp.json()

    assert "error" in err_data
    err = err_data["error"]
    assert "code" in err
    assert "message" in err
    assert "details" in err
    assert err["code"] == "VALIDATION_FAILED"
    assert isinstance(err["details"], list)
    assert len(err["details"]) > 0
    for detail in err["details"]:
        assert "field" in detail
        assert "code" in detail or "reason" in detail
        assert "message" in detail
