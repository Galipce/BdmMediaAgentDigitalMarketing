"""Spec 0014 AC-9: who may connect and remove, company isolation, the link belongs to the company;
sensitive area: external-accounts."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import GmailConnection
from tests.gmail_flow import connect, fake_gmail, gmail_url, user_id
from tests.org_flow import active_member, code, create_workspace
from tests.outreach_flow import Setup


def test_editor_viewer_read_only(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail() as g:
        s = Setup()
        for c in (s.editor, s.viewer):
            assert c.get(gmail_url(s.ws["id"])).json()["connection"]["status"] == "not_linked"
            resp = c.post(f"{gmail_url(s.ws['id'])}/connect")
            assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
        connect(s.manager, s.ws["id"])
        for c in (s.editor, s.viewer):
            assert c.get(gmail_url(s.ws["id"])).json()["connection"]["address"] == "thedidivibe@gmail.com"
            resp = c.delete(gmail_url(s.ws["id"]))
            assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
        assert db_session.query(GmailConnection).count() == 1
        assert g.revoked == []


def test_local_business_and_hidden_workspace_not_found(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail():
        s = Setup()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        other = create_workspace(s.owner, "Başka Şirket")
        for path in (gmail_url(local["id"]), gmail_url(other["id"])):
            client = s.owner if path == gmail_url(local["id"]) else s.manager  # manager has no role in `other`
            for resp in (client.get(path), client.post(f"{path}/connect"), client.delete(path)):
                assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND", resp.text
        assert code(s.owner.get(gmail_url("yok-boyle-bir-sirket"))) == "WORKSPACE_NOT_FOUND"


def test_linker_leaves_connection_stays(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail():
        s = Setup()
        connect(s.manager, s.ws["id"])
        ayse = user_id("ayse@ornek.com")
        # role changes: still linked, still a member
        assert s.owner.put(f"/api/workspaces/{s.ws['id']}/members/{ayse}", json={"role": "viewer"}).status_code == 200
        conn = s.owner.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["status"], conn["linkedBy"], conn["linkedByActive"]) == ("linked", "ayse@ornek.com", True)
        # leaves the company: the link and the record stay (G-6)
        assert s.owner.delete(f"/api/workspaces/{s.ws['id']}/members/{ayse}").status_code == 204
        conn = s.owner.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["status"], conn["linkedBy"], conn["linkedByActive"]) == ("linked", "ayse@ornek.com", False)
        # leaves the organization: still there
        assert s.owner.delete(f"/api/org/members/{ayse}").status_code == 204
        conn = s.owner.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["status"], conn["linkedBy"], conn["linkedByActive"]) == ("linked", "ayse@ornek.com", False)


def test_one_connection_per_company(api_client: TestClient, db_session: Session, fixed_now):
    with fake_gmail():
        s = Setup()
        second = create_workspace(s.owner, "İkinci Creator")
        boss, _ = active_member(s.owner, "patron@ornek.com", [(second["id"], "manager")])
        connect(s.manager, s.ws["id"])
        connect(boss, second["id"])
        assert db_session.query(GmailConnection).count() == 2
        assert s.manager.get(gmail_url(second["id"])).status_code == 404  # not her company


def test_other_workspace_connection_never_used(api_client: TestClient, db_session: Session, fixed_now):
    """Company B has no Gmail; company A's connection is never used for B's draft, not even when A's
    encrypted value is copied into a row of B (it does not decrypt for B: GMAIL_BROKEN)."""
    from tests.gmail_flow import approved_email, send
    from tests.outreach_flow import fake_ai

    with fake_ai(), fake_gmail() as g:
        a = Setup()
        connect(a.manager, a.ws["id"])
        second = create_workspace(a.owner, "İkinci Creator")
        brand = a.owner.post(f"/api/workspaces/{second['id']}/brands", json={"name": "B Marka", "email": "b@marka.com"}).json()["brand"]
        base = f"/api/workspaces/{second['id']}/brands/{brand['id']}/drafts"
        d = a.owner.post(base, json={"channel": "email"}).json()["draft"]
        a.owner.post(f"{base}/{d['id']}/approve", json={"expectedVersion": 1})
        assert code(a.owner.post(f"{base}/{d['id']}/send", json={})) == "GMAIL_NOT_LINKED"
        src = db_session.get(GmailConnection, a.ws["id"])
        db_session.add(
            GmailConnection(
                workspace_id=second["id"], address=src.address, refresh_token_enc=src.refresh_token_enc,
                key_id=src.key_id, status="linked", linked_by_user_id=None, linked_by_email="x@y.com", linked_at=src.linked_at,
            )
        )
        db_session.commit()
        assert code(a.owner.post(f"{base}/{d['id']}/send", json={})) == "GMAIL_BROKEN"
        assert g.refreshed == [] and g.sent == []
        # A itself still sends with its own connection
        ad = approved_email(a)
        assert send(a.manager, a, ad["id"]).status_code == 200
        assert len(g.sent) == 1
