"""Spec 0009 AC-1, AC-2 — creating briefs, ownership and field boundaries."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import Brief
from tests.conftest import iso, valid_brief_body


def _count(db: Session) -> int:
    db.expire_all()
    return db.query(Brief).count()


def test_create_draft_and_publish_persist(brand, fixed_now, db_session: Session):
    draft = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now))
    assert draft.status_code == 201, draft.text
    d = draft.json()["brief"]
    assert d["status"] == "draft"

    body = valid_brief_body(
        fixed_now, title="SaaS onboarding videoları", category="saas", guidelines=[]
    )
    pub = brand.client.post("/api/briefs", json={**body, "publish": True})
    assert pub.status_code == 201, pub.text
    p = pub.json()["brief"]
    assert p["status"] == "published"

    # Same data after a fresh login (logout/login) and from another browser.
    brand.relogin()
    other_browser = TestClient(app, base_url="https://testserver")
    login = other_browser.post(
        "/api/auth/login", json={"email": brand.email, "password": "validPass123"}
    )
    assert login.status_code == 200
    for c in (brand.client, other_browser):
        got = c.get(f"/api/briefs/{d['id']}").json()["brief"]
        assert got["title"] == "Kış koleksiyonu için dikey tanıtım"
        assert got["category"] == "fashion"
        assert got["budgetCents"] == 1_800_000
        assert got["deadline"] == iso(fixed_now + timedelta(days=14))
        assert got["guidelines"] == ["İlk 3 saniyede ürünü gösterin"]
        assert got["status"] == "draft"
        listed = c.get("/api/briefs").json()["briefs"]
        assert [b["id"] for b in listed] == [p["id"], d["id"]]
        assert listed[0]["status"] == "published"


def test_owner_from_session_not_body(brand, brand_b, fixed_now, db_session: Session):
    body = valid_brief_body(
        fixed_now,
        brandId=brand_b.id,
        status="approved",
        id="forged-id",
        assignedCreatorId=brand_b.id,
    )
    resp = brand.client.post("/api/briefs", json=body)
    assert resp.status_code == 201, resp.text
    created = resp.json()["brief"]
    assert created["status"] == "draft"
    assert created["id"] != "forged-id"
    db_session.expire_all()
    row = db_session.get(Brief, created["id"])
    assert row is not None
    assert row.brand_id == brand.id
    assert row.assigned_creator_id is None
    # The other brand does not see it.
    assert brand_b.client.get(f"/api/briefs/{created['id']}").status_code == 404


BOUNDARY_CASES = [
    # (field, value-or-callable, accepted, expected detail code)
    ("budgetCents", 100, True, None),
    ("budgetCents", 1_000_000_000, True, None),
    ("budgetCents", 99, False, "BUDGET_RANGE"),
    ("budgetCents", 1_000_000_001, False, "BUDGET_RANGE"),
    ("budgetCents", 0, False, "BUDGET_RANGE"),
    ("budgetCents", -500, False, "BUDGET_RANGE"),
    ("budgetCents", 150.5, False, "BUDGET_NOT_INTEGER"),
    ("budgetCents", 100.0, False, "BUDGET_NOT_INTEGER"),
    ("budgetCents", "1000", False, "BUDGET_NOT_INTEGER"),
    ("budgetCents", True, False, "BUDGET_NOT_INTEGER"),
    ("deadline", lambda n: iso(n + timedelta(hours=24)), True, None),
    ("deadline", lambda n: iso(n + timedelta(hours=24) - timedelta(minutes=1)), False, "DEADLINE_RANGE"),
    ("deadline", lambda n: iso(n + timedelta(days=365)), True, None),
    ("deadline", lambda n: iso(n + timedelta(days=365, minutes=1)), False, "DEADLINE_RANGE"),
    ("deadline", lambda n: iso(n - timedelta(days=1)), False, "DEADLINE_RANGE"),
    ("deadline", "2026-12-12T17:00:00", False, "DEADLINE_INVALID"),
    ("deadline", "yarın", False, "DEADLINE_INVALID"),
    ("deadline", lambda n: (n + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S+03:00"), True, None),
    ("guidelines", ["madde"] * 10, True, None),
    ("guidelines", ["madde"] * 11, False, "GUIDELINES_COUNT"),
    ("guidelines", ["x" * 300], True, None),
    ("guidelines", ["x" * 301], False, "GUIDELINE_LENGTH"),
    ("guidelines", ["   "], False, "GUIDELINE_LENGTH"),
    ("guidelines", "tek madde", False, "FIELD_TYPE"),
    ("title", "ab", False, "TITLE_LENGTH"),
    ("title", "  abc  ", True, None),
    ("title", "x" * 120, True, None),
    ("title", "x" * 121, False, "TITLE_LENGTH"),
    ("title", 12345, False, "FIELD_TYPE"),
    ("description", "kısa", False, "DESCRIPTION_LENGTH"),
    ("description", "x" * 5000, True, None),
    ("description", "x" * 5001, False, "DESCRIPTION_LENGTH"),
    ("category", "gaming", False, "CATEGORY_INVALID"),
    ("category", ["tech"], False, "FIELD_TYPE"),
    ("unexpected", "değer", False, "FIELD_UNKNOWN"),
    # Empty or blank text counts as not given (R-9) → the field's own code (review round 1 L-2).
    ("title", "", False, "TITLE_LENGTH"),
    ("title", "   ", False, "TITLE_LENGTH"),
    ("description", "", False, "DESCRIPTION_LENGTH"),
    ("description", " \n\t ", False, "DESCRIPTION_LENGTH"),
    ("deadline", "", False, "DEADLINE_INVALID"),
    ("deadline", "   ", False, "DEADLINE_INVALID"),
]


@pytest.mark.parametrize(
    "field,value,accepted,code",
    BOUNDARY_CASES,
    ids=[f"{c[0]}-{i}" for i, c in enumerate(BOUNDARY_CASES)],
)
def test_field_boundaries(brand, fixed_now, db_session: Session, field, value, accepted, code):
    if callable(value):
        value = value(fixed_now)
    before = _count(db_session)
    resp = brand.client.post("/api/briefs", json=valid_brief_body(fixed_now, **{field: value}))
    if accepted:
        assert resp.status_code == 201, resp.text
        assert _count(db_session) == before + 1
        return
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "VALIDATION_FAILED"
    assert err["message"].strip()
    codes = {(d["field"], d["code"]) for d in err["details"]}
    assert (field, code) in codes, err["details"]
    assert all(d["message"].strip() for d in err["details"])
    assert _count(db_session) == before


def test_required_fields_missing(brand, fixed_now, db_session: Session):
    resp = brand.client.post("/api/briefs", json={})
    assert resp.status_code == 422
    codes = {(d["field"], d["code"]) for d in resp.json()["error"]["details"]}
    assert {
        ("title", "TITLE_LENGTH"),
        ("description", "DESCRIPTION_LENGTH"),
        ("category", "CATEGORY_INVALID"),
        ("budgetCents", "BUDGET_NOT_INTEGER"),
        ("deadline", "DEADLINE_INVALID"),
    } <= codes
    assert _count(db_session) == 0


def test_body_must_be_object(brand, fixed_now):
    resp = brand.client.post("/api/briefs", json=["liste"])
    assert resp.status_code == 422
    assert resp.json()["error"]["details"][0]["code"] == "FIELD_TYPE"


def test_unauthenticated_create_rejected(fixed_now):
    anon = TestClient(app, base_url="https://testserver")
    resp = anon.post("/api/briefs", json=valid_brief_body(fixed_now))
    assert resp.status_code == 401
