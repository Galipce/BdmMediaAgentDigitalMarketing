"""Spec 0022 (plan step 4): who sees and changes a company's Meta connection (AC-2, AC-9; plan 0022 A-3,
A-8, M-4). Another company's connection is never seen or used ("şirket yok", 0010)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import InstagramConnection
from tests.instagram_flow import PAGE_ID, PAGE_PERMISSIONS, analysis_url, connect, fake_creator_ai, fake_instagram, ig_url
from tests.org_flow import active_member, create_workspace
from tests.outreach_flow import Setup

BOTH = frozenset({"instagram_basic", "instagram_manage_insights"}) | PAGE_PERMISSIONS


def _not_found(resp) -> None:
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"


def test_roles_on_a_creator_company(api_client: TestClient, db_session: Session, fixed_now):
    """R-2, R-11: only the manager connects and removes; the editor and the viewer see the state."""
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        for c in (s.editor, s.viewer):
            assert c.post(f"{ig_url(s.ws['id'])}/connect").status_code == 403
        connect(s.manager, s.ws["id"])
        for c in (s.editor, s.viewer):
            conn = c.get(ig_url(s.ws["id"])).json()["connection"]
            assert (conn["status"], conn["username"], conn["pageName"]) == ("linked", "thedidivibe", "Badem Kahvaltı Evi")
            r = c.delete(ig_url(s.ws["id"]))
            assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"
        assert db_session.query(InstagramConnection).count() == 1


def test_other_company_sees_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        connect(s.owner, local["id"])
        outsider, _ = active_member(s.owner, "disari@ornek.com", [(s.ws["id"], "manager")])
        used = list(ig.tokens_used)
        for method, path in (
            ("get", ig_url(local["id"])),
            ("get", ig_url(local["id"]) + "?counts=1"),
            ("delete", ig_url(local["id"])),
            ("post", f"{ig_url(local['id'])}/connect"),
        ):
            _not_found(getattr(outsider, method)(path))
        assert ig.tokens_used == used  # nothing of the other company's was read
        assert outsider.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "not_linked"
        assert db_session.query(InstagramConnection).count() == 1


def test_counts_only_for_manager_no_meta_call(api_client: TestClient, db_session: Session, fixed_now):
    """M-4: the counts are read for the manager only; for the others no call goes to Meta."""
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        connect(s.manager, s.ws["id"])
        used, pages = list(ig.tokens_used), list(ig.counts_read)
        for c in (s.editor, s.viewer):
            conn = c.get(ig_url(s.ws["id"]) + "?counts=1").json()["connection"]
            assert (conn["followers"], conn["countsUnavailable"]) == (None, False)
        assert ig.tokens_used == used and ig.counts_read == pages
        conn = s.manager.get(ig_url(s.ws["id"]) + "?counts=1").json()["connection"]
        assert conn["followers"] == {"instagram": 18400, "page": 2350}
        assert s.manager.get(ig_url(s.ws["id"])).json()["connection"]["followers"] is None  # only when asked


def test_local_business_non_manager_gets_404(api_client: TestClient, db_session: Session, fixed_now):
    """Plan 0022 A-8: in a local business the editor and the viewer have no Settings and no Creator x
    Marka; the connection answers them as a missing company."""
    with fake_instagram() as ig:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        editor, _ = active_member(s.owner, "editor2@ornek.com", [(local["id"], "editor")])
        viewer, _ = active_member(s.owner, "viewer2@ornek.com", [(local["id"], "viewer")])
        connect(s.owner, local["id"])
        for c in (editor, viewer):
            for method, path in (("get", ig_url(local["id"])), ("delete", ig_url(local["id"])), ("post", f"{ig_url(local['id'])}/connect")):
                r = getattr(c, method)(path)
                expected = 404 if method == "get" else 403  # A-8: reading is "no company"; changing is the role's
                assert r.status_code == expected, (method, r.text)
            _not_found(c.get(ig_url(local["id"])))
        assert db_session.query(InstagramConnection).count() == 1


def test_local_business_analysis_routes_still_404(api_client: TestClient, db_session: Session, fixed_now):
    """Plan 0022 A-3, R-10: a connected local business still has no analysis, discovery or brands."""
    with fake_instagram() as ig, fake_creator_ai() as ai:
        ig.permissions, ig.page_id = BOTH, PAGE_ID
        s = Setup()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        connect(s.owner, local["id"])
        for method, path in (
            ("get", analysis_url(local["id"])),
            ("post", analysis_url(local["id"])),
            ("get", f"/api/workspaces/{local['id']}/creator/discovery"),
            ("post", f"/api/workspaces/{local['id']}/creator/discovery"),
            ("get", f"/api/workspaces/{local['id']}/creator/brands"),
        ):
            _not_found(getattr(s.owner, method)(path))
        assert ai.payloads == []


def test_page_only_analysis_not_linked(api_client: TestClient, db_session: Session, fixed_now):
    """R-10: a creator connected with a page alone has no Instagram to analyse."""
    with fake_instagram() as ig, fake_creator_ai() as ai:
        ig.permissions, ig.page_id = PAGE_PERMISSIONS, PAGE_ID
        s = Setup()
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
        r = s.editor.post(analysis_url(s.ws["id"]))
        assert r.status_code == 409 and r.json()["error"]["code"] == "INSTAGRAM_NOT_LINKED"
        assert ai.payloads == [] and ig.users_read == []
