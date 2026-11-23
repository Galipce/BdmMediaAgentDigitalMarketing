"""Spec 0009 AC-8 — the lifecycle persists end to end and the 0006 rules hold on the server."""

from fastapi.testclient import TestClient

from app.main import app
from tests.brief_flow import apply, create, error_code, get, ok_transition, transition


def _fresh_read(actor, brief_id):
    c = TestClient(app, base_url="https://testserver")
    assert c.post("/api/auth/login", json={"email": actor.email, "password": "validPass123"}).status_code == 200
    resp = c.get(f"/api/briefs/{brief_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["brief"]


def test_full_lifecycle_persists(brand, creator, fixed_now):
    b = create(brand, fixed_now, title="Uçtan uca yaşam döngüsü")
    steps = [
        (brand, "published", "draft", {}, {"status": "published"}),
        (None, None, None, None, None),  # apply
        (brand, "assigned", "published", {"assignedCreatorId": creator.id}, {"status": "assigned", "assignedCreatorId": creator.id}),
        (creator, "submitted", "assigned", {"deliverableUrl": "https://Example.com/ilk"}, {"status": "submitted", "deliverableUrl": "https://example.com/ilk"}),
        (brand, "assigned", "submitted", {}, {"status": "assigned", "assignedCreatorId": creator.id}),
        (creator, "submitted", "assigned", {"deliverableUrl": "https://example.com/ikinci"}, {"status": "submitted", "deliverableUrl": "https://example.com/ikinci"}),
        (brand, "approved", "submitted", {}, {"status": "approved", "deliverableUrl": "https://example.com/ikinci"}),
        (brand, "completed", "approved", {}, {"status": "completed", "deliverableUrl": "https://example.com/ikinci"}),
    ]
    for actor, to, expected, payload, want in steps:
        if actor is None:
            assert apply(creator, b["id"]).status_code == 201
            continue
        ok_transition(actor, b["id"], to, expected, **payload)
        stored = _fresh_read(brand, b["id"])
        for key, value in want.items():
            assert stored[key] == value, (to, key)
        if to == "assigned" and expected == "submitted":
            assert "deliverableUrl" not in stored  # revision clears the link (0006/CB-5)


def test_cancel_before_delivery_persists(brand, creator, fixed_now):
    d = create(brand, fixed_now, title="Taslakken iptal")
    ok_transition(brand, d["id"], "cancelled", "draft")
    assert _fresh_read(brand, d["id"])["status"] == "cancelled"
    p = create(brand, fixed_now, publish=True, title="Atanmışken iptal")
    assert apply(creator, p["id"]).status_code == 201
    ok_transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id)
    ok_transition(brand, p["id"], "cancelled", "assigned")
    assert _fresh_read(brand, p["id"])["status"] == "cancelled"


def test_server_enforces_0006_codes(brand, creator, creator_b, fixed_now):
    b = create(brand, fixed_now, publish=True, title="0006 kodları sunucuda")
    assert apply(creator, b["id"]).status_code == 201
    assert apply(creator_b, b["id"]).status_code == 201

    r = transition(brand, b["id"], "published", "published")
    assert (r.status_code, error_code(r)) == (409, "SAME_STATUS")
    r = transition(brand, b["id"], "approved", "published")
    assert (r.status_code, error_code(r)) == (409, "INVALID_TRANSITION")
    r = transition(brand, b["id"], "assigned", "published")
    assert (r.status_code, error_code(r)) == (409, "ASSIGNEE_REQUIRED")
    r = transition(brand, b["id"], "cancelled", "published", assignedCreatorId=creator.id)
    assert (r.status_code, error_code(r)) == (409, "ASSIGNEE_NOT_ALLOWED")
    r = transition(brand, b["id"], "assigned", "published", assignedCreatorId=creator.id, deliverableUrl="https://example.com/x")
    assert (r.status_code, error_code(r)) == (409, "DELIVERABLE_NOT_ALLOWED")

    ok_transition(brand, b["id"], "assigned", "published", assignedCreatorId=creator.id)
    for url in ("ftp://example.com/v", "https://user:pass@example.com/v", "drive/video"):
        r = transition(creator, b["id"], "submitted", "assigned", deliverableUrl=url)
        assert (r.status_code, error_code(r)) == (409, "DELIVERABLE_INVALID_URL"), url
    ok_transition(creator, b["id"], "submitted", "assigned", deliverableUrl="https://example.com/v")
    r = transition(brand, b["id"], "assigned", "submitted", assignedCreatorId=creator_b.id)
    assert (r.status_code, error_code(r)) == (409, "ASSIGNEE_CHANGE_ON_REVISION")
    r = transition(brand, b["id"], "cancelled", "submitted")
    assert (r.status_code, error_code(r)) == (409, "INVALID_TRANSITION")
    stored = get(brand, b["id"]).json()["brief"]
    assert stored["status"] == "submitted"
    assert stored["deliverableUrl"] == "https://example.com/v"


def test_stale_expected_status_returns_current_brief(brand, creator, fixed_now):
    b = create(brand, fixed_now, publish=True, title="Bayat durum testi")
    ok_transition(brand, b["id"], "cancelled", "published")
    r = transition(brand, b["id"], "assigned", "published", assignedCreatorId=creator.id)
    assert r.status_code == 409
    body = r.json()
    assert body["error"]["code"] == "BRIEF_CHANGED"
    assert body["error"]["message"].strip()
    assert body["brief"]["status"] == "cancelled"
    assert body["brief"]["id"] == b["id"]
