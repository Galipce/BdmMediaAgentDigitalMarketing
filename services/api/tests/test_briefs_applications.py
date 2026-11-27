"""Spec 0009 AC-6, AC-7 — applying, withdrawing, assigning and the outcomes creators see."""

from datetime import timedelta

from app.clock import advance_clock
from tests.brief_flow import (
    apply,
    assigned_brief,
    create,
    error_code,
    get,
    ok_transition,
    outcomes,
    transition,
    withdraw,
)
from tests.conftest import iso, make_actor


def _applicant_emails(brand, brief_id):
    resp = brand.client.get(f"/api/briefs/{brief_id}/applications")
    assert resp.status_code == 200, resp.text
    return [a["email"] for a in resp.json()["applicants"]]


def test_apply_once_withdraw_reapply(brand, creator, fixed_now):
    p = create(brand, fixed_now, publish=True, title="Başvuru döngüsü briefi")
    assert apply(creator, p["id"]).status_code == 201
    second = apply(creator, p["id"])
    assert second.status_code == 409
    assert error_code(second) == "ALREADY_APPLIED"
    assert _applicant_emails(brand, p["id"]) == [creator.email]
    assert outcomes(creator)["Başvuru döngüsü briefi"]["outcome"] == "pending"
    assert get(creator, p["id"]).json()["brief"]["myApplication"]["status"] == "active"

    assert withdraw(creator, p["id"]).status_code == 200
    assert _applicant_emails(brand, p["id"]) == []
    assert outcomes(creator)["Başvuru döngüsü briefi"]["outcome"] == "withdrawn"
    assert "myApplication" not in get(creator, p["id"]).json()["brief"]

    again = withdraw(creator, p["id"])
    assert again.status_code == 409
    assert error_code(again) == "WITHDRAW_NOT_ALLOWED"

    assert apply(creator, p["id"]).status_code == 201
    assert _applicant_emails(brand, p["id"]) == [creator.email]
    assert outcomes(creator)["Başvuru döngüsü briefi"]["outcome"] == "pending"


def test_apply_rejected_states(brand, creator, creator_b, fixed_now):
    draft = create(brand, fixed_now, title="Taslak başvuru testi")
    r = apply(creator, draft["id"])
    assert (r.status_code, error_code(r)) == (404, "BRIEF_NOT_FOUND")

    mine = assigned_brief(brand, creator, fixed_now, title="Kendisine atanmış")
    r = apply(creator, mine["id"])
    assert (r.status_code, error_code(r)) == (409, "BRIEF_NOT_OPEN")
    assert withdraw(creator, mine["id"]).status_code == 409
    assert error_code(withdraw(creator, mine["id"])) == "WITHDRAW_NOT_ALLOWED"
    r = apply(creator_b, mine["id"])
    assert (r.status_code, error_code(r)) == (404, "BRIEF_NOT_FOUND")

    # The applicant of a brief assigned to someone else no longer sees it: R-4, same as missing.
    other = create(brand, fixed_now, publish=True, title="Başkasına atanan")
    assert apply(creator, other["id"]).status_code == 201
    assert apply(creator_b, other["id"]).status_code == 201
    ok_transition(brand, other["id"], "assigned", "published", assignedCreatorId=creator_b.id)
    r = withdraw(creator, other["id"])
    assert (r.status_code, error_code(r)) == (404, "BRIEF_NOT_FOUND")
    assert r.json() == withdraw(creator, "00000000-0000-7000-8000-000000000000").json()

    # Same for the applicant of a brief cancelled before any assignment.
    gone = create(brand, fixed_now, publish=True, title="Atamasız iptal")
    assert apply(creator, gone["id"]).status_code == 201
    ok_transition(brand, gone["id"], "cancelled", "published")
    r = withdraw(creator, gone["id"])
    assert (r.status_code, error_code(r)) == (404, "BRIEF_NOT_FOUND")

    cancelled = create(brand, fixed_now, publish=True, title="İptal edilen açık brief")
    ok_transition(brand, cancelled["id"], "cancelled", "published")
    r = apply(creator, cancelled["id"])
    assert (r.status_code, error_code(r)) == (404, "BRIEF_NOT_FOUND")

    # A submitted brief assigned to the creator: still not open.
    sub = assigned_brief(brand, creator_b, fixed_now, title="Teslim aşamasında")
    ok_transition(creator_b, sub["id"], "submitted", "assigned", deliverableUrl="https://example.com/s")
    r = apply(creator_b, sub["id"])
    assert (r.status_code, error_code(r)) == (409, "BRIEF_NOT_OPEN")


def test_deadline_passed_apply_rejected_but_lifecycle_allowed(brand, creator, fixed_now):
    p = create(
        brand, fixed_now, publish=True, title="Süresi geçen brief",
        deadline=iso(fixed_now + timedelta(hours=25)),
    )
    assert apply(creator, p["id"]).status_code == 201
    advance_clock(26 * 3600)
    late = make_actor("gec.creator@ornek.com", "creator")
    brand.relogin()
    creator.relogin()
    r = apply(late, p["id"])
    assert r.status_code == 409
    assert error_code(r) == "DEADLINE_PASSED"
    ok_transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id)
    ok_transition(creator, p["id"], "submitted", "assigned", deliverableUrl="https://example.com/late")
    done = ok_transition(brand, p["id"], "approved", "submitted")
    assert done["status"] == "approved"


def test_assign_only_active_applicant(brand, creator, creator_b, fixed_now):
    p = create(brand, fixed_now, publish=True, title="Atama kuralı briefi")
    r = transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator_b.id)
    assert (r.status_code, error_code(r)) == (409, "NOT_AN_APPLICANT")
    assert apply(creator, p["id"]).status_code == 201
    assert withdraw(creator, p["id"]).status_code == 200
    r = transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id)
    assert (r.status_code, error_code(r)) == (409, "NOT_AN_APPLICANT")
    r = transition(brand, p["id"], "assigned", "published", assignedCreatorId="00000000-0000-7000-8000-000000000000")
    assert (r.status_code, error_code(r)) == (409, "NOT_AN_APPLICANT")
    assert get(brand, p["id"]).json()["brief"]["status"] == "published"
    assert apply(creator, p["id"]).status_code == 201
    done = ok_transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id)
    assert done["assignedCreatorId"] == creator.id
    assert done["assignedCreatorEmail"] == creator.email


def test_outcomes_after_assign_and_cancel(brand, creator, creator_b, fixed_now):
    p1 = create(brand, fixed_now, publish=True, title="Seçim yapılan brief")
    assert apply(creator, p1["id"]).status_code == 201
    assert apply(creator_b, p1["id"]).status_code == 201
    ok_transition(brand, p1["id"], "assigned", "published", assignedCreatorId=creator.id)

    mine = outcomes(creator)["Seçim yapılan brief"]
    assert mine["outcome"] == "selected"
    assert mine["briefVisible"] is True
    assert mine["briefId"] == p1["id"]
    theirs = outcomes(creator_b)["Seçim yapılan brief"]
    assert theirs["outcome"] == "not_selected"
    assert theirs["briefVisible"] is False
    assert "briefId" not in theirs
    assert "briefStatus" not in theirs
    assert get(creator_b, p1["id"]).status_code == 404
    assert p1["id"] not in [b["id"] for b in creator_b.client.get("/api/briefs?view=open").json()["briefs"]]

    # Cancelled after assignment (plan R-8): not selected stays not selected.
    ok_transition(brand, p1["id"], "cancelled", "assigned")
    assert outcomes(creator)["Seçim yapılan brief"]["outcome"] == "selected"
    assert outcomes(creator)["Seçim yapılan brief"]["briefStatus"] == "cancelled"
    assert outcomes(creator_b)["Seçim yapılan brief"]["outcome"] == "not_selected"

    # Cancelled before any assignment: brief cancelled.
    p2 = create(brand, fixed_now, publish=True, title="Atamasız iptal")
    assert apply(creator_b, p2["id"]).status_code == 201
    ok_transition(brand, p2["id"], "cancelled", "published")
    gone = outcomes(creator_b)["Atamasız iptal"]
    assert gone["outcome"] == "brief_cancelled"
    assert gone["briefVisible"] is False
