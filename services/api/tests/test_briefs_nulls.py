"""Spec 0009 AC-10 (B-004) — null is invalid in brief operations; an empty string means
"not given"."""

import pytest
from sqlalchemy.orm import Session

from app.models import Brief
from tests.conftest import valid_brief_body

CREATE_FIELDS = ["title", "description", "category", "budgetCents", "deadline", "guidelines", "publish", "brandId"]


def _null_detail(resp, field):
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "VALIDATION_FAILED"
    assert (field, "FIELD_NULL") in {(d["field"], d["code"]) for d in err["details"]}


@pytest.mark.parametrize("field", CREATE_FIELDS)
def test_null_fields_rejected_on_create(brand, fixed_now, db_session: Session, field):
    resp = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now, **{field: None}))
    _null_detail(resp, field)
    db_session.expire_all()
    assert db_session.query(Brief).count() == 0


def test_null_guideline_item_rejected(brand, fixed_now):
    resp = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now, guidelines=["a", None]))
    _null_detail(resp, "guidelines")


@pytest.mark.parametrize("field", CREATE_FIELDS[:6])
def test_null_fields_rejected_on_edit(brand, fixed_now, field):
    b = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now)).json()["brief"]
    resp = brand.client.patch(f"/api/briefs/{b['id']}", json={field: None})
    _null_detail(resp, field)
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == b


@pytest.mark.parametrize("field", ["to", "expectedStatus", "assignedCreatorId", "deliverableUrl"])
def test_null_fields_rejected_on_transition(brand, fixed_now, field):
    b = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now)).json()["brief"]
    body = {"to": "published", "expectedStatus": "draft", field: None}
    resp = brand.client.post(f"/api/briefs/{b['id']}/transitions", json=body)
    _null_detail(resp, field)
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == b


def test_null_fields_rejected(brand, fixed_now):
    """Summary case named in the plan's criterion map."""
    resp = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now, title=None))
    _null_detail(resp, "title")


def test_empty_string_is_absent(brand, fixed_now):
    b = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now)).json()["brief"]
    # Empty string in an edit leaves the field as it is.
    r = brand.client.patch(f"/api/briefs/{b['id']}", json={"title": "", "description": "  "})
    assert r.status_code == 200, r.text
    got = brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]
    assert got["title"] == b["title"]
    assert got["description"] == b["description"]
    # Empty assignee / deliverable on a transition count as not given.
    r = brand.client.post(
        f"/api/briefs/{b['id']}/transitions",
        json={"to": "published", "expectedStatus": "draft", "assignedCreatorId": "", "deliverableUrl": " "},
    )
    assert r.status_code == 200, r.text
    assert r.json()["brief"]["status"] == "published"
