"""Spec 0015 CB-1, CB-2 (a brand's contacts), G-2 (the brand forms), PB-3 (isolation)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import BrandContact
from tests.contacts_flow import AYSE, EMAIL, MERT, Setup, add, brand_url, contacts, contacts_url, emails, find
from tests.org_flow import code, create_workspace


def test_editor_admin_manage_contacts(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    assert emails(s) == [(EMAIL, True)]
    resp = add(s.editor, s, AYSE, "Ayşe Yılmaz — PR")
    assert resp.status_code == 201, resp.text
    assert [(c["email"], c["name"], c["primary"]) for c in resp.json()["contacts"]] == [
        (EMAIL, "", True),
        (AYSE, "Ayşe Yılmaz — PR", False),
    ]
    ayse = find(s, AYSE)
    edited = s.manager.patch(f"{contacts_url(s)}/{ayse['id']}", json={"name": "Ayşe — basın"})
    assert edited.status_code == 200, edited.text
    assert find(s, AYSE)["name"] == "Ayşe — basın" and find(s, AYSE)["email"] == AYSE
    moved = s.editor.patch(f"{contacts_url(s)}/{ayse['id']}", json={"email": "  Ayse.Basin@lavanta-ornek.com "})
    assert moved.status_code == 200, moved.text
    assert find(s, "Ayse.Basin@lavanta-ornek.com")["id"] == ayse["id"]  # trimmed, case kept
    made = s.manager.post(f"{contacts_url(s)}/{ayse['id']}/primary")
    assert made.status_code == 200, made.text
    assert [(c["email"], c["primary"]) for c in made.json()["contacts"]] == [
        ("Ayse.Basin@lavanta-ornek.com", True),
        (EMAIL, False),
    ]
    old = find(s, EMAIL)
    assert s.editor.delete(f"{contacts_url(s)}/{old['id']}").status_code == 200
    assert emails(s) == [("Ayse.Basin@lavanta-ornek.com", True)]
    # the owner is a manager everywhere
    assert add(s.owner, s, MERT).status_code == 201


def test_viewer_sees_list_and_is_refused(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    add(s.editor, s, AYSE, "Ayşe")
    seen = contacts(s, s.viewer)
    assert [(c["email"], c["name"], c["primary"]) for c in seen] == [(EMAIL, "", True), (AYSE, "Ayşe", False)]
    ayse = seen[1]
    for resp in (
        add(s.viewer, s, MERT),
        s.viewer.patch(f"{contacts_url(s)}/{ayse['id']}", json={"name": "x"}),
        s.viewer.delete(f"{contacts_url(s)}/{ayse['id']}"),
        s.viewer.post(f"{contacts_url(s)}/{ayse['id']}/primary"),
    ):
        assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN", resp.text
    assert contacts(s) == seen


@pytest.mark.parametrize(
    ("address", "ok"),
    [
        # 0012's e-mail rule, carried over (spec 0015 CB-2; the cases of test_brands_create.py)
        ("pr@lavanta", False),
        ("a" * 245 + "@ornek.com", False),
        ("a" * 244 + "@ornek.com", True),
        ("pr@lavanta.com?bcc=a@b.co", False),
        ("pr@lavanta.com&body=x", False),
        ("pr@lavanta.com,b@c.co", False),
        ("pr.ekip+marka@lavanta.com.tr", True),
        ("pr@lavanta.com?subject=x", False),
        ("pr@lavanta.com,ekip.com", False),
        ("pr@lavanta.com;ekip.com", False),
        ("pr@lavanta.com#x", False),
        ("pr@lavanta.com%20", False),
        ("pr@lavanta.com/x", False),
        ("", False),
        ("   ", False),
    ],
)
def test_email_rules_carried_from_0012(api_client: TestClient, db_session: Session, fixed_now, address, ok):
    s = Setup()
    resp = add(s.editor, s, address)
    if ok:
        assert resp.status_code == 201, resp.text
    else:
        assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", resp.text
        assert [d["field"] for d in resp.json()["error"]["details"]] == ["email"]
        assert db_session.query(BrandContact).count() == 1
    # the same rule on an edit of the primary contact
    first = contacts(s)[0]
    edit = s.editor.patch(f"{contacts_url(s)}/{first['id']}", json={"email": address})
    if ok:  # valid, but the address was just added as the second contact
        assert edit.status_code == 409 and code(edit) == "CONTACT_EMAIL_TAKEN", edit.text
    else:
        assert edit.status_code == 422 and code(edit) == "VALIDATION_FAILED", edit.text
    assert contacts(s)[0]["email"] == EMAIL


def test_name_max_60(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    assert add(s.editor, s, AYSE, "n" * 60).status_code == 201
    long = add(s.editor, s, MERT, "n" * 61)
    assert long.status_code == 422
    assert long.json()["error"]["details"][0]["code"] == "CONTACT_NAME_LENGTH"
    assert add(s.editor, s, MERT, "").status_code == 201
    for body in ({"email": None}, {"email": MERT, "name": None}, {"email": 5}, {"name": "x"}, {"email": MERT, "x": 1}):
        resp = s.editor.post(contacts_url(s), json=body)
        assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", body
    mert = find(s, MERT)
    assert s.editor.patch(f"{contacts_url(s)}/{mert['id']}", json={"name": "n" * 61}).status_code == 422
    assert find(s, MERT)["name"] == ""


def test_duplicate_email_case_and_space(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    add(s.editor, s, AYSE)
    for twin in (EMAIL, EMAIL.upper(), f"  {EMAIL}  ", " AYSE@Lavanta-Ornek.com"):
        resp = add(s.editor, s, twin)
        assert resp.status_code == 409 and code(resp) == "CONTACT_EMAIL_TAKEN", twin
    ayse = find(s, AYSE)
    clash = s.editor.patch(f"{contacts_url(s)}/{ayse['id']}", json={"email": EMAIL.upper()})
    assert clash.status_code == 409 and code(clash) == "CONTACT_EMAIL_TAKEN"
    # its own address, written differently, is not a clash
    assert s.editor.patch(f"{contacts_url(s)}/{ayse['id']}", json={"email": AYSE.upper()}).status_code == 200
    assert len(contacts(s)) == 2
    # the same address on another brand is allowed
    other = s.owner.post(f"/api/workspaces/{s.ws['id']}/brands", json={"name": "Kuzey", "email": EMAIL})
    assert other.status_code == 201, other.text


def test_sixth_refused(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    for i in range(4):
        assert add(s.editor, s, f"k{i}@lavanta-ornek.com").status_code == 201
    sixth = add(s.editor, s, "alti@lavanta-ornek.com")
    assert sixth.status_code == 409 and code(sixth) == "CONTACT_LIMIT"
    assert "alti@" not in sixth.text
    assert len(contacts(s)) == 5


def test_primary_delete_promotes_next(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    add(s.editor, s, AYSE)
    add(s.editor, s, MERT)
    primary = find(s, EMAIL)
    resp = s.manager.delete(f"{contacts_url(s)}/{primary['id']}")
    assert resp.status_code == 200
    assert [(c["email"], c["primary"]) for c in resp.json()["contacts"]] == [(AYSE, True), (MERT, False)]
    # deleting the last one leaves none, and the brand stays
    for c in contacts(s):
        assert s.manager.delete(f"{contacts_url(s)}/{c['id']}").status_code == 200
    assert contacts(s) == []
    assert s.owner.get(brand_url(s)).status_code == 200
    gone = s.manager.delete(f"{contacts_url(s)}/{primary['id']}")
    assert gone.status_code == 404 and code(gone) == "CONTACT_NOT_FOUND"
    # the first contact added to an empty list is primary
    assert add(s.editor, s, MERT).json()["contacts"] == [find(s, MERT)] and find(s, MERT)["primary"] is True


def test_order_primary_then_added(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    for a in (AYSE, MERT, "selin@ajans-ornek.com"):
        add(s.editor, s, a)
    last = find(s, "selin@ajans-ornek.com")
    s.editor.post(f"{contacts_url(s)}/{last['id']}/primary")
    assert emails(s) == [("selin@ajans-ornek.com", True), (EMAIL, False), (AYSE, False), (MERT, False)]
    # an edit does not move a contact (G-8)
    ayse = find(s, AYSE)
    s.editor.patch(f"{contacts_url(s)}/{ayse['id']}", json={"name": "Ayşe"})
    assert [e for e, _ in emails(s)] == ["selin@ajans-ornek.com", EMAIL, AYSE, MERT]
    # making the primary primary again changes nothing
    s.editor.post(f"{contacts_url(s)}/{last['id']}/primary")
    assert [e for e, _ in emails(s)] == ["selin@ajans-ornek.com", EMAIL, AYSE, MERT]
    assert db_session.query(BrandContact).filter(BrandContact.is_primary.is_(True)).count() == 1


def test_create_brand_email_becomes_primary(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    base = f"/api/workspaces/{s.ws['id']}/brands"
    made = s.editor.post(base, json={"name": "Kuzey Kahve", "email": "  Is@Kuzey-ornek.com "})
    assert made.status_code == 201, made.text
    assert made.json()["contacts"] == [{"id": made.json()["contacts"][0]["id"], "email": "Is@Kuzey-ornek.com", "name": "", "primary": True}]
    none = s.editor.post(base, json={"name": "Postasız", "email": ""})
    assert none.status_code == 201 and none.json()["contacts"] == []


def test_edit_brand_email_unknown_field(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    resp = s.editor.patch(brand_url(s), json={"email": "yeni@lavanta-ornek.com"})
    assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED"
    assert resp.json()["error"]["details"][0]["code"] == "FIELD_UNKNOWN"
    assert emails(s) == [(EMAIL, True)]


def test_local_business_and_hidden_workspace_not_found(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    primary = find(s, EMAIL)
    local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
    other = create_workspace(s.owner, "Başka Şirket")
    for ws_id in (local["id"], other["id"], "yok-boyle"):
        base = f"/api/workspaces/{ws_id}/brands/{s.brand_id}/contacts"
        for resp in (
            s.owner.post(base, json={"email": MERT}),
            s.owner.patch(f"{base}/{primary['id']}", json={"name": "x"}),
            s.owner.delete(f"{base}/{primary['id']}"),
            s.owner.post(f"{base}/{primary['id']}/primary"),
        ):
            assert resp.status_code == 404, resp.text
            assert code(resp) in ("BRAND_NOT_FOUND", "WORKSPACE_NOT_FOUND"), resp.text
    # the editor has no role in "other": the same answer as a company that does not exist
    hidden = s.editor.post(f"/api/workspaces/{other['id']}/brands/{s.brand_id}/contacts", json={"email": MERT})
    missing = s.editor.post(f"/api/workspaces/yok-boyle/brands/{s.brand_id}/contacts", json={"email": MERT})
    assert (hidden.status_code, hidden.json()) == (missing.status_code, missing.json())
    # a contact id of another brand is not found on this brand
    kuzey = s.owner.post(f"/api/workspaces/{s.ws['id']}/brands", json={"name": "Kuzey", "email": MERT}).json()
    foreign = kuzey["contacts"][0]["id"]
    for resp in (
        s.owner.patch(f"{contacts_url(s)}/{foreign}", json={"name": "x"}),
        s.owner.delete(f"{contacts_url(s)}/{foreign}"),
        s.owner.post(f"{contacts_url(s)}/{foreign}/primary"),
    ):
        assert resp.status_code == 404 and code(resp) == "CONTACT_NOT_FOUND"
    assert emails(s) == [(EMAIL, True)]
