"""Spec 0017 AC-8, AC-9 (ADR 0007): the model gets the cleaned, masked reply and our sent e-mail only
— never the replier's name or address, the contacts or the note; the reply's text is never stored,
logged or put in an error, and Gmail is read only during the request."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.gmail_flow import fake_gmail
from tests.outreach_flow import EMAIL, NOTE, fake_ai
from tests.test_reply_draft import brand_reply, our_message, prepare_reply, replied

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "outreach-reply-draft-request.json"
SECRET = "GIZLI-CEVAP-8842"


def test_ai_gets_clean_masked_text_only(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s, d, _ = replied(g)
        resp = prepare_reply(s.editor, s, d["id"], instruction="Tarihleri teyit et.")
        assert resp.status_code == 201, resp.text
        payload = ai.payloads[-1]
        # exactly the shared contract body that ai-engine's own test accepts (0013 review L-4)
        assert payload == json.loads(CONTRACT.read_text(encoding="utf-8"))
        sent = json.dumps(payload, ensure_ascii=False)
        for never in ("Ayşe", "Yılmaz", EMAIL, "pr@lavanta-ornek.com", "0532", "123 45 67", NOTE, "PR Müdürü",
                      "wrote:", "ornek@gmail.com", "mert@ornek.com", "ayse@ornek.com"):
            assert never not in sent, never
        assert set(payload) == {"channel", "language", "brand", "company", "instruction", "reply"}
        assert set(payload["reply"]) == {"incoming", "sent_subject", "sent_body"}


def test_masking_holds_when_cleaning_misses(api_client: TestClient, db_session: Session, fixed_now):
    """G-3: no quote header, no signature marker — the name and address are masked all the same; an
    HTML-only reply arrives as text."""
    with fake_ai() as ai, fake_gmail() as g:
        raw = "Selam,\nAYŞE burada; işim bitince dönerim.\nAyse.Yilmaz@Lavanta-Ornek.com | +90 (532) 123 45 67\nAyşe Yılmaz"
        s, d, _ = replied(g, messages=[our_message(), brand_reply(text=raw)])
        assert prepare_reply(s.editor, s, d["id"]).status_code == 201
        incoming = ai.payloads[-1]["reply"]["incoming"]
        assert incoming == "Selam,\n[AD] burada; işim bitince dönerim.\n[E-POSTA] | [TELEFON]\n[AD]"


def _everything_stored(db: Session) -> str:
    """Every row of every table, as text: the reply must be in none of them (AC-9)."""
    tables = [r[0] for r in db.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))]
    out = []
    for t in tables:
        out += [r[0] for r in db.execute(text(f'SELECT row_to_json(x)::text FROM "{t}" x'))]
    return "\n".join(out)


@pytest.mark.parametrize("ending", ["ok", "ai_failure", "unexpected", "empty"])
def test_reply_text_never_stored_or_logged(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture, ending
):
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai, fake_gmail() as g:
        body = f"Merhaba,\nTeklifiniz için teşekkürler. {SECRET} kodlu ürünü öneriyoruz."
        if ending == "empty":
            body = f"> {SECRET}\n-- \n{SECRET}"
        s, d, _ = replied(g, messages=[our_message(), brand_reply(text=body, sender=f"Ayşe GIZLIAD <{EMAIL}>")])
        if ending == "ai_failure":
            ai.error = "AI_TIMEOUT"
        if ending == "unexpected":
            # an unexpected failure whose message carries the text (as a driver error might)
            def boom(payload):
                raise RuntimeError(json.dumps(payload, ensure_ascii=False))

            ai.draft = boom  # type: ignore[method-assign]
        resp = prepare_reply(s.editor, s, d["id"])
        expected = {"ok": 201, "ai_failure": 504, "unexpected": 500, "empty": 409}[ending]
        assert resp.status_code == expected, resp.text
        assert SECRET not in resp.text and "GIZLIAD" not in resp.text
        assert SECRET not in caplog.text and "GIZLIAD" not in caplog.text
        assert "Teklifiniz" not in caplog.text
        db_session.expire_all()
        stored = _everything_stored(db_session)
        assert SECRET not in stored and "GIZLIAD" not in stored
        if ending == "ok":
            # what is kept: the answered reply's Message-ID and time, never its text or sender name
            row = db_session.execute(
                text("SELECT reply_to_message_id, reply_to_at FROM outreach_drafts WHERE reply_of_draft_id IS NOT NULL")
            ).one()
            assert row[0] == "<CAF-reply-0017@mail.lavanta-ornek.com>" and row[1] is not None


def test_unexpected_read_failure_keeps_text_out_verify_r1_f1(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    """VERIFY round 1 F-1 (AC-9): the Gmail read fails with an unexpected error whose message carries
    the reply's text (as a parser or driver error might) — the text is in no answer, log or row; the
    member gets the fixed REPLY_READ_FAILED, no slot is taken and the model is never asked."""
    caplog.set_level(logging.DEBUG)
    with fake_ai() as ai, fake_gmail() as g:
        s, d, _thread = replied(g)
        start_used, asked = s.owner.get(s.base).json()["quota"]["used"], len(ai.payloads)

        def boom(access_token: str, thread_id: str, timeout: float | None = None):
            raise RuntimeError(f"could not parse part: Merhaba, {SECRET} kodlu ürün — Ayşe GIZLIAD <{EMAIL}>")

        g.thread_full = boom  # type: ignore[method-assign]
        resp = prepare_reply(s.editor, s, d["id"])
        assert resp.status_code == 502, resp.text
        assert resp.json()["error"]["code"] == "REPLY_READ_FAILED"
        for never in (SECRET, "GIZLIAD", "could not parse"):
            assert never not in resp.text, never
            assert never not in caplog.text, never
        assert "RuntimeError" in caplog.text  # logged by type only
        db_session.expire_all()
        stored = _everything_stored(db_session)
        assert SECRET not in stored and "GIZLIAD" not in stored
        assert s.owner.get(s.base).json()["quota"]["used"] == start_used and len(ai.payloads) == asked


def test_gmail_read_only_during_the_request(api_client: TestClient, db_session: Session, fixed_now):
    """R-8: the text is read when a member asks, each time again; viewing drafts never reads it."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = replied(g)
        for client in (s.viewer, s.editor, s.manager):
            assert client.get(s.base).status_code == 200
            assert client.get(f"{s.base}/{d['id']}").status_code == 200
        assert g.full_calls == []
        assert prepare_reply(s.editor, s, d["id"]).status_code == 201
        assert prepare_reply(s.editor, s, d["id"]).status_code == 201
        assert g.full_calls == [thread, thread]


def test_real_client_full_read_and_thread_send(fixed_now):
    """ADR 0007: the real client reads one thread with format=full and no snippet; only the asked-for
    headers are kept; an attachment is never fetched; a reply is sent with the thread id. Failures are
    fixed codes."""
    import base64

    import httpx

    from app.gmail_client import FULL_HEADERS, GmailFailure, HttpGmailClient
    from tests.gmail_flow import ACCESS_TOKEN

    seen: list[httpx.Request] = []
    b64 = lambda s: base64.urlsafe_b64encode(s.encode()).decode()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "m9", "threadId": "18c1"})
        if request.url.path.endswith("/18c2"):
            return httpx.Response(403, json={"error": {"errors": [{"reason": "insufficientPermissions"}]}})
        return httpx.Response(
            200,
            json={
                "messages": [
                    {
                        "labelIds": ["INBOX"],
                        "internalDate": "1765000060000",
                        "snippet": "gövdeden parça",
                        "payload": {
                            "mimeType": "multipart/mixed",
                            "headers": [
                                {"name": "From", "value": f"Ayşe <{EMAIL}>"},
                                {"name": "Subject", "value": "Re: gizli konu"},
                                {"name": "Message-ID", "value": "<r1@x>"},
                            ],
                            "parts": [
                                {"mimeType": "text/plain", "filename": "", "body": {"data": b64("Merhaba, ocak uygun.")}},
                                {"mimeType": "application/pdf", "filename": "teklif.pdf", "body": {"attachmentId": "A1"}},
                            ],
                        },
                    }
                ]
            },
        )

    client = HttpGmailClient(transport=httpx.MockTransport(handler))
    out = client.thread_full(ACCESS_TOKEN, "18c1")
    req = seen[0]
    assert req.url.path == "/gmail/v1/users/me/threads/18c1"
    assert req.url.params.get_list("format") == ["full"]
    assert req.url.params.get_list("fields") == ["messages(labelIds,internalDate,payload)"]  # no snippet
    assert out[0].headers == {"From": f"Ayşe <{EMAIL}>", "Message-ID": "<r1@x>"}  # no subject kept
    assert out[0].text == "Merhaba, ocak uygun."
    assert set(FULL_HEADERS) == {"From", "Auto-Submitted", "X-Autoreply", "Precedence", "Content-Type", "Message-ID"}
    assert all("attachments" not in str(r.url) for r in seen)  # G-4
    with pytest.raises(GmailFailure) as err:
        client.thread_full(ACCESS_TOKEN, "18c2")
    assert err.value.code == "GMAIL_READ_NOT_GRANTED"
    assert client.send(ACCESS_TOKEN, b"raw", "18c1") == "18c1"
    assert json.loads(seen[-1].content) == {"raw": base64.urlsafe_b64encode(b"raw").decode(), "threadId": "18c1"}
    with pytest.raises(GmailFailure):
        client.send(ACCESS_TOKEN, b"raw", "../x")
