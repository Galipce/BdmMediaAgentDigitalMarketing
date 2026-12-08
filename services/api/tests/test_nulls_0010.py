"""Spec 0010 AC-12 / R-10: a field sent as null is rejected with a fixed reason code, on every endpoint
that takes a body; unknown fields and wrong types too."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, Workspace, WorkspaceMember
from tests.org_flow import TEMP_PASSWORD, active_member, add_member, create_workspace, login, owner_client


def details(resp) -> list[tuple[str, str]]:
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_FAILED"
    return [(d["field"], d["code"]) for d in resp.json()["error"]["details"]]


@pytest.mark.parametrize("field", ["name", "kind", "description"])
def test_null_fields_rejected(api_client: TestClient, db_session: Session, field: str):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe", description="ilk")
    _, member_id = active_member(owner, "ece@ornek.com", [(ws["id"], "viewer")])

    body = {"name": "Yeni", "kind": "creator", "description": "x", field: None}
    assert (field, "FIELD_NULL") in details(owner.post("/api/workspaces", json=body))
    assert (field, "FIELD_NULL") in details(owner.patch(f"/api/workspaces/{ws['id']}", json={field: None}))
    assert db_session.query(Workspace).count() == 1
    assert db_session.query(Workspace).one().description == "ilk"

    # the other bodies of 0010, one null field each
    for f in ("email", "temporaryPassword", "workspaces"):
        b = {"email": "yeni@ornek.com", "temporaryPassword": TEMP_PASSWORD, f: None}
        assert (f, "FIELD_NULL") in details(owner.post("/api/org/members", json=b))
    assert ("workspaces", "FIELD_NULL") in details(
        owner.post("/api/org/members", json={"email": "yeni@ornek.com", "temporaryPassword": TEMP_PASSWORD, "workspaces": [None]})
    )
    assert ("workspaces", "FIELD_NULL") in details(
        owner.post(
            "/api/org/members",
            json={"email": "yeni@ornek.com", "temporaryPassword": TEMP_PASSWORD, "workspaces": [{"workspaceId": None, "role": "viewer"}]},
        )
    )
    assert db_session.query(User).filter_by(email="yeni@ornek.com").count() == 0
    assert ("role", "FIELD_NULL") in details(
        owner.put(f"/api/workspaces/{ws['id']}/members/{member_id}", json={"role": None})
    )
    assert db_session.query(WorkspaceMember).filter_by(user_id=member_id).one().role == "viewer"

    assert add_member(owner, "ilk@ornek.com").status_code == 201
    first = login("ilk@ornek.com", TEMP_PASSWORD)
    assert ("newPassword", "FIELD_NULL") in details(first.post("/api/me/password", json={"newPassword": None}))


def test_unknown_and_wrong_types(api_client: TestClient):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    assert ("owner", "FIELD_UNKNOWN") in details(owner.post("/api/workspaces", json={"name": "A", "kind": "creator", "owner": True}))
    assert ("name", "FIELD_TYPE") in details(owner.post("/api/workspaces", json={"name": 5, "kind": "creator"}))
    assert ("description", "FIELD_TYPE") in details(owner.patch(f"/api/workspaces/{ws['id']}", json={"description": ["x"]}))
    assert ("body", "FIELD_TYPE") in details(owner.post("/api/workspaces", json=["name"]))
    assert ("role", "FIELD_TYPE") in details(owner.put(f"/api/workspaces/{ws['id']}/members/x", json={"role": 1}))
    assert ("isOwner", "FIELD_UNKNOWN") in details(
        owner.post("/api/org/members", json={"email": "a@ornek.com", "temporaryPassword": TEMP_PASSWORD, "isOwner": True})
    )
    assert ("email", "FIELD_TYPE") in details(owner.post("/api/org/members", json={"email": 7, "temporaryPassword": TEMP_PASSWORD}))


def test_empty_string_is_not_null(api_client: TestClient):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe", description="ilk")
    # an empty description is a valid value (0 characters), not a null
    resp = owner.patch(f"/api/workspaces/{ws['id']}", json={"description": ""})
    assert resp.status_code == 200 and resp.json()["workspace"]["description"] == ""
