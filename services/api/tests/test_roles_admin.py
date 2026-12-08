"""0008 role tests, converted by spec 0010 (plan R-2): roles and ownership come only from the server's
records, never from the client (R-6, AC-6); the platform admin and its command are gone (R-5a, AC-10)."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User, WorkspaceMember
from tests.org_flow import active_member, code, create_workspace, owner_client


def test_role_immutable_and_client_identity_ignored(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    member, member_id = active_member(owner, "immutable@example.com", [(ws["id"], "viewer")])

    # Client tries to send spoofed role, ownership or workspace in headers or body
    spoof = {"X-User-Role": "admin", "X-Role": "manager", "Role": "owner", "X-Workspace": ws["id"]}
    me_resp = member.get("/api/me", headers=spoof)
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["user"]["isOwner"] is False
    assert [w["role"] for w in me["workspaces"]] == ["viewer"]

    # a viewer who claims a higher role in the body still cannot change anything
    resp = member.patch(f"/api/workspaces/{ws['id']}", json={"name": "Başka ad"}, headers=spoof)
    assert resp.status_code == 403
    assert code(resp) == "OWNER_ONLY"
    resp = member.put(
        f"/api/workspaces/{ws['id']}/members/{member_id}", json={"role": "manager"}, headers=spoof
    )
    assert resp.status_code == 403
    assert code(resp) == "ROLE_FORBIDDEN"
    row = db_session.query(WorkspaceMember).filter_by(user_id=member_id).first()
    assert row is not None and row.role == "viewer"


def test_admin_grant_command(api_client: TestClient, db_session: Session):
    # The admin module and its grant-admin command no longer exist
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.admin")
    api_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "app.admin", "grant-admin", "candidate@example.com"],
        cwd=api_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0

    # The setup command offers no admin either: its only command is init-org
    help_out = subprocess.run(
        [sys.executable, "-m", "app.setup_cli", "--help"],
        cwd=api_dir,
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    assert "init-org" in help_out
    assert "admin" not in help_out

    # Nobody holds an "admin" role
    assert db_session.query(User).filter(User.role == "admin").count() == 0
