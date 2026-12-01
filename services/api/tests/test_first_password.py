"""Spec 0010 AC-4: the first sign-in sets the member's own password before anything else."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.org_flow import NEW_PASSWORD, TEMP_PASSWORD, add_member, code, create_workspace, login, new_client, owner_client


def test_blocked_until_changed(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    assert add_member(owner, "ece@ornek.com", [(ws["id"], "manager")]).status_code == 201

    c = login("ece@ornek.com", TEMP_PASSWORD)
    me = c.get("/api/me").json()
    assert me["user"]["mustChangePassword"] is True
    assert me["workspaces"] == []  # nothing of a workspace before the password is set

    for method, path in (
        ("get", "/api/workspaces"),
        ("get", f"/api/workspaces/{ws['id']}"),
        ("get", f"/api/workspaces/{ws['id']}/members"),
        ("patch", f"/api/workspaces/{ws['id']}"),
        ("post", "/api/workspaces"),
        ("get", "/api/org/members"),
    ):
        resp = getattr(c, method)(path)
        assert resp.status_code == 403, (method, path)
        assert code(resp) == "PASSWORD_CHANGE_REQUIRED"

    # the 0008 rules hold for the new password
    short = c.post("/api/me/password", json={"newPassword": "kisa"})
    assert short.status_code == 422
    assert short.json()["error"]["details"][0]["code"] == "PASSWORD_LENGTH"

    assert c.post("/api/me/password", json={"newPassword": NEW_PASSWORD}).status_code == 204
    assert c.get(f"/api/workspaces/{ws['id']}").status_code == 200
    # set once: the step is not a general password change
    again = c.post("/api/me/password", json={"newPassword": "baskaSifre12345"})
    assert again.status_code == 409 and code(again) == "PASSWORD_ALREADY_SET"

    # later sign-ins open straight into the panel; the temporary password no longer works
    assert new_client().post("/api/auth/login", json={"email": "ece@ornek.com", "password": TEMP_PASSWORD}).status_code == 401
    later = login("ece@ornek.com", NEW_PASSWORD)
    me = later.get("/api/me").json()
    assert me["user"]["mustChangePassword"] is False
    assert [w["id"] for w in me["workspaces"]] == [ws["id"]]


def test_temp_password_never_returned(api_client: TestClient, db_session: Session):
    owner = owner_client()
    resp = add_member(owner, "ece@ornek.com")
    c = new_client()
    login_resp = c.post("/api/auth/login", json={"email": "ece@ornek.com", "password": TEMP_PASSWORD})
    for r in (resp, login_resp, c.get("/api/me"), c.get("/api/auth/me"), owner.get("/api/org/members")):
        assert TEMP_PASSWORD not in r.text
        assert "password_hash" not in r.text and "passwordHash" not in r.text
    user = db_session.query(User).filter_by(email="ece@ornek.com").one()
    assert TEMP_PASSWORD not in user.password_hash
