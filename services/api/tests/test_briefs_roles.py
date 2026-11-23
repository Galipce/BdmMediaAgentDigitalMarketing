"""Spec 0009 AC-5 — role matrix: each forbidden operation is rejected with a fixed code."""

from tests.brief_flow import apply, assigned_brief, create, submitted_brief, transition
from tests.conftest import valid_brief_body


def test_role_matrix(brand, creator, admin, fixed_now):
    published = create(brand, fixed_now, publish=True, title="Rol matrisi yayında")
    assert apply(creator, published["id"]).status_code == 201
    assigned = assigned_brief(brand, creator, fixed_now, title="Rol matrisi atanmış")
    submitted = submitted_brief(brand, creator, fixed_now, title="Rol matrisi teslim")

    cases = [
        ("creator creates", creator.client.post("/api/briefs", json=valid_brief_body(fixed_now))),
        ("creator edits", creator.client.patch(f"/api/briefs/{published['id']}", json={"title": "Creator düzenler"})),
        ("creator assigns", transition(creator, published["id"], "assigned", "published", assignedCreatorId=creator.id)),
        ("creator cancels", transition(creator, published["id"], "cancelled", "published")),
        ("creator approves", transition(creator, submitted["id"], "approved", "submitted")),
        ("creator lists applicants", creator.client.get(f"/api/briefs/{published['id']}/applications")),
        ("brand applies", apply(brand, published["id"])),
        ("brand withdraws", brand.client.delete(f"/api/briefs/{published['id']}/applications/me")),
        ("brand submits", transition(brand, assigned["id"], "submitted", "assigned", deliverableUrl="https://example.com/x")),
        ("brand reads my applications", brand.client.get("/api/me/applications")),
        ("admin creates", admin.client.post("/api/briefs", json=valid_brief_body(fixed_now))),
        ("admin applies", apply(admin, published["id"])),
    ]
    for name, resp in cases:
        assert resp.status_code == 403, (name, resp.text)
        err = resp.json()["error"]
        assert err["code"] == "UNAUTHORIZED_ROLE", name
        assert err["message"].strip(), name

    # Nothing moved.
    for brief, status in ((published, "published"), (assigned, "assigned"), (submitted, "submitted")):
        assert brand.client.get(f"/api/briefs/{brief['id']}").json()["brief"]["status"] == status
