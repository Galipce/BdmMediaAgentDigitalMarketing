"""Spec 0018 (plan step 4): connecting, the three states, removing (AC-1, AC-2, AC-3)."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import set_clock
from app.models import CreatorAnalysis, InstagramConnection, OAuthState
from tests.instagram_flow import ACCOUNT_ID, LONG_TOKEN, NEW_TOKEN, connect, fake_instagram, ig_url, state_of
from tests.org_flow import create_workspace, new_client
from tests.outreach_flow import Setup


def _seed_analysis(db: Session, ws_id: str, account: str = ACCOUNT_ID) -> None:
    db.add(
        CreatorAnalysis(
            workspace_id=ws_id,
            ig_user_id=account,
            body={"eski": True},
            generated_by_email="ayse@ornek.com",
            generated_at=db.query(InstagramConnection).one().linked_at,
        )
    )
    db.commit()


def test_manager_connects_with_two_permissions(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig:
        s = Setup()
        start = s.manager.post(f"{ig_url(s.ws['id'])}/connect")
        assert start.status_code == 200, start.text
        query = parse_qs(urlparse(start.json()["authorizationUrl"]).query)
        assert set(query["scope"][0].split(",")) == {"instagram_business_basic", "instagram_business_manage_insights"}
        back = new_client().get(
            "/api/oauth/instagram/callback", params={"state": state_of(start.json()["authorizationUrl"]), "code": "k#_"}
        )
        assert back.status_code == 200
        assert f"/?instagram=connected&amp;workspace={s.ws['id']}" in back.text
        assert back.headers["cache-control"] == "no-store"
        assert back.headers["referrer-policy"] == "no-referrer"
        assert back.headers["content-security-policy"] == "default-src 'none'"
        assert ig.exchanged == ["k#_"]
        conn = s.viewer.get(ig_url(s.ws["id"])).json()["connection"]
        assert conn == {
            "status": "linked",
            "username": "thedidivibe",
            "linkedBy": "ayse@ornek.com",
            "linkedAt": fixed_now.isoformat(),
            "linkedByActive": True,
            "accessExpiresAt": (fixed_now + timedelta(days=60)).isoformat(),
        }
        # the owner connects too
        assert "instagram=connected" in connect(s.owner, s.ws["id"]).text


def test_refusals_store_nothing(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig:
        s = Setup()
        assert "instagram=denied" in connect(s.manager, s.ws["id"], code="", error="access_denied").text
        ig.permissions = frozenset({"instagram_business_basic"})
        assert "instagram=missing_permission" in connect(s.manager, s.ws["id"]).text
        ig.permissions = frozenset({"instagram_business_basic", "instagram_business_manage_insights"})
        ig.account_type = "PERSONAL"
        assert "instagram=not_professional" in connect(s.manager, s.ws["id"]).text
        ig.account_type = "Business"
        ig.exchange_error = "INSTAGRAM_REJECTED"
        assert "instagram=failed" in connect(s.manager, s.ws["id"]).text
        ig.exchange_error = None
        ig.profile_error = "INSTAGRAM_BUSY"
        assert "instagram=failed" in connect(s.manager, s.ws["id"]).text
        assert db_session.query(InstagramConnection).count() == 0
        assert s.manager.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "not_linked"


def test_state_single_use_expires_and_provider_bound(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig:
        s = Setup()
        start = s.manager.post(f"{ig_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        state = state_of(start)
        # a Gmail return never takes an Instagram state (ADR 0009 madde 3)
        assert "gmail=failed" in new_client().get("/api/oauth/google/callback", params={"state": state, "code": "k"}).text
        assert "instagram=connected" in new_client().get("/api/oauth/instagram/callback", params={"state": state, "code": "k"}).text
        assert "instagram=failed" in new_client().get("/api/oauth/instagram/callback", params={"state": state, "code": "k"}).text
        assert len(ig.exchanged) == 1
        assert "instagram=failed" in new_client().get("/api/oauth/instagram/callback").text
        start = s.manager.post(f"{ig_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        row = db_session.query(OAuthState).one()
        assert row.provider == "instagram" and row.code_verifier is None
        row.expires_at = fixed_now - timedelta(seconds=1)
        db_session.commit()
        assert "instagram=failed" in new_client().get(
            "/api/oauth/instagram/callback", params={"state": state_of(start), "code": "k"}
        ).text
        assert len(ig.exchanged) == 1


def test_only_manager_connects_and_removes(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram():
        s = Setup()
        for c in (s.editor, s.viewer):
            r = c.post(f"{ig_url(s.ws['id'])}/connect")
            assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"
        connect(s.manager, s.ws["id"])
        for c in (s.editor, s.viewer):
            r = c.delete(ig_url(s.ws["id"]))
            assert r.status_code == 403 and r.json()["error"]["code"] == "ROLE_FORBIDDEN"
        assert db_session.query(InstagramConnection).count() == 1
        # every role sees the state
        for c in (s.editor, s.viewer):
            assert c.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "linked"


def test_role_checked_again_on_return(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram() as ig:
        s = Setup()
        start = s.manager.post(f"{ig_url(s.ws['id'])}/connect").json()["authorizationUrl"]
        from tests.gmail_flow import user_id

        s.owner.put(f"/api/workspaces/{s.ws['id']}/members/{user_id('ayse@ornek.com')}", json={"role": "editor"})
        assert "instagram=failed" in new_client().get(
            "/api/oauth/instagram/callback", params={"state": state_of(start), "code": "k"}
        ).text
        assert ig.exchanged == []
        assert db_session.query(InstagramConnection).count() == 0


def test_local_business_has_no_instagram(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram():
        s = Setup()
        local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
        for method in ("get", "delete"):
            r = getattr(s.owner, method)(ig_url(local["id"]))
            assert r.status_code == 404 and r.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
        r = s.owner.post(f"{ig_url(local['id'])}/connect")
        assert r.status_code == 404


def test_remove_deletes_token_and_analysis(api_client: TestClient, db_session: Session, fixed_now):
    with fake_instagram():
        s = Setup()
        connect(s.manager, s.ws["id"])
        _seed_analysis(db_session, s.ws["id"])
        r = s.manager.delete(ig_url(s.ws["id"]))
        assert r.status_code == 200
        assert r.json()["connection"]["status"] == "not_linked"
        db_session.expire_all()
        assert db_session.query(InstagramConnection).count() == 0
        assert db_session.query(CreatorAnalysis).count() == 0
        # removing again is harmless
        assert s.manager.delete(ig_url(s.ws["id"])).status_code == 200


def test_reconnect_same_account_keeps_analysis_other_account_deletes_it(api_client: TestClient, db_session: Session, fixed_now):
    """G-8."""
    with fake_instagram() as ig:
        s = Setup()
        connect(s.manager, s.ws["id"])
        _seed_analysis(db_session, s.ws["id"])
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
        db_session.expire_all()
        assert db_session.query(CreatorAnalysis).count() == 1
        ig.account_id, ig.username = "17841400000000999", "baska.hesap"
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
        db_session.expire_all()
        assert db_session.query(CreatorAnalysis).count() == 0
        assert s.viewer.get(ig_url(s.ws["id"])).json()["connection"]["username"] == "baska.hesap"


def test_token_renewed_after_a_day_and_broken_when_refused(api_client: TestClient, db_session: Session, fixed_now):
    """R-4, ADR 0009 madde 2: used after 24 hours → renewed first; Instagram refuses → broken."""
    from app.db import get_session_factory
    from app.routes_instagram import usable_token

    with fake_instagram() as ig:
        s = Setup()
        connect(s.manager, s.ws["id"])
        with get_session_factory()() as db:
            assert usable_token(db, s.ws["id"], ig)[0] == LONG_TOKEN
        assert ig.refreshed == []
        set_clock(fixed_now + timedelta(hours=25))
        with get_session_factory()() as db:
            assert usable_token(db, s.ws["id"], ig)[0] == NEW_TOKEN
        assert ig.refreshed == [LONG_TOKEN]
        # the session cookies expired with the clock moved; the stored row tells the state
        db_session.expire_all()
        row = db_session.query(InstagramConnection).one()
        assert row.token_expires_at == fixed_now + timedelta(hours=25) + timedelta(days=60)
        assert row.token_refreshed_at == fixed_now + timedelta(hours=25)
        set_clock(fixed_now + timedelta(hours=50))
        ig.refresh_error = "INSTAGRAM_BROKEN"
        with get_session_factory()() as db:
            try:
                usable_token(db, s.ws["id"], ig)
                raise AssertionError("expected INSTAGRAM_BROKEN")
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "code", None) == "INSTAGRAM_BROKEN"
        db_session.expire_all()
        assert db_session.query(InstagramConnection).one().status == "broken"


def test_expired_token_is_broken_without_a_call(api_client: TestClient, db_session: Session, fixed_now):
    from app.db import get_session_factory
    from app.routes_instagram import usable_token

    with fake_instagram() as ig:
        s = Setup()
        connect(s.manager, s.ws["id"])
        set_clock(fixed_now + timedelta(days=61))
        with get_session_factory()() as db:
            try:
                usable_token(db, s.ws["id"], ig)
                raise AssertionError("expected INSTAGRAM_BROKEN")
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "code", None) == "INSTAGRAM_BROKEN"
        assert ig.refreshed == []
        db_session.expire_all()
        assert db_session.query(InstagramConnection).one().status == "broken"
        # reconnecting heals it (back at the original time, so the session cookies are valid)
        set_clock(fixed_now)
        assert s.manager.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "broken"
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
        assert s.manager.get(ig_url(s.ws["id"])).json()["connection"]["status"] == "linked"


def test_unavailable_without_configuration(api_client: TestClient, db_session: Session, fixed_now, monkeypatch):
    with fake_instagram():
        s = Setup()
        monkeypatch.delenv("INSTAGRAM_APP_SECRET")
        r = s.manager.post(f"{ig_url(s.ws['id'])}/connect")
        assert r.status_code == 503 and r.json()["error"]["code"] == "INSTAGRAM_UNAVAILABLE"
        monkeypatch.setenv("INSTAGRAM_APP_SECRET", "x")
        monkeypatch.setenv("EXTERNAL_TOKEN_KEY", "kisa")
        assert s.manager.post(f"{ig_url(s.ws['id'])}/connect").status_code == 503
