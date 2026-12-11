"""Spec 0016 AC-3, AC-9 (ADR 0006): only headers are asked for and only a count, an address and a
time are kept; the reply address never reaches a log, an error or the AI; one company's connection
and replies never serve another; sensitive areas: external-accounts, contact-data."""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.gmail_client import REPLY_HEADERS, GmailFailure, HttpGmailClient
from app.models import OutreachDraft
from tests.gmail_flow import ACCESS_TOKEN, connect, fake_gmail, gmail_url
from tests.outreach_flow import EMAIL, fake_ai
from tests.replies_flow import STRANGER, T0, brand_row, check, draft_of, message, sent_draft

NAME = "Gizli Kişi Adı"
SUBJECT = "Re: Gizli konu satırı"


def test_only_metadata_requested(fixed_now):
    """The real client asks `threads.get` for metadata and exactly REPLY_HEADERS, and keeps only those
    even when Google sends more; an id that is not Gmail's hex never reaches the URL."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "id": "18c1",
                "messages": [
                    {
                        "id": "m1",
                        "labelIds": ["INBOX"],
                        "internalDate": str(T0),
                        "snippet": "gövdeden bir parça",
                        "payload": {
                            "headers": [
                                {"name": "From", "value": f"{NAME} <{EMAIL}>"},
                                {"name": "Subject", "value": SUBJECT},
                                {"name": "To", "value": "ornek@gmail.com"},
                                {"name": "auto-submitted", "value": "auto-replied"},
                            ],
                            "body": {"data": "Z2l6bGkgbWV0aW4="},
                        },
                    }
                ],
            },
        )

    client = HttpGmailClient(transport=httpx.MockTransport(handler))
    out = client.thread_headers(ACCESS_TOKEN, "18c1")
    req = seen[0]
    assert req.method == "GET"
    assert req.url.path == "/gmail/v1/users/me/threads/18c1"
    assert req.url.params.get_list("format") == ["metadata"]
    assert req.url.params.get_list("metadataHeaders") == list(REPLY_HEADERS)
    assert req.url.params.get_list("fields") == ["messages(labelIds,internalDate,payload/headers)"]  # M-2
    assert set(REPLY_HEADERS) == {"From", "Auto-Submitted", "X-Autoreply", "Precedence", "Content-Type"}
    assert len(out) == 1
    assert out[0].headers == {"From": f"{NAME} <{EMAIL}>", "Auto-Submitted": "auto-replied"}
    for bad in ("../messages/x", "18c1?format=full", "", "z" * 10):
        with pytest.raises(GmailFailure) as err:
            client.thread_headers(ACCESS_TOKEN, bad)
        assert err.value.code == "GMAIL_THREAD_GONE"
    assert len(seen) == 1


def test_only_count_address_time_stored(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(f"{NAME} <{STRANGER}>", T0 + 1_000, Subject=SUBJECT))
        assert check(s.editor, s).status_code == 200
        row = db_session.get(OutreachDraft, d["id"])
        db_session.refresh(row)
        raw = repr({c.name: getattr(row, c.key) for c in OutreachDraft.__table__.columns})
        assert STRANGER in raw
        # as typed: neither the name, a part of it, nor the subject is kept
        for secret in (NAME, "Gizli", SUBJECT, "konu satırı"):
            assert secret not in raw, secret
        # VERIFY round 1 F-4: also without case — a lower-cased name or subject is still caught ("gizli"
        # alone is left out here: it is in the brand contact address gizli.kisi@…; review round 3)
        stored = raw.lower()
        for secret in (NAME, "kişi adı", SUBJECT, "konu satırı"):
            assert secret.lower() not in stored, secret
        out = json.dumps(draft_of(s.editor, s, d["id"]), ensure_ascii=False)
        assert NAME not in out and SUBJECT not in out


def test_reply_address_never_logged(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    with fake_ai(), fake_gmail() as g:
        s, _d, thread = sent_draft(g)
        g.threads[thread].append(message(f"{NAME} <{STRANGER}>", T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        g.thread_errors[thread] = "GMAIL_NETWORK"
        from app.clock import advance_clock

        advance_clock(61)
        failed = check(s.editor, s)
        assert failed.status_code == 502
    for secret in (STRANGER, "baska.kisi", NAME, thread):
        assert secret not in caplog.text, secret
        assert secret not in failed.text, secret
    assert "reply check outcome=ok threads=1 read=1" in caplog.text
    assert "reply check outcome=GMAIL_NETWORK" in caplog.text


def test_ai_request_has_no_reply(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s, _d, thread = sent_draft(g)
        g.threads[thread].append(message(f"{NAME} <{STRANGER}>", T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        ai.payloads.clear()
        assert s.generate().status_code == 201
        assert len(ai.payloads) == 1
        flat = repr(ai.payloads[0])
        for value in (STRANGER, "baska.kisi", NAME, thread):
            assert value not in flat, value


def test_other_workspace_never_used(api_client: TestClient, db_session: Session, fixed_now):
    """A second company of the same owner, connected to another account with its own reply: each check
    reads only its own company's threads, and neither company's answers carry the other's reply."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        from tests.org_flow import create_workspace

        other = create_workspace(s.owner, "İkinci Şirket", description="Başka işler.")
        g.address = "ikinci@gmail.com"
        assert "gmail=connected" in connect(s.owner, other["id"]).text
        brand = s.owner.post(
            f"/api/workspaces/{other['id']}/brands", json={"name": "Kuzey Kahve", "email": "is@kuzey-ornek.com"}
        ).json()["brand"]
        base = f"/api/workspaces/{other['id']}/brands/{brand['id']}/drafts"
        made = s.owner.post(base, json={"channel": "email"}).json()["draft"]
        assert s.owner.post(f"{base}/{made['id']}/approve", json={"expectedVersion": made["version"]}).status_code == 200
        sent = s.owner.post(f"{base}/{made['id']}/send", json={"to": ["is@kuzey-ornek.com"], "cc": []})
        assert sent.status_code == 200, sent.text
        other_thread = g.sent_threads[-1]
        g.threads[other_thread] = [message(STRANGER, T0 + 5_000)]
        assert s.owner.post(f"{gmail_url(other['id'])}/replies/check").status_code == 200
        assert g.thread_calls == [other_thread]
        g.thread_calls.clear()
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == [thread]
        mine = json.dumps(s.editor.get(f"/api/workspaces/{s.ws['id']}/brands").json()) + json.dumps(
            draft_of(s.editor, s, d["id"])
        )
        assert STRANGER not in mine and other_thread not in mine
        theirs = s.owner.get(f"{base}/{made['id']}").json()["draft"]["reply"]
        assert theirs["lastFrom"] == STRANGER
        assert brand_row(s.editor, s)["lastReplyAt"] is not None


def test_brand_delete_removes_replies(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, _d, thread = sent_draft(g)
        g.threads[thread].append(message(STRANGER, T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        brand_url = s.base.rsplit("/drafts", 1)[0]
        assert s.manager.delete(brand_url).status_code == 204
        db_session.expire_all()
        assert db_session.query(OutreachDraft).filter(OutreachDraft.reply_last_from == STRANGER).count() == 0
        assert db_session.query(OutreachDraft).count() == 0


def test_same_address_two_companies_isolated(api_client: TestClient, db_session: Session, fixed_now):
    """VERIFY round 1 F-2b: two companies connected to the SAME Gmail address — each check reads only
    its own company's threads (the company filter, not the address, keeps them apart)."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        from tests.org_flow import create_workspace

        other = create_workspace(s.owner, "İkinci Şirket", description="Başka işler.")
        assert "gmail=connected" in connect(s.owner, other["id"]).text  # same fake address
        brand = s.owner.post(
            f"/api/workspaces/{other['id']}/brands", json={"name": "Kuzey Kahve", "email": "is@kuzey-ornek.com"}
        ).json()["brand"]
        base = f"/api/workspaces/{other['id']}/brands/{brand['id']}/drafts"
        made = s.owner.post(base, json={"channel": "email"}).json()["draft"]
        assert s.owner.post(f"{base}/{made['id']}/approve", json={"expectedVersion": made["version"]}).status_code == 200
        assert s.owner.post(f"{base}/{made['id']}/send", json={"to": ["is@kuzey-ornek.com"], "cc": []}).status_code == 200
        other_thread = g.sent_threads[-1]
        g.threads[other_thread] = [message(STRANGER, T0 + 5_000)]
        g.thread_calls.clear()
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == [thread]
        assert draft_of(s.editor, s, d["id"])["reply"]["count"] == 0
        g.thread_calls.clear()
        assert s.owner.post(f"{gmail_url(other['id'])}/replies/check").status_code == 200
        assert g.thread_calls == [other_thread]
