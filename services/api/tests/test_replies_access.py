"""Spec 0016 AC-8: who starts a reply check and who only sees it; a local business or a hidden
workspace answers as missing; sensitive areas: external-accounts, contact-data."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.gmail_flow import fake_gmail, gmail_url
from tests.org_flow import code, create_workspace
from tests.outreach_flow import EMAIL, fake_ai
from tests.replies_flow import T0, brand_row, check, draft_of, fresh_check, message, sent_draft


def test_editor_manager_check_viewer_refused(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        resp = check(s.viewer, s)
        assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
        assert g.thread_calls == []
        for client in (s.editor, s.manager, s.owner):
            assert fresh_check(client, s).status_code == 200
        assert len(g.thread_calls) == 3
        # the viewer sees the result of the others' checks
        assert draft_of(s.viewer, s, d["id"])["reply"]["count"] == 1
        assert brand_row(s.viewer, s)["lastReplyAt"] is not None
        assert s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]["repliesCheckedAt"] is not None


def test_local_business_and_hidden_workspace_not_found(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, _, _ = sent_draft(g)
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        other = create_workspace(s.owner, "Başka Şirket")
        resp = s.owner.post(f"{gmail_url(local['id'])}/replies/check")
        assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        resp = s.manager.post(f"{gmail_url(other['id'])}/replies/check")  # no role there
        assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        resp = s.owner.post(f"{gmail_url('yok-boyle-bir-sirket')}/replies/check")
        assert resp.status_code == 404 and code(resp) == "WORKSPACE_NOT_FOUND"
        assert g.thread_calls == []
