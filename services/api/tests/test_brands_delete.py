"""Spec 0012 AC-8: deleting is permanent, history included; a request on a deleted brand is not found."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.org_flow import active_member, code, create_workspace, owner_client


def test_delete_removes_rows_and_history(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    gone = owner.post(base, json={"name": "Lavanta", "email": "pr@lavanta-ornek.com", "note": "silinecek not"}).json()["brand"]
    kept = owner.post(base, json={"name": "Kuzey Kahve"}).json()["brand"]
    owner.post(f"{base}/{gone['id']}/stage", json={"to": "contacted", "expectedStage": "candidate"})

    assert owner.delete(f"{base}/{gone['id']}").status_code == 204
    count = lambda sql, **p: db_session.execute(text(sql), p).scalar_one()
    assert count("select count(*) from brands where id = :b", b=gone["id"]) == 0
    assert count("select count(*) from brand_stage_events where brand_id = :b", b=gone["id"]) == 0
    assert count("select count(*) from brands where note like '%silinecek%'") == 0
    # spec 0015 G-7: the brand's contacts go with it (the e-mail is a contact since 0015)
    assert count("select count(*) from brand_contacts where brand_id = :b or email = 'pr@lavanta-ornek.com'", b=gone["id"]) == 0
    assert count("select count(*) from brand_stage_events where brand_id = :b", b=kept["id"]) == 1
    assert [b["id"] for b in owner.get(base).json()["brands"]] == [kept["id"]]


def test_requests_on_deleted_brand_not_found(api_client: TestClient, db_session: Session, fixed_now):
    """G-3: an edit or a stage change still open on a brand someone deleted gets "not found"."""
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    editor, _ = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    brand = owner.post(base, json={"name": "Lavanta"}).json()["brand"]
    assert owner.delete(f"{base}/{brand['id']}").status_code == 204
    for resp in (
        editor.get(f"{base}/{brand['id']}"),
        editor.patch(f"{base}/{brand['id']}", json={"note": "geç kalan düzenleme"}),
        editor.post(f"{base}/{brand['id']}/stage", json={"to": "agreed", "expectedStage": "candidate"}),
        owner.delete(f"{base}/{brand['id']}"),
    ):
        assert resp.status_code == 404 and code(resp) == "BRAND_NOT_FOUND"
