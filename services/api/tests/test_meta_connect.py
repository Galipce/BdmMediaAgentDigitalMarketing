"""Spec 0022 (plan step 4): the Meta connection of a company of any kind: an Instagram account and/or a
Facebook page, the needed permissions (extra ones accepted, unused: Revision 2), one company per asset, the follower counts and the states
(AC-1…AC-8; ADR 0014)."""

import pathlib
import re
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import instagram_client
import app.routes_instagram as routes
from app.clock import set_clock
from app.db import get_session_factory
from app.instagram_client import InstagramClient
from app.models import CreatorAnalysis, InstagramConnection
from tests.instagram_flow import (
    ACCOUNT_ID,
    LONG_TOKEN,
    PAGE_ID,
    PAGE_NAME,
    PAGE_PERMISSIONS,
    FakeInstagram,
    connect,
    fake_instagram,
    ig_url,
)
from tests.org_flow import active_member, create_workspace
from tests.outreach_flow import Setup

IG_PERMISSIONS = frozenset({"instagram_basic", "instagram_manage_insights", "business_management"})
BOTH = IG_PERMISSIONS | PAGE_PERMISSIONS


@pytest.fixture
def meta() -> Iterator[FakeInstagram]:
    with fake_instagram() as ig:
        yield ig


def _conn(client: TestClient, ws_id: str, counts: bool = False) -> dict[str, Any]:
    resp = client.get(ig_url(ws_id) + ("?counts=1" if counts else ""))
    assert resp.status_code == 200, resp.text
    return resp.json()["connection"]


def _both(ig: FakeInstagram) -> None:
    ig.permissions = BOTH
    ig.page_id = PAGE_ID


def _page_only(ig: FakeInstagram) -> None:
    ig.permissions = PAGE_PERMISSIONS | {"business_management"}
    ig.page_id = PAGE_ID


def _seed_analysis(db: Session, ws_id: str, account: str = ACCOUNT_ID) -> None:
    db.add(
        CreatorAnalysis(
            workspace_id=ws_id,
            ig_user_id=account,
            body={"eski": True},
            generated_by_email="ayse@ornek.com",
            generated_at=db.query(InstagramConnection).filter_by(workspace_id=ws_id).one().linked_at,
        )
    )
    db.commit()


def _rows(db: Session) -> int:
    db.expire_all()
    return db.query(InstagramConnection).count()


# --- AC-1, AC-2: connecting -------------------------------------------------------------------------


def test_connects_account_and_page(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    s = Setup()
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert conn == {
        "status": "linked",
        "username": "thedidivibe",
        "pageName": PAGE_NAME,
        "linkedBy": "ayse@ornek.com",
        "linkedAt": fixed_now.isoformat(),
        "linkedByActive": True,
        "accessExpiresAt": (fixed_now + timedelta(days=60)).isoformat(),
        "followers": {"instagram": 18400, "page": 2350},
        "countsUnavailable": False,
    }
    row = db_session.query(InstagramConnection).one()
    assert (row.ig_user_id, row.username, row.page_id, row.page_name) == (ACCOUNT_ID, "thedidivibe", PAGE_ID, PAGE_NAME)


def test_connects_only_account(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["username"], conn["pageName"], conn["followers"]) == ("thedidivibe", None, {"instagram": 18400, "page": None})
    assert conn["countsUnavailable"] is False
    assert meta.counts_read == []  # no page, no page read


def test_connects_only_page(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _page_only(meta)
    s = Setup()
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["username"], conn["pageName"], conn["followers"]) == (None, PAGE_NAME, {"instagram": None, "page": 2350})
    assert meta.users_read == []  # no account: no profile read on connect or for the counts
    row = db_session.query(InstagramConnection).one()
    assert (row.ig_user_id, row.username, row.page_id) == (None, None, PAGE_ID)


def test_local_business_connects(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """AC-2 (Supersedes 0018/AC-2): a local business connects, sees and removes its Meta connection."""
    _both(meta)
    s = Setup()
    local = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
    manager, _ = active_member(s.owner, "yonetici@ornek.com", [(local["id"], "manager")])
    assert _conn(manager, local["id"])["status"] == "not_linked"
    assert "instagram=connected" in connect(manager, local["id"]).text
    assert f"workspace={local['id']}" in connect(manager, local["id"]).text  # the return names the company
    conn = _conn(manager, local["id"], counts=True)
    assert (conn["status"], conn["username"], conn["pageName"]) == ("linked", "thedidivibe", PAGE_NAME)
    assert s.owner.get(ig_url(local["id"])).json()["connection"]["status"] == "linked"  # the owner too
    removed = manager.delete(ig_url(local["id"]))
    assert removed.status_code == 200 and removed.json()["connection"]["status"] == "not_linked"
    assert _rows(db_session) == 0


# --- AC-3: the 0018 connection ----------------------------------------------------------------------


def test_old_creator_connection_works_without_page(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """R-9: a connection made before spec 0022 (account, no page) keeps working as it is."""
    s = Setup()
    connect(s.manager, s.ws["id"])  # the 0018 grant: Instagram permissions only
    _seed_analysis(db_session, s.ws["id"])
    conn = _conn(s.viewer, s.ws["id"])
    assert (conn["status"], conn["username"], conn["pageName"]) == ("linked", "thedidivibe", None)
    with get_session_factory()() as db:
        assert routes.usable_token(db, s.ws["id"], meta)[1] == ACCOUNT_ID  # the analysis reads it as before
    assert db_session.query(CreatorAnalysis).count() == 1


def test_reconnect_same_account_keeps_analysis(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """R-9: adding the page by reconnecting with the same account keeps the analysis."""
    s = Setup()
    connect(s.manager, s.ws["id"])
    _seed_analysis(db_session, s.ws["id"])
    _both(meta)
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    assert db_session.query(CreatorAnalysis).count() == 1
    assert db_session.query(InstagramConnection).one().page_id == PAGE_ID


def test_switch_to_page_only_drops_analysis(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    connect(s.manager, s.ws["id"])
    _seed_analysis(db_session, s.ws["id"])
    _page_only(meta)
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    assert db_session.query(CreatorAnalysis).count() == 0  # the analysis belonged to the account


# --- AC-4, AC-5: refusals store nothing --------------------------------------------------------------


def _refused(s: Setup, db: Session, result: str) -> None:
    assert f"instagram={result}" in connect(s.manager, s.ws["id"]).text
    assert _rows(db) == 0
    assert _conn(s.manager, s.ws["id"])["status"] == "not_linked"


def test_rejects_many_accounts(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    meta.many_accounts = True
    _refused(Setup(), db_session, "many_accounts")


def test_rejects_many_pages(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    meta.many_pages = True
    _refused(Setup(), db_session, "many_accounts")


def test_rejects_none_selected(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    meta.permissions = BOTH
    meta.account_id = None
    meta.page_id = None
    _refused(Setup(), db_session, "none_selected")


def test_rejects_not_professional(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    meta.personal = True  # the page does not make a personal account acceptable
    _refused(Setup(), db_session, "not_professional")


def test_rejects_missing_permission(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    meta.page_id = PAGE_ID
    for granted in (
        frozenset({"pages_show_list"}),  # a page without pages_read_engagement
        frozenset({"instagram_basic", "pages_show_list", "pages_read_engagement"}),  # an account without insights
        frozenset({"public_profile"}),  # nothing usable
        frozenset({"pages_show_list", "instagram_content_publish"}),  # an extra one never stands in for a needed one
    ):
        meta.permissions = granted
        _refused(s, db_session, "missing_permission")


EXTRA = ("ads_management", "email", "instagram_content_publish", "instagram_manage_messages", "pages_manage_posts")


def test_extra_permission_accepted_not_used(
    api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram, caplog: pytest.LogCaptureFixture
):
    """AC-5 (Revision 2), R-5: publishing, messaging, comment, ad or other permissions beyond the read ones
    do not stop the connection; they are logged by name only and the panel never uses them."""
    s = Setup()
    meta.page_id = PAGE_ID
    meta.permissions = BOTH | set(EXTRA) | {"bad name\nx"}
    with caplog.at_level("INFO", logger="bdm.api.instagram"):
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    row = db_session.query(InstagramConnection).one()
    assert (row.ig_user_id, row.page_id) == (ACCOUNT_ID, PAGE_ID)
    assert f"instagram connect outcome=ok extra_permissions={','.join(EXTRA)},<1 other>" in caplog.text
    assert "bad name" not in caplog.text  # Meta's text that is not a permission name is never written
    assert LONG_TOKEN not in caplog.text
    # never used: the client only reads (GET) and has no publishing, comment, message or ad call
    src = pathlib.Path(instagram_client.__file__).read_text(encoding="utf-8")
    assert re.findall(r'_send\("(\w+)"', src) == ["GET"]
    assert {n for n in vars(InstagramClient) if not n.startswith("_")} == {
        "authorization_url", "exchange_code", "profile", "recent_posts", "reach", "audience", "page_followers"
    }


def test_read_permissions_only_logs_no_extra(
    api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram, caplog: pytest.LogCaptureFixture
):
    s = Setup()
    _both(meta)
    with caplog.at_level("INFO", logger="bdm.api.instagram"):
        assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    assert "instagram connect outcome=ok extra_permissions=-" in caplog.text


def test_denied_stores_nothing(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    assert "instagram=denied" in connect(s.manager, s.ws["id"], code="", error="access_denied").text
    assert _rows(db_session) == 0
    assert meta.exchanged == []


def test_meta_error_stores_nothing(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """R-12: Meta's temporary error is "busy", any other refusal "failed"; neither stores anything."""
    s = Setup()
    _both(meta)
    meta.exchange_error = "INSTAGRAM_BUSY"
    _refused(s, db_session, "busy")
    meta.exchange_error = "INSTAGRAM_REJECTED"
    _refused(s, db_session, "failed")
    meta.exchange_error = None
    meta.profile_error = "INSTAGRAM_BUSY"
    _refused(s, db_session, "busy")


def test_rejects_account_of_other_company(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """R-3a: an account or a page in another company is refused; that company is never named."""
    _both(meta)
    s = Setup()
    other = create_workspace(s.owner, "Başka Şirket", kind="local_business")
    assert "instagram=connected" in connect(s.owner, other["id"]).text
    page = connect(s.manager, s.ws["id"])
    assert "instagram=account_elsewhere" in page.text and "Başka Şirket" not in page.text
    assert other["id"] not in page.text
    meta.permissions = IG_PERMISSIONS  # the account alone
    assert "instagram=account_elsewhere" in connect(s.manager, s.ws["id"]).text
    _page_only(meta)  # the page alone
    assert "instagram=account_elsewhere" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    assert [r.workspace_id for r in db_session.query(InstagramConnection)] == [other["id"]]


def test_same_company_reconnect_allowed(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    s = Setup()
    connect(s.manager, s.ws["id"])
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text  # its own account and page
    assert _rows(db_session) == 1


def _insert_during_save(monkeypatch: pytest.MonkeyPatch, row: dict[str, Any]) -> None:
    """Another request commits `row` after this return has looked for clashes and before it saves."""
    real = routes.encrypt_token

    def racing(*args: Any) -> bytes:
        with get_session_factory()() as other:
            other.add(InstagramConnection(**row))
            other.commit()
        monkeypatch.setattr(routes, "encrypt_token", real)
        return real(*args)

    monkeypatch.setattr(routes, "encrypt_token", racing)


def _row(ws_id: str, account: str | None, page: str | None, fixed_now: Any) -> dict[str, Any]:
    return {
        "workspace_id": ws_id,
        "ig_user_id": account,
        "username": "baska" if account else None,
        "page_id": page,
        "page_name": "Başka sayfa" if page else None,
        "token_enc": b"\x00",
        "key_id": "k1",
        "status": "linked",
        "linked_by_email": "x@ornek.com",
        "linked_at": fixed_now,
    }


def test_concurrent_other_company_is_account_elsewhere(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram, monkeypatch):
    _both(meta)
    s = Setup()
    other = create_workspace(s.owner, "Başka Şirket")
    _insert_during_save(monkeypatch, _row(other["id"], None, PAGE_ID, fixed_now))
    assert "instagram=account_elsewhere" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    assert [r.workspace_id for r in db_session.query(InstagramConnection)] == [other["id"]]


def test_integrity_error_mapped_by_constraint(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram, monkeypatch):
    """Plan 0022 A-7: two returns of the same company at once → "failed" (the other one won); a clash
    on an account or page index → "account_elsewhere"."""
    s = Setup()
    _insert_during_save(monkeypatch, _row(s.ws["id"], "17841400000000555", None, fixed_now))
    assert "instagram=failed" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    assert db_session.query(InstagramConnection).one().ig_user_id == "17841400000000555"  # the winner kept
    other = create_workspace(s.owner, "Başka Şirket")
    db_session.query(InstagramConnection).delete()
    db_session.commit()
    _insert_during_save(monkeypatch, _row(other["id"], ACCOUNT_ID, None, fixed_now))
    assert "instagram=account_elsewhere" in connect(s.manager, s.ws["id"]).text


# --- AC-6, AC-7: counts and states ------------------------------------------------------------------


def test_counts_unreachable_keeps_status(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    s = Setup()
    connect(s.manager, s.ws["id"])
    meta.counts_error = ("INSTAGRAM_BUSY", None)
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["status"], conn["followers"], conn["countsUnavailable"]) == ("linked", {"instagram": None, "page": None}, True)
    meta.counts_error = None
    meta.page_followers_value = None  # Meta does not give the page's field (ADR 0014 madde 4)
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["followers"], conn["countsUnavailable"]) == ({"instagram": 18400, "page": None}, True)


def test_transient_error_keeps_state(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """Plan 0022 A-6: a temporary error or a refusal other than the token's leaves the state alone."""
    _both(meta)
    s = Setup()
    connect(s.manager, s.ws["id"])
    for failure in (("INSTAGRAM_BUSY", 2), ("INSTAGRAM_BUSY", None), ("INSTAGRAM_BROKEN", 200), ("INSTAGRAM_REJECTED", 100)):
        meta.counts_error = failure
        assert _conn(s.manager, s.ws["id"], counts=True)["status"] == "linked"
    db_session.expire_all()
    assert db_session.query(InstagramConnection).one().status == "linked"


def test_token_rejected_marks_broken(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    connect(s.manager, s.ws["id"])
    meta.counts_error = ("INSTAGRAM_BROKEN", 190)
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["status"], conn["followers"], conn["countsUnavailable"]) == ("broken", None, False)
    meta.counts_error = None
    assert _conn(s.manager, s.ws["id"], counts=True)["status"] == "broken"  # no read once broken
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text  # reconnecting heals it
    assert _conn(s.manager, s.ws["id"])["status"] == "linked"


def test_revoked_becomes_broken(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """AC-7: access taken back in Meta shows on first use, a page-only connection included."""
    _page_only(meta)
    s = Setup()
    connect(s.manager, s.ws["id"])
    meta.counts_error = ("INSTAGRAM_BROKEN", 190)
    assert _conn(s.manager, s.ws["id"], counts=True)["status"] == "broken"
    db_session.expire_all()
    assert db_session.query(InstagramConnection).one().status == "broken"


def test_expiring_soon(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    """R-6: the end is given so the screen can warn under 10 days; once it has passed the first read
    turns the connection broken without calling Meta."""
    _both(meta)
    meta.expires_in = 5 * 24 * 3600
    s = Setup()
    connect(s.manager, s.ws["id"])
    assert _conn(s.manager, s.ws["id"])["accessExpiresAt"] == (fixed_now + timedelta(days=5)).isoformat()
    used = list(meta.tokens_used)
    row = db_session.query(InstagramConnection).one()
    row.token_expires_at = fixed_now - timedelta(seconds=1)  # the end has passed (cookies stay valid)
    db_session.commit()
    conn = _conn(s.manager, s.ws["id"], counts=True)
    assert (conn["status"], conn["followers"]) == ("broken", None)
    assert meta.tokens_used == used


def test_reconnect_updates_same_row(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    s = Setup()
    connect(s.manager, s.ws["id"])
    meta.counts_error = ("INSTAGRAM_BROKEN", 190)
    _conn(s.manager, s.ws["id"], counts=True)
    meta.counts_error = None
    _both(meta)
    set_clock(fixed_now + timedelta(minutes=5))
    assert "instagram=connected" in connect(s.manager, s.ws["id"]).text
    db_session.expire_all()
    row = db_session.query(InstagramConnection).one()
    assert (row.workspace_id, row.status, row.page_id, row.linked_at) == (s.ws["id"], "linked", PAGE_ID, fixed_now + timedelta(minutes=5))


# --- AC-8: removing ----------------------------------------------------------------------------------


def test_remove_deletes_token_and_analysis(api_client: TestClient, db_session: Session, fixed_now, meta: FakeInstagram):
    _both(meta)
    s = Setup()
    connect(s.manager, s.ws["id"])
    _seed_analysis(db_session, s.ws["id"])
    assert s.editor.delete(ig_url(s.ws["id"])).status_code == 403  # only the manager
    r = s.manager.delete(ig_url(s.ws["id"]))
    assert r.status_code == 200 and r.json()["connection"]["status"] == "not_linked"
    db_session.expire_all()
    assert db_session.query(InstagramConnection).count() == 0
    assert db_session.query(CreatorAnalysis).count() == 0
    # the page is free again for this or another company
    other = create_workspace(s.owner, "Badem Kahvaltı", kind="local_business")
    assert "instagram=connected" in connect(s.owner, other["id"]).text
