"""Spec 0014 AC-3, AC-4, AC-5, AC-7, AC-7a: sending an approved e-mail draft from the company's
Gmail; sensitive areas: external-accounts, contact-data."""

import json
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.gmail_client import GmailFailure, HttpGmailClient
from app.mail_rules import MESSAGES, build_message
from app.models import GmailConnection, OutreachDraft
from tests.gmail_flow import ADDRESS, approved_email, connect, fake_gmail, gmail_url, parsed, send, text_of
from tests.org_flow import code
from tests.outreach_flow import EMAIL, EMAIL_TEXT, Setup, fake_ai


def linked() -> tuple[Setup, dict]:
    s = Setup()
    connect(s.manager, s.ws["id"])
    return s, approved_email(s)


def test_send_exact_text_to_brand_email(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        resp = send(s.manager, s, d["id"])
        assert resp.status_code == 200, resp.text
        assert len(g.sent) == 1
        msg = parsed(g.sent[0])
        assert msg["To"] == EMAIL
        assert msg["From"].addresses[0].display_name == "thedidivibe"
        assert msg["From"].addresses[0].addr_spec == ADDRESS
        assert msg["Subject"] == EMAIL_TEXT["subject"]
        assert text_of(msg) == EMAIL_TEXT["body"]
        for header in ("Cc", "Bcc", "Reply-To"):
            assert msg[header] is None
        assert not msg.is_multipart()
        assert msg.get_content_type() == "text/plain"
        assert msg.get_content_charset() == "utf-8"
        assert msg["Message-ID"].endswith("@bdm-panel>")


def test_mime_plain_utf8_turkish_sender_name(api_client: TestClient, db_session: Session, fixed_now):
    subject = "Çağrı: İş birliği önerisi — şimdi ğüşıöç"
    body = "Merhaba,\n\nİstanbul'dan selamlar: ĞÜŞİÖÇ ğüşıöç.\n\nBadem Kahvaltı ekibi"
    raw = build_message("Badem Kahvaltı", "badem@gmail.com", ["is@marka.com"], [], subject, body, "<a@bdm-panel>")
    head = raw.split(b"\r\n\r\n")[0]
    head.decode("ascii")  # every header is 7-bit (RFC 2047)
    msg = parsed(raw)
    assert msg["Subject"] == subject
    assert msg["From"].addresses[0].display_name == "Badem Kahvaltı"
    assert text_of(msg) == body
    with pytest.raises(ValueError):
        build_message("thedidivibe", "a@gmail.com", ["b@c.com"], [], "Konu\r\nBcc: x@y.com", "m", "<a@bdm-panel>")
    # through the route, Turkish text arrives unchanged
    with fake_ai() as ai, fake_gmail() as g:
        ai.result = {"subject": subject, "body": body}
        s, d = linked()
        assert send(s.owner, s, d["id"]).status_code == 200
        msg = parsed(g.sent[0])
        assert (msg["Subject"], text_of(msg)) == (subject, body)


def test_sent_records_sender_time_recipient(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail():
        s, d = linked()
        out = send(s.manager, s, d["id"]).json()["draft"]
        assert (out["sendState"], out["sentBy"], out["sentTo"], out["sentManually"]) == ("sent", "ayse@ornek.com", [EMAIL], False)  # spec 0015 C-6: a list
        assert out["sentAt"] == fixed_now.isoformat()
        assert out["status"] == "approved" and out["subject"] == d["subject"]
        row = next(r for r in s.viewer.get(s.base).json()["drafts"] if r["id"] == d["id"])
        assert (row["sendState"], row["sentBy"], row["sentTo"]) == ("sent", "ayse@ornek.com", [EMAIL])


def test_rejects_unapproved_dm_no_email_not_linked_editor_viewer(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s = Setup()
        d = approved_email(s)
        assert code(send(s.manager, s, d["id"])) == "GMAIL_NOT_LINKED"
        connect(s.manager, s.ws["id"])
        raw = s.draft()
        assert code(send(s.manager, s, raw["id"])) == "DRAFT_NOT_APPROVED"
        ai.result = {"subject": "", "body": "Merhaba Lavanta ekibi!"}
        dm = approved_email(s, channel="dm")
        assert code(send(s.manager, s, dm["id"])) == "DRAFT_NOT_EMAIL"
        for c in (s.editor, s.viewer):
            resp = send(c, s, d["id"])
            assert resp.status_code == 403 and code(resp) == "ROLE_FORBIDDEN"
        for extra in ({"to": "baska@ornek.com"}, {"cc": "x@y.com"}, {"bcc": "x@y.com"}, {"force": "evet"}, {"force": None}):
            resp = send(s.manager, s, d["id"], **extra)
            assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", extra
        # spec 0015 supersedes 0014/AC-5 "no e-mail": a brand without a contact (CB-5)
        nb = s.owner.post(f"/api/workspaces/{s.ws['id']}/brands", json={"name": "Postasız Marka"}).json()["brand"]
        base = f"/api/workspaces/{s.ws['id']}/brands/{nb['id']}/drafts"
        ai.result = dict(EMAIL_TEXT)
        nd = s.editor.post(base, json={"channel": "email"}).json()["draft"]
        s.manager.post(f"{base}/{nd['id']}/approve", json={"expectedVersion": 1})
        assert code(s.manager.post(f"{base}/{nd['id']}/send", json={"to": [EMAIL], "cc": []})) == "BRAND_NO_CONTACTS"
        assert g.sent == [] and g.refreshed == []
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] is None


def test_invalid_grant_marks_broken(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        g.token_error = "GMAIL_BROKEN"
        resp = send(s.manager, s, d["id"])
        assert resp.status_code == 409 and code(resp) == "GMAIL_BROKEN"
        assert resp.json()["error"]["message"] == "Gmail bağlantısı koptu; Yönetici yeniden bağlamalı."
        assert s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]["status"] == "broken"
        after = s.manager.get(f"{s.base}/{d['id']}").json()["draft"]
        assert (after["status"], after["sendState"]) == ("approved", None)
        calls = len(g.refreshed)
        assert code(send(s.manager, s, d["id"])) == "GMAIL_BROKEN"
        assert len(g.refreshed) == calls  # a broken link is not even tried


def test_reconnect_then_send(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        g.token_error = "GMAIL_BROKEN"
        send(s.manager, s, d["id"])
        g.token_error = None
        assert "gmail=connected" in connect(s.owner, s.ws["id"]).text
        assert send(s.manager, s, d["id"]).json()["draft"]["sendState"] == "sent"
        assert len(g.sent) == 1


@pytest.mark.parametrize(("failure", "status"), [("GMAIL_REJECTED", 502), ("GMAIL_NETWORK", 503), ("GMAIL_LIMIT", 429)])
def test_known_failures_keep_approved(api_client: TestClient, db_session: Session, fixed_now, failure: str, status: int):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        g.send_error = failure
        resp = send(s.manager, s, d["id"])
        assert resp.status_code == status and code(resp) == failure
        after = s.manager.get(f"{s.base}/{d['id']}").json()["draft"]
        assert (after["status"], after["sendState"], after["sentBy"]) == ("approved", None, None)
        g.send_error = None  # "Tekrar dene"
        assert send(s.manager, s, d["id"]).status_code == 200
        assert len(g.sent) == 1


def test_error_body_has_no_google_detail(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        for failure in ("GMAIL_REJECTED", "GMAIL_NETWORK", "GMAIL_LIMIT", "GMAIL_SEND_UNKNOWN"):
            g.send_error = failure
            body = send(s.manager, s, d["id"]).json()  # the last one leaves the draft unknown
            assert body["error"]["code"] == failure
            assert body["error"]["message"] == MESSAGES[failure]
            assert set(body) == {"error"}
            assert set(body["error"]) == {"code", "message", "details"}
            assert body["error"]["details"] == []


def test_timeout_unknown(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        g.send_error = "GMAIL_SEND_UNKNOWN"
        resp = send(s.manager, s, d["id"])
        assert resp.status_code == 504 and code(resp) == "GMAIL_SEND_UNKNOWN"
        assert "Gönderilenler" in resp.json()["error"]["message"]
        after = s.viewer.get(f"{s.base}/{d['id']}").json()["draft"]
        assert (after["status"], after["sendState"], after["sentBy"]) == ("approved", "unknown", None)
        g.send_error = None
        assert code(send(s.manager, s, d["id"])) == "DRAFT_SEND_UNKNOWN"  # no plain send from unknown
        assert g.sent == []


def test_mark_sent_manual_no_email(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        url = f"{s.base}/{d['id']}/mark-sent"
        assert code(s.manager.post(url)) == "DRAFT_NOT_UNKNOWN"
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, d["id"])
        for c in (s.editor, s.viewer):
            assert code(c.post(url)) == "ROLE_FORBIDDEN"
        out = s.owner.post(url).json()["draft"]
        assert (out["sendState"], out["sentManually"], out["sentBy"], out["sentTo"]) == ("sent", True, "sahip@ornek.com", [EMAIL])
        assert out["sentAt"] == fixed_now.isoformat()
        assert g.sent == []  # marking never sends
        g.send_error = None
        assert code(send(s.manager, s, d["id"], force=True)) == "DRAFT_ALREADY_SENT"
        assert code(send(s.manager, s, d["id"])) == "DRAFT_ALREADY_SENT"
        assert code(s.manager.post(url)) == "DRAFT_NOT_UNKNOWN"


def test_force_send_only_from_unknown_manager(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        assert code(send(s.manager, s, d["id"], force=True)) == "DRAFT_NOT_UNKNOWN"
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, d["id"])
        assert code(send(s.editor, s, d["id"], force=True)) == "ROLE_FORBIDDEN"
        g.send_error = "GMAIL_NETWORK"  # a certain failure of the forced send: still unknown
        assert code(send(s.manager, s, d["id"], force=True)) == "GMAIL_NETWORK"
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "unknown"
        g.send_error = None
        out = send(s.manager, s, d["id"], force=True).json()["draft"]
        assert (out["sendState"], out["sentManually"]) == ("sent", False)
        assert len(g.sent) == 1


def test_stale_sending_reads_unknown(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail():
        s, d = linked()
        row = db_session.get(OutreachDraft, d["id"])
        row.send_state, row.send_started_at = "sending", fixed_now - timedelta(seconds=10)
        db_session.commit()
        assert code(send(s.manager, s, d["id"])) == "DRAFT_SEND_IN_PROGRESS"
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "sending"
        row.send_started_at = fixed_now - timedelta(seconds=61)
        db_session.commit()  # a live request may still be within its phases (review round 1 L-1)
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "sending"
        row.send_started_at = fixed_now - timedelta(seconds=121)
        db_session.commit()
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "unknown"
        assert code(send(s.manager, s, d["id"])) == "DRAFT_SEND_UNKNOWN"
        assert s.manager.post(f"{s.base}/{d['id']}/mark-sent").json()["draft"]["sendState"] == "sent"


def test_send_after_removal_not_linked_and_records_kept(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail():
        s, d = linked()
        send(s.manager, s, d["id"])
        other = approved_email(s)
        assert s.manager.delete(gmail_url(s.ws["id"])).status_code == 200
        assert code(send(s.manager, s, other["id"])) == "GMAIL_NOT_LINKED"
        kept = s.manager.get(f"{s.base}/{d['id']}").json()["draft"]  # AC-2: earlier sends stay recorded
        assert (kept["sendState"], kept["sentBy"], kept["sentTo"]) == ("sent", "ayse@ornek.com", [EMAIL])
        assert db_session.query(GmailConnection).count() == 0


# --- the real client's mapping of Google's answers (httpx mock transport; no network) ---------


def _client(handler) -> HttpGmailClient:
    return HttpGmailClient(transport=httpx.MockTransport(handler))


def _id_token(claims: dict) -> str:
    import base64

    part = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"e30.{part}.sig"


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(401, json={}), "GMAIL_BROKEN"),
        (httpx.Response(429, json={}), "GMAIL_LIMIT"),
        (httpx.Response(403, json={"error": {"errors": [{"reason": "rateLimitExceeded"}]}}), "GMAIL_LIMIT"),
        (httpx.Response(403, json={"error": {"errors": [{"reason": "forbidden"}]}}), "GMAIL_REJECTED"),
        (httpx.Response(400, json={"error": {"message": "GOOGLE-ICERIK"}}), "GMAIL_REJECTED"),
        (httpx.Response(500, text="x"), "GMAIL_SEND_UNKNOWN"),
        (httpx.ReadTimeout("t"), "GMAIL_SEND_UNKNOWN"),
        (httpx.ConnectError("c"), "GMAIL_NETWORK"),
        (httpx.ConnectTimeout("c"), "GMAIL_NETWORK"),
    ],
)
def test_http_client_maps_send_answers(answer, expected: str):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer at"
        assert set(json.loads(request.content)) == {"raw"}
        if isinstance(answer, Exception):
            raise answer
        return answer

    with pytest.raises(GmailFailure) as caught:
        _client(handler).send("at", b"raw")
    assert caught.value.code == expected
    assert "GOOGLE-ICERIK" not in str(caught.value)
    _client(lambda r: httpx.Response(200, json={"id": "m1"})).send("at", b"raw")


def test_http_client_tokens_and_revoke(monkeypatch: pytest.MonkeyPatch):
    from tests.gmail_flow import configure

    configure()
    cid = "test-client.apps.googleusercontent.com"
    good = {"aud": cid, "email": "Ornek@gmail.com", "email_verified": True}
    scope = "openid email https://www.googleapis.com/auth/gmail.send"

    def token_answer(body: dict):
        return _client(lambda r: httpx.Response(200, json=body))

    grant = token_answer({"refresh_token": "rt", "scope": scope, "id_token": _id_token(good)}).exchange_code("c", "v")
    assert (grant.refresh_token, grant.address) == ("rt", "ornek@gmail.com")
    for bad in (
        {"refresh_token": "rt", "scope": "openid email", "id_token": _id_token(good)},  # send unticked
        {"refresh_token": "rt", "scope": scope, "id_token": _id_token({**good, "aud": "baska"})},
        {"refresh_token": "rt", "scope": scope, "id_token": _id_token({**good, "email_verified": False})},
        {"scope": scope, "id_token": _id_token(good)},
    ):
        with pytest.raises(GmailFailure) as caught:
            token_answer(bad).exchange_code("c", "v")
        assert caught.value.code == "GMAIL_REJECTED"
    with pytest.raises(GmailFailure) as caught:
        _client(lambda r: httpx.Response(400, json={"error": "invalid_grant"})).access_token("rt")
    assert caught.value.code == "GMAIL_BROKEN"
    assert token_answer({"access_token": "at"}).access_token("rt") == "at"
    seen: list[httpx.Request] = []

    def revoke(r: httpx.Request) -> httpx.Response:
        seen.append(r)
        return httpx.Response(200)

    assert _client(revoke).revoke("rt-GIZLI") is True
    assert "rt-GIZLI" not in str(seen[0].url) and b"token=rt-GIZLI" in seen[0].content
    assert _client(lambda r: httpx.Response(400)).revoke("rt") is False
    url = HttpGmailClient().authorization_url("st", "ch")
    # spec 0017 supersedes 0016/AC-6: gmail.readonly is asked (ADR 0007); never a scope that changes mail
    assert "gmail.readonly" in url and "gmail.modify" not in url and "mail.google.com" not in url and "access_type=offline" in url


def test_mark_sent_records_the_attempted_recipient(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 L-2: the record keeps the address the unknown attempt went to. Spec 0015 G-4:
    the brand's address changes through its contacts now (0014/AC-4 superseded)."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, d["id"])
        brand_url = f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}"
        assert s.editor.post(f"{brand_url}/contacts", json={"email": "yeni@lavanta-ornek.com"}).status_code == 201
        old = next(c for c in s.editor.get(brand_url).json()["contacts"] if c["email"] == EMAIL)
        assert s.editor.delete(f"{brand_url}/contacts/{old['id']}").status_code == 200
        out = s.manager.post(f"{s.base}/{d['id']}/mark-sent").json()["draft"]
        assert (out["sentTo"], out["sentCc"]) == ([EMAIL], [])
        # a certain failure puts the earlier record back: nothing went to a new address
        g.send_error = "GMAIL_NETWORK"
        other = approved_email(s)
        send(s.manager, s, other["id"])
        db_session.expire_all()
        row = db_session.get(OutreachDraft, other["id"])
        assert (row.recipients_to, row.recipients_cc) == ([], [])


def test_record_failure_leaves_unknown_not_sending(api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch):
    """Review round 1 L-6: when the outcome cannot be written, the draft says unknown, not sending."""
    import app.routes_outreach as routes

    real = routes._finish_send
    calls = {"n": 0}

    def flaky(db, draft_id, apply):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db gone")
        return real(db, draft_id, apply)

    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        monkeypatch.setattr(routes, "_finish_send", flaky)
        resp = send(s.manager, s, d["id"])
        assert resp.status_code == 500 and code(resp) == "INTERNAL_ERROR"
        assert "Gönderilenler" in resp.json()["error"]["message"]
        monkeypatch.setattr(routes, "_finish_send", real)
        assert s.manager.get(f"{s.base}/{d['id']}").json()["draft"]["sendState"] == "unknown"
        assert len(g.sent) == 1
