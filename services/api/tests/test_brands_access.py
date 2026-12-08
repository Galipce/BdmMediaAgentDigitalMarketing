"""Spec 0012 AC-1 (creator workspaces only, kind flip keeps brands), AC-8 (only a manager deletes) and
AC-9 (viewer reads only; isolation identical to missing; client role fields ignored)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Brand, BrandStageEvent
from tests.org_flow import active_member, code, create_workspace, owner_client

MISSING = "00000000-0000-7000-8000-000000000000"


def requests_on(c: TestClient, base: str, brand_id: str):
    return [
        c.get(base),
        c.post(base, json={"name": "Yeni marka"}),
        c.get(f"{base}/{brand_id}"),
        c.patch(f"{base}/{brand_id}", json={"note": "değişti"}),
        c.post(f"{base}/{brand_id}/stage", json={"to": "agreed", "expectedStage": "candidate"}),
        c.delete(f"{base}/{brand_id}"),
    ]


def test_local_business_has_no_brands(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    badem = create_workspace(owner, "Badem Kahvaltı", "local_business")
    didi = create_workspace(owner, "thedidivibe")
    brand = owner.post(f"/api/workspaces/{didi['id']}/brands", json={"name": "Lavanta"}).json()["brand"]
    missing = owner.get(f"/api/workspaces/{didi['id']}/brands/{MISSING}")
    for resp in requests_on(owner, f"/api/workspaces/{badem['id']}/brands", brand["id"]):
        assert resp.status_code == 404 and code(resp) == "BRAND_NOT_FOUND"
        assert resp.json() == missing.json()
    assert db_session.query(Brand).count() == 1


def test_kind_flip_keeps_brands(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    brand = owner.post(base, json={"name": "Lavanta", "note": "not"}).json()["brand"]
    owner.post(f"{base}/{brand['id']}/stage", json={"to": "agreed", "expectedStage": "candidate"})
    assert owner.patch(f"/api/workspaces/{ws['id']}", json={"kind": "local_business"}).status_code == 200
    assert code(owner.get(base)) == "BRAND_NOT_FOUND"
    assert db_session.query(Brand).count() == 1 and db_session.query(BrandStageEvent).count() == 2
    assert owner.patch(f"/api/workspaces/{ws['id']}", json={"kind": "creator"}).status_code == 200
    back = owner.get(f"{base}/{brand['id']}").json()
    assert back["brand"]["stage"] == "agreed" and back["brand"]["note"] == "not"
    assert len(back["history"]) == 2


def test_viewer_reads_only(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    brand = owner.post(base, json={"name": "Lavanta"}).json()["brand"]
    viewer, _ = active_member(owner, "zeynep@ornek.com", [(ws["id"], "viewer")])
    assert [b["id"] for b in viewer.get(base).json()["brands"]] == [brand["id"]]
    assert viewer.get(f"{base}/{brand['id']}").status_code == 200
    for resp in requests_on(viewer, base, brand["id"])[1:]:
        if resp.request.method == "GET":
            continue
        assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN", resp.request.method
    db_session.expire_all()
    stored = db_session.query(Brand).one()
    assert (stored.note, stored.stage) == ("", "candidate")
    assert db_session.query(Brand).count() == 1


def test_only_manager_deletes(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    editor, _ = active_member(owner, "mert@ornek.com", [(ws["id"], "editor")])
    manager, _ = active_member(owner, "ayse@ornek.com", [(ws["id"], "manager")])
    a = owner.post(base, json={"name": "Lavanta"}).json()["brand"]
    b = owner.post(base, json={"name": "Kuzey Kahve"}).json()["brand"]
    refused = editor.delete(f"{base}/{a['id']}")
    assert refused.status_code == 403 and code(refused) == "ROLE_FORBIDDEN"
    assert manager.delete(f"{base}/{a['id']}").status_code == 204
    assert owner.delete(f"{base}/{b['id']}").status_code == 204
    assert db_session.query(Brand).count() == 0


def test_other_workspace_identical_to_missing(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "ikinci creator")
    member, _ = active_member(owner, "ece@ornek.com", [(a["id"], "manager")])
    brand_b = owner.post(f"/api/workspaces/{b['id']}/brands", json={"name": "Gizli Marka"}).json()["brand"]

    # B, where the member has no role, answers like a workspace that does not exist (0010)
    for no_role, missing in zip(
        requests_on(member, f"/api/workspaces/{b['id']}/brands", brand_b["id"]),
        requests_on(member, f"/api/workspaces/{MISSING}/brands", brand_b["id"]),
        strict=True,
    ):
        assert no_role.status_code == missing.status_code == 404
        assert no_role.json() == missing.json() and code(no_role) == "WORKSPACE_NOT_FOUND"
        assert "Gizli" not in no_role.text
    # B's brand asked for through A answers like a brand that does not exist
    via_a = requests_on(member, f"/api/workspaces/{a['id']}/brands", brand_b["id"])
    not_there = requests_on(member, f"/api/workspaces/{a['id']}/brands", MISSING)
    for got, want in zip(via_a[2:], not_there[2:], strict=True):
        assert got.status_code == want.status_code == 404 and got.json() == want.json()
        assert code(got) == "BRAND_NOT_FOUND"
    db_session.expire_all()
    stored = db_session.query(Brand).filter_by(id=brand_b["id"]).one()
    assert (stored.note, stored.stage, stored.workspace_id) == ("", "candidate", b["id"])


def test_client_fields_ignored(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "ikinci creator")
    viewer, _ = active_member(owner, "zeynep@ornek.com", [(a["id"], "viewer")])
    spoof = {"name": "Sahte", "workspaceId": b["id"], "role": "manager", "isOwner": True, "ownerId": "x"}
    refused = viewer.post(f"/api/workspaces/{a['id']}/brands", json=spoof)
    assert refused.status_code == 403 and code(refused) == "ROLE_FORBIDDEN"
    created = owner.post(f"/api/workspaces/{a['id']}/brands", json=spoof)
    assert created.status_code == 201, created.text
    assert db_session.query(Brand).filter_by(id=created.json()["brand"]["id"]).one().workspace_id == a["id"]
