"""Spec 0019 (plan step 5): who may prepare and read, and what other companies see (AC-10, R-14)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.org_flow import active_member, code, create_workspace
from tests.proposal_flow import world


def test_viewer_reads_but_cannot_prepare(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        r = w.prepare(w.s.viewer)
        assert r.status_code == 403 and code(r) == "ROLE_FORBIDDEN"
        assert w.ai.payloads == []
        assert w.read()["remainingToday"] == 10


def test_other_companies_and_local_business(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        assert w.prepare().status_code == 200
        # a second creator company the editor has no role in: answers as a missing company
        other = create_workspace(w.s.owner, "baska.creator")
        for resp in (
            w.s.editor.get(w.url().replace(w.ws_id, other["id"])),
            w.s.editor.post(w.url().replace(w.ws_id, other["id"])),
            w.s.editor.get(f"/api/workspaces/{other['id']}/creator/brands"),
        ):
            assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        # a brand of another company, asked through a company the member does have a role in
        outsider, _ = active_member(w.s.owner, "dis@ornek.com", [(other["id"], "editor")])
        foreign = outsider.post(f"/api/workspaces/{other['id']}/brands", json={"name": "Yabancı"}).json()["brand"]
        for resp in (
            w.s.editor.get(w.url(foreign["id"])),
            w.s.editor.post(w.url(foreign["id"])),
            outsider.get(w.url().replace(w.ws_id, other["id"])),
        ):
            assert resp.status_code == 404 and code(resp) == "BRAND_NOT_FOUND"
        # a local business has no brands, no proposal and no brand list
        shop = create_workspace(w.s.owner, "Köşe Fırın", kind="local_business")
        base = f"/api/workspaces/{shop['id']}"
        for resp in (w.s.owner.get(f"{base}/brands/x/proposal"), w.s.owner.post(f"{base}/brands/x/proposal")):
            assert resp.status_code == 404 and code(resp) == "BRAND_NOT_FOUND"
        resp = w.s.owner.get(f"{base}/creator/brands")
        assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        assert len(w.ai.payloads) == 1
