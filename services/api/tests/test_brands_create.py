"""Spec 0012 AC-2 (add), AC-3 (field limits) and AC-5 (edit keeps the stage)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.models import Brand, BrandStageEvent
from tests.org_flow import OWNER_EMAIL, active_member, code, create_workspace, owner_client


def setup_editor():
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    editor, _ = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    return owner, editor, f"/api/workspaces/{ws['id']}/brands"


def test_add_name_only_defaults_to_aday(api_client: TestClient, db_session: Session, fixed_now):
    _, editor, base = setup_editor()
    resp = editor.post(base, json={"name": "  Kuzey Kahve  "})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["brand"]["name"] == "Kuzey Kahve"
    assert body["brand"]["stage"] == "candidate"
    assert (body["brand"]["instagram"], body["brand"]["note"]) == ("", "")
    # spec 0015 supersedes 0012/AC-2: no e-mail given → the brand has no contact (CB-3, G-2)
    assert "email" not in body["brand"] and body["contacts"] == []
    assert [(h["from"], h["to"], h["by"]) for h in body["history"]] == [(None, "candidate", "mert@ornek.com")]
    listed = editor.get(base).json()["brands"]
    assert [b["name"] for b in listed] == ["Kuzey Kahve"]
    assert editor.get(f"{base}/{body['brand']['id']}").json()["brand"]["name"] == "Kuzey Kahve"


def test_add_all_fields_first_event(api_client: TestClient, db_session: Session, fixed_now):
    owner, _, base = setup_editor()
    resp = owner.post(
        base,
        json={
            "name": "Lavanta Kozmetik",
            "instagram": "@LavantaKozmetik",
            "email": "pr@lavanta-ornek.com",
            "website": "https://lavanta-ornek.com",
            "category": "Kozmetik",
            "note": "Yaz koleksiyonu için görüşme.",
            "stage": "negotiating",
        },
    )
    assert resp.status_code == 201, resp.text
    brand = resp.json()["brand"]
    assert brand["instagram"] == "lavantakozmetik"  # the leading @ is dropped, the handle is stored once
    assert brand["stage"] == "negotiating"
    assert brand["website"] == "https://lavanta-ornek.com"
    # spec 0015 supersedes 0012/AC-2: the e-mail of "Marka ekle" is the primary, unnamed contact (G-2)
    assert "email" not in brand
    contacts = resp.json()["contacts"]
    assert [(c["email"], c["name"], c["primary"]) for c in contacts] == [("pr@lavanta-ornek.com", "", True)]
    history = resp.json()["history"]
    assert len(history) == 1 and history[0]["from"] is None and history[0]["to"] == "negotiating"
    assert history[0]["by"] == OWNER_EMAIL and history[0]["at"] == fixed_now.isoformat()
    # the list carries no contact data (R-10)
    row = owner.get(base).json()["brands"][0]
    assert "email" not in row and "note" not in row
    assert db_session.query(BrandStageEvent).count() == 1


@pytest.mark.parametrize(
    ("body", "field", "ok"),
    [
        ({"name": "a"}, "name", True),
        ({"name": "a" * 80}, "name", True),
        ({"name": ""}, "name", False),
        ({"name": "   "}, "name", False),
        ({"name": "a" * 81}, "name", False),
        ({"name": "x", "instagram": "a" * 30}, "instagram", True),
        ({"name": "x", "instagram": "a" * 31}, "instagram", False),
        ({"name": "x", "instagram": "lavanta kozmetik"}, "instagram", False),
        ({"name": "x", "instagram": "lavanta-kozmetik"}, "instagram", False),
        ({"name": "x", "email": "pr@lavanta"}, "email", False),
        ({"name": "x", "email": "a" * 245 + "@ornek.com"}, "email", False),
        ({"name": "x", "website": "lavanta-ornek.com"}, "website", False),
        ({"name": "x", "website": "javascript:alert(1)"}, "website", False),
        ({"name": "x", "website": "https://" + "a" * 2041}, "website", False),
        ({"name": "x", "category": "k" * 40}, "category", True),
        ({"name": "x", "category": "k" * 41}, "category", False),
        ({"name": "x", "note": "n" * 2000}, "note", True),
        ({"name": "x", "note": "n" * 2001}, "note", False),
        ({"name": "x", "stage": "won"}, "stage", False),
        ({"name": 5}, "name", False),
        # review round 1 M-2: NUL is a fixed rejection, never a 500
        ({"name": "Lav\x00anta"}, "name", False),
        ({"name": "x", "note": "not\x00"}, "note", False),
        ({"name": "x", "category": "\x00"}, "category", False),
        # review round 1 L-1: no mailto: parameters or extra recipients
        ({"name": "x", "email": "pr@lavanta.com?bcc=a@b.co"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com&body=x"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com,b@c.co"}, "email", False),
        ({"name": "x", "email": "pr.ekip+marka@lavanta.com.tr"}, "email", True),
        # verify round 1 G-5: the upper limits are accepted exactly
        ({"name": "x", "email": "a" * 244 + "@ornek.com"}, "email", True),
        ({"name": "x", "website": "https://" + "a" * 2036 + ".com"}, "website", True),
        # review round 2 Low-2: each character alone, a single @
        ({"name": "x", "email": "pr@lavanta.com?subject=x"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com,ekip.com"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com;ekip.com"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com#x"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com%20"}, "email", False),
        ({"name": "x", "email": "pr@lavanta.com/x"}, "email", False),
    ],
)
def test_field_limits(api_client: TestClient, db_session: Session, fixed_now, body, field, ok):
    owner, _, base = setup_editor()
    resp = owner.post(base, json=body)
    if ok:
        assert resp.status_code == 201, resp.text
    else:
        assert resp.status_code == 422, resp.text
        assert code(resp) == "VALIDATION_FAILED"
        assert field in [d["field"] for d in resp.json()["error"]["details"]]
        assert db_session.query(Brand).count() == 0


def test_null_fields_rejected(api_client: TestClient, db_session: Session, fixed_now):
    owner, _, base = setup_editor()
    for field in ("name", "instagram", "email", "website", "category", "note", "stage"):
        body = {"name": "Kuzey Kahve", field: None}
        resp = owner.post(base, json=body)
        assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", field
        assert ("FIELD_NULL" in [d["code"] for d in resp.json()["error"]["details"]]), field
    created = owner.post(base, json={"name": "Kuzey Kahve"}).json()["brand"]
    resp = owner.patch(f"{base}/{created['id']}", json={"note": None})
    assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED"
    assert db_session.query(Brand).count() == 1


def test_edit_keeps_stage_no_event(api_client: TestClient, db_session: Session, fixed_now):
    owner, editor, base = setup_editor()
    created = owner.post(base, json={"name": "Kuzey Kahve", "stage": "contacted"}).json()["brand"]
    resp = editor.patch(
        f"{base}/{created['id']}",
        json={"name": "Kuzey Kahve Kavurma", "instagram": "kuzeykahve", "note": "Ocakta tekrar yazılacak."},
    )
    assert resp.status_code == 200, resp.text
    brand = resp.json()["brand"]
    assert (brand["name"], brand["instagram"], brand["note"], brand["stage"]) == (
        "Kuzey Kahve Kavurma", "kuzeykahve", "Ocakta tekrar yazılacak.", "contacted",
    )
    assert len(resp.json()["history"]) == 1
    # the stage cannot be edited here; an empty text clears an optional field
    staged = editor.patch(f"{base}/{created['id']}", json={"stage": "agreed"})
    assert staged.status_code == 422 and code(staged) == "VALIDATION_FAILED"
    cleared = editor.patch(f"{base}/{created['id']}", json={"instagram": ""}).json()["brand"]
    assert cleared["instagram"] == "" and cleared["stage"] == "contacted"
    assert db_session.query(BrandStageEvent).count() == 1


def test_unchanged_edit_keeps_updated_at(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 L-3: a save that changes nothing does not move the brand up the list (R-8)."""
    owner, editor, base = setup_editor()
    created = owner.post(base, json={"name": "Kuzey Kahve", "category": "Kahve"}).json()["brand"]
    path = f"{base}/{created['id']}"
    advance_clock(60)
    same = editor.patch(
        path,
        # spec 0015 G-2: the edit form has no e-mail field
        json={"name": "Kuzey Kahve", "instagram": "", "website": "", "category": "Kahve", "note": ""},
    )
    assert same.status_code == 200, same.text
    assert same.json()["brand"]["updatedAt"] == created["updatedAt"]
    advance_clock(60)
    changed = editor.patch(path, json={"category": "Kavurma"}).json()["brand"]
    assert changed["updatedAt"] > created["updatedAt"]


def test_nul_rejected_with_fixed_code(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 M-2: PostgreSQL text holds no NUL; add and edit both answer 422 FIELD_CHARS."""
    owner, _, base = setup_editor()
    resp = owner.post(base, json={"name": "Lavanta", "note": "a\x00b"})
    assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED"
    assert resp.json()["error"]["details"] == [
        {"field": "note", "code": "FIELD_CHARS", "message": "Not geçersiz bir karakter içeriyor."}
    ]
    created = owner.post(base, json={"name": "Lavanta"}).json()["brand"]
    edit = owner.patch(f"{base}/{created['id']}", json={"note": "a\x00b"})
    assert edit.status_code == 422 and edit.json()["error"]["details"][0]["code"] == "FIELD_CHARS"
    # spec 0015 supersedes 0012/AC-5 (e-mail edit): the e-mail is taken on creation and on a contact
    added = owner.post(base, json={"name": "Kuzey", "email": "a\x00@b.co"})
    assert added.status_code == 422 and added.json()["error"]["details"][0]["code"] == "FIELD_CHARS"
    contact = owner.post(f"{base}/{created['id']}/contacts", json={"email": "a\x00@b.co"})
    assert contact.status_code == 422 and contact.json()["error"]["details"][0]["code"] == "FIELD_CHARS"
    assert db_session.query(Brand).count() == 1
