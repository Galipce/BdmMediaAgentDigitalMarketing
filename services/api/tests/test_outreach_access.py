"""Spec 0013 AC-1 (creator workspaces only, isolation), AC-10 (delete cascade, deleted = not found) and
AC-11 (viewer reads only)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import OutreachDraft
from tests.org_flow import code, create_workspace, login
from tests.outreach_flow import Setup, fake_ai


def test_local_business_and_other_workspace_identical_to_missing(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        draft = s.draft()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        other = create_workspace(s.owner, "ikinci creator")
        missing = s.owner.get(f"/api/workspaces/{s.ws['id']}/brands/00000000-0000-7000-8000-000000000000/drafts")
        assert (missing.status_code, code(missing)) == (404, "BRAND_NOT_FOUND")
        # the brand seen through another creator workspace, or a local business, is the same "no brand"
        for ws in (local, other):
            base = f"/api/workspaces/{ws['id']}/brands/{s.brand_id}/drafts"
            for resp in (
                s.owner.get(base),
                s.owner.get(f"{base}/{draft['id']}"),
                s.owner.post(base, json={"channel": "email"}),
                s.owner.patch(f"{base}/{draft['id']}", json={"body": "x"}),
                s.owner.post(f"{base}/{draft['id']}/approve", json={"expectedVersion": 1}),
                s.owner.delete(f"{base}/{draft['id']}"),
            ):
                assert (resp.status_code, resp.json()) == (missing.status_code, missing.json()), resp.text
        # a member with no role in the workspace: the workspace itself is missing (0010)
        stranger = login("izleyici@ornek.com", "yeniSifrem12345")
        resp = stranger.get(f"/api/workspaces/{other['id']}/brands/{s.brand_id}/drafts")
        assert (resp.status_code, code(resp)) == (404, "WORKSPACE_NOT_FOUND")
        # turning the workspace into a local business hides the drafts; turning it back shows them
        assert s.owner.patch(f"/api/workspaces/{s.ws['id']}", json={"kind": "local_business"}).status_code == 200
        assert code(s.owner.get(s.base)) == "BRAND_NOT_FOUND"
        assert s.owner.patch(f"/api/workspaces/{s.ws['id']}", json={"kind": "creator"}).status_code == 200
        assert [d["id"] for d in s.owner.get(s.base).json()["drafts"]] == [draft["id"]]
        assert len(ai.payloads) == 1


def test_client_fields_ignored(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        resp = s.generate(workspaceId="baska", role="manager", isOwner=True)
        assert resp.status_code == 201, resp.text
        draft = resp.json()["draft"]
        edited = s.editor.patch(f"{s.base}/{draft['id']}", json={"body": "Yeni metin", "status": "approved", "version": 9})
        assert edited.status_code == 200
        assert (edited.json()["draft"]["status"], edited.json()["draft"]["version"]) == ("draft", 2)


def test_viewer_reads_only(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        draft = s.draft()
        assert s.viewer.get(s.base).status_code == 200
        assert s.viewer.get(f"{s.base}/{draft['id']}").json()["draft"]["body"] == draft["body"]
        for resp in (
            s.generate(s.viewer),
            s.viewer.patch(f"{s.base}/{draft['id']}", json={"body": "x"}),
            s.viewer.post(f"{s.base}/{draft['id']}/approve", json={"expectedVersion": 1}),
            s.viewer.post(f"{s.base}/{draft['id']}/duplicate"),
            s.viewer.delete(f"{s.base}/{draft['id']}"),
        ):
            assert (resp.status_code, code(resp)) == (403, "ROLE_FORBIDDEN"), resp.text
        assert len(ai.payloads) == 1
        assert db_session.query(OutreachDraft).count() == 1


def test_brand_delete_cascades(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        first = s.draft()
        s.draft(channel="dm")
        assert s.manager.post(f"{s.base}/{first['id']}/approve", json={"expectedVersion": 1}).status_code == 200
        assert s.owner.delete(f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}").status_code == 204
        assert db_session.query(OutreachDraft).count() == 0


def test_requests_on_deleted_not_found(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        draft = s.draft()
        other = s.draft()
        assert s.editor.delete(f"{s.base}/{draft['id']}").status_code == 204
        for resp in (
            s.editor.get(f"{s.base}/{draft['id']}"),
            s.editor.patch(f"{s.base}/{draft['id']}", json={"body": "x"}),
            s.manager.post(f"{s.base}/{draft['id']}/approve", json={"expectedVersion": 1}),
        ):
            assert (resp.status_code, code(resp)) == (404, "DRAFT_NOT_FOUND")
        assert s.owner.delete(f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}").status_code == 204
        resp = s.manager.post(f"{s.base}/{other['id']}/approve", json={"expectedVersion": 1})
        assert (resp.status_code, code(resp)) == (404, "BRAND_NOT_FOUND")
