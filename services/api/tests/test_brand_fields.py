"""Spec 0019 AC-1 (R-1, R-2): product/service, target audience and tone on a creator company's brand.

Editors and managers add, edit and clear them; values are trimmed; 300 characters are accepted, 301 is
refused with the field's own code and the brand stays as it was; a viewer sees them but cannot change
them. Known trap: rejections are tried with the owner (admin) too, and with blank and NUL values."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from tests.org_flow import active_member, code, create_workspace, owner_client

FIELDS = (("product", "PRODUCT_LENGTH"), ("audience", "AUDIENCE_LENGTH"), ("tone", "TONE_LENGTH"))


def setup():
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    editor, _ = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    viewer, _ = active_member(owner, "izle@ornek.com", [(ws["id"], "viewer")])
    base = f"/api/workspaces/{ws['id']}/brands"
    brand = editor.post(base, json={"name": "Lumen Kozmetik"}).json()["brand"]
    return owner, editor, viewer, base, f"{base}/{brand['id']}"


def test_add_with_the_fields_trimmed(api_client: TestClient, db_session: Session, fixed_now):
    _, editor, viewer, base, _ = setup()
    resp = editor.post(
        base,
        json={
            "name": "Kahve Durağı",
            "product": "  Nitelikli kahve çekirdeği  ",
            "audience": " 25–40 yaş, evde demleyenler ",
            "tone": "Sıcak, bilgili.",
        },
    )
    assert resp.status_code == 201, resp.text
    brand = resp.json()["brand"]
    assert (brand["product"], brand["audience"], brand["tone"]) == (
        "Nitelikli kahve çekirdeği",
        "25–40 yaş, evde demleyenler",
        "Sıcak, bilgili.",
    )
    # a viewer reads them
    seen = viewer.get(f"{base}/{brand['id']}").json()["brand"]
    assert (seen["product"], seen["audience"], seen["tone"]) == (brand["product"], brand["audience"], brand["tone"])


def test_a_brand_without_them_reads_empty(api_client: TestClient, db_session: Session, fixed_now):
    _, editor, _, _, url = setup()
    brand = editor.get(url).json()["brand"]
    assert (brand["product"], brand["audience"], brand["tone"]) == ("", "", "")


@pytest.mark.parametrize(("field", "reason"), FIELDS)
def test_300_accepted_301_refused_and_the_brand_unchanged(
    api_client: TestClient, db_session: Session, fixed_now, field: str, reason: str
):
    owner, editor, _, _, url = setup()
    ok = editor.patch(url, json={field: "ü" * 300})
    assert ok.status_code == 200, ok.text
    assert ok.json()["brand"][field] == "ü" * 300
    before = editor.get(url).json()["brand"]
    for actor in (editor, owner):
        bad = actor.patch(url, json={field: "ü" * 301, "category": "Değişmemeli"})
        assert bad.status_code == 422, bad.text
        details = bad.json()["error"]["details"]
        assert [(d["field"], d["code"]) for d in details] == [(field, reason)]
        assert "ü" * 50 not in bad.text  # the value is never echoed
    assert editor.get(url).json()["brand"] == before


@pytest.mark.parametrize(("field", "reason"), FIELDS)
def test_trimmed_before_counting_and_blank_clears(
    api_client: TestClient, db_session: Session, fixed_now, field: str, reason: str
):
    _, editor, _, _, url = setup()
    assert editor.patch(url, json={field: f"  {'a' * 300}  "}).json()["brand"][field] == "a" * 300
    assert editor.patch(url, json={field: "   "}).json()["brand"][field] == ""
    assert editor.patch(url, json={field: "dolu"}).json()["brand"][field] == "dolu"
    assert editor.patch(url, json={field: ""}).json()["brand"][field] == ""


@pytest.mark.parametrize(("field", "reason"), FIELDS)
def test_null_type_and_nul_refused(api_client: TestClient, db_session: Session, fixed_now, field: str, reason: str):
    owner, editor, _, base, url = setup()
    for actor in (editor, owner):
        for value, expected in ((None, "FIELD_NULL"), (12, "FIELD_TYPE"), ("a\x00b", "FIELD_CHARS")):
            resp = actor.patch(url, json={field: value})
            assert resp.status_code == 422, (field, value)
            assert resp.json()["error"]["details"][0]["code"] == expected, (field, value)
    added = editor.post(base, json={"name": "Yeni", field: "x" * 301})
    assert added.status_code == 422
    assert added.json()["error"]["details"][0]["code"] == reason


def test_viewer_cannot_change_them(api_client: TestClient, db_session: Session, fixed_now):
    _, editor, viewer, _, url = setup()
    editor.patch(url, json={"product": "Serum"})
    before = editor.get(url).json()["brand"]
    for field, _ in FIELDS:
        resp = viewer.patch(url, json={field: "İzleyici yazdı"})
        assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
    assert editor.get(url).json()["brand"] == before


def test_a_save_that_changes_a_field_moves_the_brand_up(api_client: TestClient, db_session: Session, fixed_now):
    _, editor, _, _, url = setup()
    first = editor.get(url).json()["brand"]["updatedAt"]
    advance_clock(60)
    same = editor.patch(url, json={"tone": ""}).json()["brand"]["updatedAt"]
    assert same == first  # nothing changed (0012 review L-3)
    changed = editor.patch(url, json={"tone": "Sade"}).json()["brand"]["updatedAt"]
    assert changed > first


def test_local_business_has_no_brands(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "Köşe Fırın", kind="local_business")
    resp = owner.post(f"/api/workspaces/{ws['id']}/brands", json={"name": "x", "product": "Ekmek"})
    assert resp.status_code == 404 and code(resp) == "BRAND_NOT_FOUND"
