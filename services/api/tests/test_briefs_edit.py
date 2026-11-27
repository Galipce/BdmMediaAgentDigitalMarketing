"""Spec 0009 AC-3 — drafts are editable by their owner only; published briefs are locked;
a draft whose deadline no longer fits cannot be published."""

from datetime import timedelta

import pytest

from app.clock import advance_clock
from tests.brief_flow import assigned_brief, ok_transition, submitted_brief
from tests.conftest import iso, valid_brief_body


def _create(actor, now, **kw):
    resp = actor.client.post("/api/briefs", json=valid_brief_body(now, **kw))
    assert resp.status_code == 201, resp.text
    return resp.json()["brief"]


def _transition(actor, brief_id, to, expected, **payload):
    return actor.client.post(
        f"/api/briefs/{brief_id}/transitions",
        json={"to": to, "expectedStatus": expected, **payload},
    )


def test_edit_draft_only_owner(brand, brand_b, creator, admin, fixed_now):
    b = _create(brand, fixed_now)
    new_deadline = iso(fixed_now + timedelta(days=30))
    resp = brand.client.patch(
        f"/api/briefs/{b['id']}",
        json={"title": "Yeni başlık burada", "budgetCents": 250_000, "deadline": new_deadline},
    )
    assert resp.status_code == 200, resp.text
    got = brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]
    assert got["title"] == "Yeni başlık burada"
    assert got["budgetCents"] == 250_000
    assert got["deadline"] == new_deadline
    assert got["description"] == b["description"]

    missing = brand_b.client.patch("/api/briefs/does-not-exist", json={"title": "Başka"})
    for other in (brand_b, creator):
        r = other.client.patch(f"/api/briefs/{b['id']}", json={"title": "Ele geçir"})
        assert r.status_code == 404
        assert r.json() == missing.json()
    r = admin.client.patch(f"/api/briefs/{b['id']}", json={"title": "Admin düzenler"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "UNAUTHORIZED_ROLE"
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]["title"] == "Yeni başlık burada"


def test_edit_validates_fields(brand, fixed_now):
    b = _create(brand, fixed_now)
    r = brand.client.patch(f"/api/briefs/{b['id']}", json={"budgetCents": 99})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["code"] == "BUDGET_RANGE"
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == b


def test_edit_after_publish_locked(brand, fixed_now):
    b = _create(brand, fixed_now)
    assert _transition(brand, b["id"], "published", "draft").status_code == 200
    before = brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]
    for field, value in (("title", "Değiştirilmiş başlık"), ("budgetCents", 500), ("guidelines", [])):
        r = brand.client.patch(f"/api/briefs/{b['id']}", json={field: value})
        assert r.status_code == 409, r.text
        assert r.json()["error"]["code"] == "BRIEF_LOCKED"
        assert r.json()["error"]["message"].strip()
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == before


def test_locked_before_field_validation(brand, fixed_now):
    """An invalid body on a published brief still answers BRIEF_LOCKED (review round 1 I-3)."""
    b = _create(brand, fixed_now)
    assert _transition(brand, b["id"], "published", "draft").status_code == 200
    before = brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]
    for body in ({"budgetCents": 99}, {"title": None}, {"unexpected": "x"}, {"title": "ab", "deadline": "yarın"}):
        r = brand.client.patch(f"/api/briefs/{b['id']}", json=body)
        assert (r.status_code, r.json()["error"]["code"]) == (409, "BRIEF_LOCKED"), (body, r.text)
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == before


def test_publish_stale_deadline_rejected(brand, fixed_now):
    b = _create(brand, fixed_now, deadline=iso(fixed_now + timedelta(hours=25)))
    advance_clock(2 * 3600)  # now the deadline is only 23 h away
    brand.relogin()
    r = _transition(brand, b["id"], "published", "draft")
    assert r.status_code == 422, r.text
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_FAILED"
    assert ("deadline", "DEADLINE_RANGE") in {(d["field"], d["code"]) for d in err["details"]}
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]["status"] == "draft"


@pytest.mark.parametrize("state", ["assigned", "submitted", "approved", "completed", "cancelled"])
def test_edit_locked_in_later_states(brand, creator, fixed_now, state):
    """AC-3 'yayındaki ya da sonraki bir durumdaki' — every later state is locked (review round 1 L-2)."""
    if state == "cancelled":
        b = _create(brand, fixed_now)
        assert _transition(brand, b["id"], "published", "draft").status_code == 200
        b = ok_transition(brand, b["id"], "cancelled", "published")
    elif state == "assigned":
        b = assigned_brief(brand, creator, fixed_now)
    else:
        b = submitted_brief(brand, creator, fixed_now)
        if state in ("approved", "completed"):
            b = ok_transition(brand, b["id"], "approved", "submitted")
        if state == "completed":
            b = ok_transition(brand, b["id"], "completed", "approved")
    assert b["status"] == state
    before = brand.client.get(f"/api/briefs/{b['id']}").json()["brief"]
    for field, value in (("title", "Değiştirilmiş başlık"), ("budgetCents", 500), ("guidelines", [])):
        r = brand.client.patch(f"/api/briefs/{b['id']}", json={field: value})
        assert (r.status_code, r.json()["error"]["code"]) == (409, "BRIEF_LOCKED"), r.text
    assert brand.client.get(f"/api/briefs/{b['id']}").json()["brief"] == before
