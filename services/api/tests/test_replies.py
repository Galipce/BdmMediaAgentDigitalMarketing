"""Spec 0016 AC-1, AC-2, AC-4, AC-5, AC-6, AC-7: replies to e-mails sent from the panel, read from
the Gmail thread's headers only (ADR 0006); sensitive areas: external-accounts, contact-data."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock, set_clock
from app.models import GmailConnection, OutreachDraft, ReplyCheck
from tests.gmail_flow import ADDRESS, approved_email, connect, fake_gmail, gmail_url, send
from tests.outreach_flow import EMAIL, Setup, fake_ai
from tests.replies_flow import STRANGER, T0, brand_row, check, draft_of, fresh_check, message, ours, sent_draft


def _at(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).isoformat()


def test_reply_shows_on_brand_and_draft(api_client: TestClient, db_session: Session, fixed_now):
    """AC-1: an editor's check finds the brand's reply; the row badge and the draft's reply section."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        before = draft_of(s.viewer, s, d["id"])["reply"]
        assert before["tracking"] == "tracked" and before["count"] == 0
        assert brand_row(s.viewer, s)["lastReplyAt"] is None
        g.threads[thread].append(message(f"Ayşe <{EMAIL}>", T0 + 60_000))
        resp = check(s.editor, s)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"repliesCheckedAt": fixed_now.isoformat(), "throttled": False}
        assert g.thread_calls == [thread]
        reply = draft_of(s.viewer, s, d["id"])["reply"]
        assert reply["count"] == 1
        assert reply["lastFrom"] == EMAIL.lower()  # the address only, never "Ayşe"
        assert reply["lastAt"] == _at(T0 + 60_000)
        assert reply["auto"] is False and reply["bounced"] is False
        assert reply["gmailUrl"] == f"https://mail.google.com/mail/?authuser=ornek%40gmail.com#all/{thread}"
        assert brand_row(s.viewer, s)["lastReplyAt"] == _at(T0 + 60_000)
        conn = s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]
        assert conn["repliesCheckedAt"] == fixed_now.isoformat()


def test_last_reply_is_latest(api_client: TestClient, db_session: Session, fixed_now):
    """AC-1: with several replies, the count and the latest (by Gmail's time, not order) one."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread] += [message(STRANGER, T0 + 9_000), message(EMAIL, T0 + 5_000)]
        assert check(s.manager, s).status_code == 200
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["lastFrom"], reply["lastAt"]) == (2, STRANGER, _at(T0 + 9_000))


def test_counts_other_address(api_client: TestClient, db_session: Session, fixed_now):
    """AC-2, C-6: an address that is not a contact counts, and is never added to the contacts."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(f"Biri <{STRANGER}>", T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        assert draft_of(s.editor, s, d["id"])["reply"]["lastFrom"] == STRANGER
        brand = s.owner.get(s.base.rsplit("/drafts", 1)[0]).json()
        assert [c["email"] for c in brand["contacts"]] == [EMAIL]


def test_own_and_sent_not_counted(api_client: TestClient, db_session: Session, fixed_now):
    """AC-2, plan R-7: our own messages in the thread — labelled SENT, or from the connected address
    (another device) — are never replies; no reply leaves "Henüz cevap yok" with the check time."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread] += [ours(T0 + 2_000), message(ADDRESS.upper(), T0 + 3_000)]
        assert check(s.editor, s).status_code == 200
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["lastFrom"], reply["lastAt"]) == (0, None, None)
        assert brand_row(s.editor, s)["lastReplyAt"] is None
        row = db_session.get(OutreachDraft, d["id"])
        db_session.refresh(row)
        assert row.replies_checked_at == fixed_now


def test_bounce_not_counted_warns(api_client: TestClient, db_session: Session, fixed_now):
    """AC-2, G-4: a delivery failure notice is no reply; the draft says "Teslim edilemedi"."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread] += [
            message("Mail Delivery Subsystem <mailer-daemon@googlemail.com>", T0 + 1_000),
            message("postmaster@lavanta-ornek.com", T0 + 2_000),
            message("bildirim@lavanta-ornek.com", T0 + 3_000, Content_Type="multipart/report; report-type=delivery-status"),
        ]
        assert check(s.editor, s).status_code == 200
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["bounced"]) == (0, True)
        assert brand_row(s.editor, s)["lastReplyAt"] is None


def test_auto_reply_marked(api_client: TestClient, db_session: Session, fixed_now):
    """AC-2, G-3: an automatic reply counts and is marked; one real reply clears "only automatic"."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread] += [
            message(EMAIL, T0 + 1_000, Auto_Submitted="auto-replied"),
            message(EMAIL, T0 + 2_000, X_Autoreply="yes"),
            message(EMAIL, T0 + 3_000, Precedence="auto_reply"),
            message(EMAIL, T0 + 4_000, Auto_Submitted="no", Precedence="bulk"),
        ]
        g.threads[thread], last = g.threads[thread][:-1], g.threads[thread][-1]
        assert check(s.editor, s).status_code == 200
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["auto"]) == (3, True)
        g.threads[thread].append(last)  # "Auto-Submitted: no" is a person writing
        assert fresh_check(s.editor, s).status_code == 200
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["auto"]) == (4, False)


def test_untracked_states_no_gmail_call(api_client: TestClient, db_session: Session, fixed_now):
    """AC-4, G-2, G-6, G-7: before-0016 and marked-by-hand sends are untracked; past 60 days expired;
    sent from an account no longer connected, other_account. None is read; each keeps its last state."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        # a 0015-style send: no thread recorded
        old = approved_email(s)
        assert send(s.manager, s, old["id"]).status_code == 200
        row = db_session.get(OutreachDraft, old["id"])
        row.gmail_thread_id, row.sent_from_address = None, None
        # a send whose result was unknown, then marked sent by hand (no thread)
        g.send_error = "GMAIL_SEND_UNKNOWN"
        manual = approved_email(s)
        assert send(s.manager, s, manual["id"]).status_code == 504
        g.send_error = None
        assert s.manager.post(f"{s.base}/{manual['id']}/mark-sent").status_code == 200
        db_session.commit()
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == [thread]
        assert draft_of(s.editor, s, old["id"])["reply"]["tracking"] == "untracked"
        assert draft_of(s.editor, s, manual["id"])["reply"]["tracking"] == "untracked"
        assert draft_of(s.editor, s, manual["id"])["reply"]["gmailUrl"] is None
        # a reply was seen, then the send is 61 days old: expired, the last state stays, nothing is read
        # (the send time is moved back instead of the clock, so the sessions stay valid)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        assert fresh_check(s.editor, s).status_code == 200
        g.thread_calls.clear()
        row = db_session.get(OutreachDraft, d["id"])
        db_session.refresh(row)
        row.sent_at = row.sent_at - timedelta(days=61)
        db_session.commit()
        g.threads[thread].append(message(STRANGER, T0 + 2_000))
        assert fresh_check(s.manager, s).status_code == 200
        assert g.thread_calls == []
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["tracking"], reply["count"], reply["lastFrom"]) == ("expired", 1, EMAIL.lower())


def test_other_account_not_read(api_client: TestClient, db_session: Session, fixed_now):
    """AC-4, G-7: after another account is connected, the old account's sends are not read."""
    with fake_ai(), fake_gmail() as g:
        s, d, _thread = sent_draft(g)
        g.address = "yeni@gmail.com"
        assert "gmail=connected" in connect(s.manager, s.ws["id"]).text
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == []
        assert draft_of(s.editor, s, d["id"])["reply"]["tracking"] == "other_account"


def test_stage_suggestion_rule(api_client: TestClient, db_session: Session, fixed_now):
    """AC-5: a reply never changes the stage by itself; accepting the suggestion is 0012's stage
    change, with its history line. The rule itself (which stages, automatic) is shared's."""
    with fake_ai(), fake_gmail() as g:
        s, _d, thread = sent_draft(g)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        brand_url = s.base.rsplit("/drafts", 1)[0]
        assert s.editor.get(brand_url).json()["brand"]["stage"] == "candidate"
        moved = s.editor.post(f"{brand_url}/stage", json={"to": "negotiating", "expectedStage": "candidate"})
        assert moved.status_code == 200, moved.text
        top = s.editor.get(brand_url).json()["history"][0]
        assert (top["from"], top["to"], top["by"]) == ("candidate", "negotiating", "mert@ornek.com")
        stale = s.manager.post(f"{brand_url}/stage", json={"to": "negotiating", "expectedStage": "candidate"})
        assert stale.status_code == 409  # 0012 R-9: the stage changed meanwhile


def test_no_read_permission_no_gmail_call(api_client: TestClient, db_session: Session, fixed_now):
    """AC-6: a connection without header reading sends, but a check says reconnect and calls nothing."""
    with fake_ai(), fake_gmail() as g:
        g.read_granted = False
        s, _d, thread = sent_draft(g)
        assert len(g.sent) == 1
        resp = check(s.editor, s)
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "GMAIL_READ_NOT_GRANTED"
        assert resp.json()["error"]["message"] == "Cevapları görmek için Gmail'i yeniden bağlayın."
        assert g.refreshed == [g.refresh_token]  # only the send's token renewal
        assert g.thread_calls == []
        # reconnected with the permission: later sends are tracked and read
        g.read_granted = True
        assert "gmail=connected" in connect(s.manager, s.ws["id"]).text
        d2 = approved_email(s)
        assert send(s.manager, s, d2["id"]).status_code == 200
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == [g.sent_threads[-1], thread]  # newest first


def test_not_linked_and_broken_keep_state(api_client: TestClient, db_session: Session, fixed_now):
    """AC-7: no connection or a broken one — nothing is read, the last state and time stay."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        conn = db_session.get(GmailConnection, s.ws["id"])
        conn.status = "broken"
        db_session.commit()
        g.thread_calls.clear()
        resp = fresh_check(s.editor, s)
        assert (resp.status_code, resp.json()["error"]["code"]) == (409, "GMAIL_BROKEN")
        assert s.manager.delete(gmail_url(s.ws["id"])).status_code == 200
        resp = fresh_check(s.editor, s)
        assert (resp.status_code, resp.json()["error"]["code"]) == (409, "GMAIL_NOT_LINKED")
        assert g.thread_calls == []
        reply = draft_of(s.editor, s, d["id"])["reply"]
        assert (reply["count"], reply["lastFrom"]) == (1, EMAIL.lower())
        assert s.editor.get(gmail_url(s.ws["id"])).json()["connection"]["repliesCheckedAt"] == fixed_now.isoformat()


def test_gmail_error_and_timeout_keep_state(api_client: TestClient, db_session: Session, fixed_now):
    """AC-7, plan R-5, R-6: a Gmail error stops the check — finished threads are written, the check
    time does not move, nothing internal leaks; a deleted thread is skipped; a broken token marks the
    connection; "Tekrar dene" goes to Gmail at once."""
    with fake_ai(), fake_gmail() as g:
        s, d1, t1 = sent_draft(g)
        assert check(s.editor, s).status_code == 200
        first = fixed_now.isoformat()
        advance_clock(60)
        d2 = approved_email(s)
        assert send(s.manager, s, d2["id"]).status_code == 200
        t2 = g.sent_threads[-1]
        g.threads[t2] = [ours(), message(EMAIL, T0 + 1_000)]
        g.threads[t1].append(message(STRANGER, T0 + 2_000))
        g.thread_errors[t1] = "GMAIL_NETWORK"  # t2 (newest) is read first, then t1 fails
        resp = fresh_check(s.editor, s)
        assert resp.status_code == 502
        body = resp.json()["error"]
        assert body["code"] == "REPLIES_CHECK_FAILED"
        assert "GMAIL_NETWORK" not in body["message"] and "token" not in resp.text.lower()
        assert draft_of(s.editor, s, d2["id"])["reply"]["count"] == 1  # finished before the failure
        assert draft_of(s.editor, s, d1["id"])["reply"]["count"] == 0  # its last state
        assert s.editor.get(gmail_url(s.ws["id"])).json()["connection"]["repliesCheckedAt"] == first
        # "Tekrar dene" right away is not held back by the once-a-minute limit
        g.thread_errors[t1] = "GMAIL_THREAD_GONE"  # deleted in Gmail meanwhile: skipped, not a failure
        retry = check(s.editor, s)
        assert retry.status_code == 200 and retry.json()["throttled"] is False
        assert draft_of(s.editor, s, d1["id"])["reply"]["count"] == 0
        # the 30-second limit: the clock of the check runs out before a thread is read
        import app.routes_replies as rr

        saved = rr.REPLY_CHECK_TIMEOUT_SECONDS
        rr.REPLY_CHECK_TIMEOUT_SECONDS = 0
        try:
            g.thread_calls.clear()
            late = fresh_check(s.editor, s)
        finally:
            rr.REPLY_CHECK_TIMEOUT_SECONDS = saved
        assert (late.status_code, late.json()["error"]["code"]) == (502, "REPLIES_CHECK_FAILED")
        assert g.thread_calls == []
        # Google refuses the token: the connection turns broken
        g.token_error = "GMAIL_BROKEN"
        broken = fresh_check(s.editor, s)
        assert (broken.status_code, broken.json()["error"]["code"]) == (409, "GMAIL_BROKEN")
        assert s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]["status"] == "broken"


def test_removed_connection_keeps_records(api_client: TestClient, db_session: Session, fixed_now):
    """AC-7, G-8: removing the connection keeps every reply record and the last check time."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message(EMAIL, T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        assert s.manager.delete(gmail_url(s.ws["id"])).status_code == 200
        reply = draft_of(s.viewer, s, d["id"])["reply"]
        assert (reply["tracking"], reply["count"]) == ("tracked", 1)
        assert brand_row(s.viewer, s)["lastReplyAt"] == _at(T0 + 1_000)
        assert db_session.get(ReplyCheck, s.ws["id"]) is not None
        # VERIFY round 1 F-6: the last check time stays with no connection (G-8)
        conn = s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["status"], conn["repliesCheckedAt"]) == ("not_linked", fixed_now.isoformat())


def test_window_and_limit_choose_newest(api_client: TestClient, db_session: Session, fixed_now):
    """Plan R-4: only the newest 100 tracked threads of the last 60 days are read in one check."""
    import app.routes_replies as rr

    with fake_ai(), fake_gmail() as g:
        s, _d, _thread = sent_draft(g)
        set_clock(fixed_now + timedelta(minutes=5))
        d2 = approved_email(s)
        assert send(s.manager, s, d2["id"]).status_code == 200
        newest = g.sent_threads[-1]
        saved = rr.REPLY_CHECK_MAX_THREADS
        rr.REPLY_CHECK_MAX_THREADS = 1
        try:
            assert check(s.editor, s).status_code == 200
        finally:
            rr.REPLY_CHECK_MAX_THREADS = saved
        assert g.thread_calls == [newest]


def test_permission_gone_turns_read_off(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 L-1: Google says the permission is missing — the connection stops reading and
    the screen says reconnect; nothing more is read."""
    with fake_ai(), fake_gmail() as g:
        s, _, thread = sent_draft(g)
        g.thread_errors[thread] = "GMAIL_READ_NOT_GRANTED"
        resp = check(s.editor, s)
        assert (resp.status_code, resp.json()["error"]["code"]) == (409, "GMAIL_READ_NOT_GRANTED")
        conn = s.viewer.get(gmail_url(s.ws["id"])).json()["connection"]
        assert (conn["status"], conn["readGranted"]) == ("linked", False)
        g.thread_calls.clear()
        again = fresh_check(s.editor, s)
        assert again.json()["error"]["code"] == "GMAIL_READ_NOT_GRANTED"
        assert g.thread_calls == []


def test_forced_resend_records_its_thread(api_client: TestClient, db_session: Session, fixed_now):
    """Review round 1 L-4: an unknown send records no thread; "Yine de gönder" records the thread and
    account of the send that went, and that thread is what the check reads."""
    with fake_ai(), fake_gmail() as g:
        s = Setup()
        connect(s.manager, s.ws["id"])
        d = approved_email(s)
        g.send_error = "GMAIL_SEND_UNKNOWN"
        assert send(s.manager, s, d["id"]).status_code == 504
        row = db_session.get(OutreachDraft, d["id"])
        db_session.refresh(row)
        assert (row.gmail_thread_id, row.sent_from_address) == (None, None)
        g.send_error = None
        forced = s.manager.post(f"{s.base}/{d['id']}/send", json={"force": True})
        assert forced.status_code == 200, forced.text
        db_session.refresh(row)
        assert (row.gmail_thread_id, row.sent_from_address) == (g.sent_threads[-1], ADDRESS)
        assert forced.json()["draft"]["reply"]["tracking"] == "tracked"
        g.threads[g.sent_threads[-1]] = [ours(), message(EMAIL, T0 + 1_000)]
        assert check(s.editor, s).status_code == 200
        assert g.thread_calls == [g.sent_threads[-1]]
        assert draft_of(s.editor, s, d["id"])["reply"]["count"] == 1


def test_deleted_thread_skipped_check_succeeds(api_client: TestClient, db_session: Session, fixed_now):
    """VERIFY round 1 F-2, plan R-6: a thread deleted in Gmail is skipped — its last state stays, the
    other thread is read and the check is complete (the last-check time moves)."""
    with fake_ai(), fake_gmail() as g:
        s, d1, t1 = sent_draft(g)
        g.threads[t1].append(message(EMAIL, T0 + 1_000))
        assert check(s.editor, s).status_code == 200
        d2 = approved_email(s)
        assert send(s.manager, s, d2["id"]).status_code == 200
        t2 = g.sent_threads[-1]
        g.threads[t2] = [ours(), message(STRANGER, T0 + 2_000)]
        g.thread_errors[t1] = "GMAIL_THREAD_GONE"
        g.thread_calls.clear()
        later = advance_clock(61)
        resp = check(s.editor, s)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"repliesCheckedAt": later.isoformat(), "throttled": False}
        assert sorted(g.thread_calls) == sorted([t1, t2])
        assert draft_of(s.editor, s, d1["id"])["reply"]["count"] == 1  # its last state
        assert draft_of(s.editor, s, d2["id"])["reply"]["lastFrom"] == STRANGER


def test_sent_label_alone_is_ours(api_client: TestClient, db_session: Session, fixed_now):
    """VERIFY round 1 F-3: a message labelled SENT from a send-as alias (another address of the
    connected account) is ours, never a reply."""
    with fake_ai(), fake_gmail() as g:
        s, d, thread = sent_draft(g)
        g.threads[thread].append(message("Takma Ad <takma@ornek-ajans.com>", T0 + 1_000, labels=("SENT",)))
        assert check(s.editor, s).status_code == 200
        assert draft_of(s.editor, s, d["id"])["reply"]["count"] == 0
