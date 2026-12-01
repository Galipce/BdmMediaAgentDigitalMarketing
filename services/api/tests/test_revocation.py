"""Spec 0010 AC-7: a role change or a removal holds on the member's next request."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import SessionModel
from tests.org_flow import NEW_PASSWORD, active_member, code, create_workspace, login, new_client, owner_client


def test_role_change_next_request(api_client: TestClient):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    member, member_id = active_member(owner, "ece@ornek.com", [(ws["id"], "manager")])
    members_url = f"/api/workspaces/{ws['id']}/members"
    assert member.get(members_url).status_code == 200

    # demoted: the very next request, same session, no new token
    assert owner.put(f"{members_url}/{member_id}", json={"role": "viewer"}).status_code == 200
    resp = member.get(members_url)
    assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
    assert member.get("/api/me").json()["workspaces"][0]["role"] == "viewer"

    # taken out of the workspace: it is "not found" on the next request
    assert owner.delete(f"{members_url}/{member_id}").status_code == 204
    gone = member.get(f"/api/workspaces/{ws['id']}")
    assert gone.status_code == 404 and code(gone) == "WORKSPACE_NOT_FOUND"
    assert member.get("/api/me").json()["workspaces"] == []


def test_removed_member_sessions_end_and_login_fails(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    member, member_id = active_member(owner, "ece@ornek.com", [(ws["id"], "editor")])
    second = login("ece@ornek.com", NEW_PASSWORD)  # another browser

    assert owner.delete(f"/api/org/members/{member_id}").status_code == 204

    for c in (member, second):
        assert c.get("/api/me").status_code == 401
        assert c.get("/api/auth/me").status_code == 401
        assert c.get(f"/api/workspaces/{ws['id']}").status_code == 401
        assert c.post("/api/auth/refresh").status_code == 401
    assert db_session.query(SessionModel).filter_by(user_id=member_id, is_revoked=False).count() == 0

    # cannot sign in again; the answer is the same as for a wrong password
    resp = new_client().post("/api/auth/login", json={"email": "ece@ornek.com", "password": NEW_PASSWORD})
    wrong = new_client().post("/api/auth/login", json={"email": "ece@ornek.com", "password": "yanlisSifre1"})
    assert resp.status_code == wrong.status_code == 401
    assert resp.json() == wrong.json()

    # gone from the member list, and a second removal is "not found"
    assert "ece@ornek.com" not in owner.get("/api/org/members").text
    again = owner.delete(f"/api/org/members/{member_id}")
    assert again.status_code == 404 and code(again) == "MEMBER_NOT_FOUND"
