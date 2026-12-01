"""Spec 0010 AC-3: the owner creates and edits workspaces; field limits and unique names."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Workspace
from tests.org_flow import active_member, code, create_workspace, owner_client


def test_owner_creates_and_edits(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "  thedidivibe  ", "creator", description=" Instagram creator hesabı ")
    assert ws["name"] == "thedidivibe"
    assert ws["kind"] == "creator"
    assert ws["description"] == "Instagram creator hesabı"
    assert ws["role"] == "manager"

    resp = owner.patch(f"/api/workspaces/{ws['id']}", json={"name": "Badem Kahvaltı", "kind": "local_business"})
    assert resp.status_code == 200
    edited = resp.json()["workspace"]
    assert (edited["name"], edited["kind"], edited["description"]) == (
        "Badem Kahvaltı",
        "local_business",
        "Instagram creator hesabı",
    )
    listed = owner.get("/api/workspaces").json()["workspaces"]
    assert [(w["name"], w["memberCount"]) for w in listed] == [("Badem Kahvaltı", 1)]
    # no delete in this work
    assert owner.delete(f"/api/workspaces/{ws['id']}").status_code == 405
    assert db_session.query(Workspace).count() == 1


@pytest.mark.parametrize(
    ("body", "ok", "field", "detail_code"),
    [
        ({"name": "a"}, True, None, None),
        ({"name": "a" * 80}, True, None, None),
        ({"name": ""}, False, "name", "NAME_LENGTH"),
        ({"name": "   "}, False, "name", "NAME_LENGTH"),
        ({"name": "a" * 81}, False, "name", "NAME_LENGTH"),
        ({"name": "ok", "description": ""}, True, None, None),
        ({"name": "ok", "description": "d" * 500}, True, None, None),
        ({"name": "ok", "description": "d" * 501}, False, "description", "DESCRIPTION_LENGTH"),
        ({"name": "ok", "description": "  " + "d" * 500 + "  "}, True, None, None),
        ({"name": "ok", "kind": "shop"}, False, "kind", "KIND_INVALID"),
    ],
)
def test_field_boundaries(api_client: TestClient, db_session: Session, body, ok, field, detail_code):
    owner = owner_client()
    payload = {"kind": "creator", **body}
    resp = owner.post("/api/workspaces", json=payload)
    if ok:
        assert resp.status_code == 201, resp.text
        target = resp.json()["workspace"]["id"]  # editing it to its own values is allowed
    else:
        assert resp.status_code == 422
        details = resp.json()["error"]["details"]
        assert (field, detail_code) in [(d["field"], d["code"]) for d in details]
        assert db_session.query(Workspace).count() == 0
        target = create_workspace(owner, "kenar")["id"]

    # the same limits hold on edit
    edit = owner.patch(f"/api/workspaces/{target}", json=body)
    assert edit.status_code == (200 if ok else 422), edit.text


def test_name_unique_case_trim(api_client: TestClient, db_session: Session):
    owner = owner_client()
    first = create_workspace(owner, "Badem Kahvaltı")
    for name in ("badem kahvaltı", "  BADEM KAHVALTI  ".replace("I", "ı"), " Badem Kahvaltı "):
        resp = owner.post("/api/workspaces", json={"name": name, "kind": "local_business"})
        assert resp.status_code == 409, name
        assert code(resp) == "WORKSPACE_NAME_TAKEN"
    other = create_workspace(owner, "thedidivibe")
    clash = owner.patch(f"/api/workspaces/{other['id']}", json={"name": " BADEM Kahvaltı"})
    assert clash.status_code == 409 and code(clash) == "WORKSPACE_NAME_TAKEN"
    # renaming a workspace to its own name in another case is allowed
    assert owner.patch(f"/api/workspaces/{first['id']}", json={"name": "badem Kahvaltı"}).status_code == 200
    assert db_session.query(Workspace).count() == 2


def test_non_owner_rejected(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    for role in ("manager", "editor", "viewer"):
        c, _ = active_member(owner, f"{role}@ornek.com", [(ws["id"], role)])
        created = c.post("/api/workspaces", json={"name": f"yeni {role}", "kind": "creator"})
        assert created.status_code == 403 and code(created) == "OWNER_ONLY"
        edited = c.patch(f"/api/workspaces/{ws['id']}", json={"name": "değişti"})
        assert edited.status_code == 403 and code(edited) == "OWNER_ONLY"
    assert db_session.query(Workspace).count() == 1
    assert db_session.query(Workspace).one().name == "thedidivibe"
