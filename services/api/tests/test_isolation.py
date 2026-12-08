"""Spec 0010 AC-6 (isolation) and the owner's read-all of AC-10."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Workspace, WorkspaceMember
from tests.org_flow import active_member, create_workspace, owner_client

MISSING = "00000000-0000-7000-8000-000000000000"


def requests_on(c: TestClient, ws_id: str, user_id: str):
    base = f"/api/workspaces/{ws_id}"
    return [
        c.get(base),
        c.patch(base, json={"name": "ele geçirildi"}),
        c.get(f"{base}/members"),
        c.put(f"{base}/members/{user_id}", json={"role": "manager"}),
        c.delete(f"{base}/members/{user_id}"),
    ]


def test_other_workspace_identical_to_missing(api_client: TestClient, db_session: Session):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "Badem Kahvaltı", "local_business")
    member, member_id = active_member(owner, "ece@ornek.com", [(a["id"], "manager")])

    for role_b, role_missing in zip(requests_on(member, b["id"], member_id), requests_on(member, MISSING, member_id), strict=True):
        assert role_b.status_code == role_missing.status_code == 404
        assert role_b.json() == role_missing.json()
        assert role_b.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
        assert "Badem" not in role_b.text

    listed = member.get("/api/workspaces").json()["workspaces"]
    assert [w["id"] for w in listed] == [a["id"]]
    assert [w["id"] for w in member.get("/api/me").json()["workspaces"]] == [a["id"]]
    # nothing of B changed and the member got no role there
    assert db_session.query(Workspace).filter_by(id=b["id"]).one().name == "Badem Kahvaltı"
    assert db_session.query(WorkspaceMember).filter_by(workspace_id=b["id"]).count() == 0


def test_client_role_fields_ignored(api_client: TestClient, db_session: Session):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "Badem Kahvaltı", "local_business")
    member, member_id = active_member(owner, "ece@ornek.com", [(a["id"], "viewer")])
    spoof = {"X-Workspace-Id": b["id"], "X-Role": "manager", "X-Owner": "true"}
    # role, ownership or workspace sent by the client is not a field the API knows
    resp = member.put(
        f"/api/workspaces/{a['id']}/members/{member_id}",
        json={"role": "manager", "isOwner": True, "workspaceId": b["id"]},
        headers=spoof,
    )
    assert (resp.status_code, resp.json()["error"]["code"]) == (403, "ROLE_FORBIDDEN")
    assert member.get(f"/api/workspaces/{b['id']}", headers=spoof).status_code == 404
    assert member.get(f"/api/workspaces/{b['id']}?role=manager&owner=1").status_code == 404
    login_spoof = member.post("/api/auth/login", json={"email": "ece@ornek.com", "password": "yeniSifrem12345", "isOwner": True, "role": "manager"})
    assert login_spoof.status_code == 200 and login_spoof.json()["user"]["isOwner"] is False
    assert db_session.query(WorkspaceMember).filter_by(user_id=member_id).one().role == "viewer"


def test_owner_reads_every_workspace(api_client: TestClient):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "Badem Kahvaltı", "local_business")
    listed = owner.get("/api/workspaces").json()["workspaces"]
    assert {w["id"] for w in listed} == {a["id"], b["id"]}
    assert all(w["role"] == "manager" for w in listed)
    for ws in (a, b):
        assert owner.get(f"/api/workspaces/{ws['id']}").status_code == 200
        assert owner.get(f"/api/workspaces/{ws['id']}/members").status_code == 200
