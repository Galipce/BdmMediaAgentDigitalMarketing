"""Spec 0023 (plan 0023 step 3, M-8, N-7): which channel can be chosen, for every role in both company
kinds, with a fixed reason; never a token, an e-mail or who linked (AC-9, AC-11)."""

import pytest

from app.db import get_session_factory
from app.models import InstagramConnection
from tests.content_flow import Company, fake_meta_publish
from tests.instagram_flow import LONG_TOKEN, PAGE_ID, PAGE_PERMISSIONS, connect, fake_instagram

BOTH = frozenset({"instagram_basic", "instagram_manage_insights", "business_management"}) | PAGE_PERMISSIONS


def _linked(c: Company, ig) -> None:
    ig.permissions, ig.page_id = BOTH, PAGE_ID
    assert "instagram=connected" in connect(c.manager, c.id).text


def _channels(client, c: Company) -> dict:
    resp = client.get(c.url("content-channels"))
    assert resp.status_code == 200, resp.text
    return resp.json()["channels"]


@pytest.mark.parametrize("kind", ["local_business", "creator"])
def test_every_role_sees_availability(api_client, kind):
    c = Company(kind=kind)
    with fake_instagram() as ig, fake_meta_publish() as meta:
        for client in (c.manager, c.editor, c.viewer):
            assert _channels(client, c)["ig"] == {"available": False, "reason": "not_linked", "label": None}
        _linked(c, ig)
        for client in (c.owner, c.manager, c.editor, c.viewer):
            ch = _channels(client, c)
            assert ch["ig"] == {"available": True, "reason": None, "label": "@thedidivibe"}
            assert ch["fb"]["available"] is True and ch["fb"]["label"]
            body = client.get(c.url("content-channels")).text
            assert LONG_TOKEN not in body and "@ornek.com" not in body and "linkedBy" not in body
        assert len(meta.permission_reads) == 1  # one live read a minute per connection (N-7)


def test_missing_publish_permission(api_client):
    c = Company()
    with fake_instagram() as ig, fake_meta_publish() as meta:
        _linked(c, ig)
        meta.granted = frozenset({"instagram_basic", "instagram_content_publish", "pages_show_list"})
        ch = _channels(c.editor, c)
        assert ch["ig"]["available"] is True
        assert ch["fb"] == {"available": False, "reason": "no_publish_permission_fb", "label": ch["fb"]["label"]}


def test_channels_transient_error_not_broken(api_client):
    """N-7: Meta not answering is `permissions_unreadable`, does not block, and never marks broken."""
    c = Company()
    with fake_instagram() as ig, fake_meta_publish() as meta:
        _linked(c, ig)
        meta.permissions_error = "META_BUSY"
        ch = _channels(c.editor, c)
        assert ch["ig"] == {"available": True, "reason": "permissions_unreadable", "label": "@thedidivibe"}
        with get_session_factory()() as db:
            assert db.query(InstagramConnection).one().status == "linked"


def test_broken_connection(api_client):
    c = Company()
    with fake_instagram() as ig, fake_meta_publish():
        _linked(c, ig)
        with get_session_factory()() as db:
            db.query(InstagramConnection).one().status = "broken"
            db.commit()
        ch = _channels(c.viewer, c)
        assert ch["ig"]["reason"] == "broken" and ch["fb"]["reason"] == "broken"
        assert not ch["ig"]["available"] and not ch["fb"]["available"]


def test_other_company_sees_nothing(api_client):
    c = Company()
    other = Company("Başka Şirket", owner=c.owner)
    with fake_meta_publish():
        resp = other.manager.get(c.url("content-channels"))
        assert resp.status_code == 404 and resp.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
