"""Spec 0011 CB-2, PB-1: an account opened with roles in several workspaces gets exactly those roles,
and a grant list with one unknown workspace opens nothing at all. Pins today's server behavior
(the server is not changed in 0011)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import OrgMember, User, WorkspaceMember
from tests.org_flow import TEMP_PASSWORD, add_member, code, create_workspace, owner_client

UNKNOWN = "00000000-0000-7000-8000-000000000000"


def test_roles_in_several_workspaces(api_client: TestClient, db_session: Session):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "Badem Kahvaltı", kind="local_business")
    c = create_workspace(owner, "Üçüncü")  # left at "Erişim yok": no role there

    resp = add_member(owner, "ece@ornek.com", [(a["id"], "editor"), (b["id"], "manager")])
    assert resp.status_code == 201, resp.text
    assert TEMP_PASSWORD not in resp.text
    member = resp.json()["member"]
    assert sorted((w["workspaceId"], w["role"]) for w in member["workspaces"]) == sorted(
        [(a["id"], "editor"), (b["id"], "manager")]
    )

    rows = db_session.query(WorkspaceMember).filter_by(user_id=member["id"]).all()
    assert {(r.workspace_id, r.role) for r in rows} == {(a["id"], "editor"), (b["id"], "manager")}
    assert all(r.workspace_id != c["id"] for r in rows)

    # the organization view shows the new member's roles straight away
    listed = owner.get("/api/org/members").json()["members"]
    ece = next(m for m in listed if m["email"] == "ece@ornek.com")
    assert sorted((w["workspaceId"], w["role"]) for w in ece["workspaces"]) == sorted(
        [(a["id"], "editor"), (b["id"], "manager")]
    )

    # no roles at all: a member with no workspace role (0010 behavior)
    bare = add_member(owner, "rolsuz@ornek.com")
    assert bare.status_code == 201
    assert bare.json()["member"]["workspaces"] == []
    assert db_session.query(WorkspaceMember).filter_by(user_id=bare.json()["member"]["id"]).count() == 0


def test_unknown_workspace_among_grants_opens_nothing(api_client: TestClient, db_session: Session):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "Badem Kahvaltı", kind="local_business")
    before_roles = db_session.query(WorkspaceMember).count()
    before_members = db_session.query(OrgMember).count()

    resp = add_member(owner, "karisik@ornek.com", [(a["id"], "editor"), (UNKNOWN, "viewer"), (b["id"], "manager")])
    assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
    assert TEMP_PASSWORD not in resp.text

    assert db_session.query(User).filter_by(email="karisik@ornek.com").count() == 0
    assert db_session.query(WorkspaceMember).count() == before_roles
    assert db_session.query(OrgMember).count() == before_members
