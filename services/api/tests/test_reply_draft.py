"""Spec 0017 reply drafts (ADR 0007): a draft answering the latest real reply of a sent e-mail, read
from Gmail only on a member's request, sent into the same conversation (AC-7, AC-10, AC-11, AC-12,
AC-13). Fakes stand in for Gmail and the model."""

from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.gmail_client import FullMessage
from app.models import OutreachDraft
from tests.gmail_flow import ADDRESS, FakeGmail, approved_email, fake_gmail, gmail_url, parsed, send
from tests.org_flow import active_member, code, create_workspace
from tests.outreach_flow import EMAIL, EMAIL_TEXT, Setup, fake_ai
from tests.replies_flow import T0, check, sent_draft

REPLY_ID = "<CAF-reply-0017@mail.lavanta-ornek.com>"
REPLY_BODY = (
    "Merhaba,\n\nTeşekkürler, ilginizi çekti. Ocak ayında çekim yapabiliriz. Bize pr@lavanta-ornek.com "
    "adresinden ya da 0532 123 45 67 numarasından ulaşabilirsiniz.\n\nAyşe\n\n-- \nAyşe Yılmaz\nPR Müdürü\n\n"
    "On Mon, Dec 8, 2026 at 10:12 AM thedidivibe <ornek@gmail.com> wrote:\n> Merhaba Lavanta Kozmetik ekibi,"
)


def full(sender: str, at_ms: int, text: str = "", *, labels: tuple[str, ...] = ("INBOX",), **headers: str) -> FullMessage:
    hs = {"From": sender, **{k.replace("_", "-"): v for k, v in headers.items()}}
    return FullMessage(labels=list(labels), received_ms=at_ms, headers=hs, text=text)


def our_message(at_ms: int = T0) -> FullMessage:
    return full(f"thedidivibe <{ADDRESS}>", at_ms, "Merhaba Lavanta Kozmetik ekibi,", labels=("SENT",))


def brand_reply(at_ms: int = T0 + 60_000, text: str = REPLY_BODY, sender: str = f"Ayşe Yılmaz <{EMAIL}>", **headers: str) -> FullMessage:
    return full(sender, at_ms, text, **{"Message_ID": REPLY_ID, **headers})


def replied(g: FakeGmail, s: Setup | None = None, messages: list[FullMessage] | None = None) -> tuple[Setup, dict[str, Any], str]:
    """A sent e-mail whose thread holds our message and the brand's reply."""
    s, d, thread = sent_draft(g, s)
    g.full_threads[thread] = messages if messages is not None else [our_message(), brand_reply()]
    g.threads[thread] = list(g.full_threads[thread])  # the same messages, as 0016's header check sees them
    return s, d, thread


def prepare_reply(client: TestClient, s: Setup, draft_id: str, **body: Any):
    return client.post(f"{s.base}/{draft_id}/reply-draft", json=body)


def used(s: Setup) -> int:
    return s.owner.get(s.base).json()["quota"]["used"]


def drafts(db: Session) -> int:
    db.expire_all()
    return db.query(OutreachDraft).count()


def test_reply_draft_from_latest_reply(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s, d, thread = replied(g)
        # an earlier real reply, the latest real one, then an out-of-office: the latest REAL one is answered
        g.full_threads[thread] = [
            our_message(),
            brand_reply(T0 + 60_000, "Merhaba, ilk cevap. ESKI-CEVAP", Message_ID="<first@x>"),
            brand_reply(T0 + 120_000),
            brand_reply(T0 + 180_000, "Ofis dışındayım.", Auto_Submitted="auto-replied", Message_ID="<auto@x>"),
        ]
        g.threads[thread] = list(g.full_threads[thread])
        assert check(s.editor, s).status_code == 200  # 0016's check never reads a text
        assert g.full_calls == []  # nothing is read or drafted by itself (AC-7)
        before = used(s)
        ai.result = {"subject": "Model konusu", "body": "Merhaba,\n\nOcak bizim için de uygun.\n\nthedidivibe ekibi"}
        resp = prepare_reply(s.editor, s, d["id"], instruction="Tarihleri teyit et.")
        assert resp.status_code == 201, resp.text
        body = resp.json()
        new = body["draft"]
        assert g.full_calls == [thread]
        assert "ESKI-CEVAP" not in ai.payloads[-1]["reply"]["incoming"]
        assert ai.payloads[-1]["reply"]["incoming"].startswith("Merhaba,\n\nTeşekkürler")
        assert (new["channel"], new["status"], new["language"], new["version"]) == ("email", "draft", "tr", 1)
        assert new["subject"] == "Re: Yaz koleksiyonu için iş birliği"  # R-11, not the model's
        assert new["body"] == ai.result["body"]
        at = datetime.fromtimestamp((T0 + 120_000) / 1000, tz=UTC).isoformat()
        assert new["replyOf"] == {"draftId": d["id"], "at": at, "from": EMAIL}
        assert body["truncated"] is False
        assert body["quota"]["used"] == before + 1 == used(s)  # one slot (R-10)
        # a normal draft from here on: edited, approved; the manager can prepare one too; English
        edit = s.editor.patch(f"{s.base}/{new['id']}", json={"body": "Merhaba, düzenlendi."})
        assert edit.status_code == 200
        ok = s.manager.post(f"{s.base}/{new['id']}/approve", json={"expectedVersion": 2})
        assert ok.status_code == 200 and ok.json()["draft"]["replyOf"]["draftId"] == d["id"]
        en = prepare_reply(s.manager, s, d["id"], language="en")
        assert en.status_code == 201 and en.json()["draft"]["language"] == "en"
        assert ai.payloads[-1]["language"] == "en"
        listed = s.viewer.get(s.base).json()["drafts"]
        assert sum(1 for x in listed if x["replyOf"]) == 2
        # a first-contact draft has no replyOf
        assert next(x for x in listed if x["id"] == d["id"])["replyOf"] is None


def test_send_threads_into_conversation(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d, thread = replied(g)
        first_raw = parsed(g.sent[0])
        new = prepare_reply(s.editor, s, d["id"]).json()["draft"]
        approved = s.manager.post(f"{s.base}/{new['id']}/approve", json={"expectedVersion": 1})
        assert approved.status_code == 200
        # R-11 / 0015: only contacts receive it; the replier is a contact here, so the default To
        assert code(send(s.manager, s, new["id"], to=["yabanci@ornek.com"], cc=[])) == "RECIPIENTS_CHANGED"
        resp = send(s.manager, s, new["id"], to=[EMAIL], cc=[])
        assert resp.status_code == 200, resp.text
        assert g.send_threads[-1] == thread  # into the same Gmail conversation
        msg = parsed(g.sent[-1])
        assert msg["Subject"] == "Re: Yaz koleksiyonu için iş birliği"
        assert msg["In-Reply-To"] == REPLY_ID
        assert msg["References"].split() == [first_raw["Message-ID"], REPLY_ID]
        assert msg["To"] == EMAIL
        sent = resp.json()["draft"]
        assert sent["sendState"] == "sent" and sent["reply"]["tracking"] == "tracked"
        # a first-contact send is unchanged: no thread, no reply headers
        other = approved_email(s)
        assert send(s.manager, s, other["id"]).status_code == 200
        assert g.send_threads[-1] is None
        plain = parsed(g.sent[-1])
        assert plain["In-Reply-To"] is None and plain["References"] is None


def test_metadata_only_connection_reconnect(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        g.text_read_granted = False  # a 0016-style grant: headers only
        s, d, thread = replied(g)
        conn = s.editor.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["readGranted"], conn["textReadGranted"]) == (True, False)
        before = used(s)
        resp = prepare_reply(s.editor, s, d["id"])
        assert (resp.status_code, code(resp)) == (409, "GMAIL_READ_NOT_GRANTED")
        assert resp.json()["error"]["message"] == "Cevap taslağı için Gmail'i yeniden bağlayın."
        assert g.full_calls == [] and len(ai.payloads) == 1 and used(s) == before  # no request to Gmail
        # 0016's reply tracking goes on with the headers-only connection
        g.threads[thread] = [our_message(), brand_reply()]
        assert check(s.editor, s).status_code == 200
        assert s.editor.get(f"{s.base}/{d['id']}").json()["draft"]["reply"]["count"] == 1
        # reconnected with gmail.readonly: tracking still works, and the draft can be prepared
        from tests.gmail_flow import connect

        g.text_read_granted = True
        assert "gmail=connected" in connect(s.manager, s.ws["id"]).text
        assert s.editor.get(gmail_url(s.ws["id"])).json()["connection"]["textReadGranted"] is True
        from tests.replies_flow import fresh_check

        assert fresh_check(s.editor, s).status_code == 200
        assert prepare_reply(s.editor, s, d["id"]).status_code == 201
        # Google says the permission is gone: the connection records it
        g.thread_errors[thread] = "GMAIL_READ_NOT_GRANTED"
        assert code(prepare_reply(s.editor, s, d["id"])) == "GMAIL_READ_NOT_GRANTED"
        assert s.editor.get(gmail_url(s.ws["id"])).json()["connection"]["textReadGranted"] is False


def test_failures_no_draft_no_quota(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s, d, thread = replied(g)
        start_drafts, start_used = drafts(db_session), used(s)

        def refused(expect_status: int, expect_code: str, message: str | None = None) -> None:
            resp = prepare_reply(s.editor, s, d["id"])
            assert (resp.status_code, code(resp)) == (expect_status, expect_code), resp.text
            if message is not None:
                assert resp.json()["error"]["message"] == message
            assert drafts(db_session) == start_drafts and used(s) == start_used  # no draft, no slot

        g.full_threads[thread] = [our_message(), brand_reply(Auto_Submitted="auto-replied")]
        refused(409, "REPLY_ONLY_AUTO", "Yalnızca otomatik yanıt var; yanıtlanacak bir cevap yok. Hak düşmedi.")
        g.full_threads[thread] = [our_message(), brand_reply(sender="Mail Delivery <mailer-daemon@googlemail.com>")]
        refused(404, "REPLY_NOT_FOUND", "Cevap Gmail'de bulunamadı (silinmiş olabilir). Hak düşmedi.")
        g.full_threads[thread] = [our_message()]
        refused(404, "REPLY_NOT_FOUND")
        g.full_threads[thread] = [our_message(), brand_reply(text="> yalnızca alıntı\n-- \nimza")]
        refused(409, "REPLY_EMPTY")
        g.full_threads[thread] = [our_message(), brand_reply()]
        g.thread_errors[thread] = "GMAIL_THREAD_GONE"
        refused(404, "REPLY_NOT_FOUND")
        for failure in ("GMAIL_NETWORK", "GMAIL_LIMIT", "GMAIL_REJECTED"):
            g.thread_errors[thread] = failure
            refused(502, "REPLY_READ_FAILED", "Cevap Gmail'den okunamadı. Hak düşmedi; birazdan tekrar deneyin.")
        g.thread_errors.clear()
        for ai_code, status in (("AI_TIMEOUT", 504), ("AI_REFUSED", 503), ("AI_UNAVAILABLE", 503)):
            ai.error = ai_code
            refused(status, ai_code)
        ai.error = None
        ai.result = {"subject": "K", "body": ""}
        refused(503, "AI_BAD_OUTPUT")
        ai.result = dict(EMAIL_TEXT)
        # the daily limit: nothing is read from Gmail
        from app.db import get_session_factory
        from app.models import OutreachDailyUsage
        from app.outreach_rules import turkey_day
        from app.clock import now_utc

        with get_session_factory()() as db:
            row = db.get(OutreachDailyUsage, (s.ws["id"], turkey_day(now_utc())))
            assert row is not None
            saved = row.used
            row.used = 30
            db.commit()
        calls = len(g.full_calls)
        resp = prepare_reply(s.editor, s, d["id"])
        assert (resp.status_code, code(resp)) == (429, "DAILY_LIMIT_REACHED")
        assert len(g.full_calls) == calls and drafts(db_session) == start_drafts
        with get_session_factory()() as db:
            row = db.get(OutreachDailyUsage, (s.ws["id"], turkey_day(now_utc())))
            assert row is not None
            row.used = saved
            db.commit()
        # Gmail broken (Google refuses the token) and not linked
        g.token_error = "GMAIL_BROKEN"
        refused(409, "GMAIL_BROKEN")
        g.token_error = None
        assert s.editor.get(gmail_url(s.ws["id"])).json()["connection"]["status"] == "broken"
        refused(409, "GMAIL_BROKEN")
        assert s.manager.delete(gmail_url(s.ws["id"])).status_code == 200
        refused(409, "GMAIL_NOT_LINKED")
        # over 5000 characters: cut, said so, and the draft is made (the one exception, AC-12)
        from tests.gmail_flow import connect

        connect(s.manager, s.ws["id"])
        g.full_threads[thread] = [our_message(), brand_reply(text="Uzun cevap. " + "a" * 6000)]
        resp = prepare_reply(s.editor, s, d["id"])
        assert resp.status_code == 201 and resp.json()["truncated"] is True
        assert len(ai.payloads[-1]["reply"]["incoming"]) == 5000


def test_viewer_refused_other_workspace_never_used(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai, fake_gmail() as g:
        s, d, thread = replied(g)
        # the viewer: refused, and nothing is read
        resp = prepare_reply(s.viewer, s, d["id"])
        assert (resp.status_code, code(resp)) == (403, "ROLE_FORBIDDEN")
        assert g.full_calls == []
        # a member of another company: as if this one did not exist
        other_ws = create_workspace(s.owner, "Diğer Creator", "creator")
        outsider, _ = active_member(s.owner, "baska@ornek.com", [(other_ws["id"], "manager")])
        resp = prepare_reply(outsider, s, d["id"])
        assert (resp.status_code, code(resp)) == (404, "WORKSPACE_NOT_FOUND")
        # the draft through another company's path: not found; that company's (missing) connection is
        # never swapped for this one's
        other_brand = s.owner.post(f"/api/workspaces/{other_ws['id']}/brands", json={"name": "Başka Marka"}).json()["brand"]
        resp = s.owner.post(f"/api/workspaces/{other_ws['id']}/brands/{other_brand['id']}/drafts/{d['id']}/reply-draft", json={})
        assert (resp.status_code, code(resp)) == (404, "DRAFT_NOT_FOUND")
        assert g.full_calls == []
        # an unsent e-mail, a DM and a bad body
        unsent = s.draft()
        assert code(prepare_reply(s.editor, s, unsent["id"])) == "REPLY_NOT_FOUND"
        dm = s.draft(channel="dm")
        assert code(prepare_reply(s.editor, s, dm["id"])) == "REPLY_NOT_FOUND"
        for bad in ({"language": "de"}, {"instruction": "a" * 501}, {"channel": "dm"}, {"instruction": None}):
            resp = prepare_reply(s.editor, s, d["id"], **bad)
            assert (resp.status_code, code(resp)) == (422, "VALIDATION_FAILED"), bad
        assert g.full_calls == [] and len(ai.payloads) == 3  # the setup's drafts only
        assert prepare_reply(s.editor, s, d["id"]).status_code == 201
        assert g.full_calls == [thread]


def test_other_company_connection_never_used_verify_r1_f2(api_client: TestClient, db_session: Session, fixed_now):
    """VERIFY round 1 F-2 (AC-13): another company has its own connected Gmail (the same address,
    another token, no text-reading permission, linked first). This company's reply draft reads with
    this company's token only; with this company's connection gone, the other one is never taken in
    its place."""
    from app.models import GmailConnection
    from tests.gmail_flow import REFRESH_TOKEN, connect

    with fake_ai(), fake_gmail() as g:
        s = Setup()
        other_ws = create_workspace(s.owner, "Diğer Creator", "creator")
        g.refresh_token, g.text_read_granted = "1//rt-BASKA-SIRKET-0017-zyxwvutsrq", False
        assert "gmail=connected" in connect(s.owner, other_ws["id"]).text
        g.refresh_token, g.text_read_granted = REFRESH_TOKEN, True
        s, d, thread = replied(g, s)
        g.refreshed.clear()
        resp = prepare_reply(s.editor, s, d["id"])
        assert resp.status_code == 201, resp.text
        assert g.refreshed == [REFRESH_TOKEN] and g.full_calls == [thread]
        # this company's connection removed: not linked — the other company's is not used instead
        db_session.query(GmailConnection).filter(GmailConnection.workspace_id == s.ws["id"]).delete()
        db_session.commit()
        g.refreshed.clear()
        resp = prepare_reply(s.editor, s, d["id"])
        assert (resp.status_code, code(resp)) == (409, "GMAIL_NOT_LINKED"), resp.text
        assert g.refreshed == [] and g.full_calls == [thread]
        db_session.expire_all()
        assert db_session.get(GmailConnection, other_ws["id"]) is not None  # still there, untouched


def test_answered_draft_deleted_meanwhile_no_draft_no_slot_review_f5(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 F-5: the answered draft is deleted while Gmail answers — no unlinked "Re:" draft
    is saved, no slot is taken and the model is never asked."""
    from app.db import get_session_factory

    with fake_ai() as ai, fake_gmail() as g:
        s, d, _thread = replied(g)
        start_drafts, start_used, asked = drafts(db_session), used(s), len(ai.payloads)
        read = g.thread_full

        def read_then_delete(access_token: str, thread_id: str, timeout: float | None = None) -> list[FullMessage]:
            messages = read(access_token, thread_id, timeout)
            with get_session_factory()() as db:  # someone else removes the answered draft meanwhile
                db.query(OutreachDraft).filter(OutreachDraft.id == d["id"]).delete()
                db.commit()
            return messages

        g.thread_full = read_then_delete  # type: ignore[method-assign]
        resp = prepare_reply(s.editor, s, d["id"])
        assert (resp.status_code, code(resp)) == (404, "DRAFT_NOT_FOUND"), resp.text
        assert drafts(db_session) == start_drafts - 1  # only the deleted one is gone; nothing new
        assert used(s) == start_used and len(ai.payloads) == asked
