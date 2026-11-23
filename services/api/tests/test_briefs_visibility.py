"""Spec 0009 AC-4 — isolation: what each role can see."""

from tests.brief_flow import apply, assigned_brief, create, get, ok_transition, outcomes


def _probe(actor, brief_id: str):
    """Every brief operation another brand might try, as (status, body) pairs."""
    c = actor.client
    calls = [
        c.get(f"/api/briefs/{brief_id}"),
        c.patch(f"/api/briefs/{brief_id}", json={"title": "Ele geçirilmiş başlık"}),
        c.post(
            f"/api/briefs/{brief_id}/transitions",
            json={"to": "cancelled", "expectedStatus": "published"},
        ),
        c.get(f"/api/briefs/{brief_id}/applications"),
        c.post(f"/api/briefs/{brief_id}/applications"),
        c.delete(f"/api/briefs/{brief_id}/applications/me"),
    ]
    return [(r.status_code, r.json()) for r in calls]


def test_cross_brand_identical_to_missing(brand, brand_b, creator, fixed_now):
    draft = create(brand, fixed_now)
    published = create(brand, fixed_now, publish=True, title="Yayındaki A briefi")
    assert apply(creator, published["id"]).status_code == 201
    missing = _probe(brand_b, "00000000-0000-7000-8000-000000000000")
    assert all(status == 404 for status, _ in missing)
    assert all(body["error"]["code"] == "BRIEF_NOT_FOUND" for _, body in missing)
    for brief in (draft, published):
        assert _probe(brand_b, brief["id"]) == missing
    assert brand_b.client.get("/api/briefs").json()["briefs"] == []
    # Nothing changed for the owner.
    assert get(brand, published["id"]).json()["brief"]["status"] == "published"
    assert get(brand, published["id"]).json()["brief"]["title"] == "Yayındaki A briefi"
    applicants = brand.client.get(f"/api/briefs/{published['id']}/applications").json()
    assert [a["email"] for a in applicants["applicants"]] == [creator.email]


def test_creator_visibility(brand, creator, creator_b, fixed_now):
    draft = create(brand, fixed_now, title="Gizli taslak brief")
    open_brief = create(brand, fixed_now, publish=True, title="Açık brief başlığı")
    open_ids = [b["id"] for b in creator.client.get("/api/briefs?view=open").json()["briefs"]]
    assert open_ids == [open_brief["id"]]
    assert get(creator, draft["id"]).status_code == 404

    # Assigned to creator_b: creator (who also applied) loses it, creator_b keeps it.
    assert apply(creator, open_brief["id"]).status_code == 201
    assert apply(creator_b, open_brief["id"]).status_code == 201
    ok_transition(brand, open_brief["id"], "assigned", "published", assignedCreatorId=creator_b.id)
    assert get(creator, open_brief["id"]).status_code == 404
    assert creator.client.get("/api/briefs?view=open").json()["briefs"] == []
    assert get(creator_b, open_brief["id"]).status_code == 200
    mine = creator_b.client.get("/api/briefs?view=mine").json()["briefs"]
    assert [b["id"] for b in mine] == [open_brief["id"]]
    assert creator.client.get("/api/briefs?view=mine").json()["briefs"] == []

    # Other creators' applications are not visible to a creator.
    other = create(brand, fixed_now, publish=True, title="Başka açık brief")
    assert apply(creator_b, other["id"]).status_code == 201
    r = creator.client.get(f"/api/briefs/{other['id']}/applications")
    assert r.status_code == 403
    assert "ayse" not in r.text

    # The assigned creator still sees the brief after it is cancelled.
    ok_transition(brand, open_brief["id"], "cancelled", "assigned")
    seen = get(creator_b, open_brief["id"])
    assert seen.status_code == 200
    assert seen.json()["brief"]["status"] == "cancelled"


def test_no_brand_email_to_creator(brand, creator, fixed_now):
    p = create(brand, fixed_now, publish=True, title="Marka kimliği testi")
    assert apply(creator, p["id"]).status_code == 201
    a = assigned_brief(brand, creator, fixed_now, title="Atanmış kimlik testi")
    texts = [
        get(creator, p["id"]).text,
        get(creator, a["id"]).text,
        creator.client.get("/api/briefs?view=open").text,
        creator.client.get("/api/briefs?view=mine").text,
        creator.client.get("/api/me/applications").text,
    ]
    for text in texts:
        assert brand.email not in text
        assert brand.id not in text
        assert "brandId" not in text
    assert outcomes(creator)["Atanmış kimlik testi"]["outcome"] == "selected"


def test_brand_sees_only_its_applicants_emails(brand, brand_b, creator, creator_b, fixed_now):
    p = create(brand, fixed_now, publish=True)
    q = create(brand_b, fixed_now, publish=True)
    assert apply(creator, p["id"]).status_code == 201
    assert apply(creator_b, q["id"]).status_code == 201
    text = brand.client.get(f"/api/briefs/{p['id']}/applications").text
    assert creator.email in text
    assert creator_b.email not in text
    listing = brand.client.get("/api/briefs").text
    assert creator.email not in listing  # not assigned yet: no email in the list


def test_admin_reads_all(brand, brand_b, creator, admin, fixed_now):
    a = create(brand, fixed_now, title="A markası taslağı")
    b = create(brand_b, fixed_now, publish=True, title="B markası briefi")
    assert apply(creator, b["id"]).status_code == 201
    ids = {x["id"] for x in admin.client.get("/api/briefs").json()["briefs"]}
    assert {a["id"], b["id"]} <= ids
    assert get(admin, a["id"]).status_code == 200
    applicants = admin.client.get(f"/api/briefs/{b['id']}/applications")
    assert applicants.status_code == 200
    assert [x["email"] for x in applicants.json()["applicants"]] == [creator.email]
    r = admin.client.post("/api/briefs", json={"title": "Admin briefi"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "UNAUTHORIZED_ROLE"
