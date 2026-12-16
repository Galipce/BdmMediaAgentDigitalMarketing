"""Spec 0020 (plan step 4): who may search and read, and what other companies see (AC-8, R-9)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.discovery_flow import discovery_world
from tests.org_flow import active_member, code, create_workspace


def test_viewer_reads_but_cannot_search(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        d.search()
        r = d.search(client=d.w.s.viewer)
        assert r.status_code == 403 and code(r) == "ROLE_FORBIDDEN"
        assert len(d.ai.payloads) == 1
        assert d.category("Kahve")["result"] is not None  # every role reads
        assert d.read()["remainingToday"] == 9


def test_other_companies_and_local_business(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        assert d.search().status_code == 200
        other = create_workspace(d.w.s.owner, "baska.creator")
        url = d.url.replace(d.ws_id, other["id"])
        for resp in (d.w.s.editor.get(url), d.w.s.editor.post(url, json={"category": "Kahve"})):
            assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        # a member of the other company sees nothing of this one's results
        outsider, _ = active_member(d.w.s.owner, "dis@ornek.com", [(other["id"], "editor")])
        assert outsider.get(url).json() == {"categories": [], "remainingToday": 10}
        for resp in (outsider.get(d.url), outsider.post(d.url, json={"category": "Kahve"})):
            assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        shop = create_workspace(d.w.s.owner, "Köşe Fırın", kind="local_business")
        shop_url = f"/api/workspaces/{shop['id']}/creator/discovery"
        for resp in (d.w.s.owner.get(shop_url), d.w.s.owner.post(shop_url, json={"category": "Kahve"})):
            assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        assert len(d.ai.payloads) == 1
