"""Spec 0010 AC-4 (adding members) and the owner-only account opening of R-5."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import OrgMember, User, WorkspaceMember
from tests.org_flow import TEMP_PASSWORD, active_member, add_member, code, create_workspace, owner_client


def test_add_member_rules(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    resp = add_member(owner, "  Ece@Ornek.com ", [(ws["id"], "editor")])
    assert resp.status_code == 201
    member = resp.json()["member"]
    assert member["email"] == "ece@ornek.com"
    assert member["isOwner"] is False
    assert member["mustChangePassword"] is True
    assert member["workspaces"] == [{"workspaceId": ws["id"], "role": "editor"}]
    assert TEMP_PASSWORD not in resp.text

    user = db_session.query(User).filter_by(email="ece@ornek.com").one()
    assert user.password_hash.startswith("$argon2id$") and TEMP_PASSWORD not in user.password_hash
    assert db_session.get(OrgMember, user.id) is not None

    listed = owner.get("/api/org/members")
    assert listed.status_code == 200
    assert TEMP_PASSWORD not in listed.text
    emails = [m["email"] for m in listed.json()["members"]]
    assert emails == sorted(emails) and "ece@ornek.com" in emails and "sahip@ornek.com" in emails

    # a grant to a workspace that does not exist opens no account
    bad = add_member(owner, "yok@ornek.com", [("00000000-0000-7000-8000-000000000000", "viewer")])
    assert bad.status_code == 404 and code(bad) == "WORKSPACE_NOT_FOUND"
    assert db_session.query(User).filter_by(email="yok@ornek.com").count() == 0


def test_duplicate_email(api_client: TestClient, db_session: Session):
    owner = owner_client()
    assert add_member(owner, "ece@ornek.com").status_code == 201
    again = add_member(owner, "ECE@ornek.com ")
    assert again.status_code == 409 and code(again) == "EMAIL_TAKEN"
    # the owner's own address is taken too
    assert code(add_member(owner, "sahip@ornek.com")) == "EMAIL_TAKEN"
    assert db_session.query(User).filter_by(email="ece@ornek.com").count() == 1


def test_only_owner_opens_accounts(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    manager, _ = active_member(owner, "yonetici@ornek.com", [(ws["id"], "manager")])
    resp = add_member(manager, "yeni@ornek.com", [(ws["id"], "viewer")])
    assert resp.status_code == 403 and code(resp) == "OWNER_ONLY"
    assert manager.get("/api/org/members").status_code == 403
    assert db_session.query(User).filter_by(email="yeni@ornek.com").count() == 0
    assert db_session.query(WorkspaceMember).count() == 1
