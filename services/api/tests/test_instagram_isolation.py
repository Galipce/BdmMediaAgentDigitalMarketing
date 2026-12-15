"""Spec 0018: one company's Instagram connection is never seen or used by another (AC-3, AC-9).
The analysis half is in step 6 of the plan."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_session_factory
from app.errors import APIError
from app.models import InstagramConnection
from app.routes_instagram import usable_token
from tests.instagram_flow import connect, fake_instagram, ig_url
from tests.org_flow import active_member, create_workspace
from tests.outreach_flow import Setup


def test_other_company_sees_not_found(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram():
        s = Setup()
        connect(s.manager, s.ws["id"])
        other_ws = create_workspace(s.owner, "Başka Creator")
        outsider, _ = active_member(s.owner, "disari@ornek.com", [(other_ws["id"], "manager")])
        for method, path in (("get", ig_url(s.ws["id"])), ("delete", ig_url(s.ws["id"])), ("post", f"{ig_url(s.ws['id'])}/connect")):
            r = getattr(outsider, method)(path)
            assert r.status_code == 404, (method, r.text)
            assert r.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
        # a missing company answers the same
        missing = outsider.get(ig_url("00000000-0000-0000-0000-000000000000"))
        assert missing.status_code == 404 and missing.json() == outsider.get(ig_url(s.ws["id"])).json()
        # the outsider's own company has no connection
        assert outsider.get(ig_url(other_ws["id"])).json()["connection"]["status"] == "not_linked"
        assert db_session.query(InstagramConnection).count() == 1


def test_token_copied_to_another_company_does_not_decrypt(api_client: TestClient, db_session: Session, fixed_now):
    """ADR 0005 / 0009: the company id is bound into the encryption (AAD)."""
    with fake_instagram() as ig:
        s = Setup()
        other_ws = create_workspace(s.owner, "Başka Creator")
        connect(s.manager, s.ws["id"])
        row = db_session.query(InstagramConnection).one()
        db_session.add(
            InstagramConnection(
                workspace_id=other_ws["id"],
                ig_user_id=row.ig_user_id,
                username=row.username,
                token_enc=row.token_enc,
                key_id=row.key_id,
                token_expires_at=row.token_expires_at,
                token_refreshed_at=row.token_refreshed_at,
                status="linked",
                linked_by_email=row.linked_by_email,
                linked_at=row.linked_at,
            )
        )
        db_session.commit()
        used_before = list(ig.tokens_used)
        with get_session_factory()() as db:
            try:
                usable_token(db, other_ws["id"], ig)
                raise AssertionError("expected INSTAGRAM_BROKEN")
            except APIError as exc:
                assert exc.code == "INSTAGRAM_BROKEN"
        assert ig.tokens_used == used_before
        db_session.expire_all()
        copied = db_session.get(InstagramConnection, other_ws["id"])
        assert copied is not None and copied.status == "broken"
        # the real company's connection is untouched
        assert db_session.get(InstagramConnection, s.ws["id"]).status == "linked"
