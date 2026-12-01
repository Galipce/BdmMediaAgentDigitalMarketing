"""0008 contract tests, converted by spec 0010 (plan R-2): the register contract is gone (R-1); the login,
/api/auth/me and /api/me shapes the web client reads are pinned here instead."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import create_user
from tests.org_flow import owner_client


def test_contract_login_and_me_payload_shapes(
    api_client: TestClient, db_session: Session
) -> None:
    create_user("contract.user@example.com", "validContractPassword123")

    # 1. Login with exact contract payload
    login_payload = {
        "email": "contract.user@example.com",
        "password": "validContractPassword123",
    }
    login_resp = api_client.post("/api/auth/login", json=login_payload)
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "user" in login_data
    user = login_data["user"]
    assert "id" in user
    assert user["email"] == "contract.user@example.com"
    assert user["role"] == "creator"
    assert user["isOwner"] is False
    assert user["mustChangePassword"] is False
    assert "createdAt" in user
    assert "password" not in user

    # 2. GET /api/auth/me returns the same user
    me_resp = api_client.get("/api/auth/me")
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["id"] == user["id"]
    assert me_data["email"] == user["email"]
    assert me_data["role"] == "creator"
    assert me_data["isOwner"] is False


def test_contract_error_response_shape(api_client: TestClient) -> None:
    # Invalid workspace triggering validation failure
    owner = owner_client()
    resp = owner.post("/api/workspaces", json={"name": "", "kind": "invalid", "description": 5})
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

    # /api/me: the organization, the owner flag and the workspaces with the member's role
    me = owner.get("/api/me").json()
    assert me["organization"] == {"name": "BDM Media"}
    assert me["user"]["isOwner"] is True
    assert me["workspaces"] == []
