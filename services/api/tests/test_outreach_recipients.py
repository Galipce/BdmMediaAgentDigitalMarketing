"""Spec 0015 CB-4…CB-7, PB-5 (sensitive areas: contact-data, external-accounts): an approved e-mail goes
to the To and CC contacts the manager chose; the server checks every one of them at send time."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.contacts_flow import AYSE, EMAIL, MERT, Setup, add, contacts_url, find
from tests.gmail_flow import approved_email, connect, fake_gmail, parsed, send
from tests.org_flow import code
from tests.outreach_flow import fake_ai


def linked(*extra: tuple[str, str]) -> tuple[Setup, dict]:
    s = Setup()
    connect(s.manager, s.ws["id"])
    for address, name in extra:
        assert add(s.editor, s, address, name).status_code == 201
    return s, approved_email(s)


def draft(s: Setup, draft_id: str) -> dict:
    return s.manager.get(f"{s.base}/{draft_id}").json()["draft"]


def untouched(s: Setup, draft_id: str) -> None:
    d = draft(s, draft_id)
    assert (d["status"], d["sendState"], d["sentTo"], d["sentCc"]) == ("approved", None, [], [])


def addrs(header) -> list[str]:
    return [a.addr_spec for a in header.addresses]


def test_to_and_cc_headers_exact(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, "Ayşe Yılmaz — PR"), (MERT, "Mert"))
        # a request names addresses as the screen shows them; case and spaces do not matter
        resp = send(s.manager, s, d["id"], to=[EMAIL, f" {AYSE.upper()} "], cc=[MERT])
        assert resp.status_code == 200, resp.text
        assert len(g.sent) == 1
        msg = parsed(g.sent[0])
        assert addrs(msg["To"]) == [EMAIL, AYSE]  # the contact's saved address goes out
        assert addrs(msg["Cc"]) == [MERT]
        assert msg["Bcc"] is None and msg["Reply-To"] is None
        out = resp.json()["draft"]
        assert (out["sendState"], out["sentTo"], out["sentCc"]) == ("sent", [EMAIL, AYSE], [MERT])


def test_no_bcc_no_attachment_plain_utf8(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, ""))
        for extra in ({"bcc": [AYSE]}, {"attachments": []}, {"to": AYSE, "cc": []}, {"to": [5], "cc": []}, {"to": [EMAIL]}):
            resp = s.manager.post(f"{s.base}/{d['id']}/send", json=extra)
            assert resp.status_code == 422 and code(resp) == "VALIDATION_FAILED", extra
        assert g.sent == []
        assert send(s.manager, s, d["id"], to=[EMAIL], cc=[AYSE]).status_code == 200
        msg = parsed(g.sent[0])
        assert not msg.is_multipart()
        assert (msg.get_content_type(), msg.get_content_charset()) == ("text/plain", "utf-8")


def test_headers_have_no_names(api_client: TestClient, db_session: Session, fixed_now):
    """G-5: only addresses in To and Cc; a contact's name never leaves the panel."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, "Ayşe Yılmaz — PR"), (MERT, "Mert Kaya"))
        assert send(s.manager, s, d["id"], to=[AYSE], cc=[MERT]).status_code == 200
        raw = g.sent[0]
        head = raw.split(b"\r\n\r\n")[0].decode("ascii")
        for value in ("Ay", "Yılmaz", "Mert Kaya", "PR", "=?utf-8?"):
            to_cc = [line for line in head.split("\r\n") if line.startswith(("To:", "Cc:"))]
            assert all(value not in line for line in to_cc), (value, to_cc)
        msg = parsed(raw)
        assert [a.display_name for a in msg["To"].addresses + msg["Cc"].addresses] == ["", ""]


def test_no_contacts_refused(api_client: TestClient, db_session: Session, fixed_now):
    """CB-5: a brand with no contact cannot send; nothing goes out, the draft stays approved."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        only = find(s, EMAIL)
        assert s.editor.delete(f"{contacts_url(s)}/{only['id']}").status_code == 200
        resp = send(s.manager, s, d["id"], to=[EMAIL], cc=[])
        assert resp.status_code == 409 and code(resp) == "BRAND_NO_CONTACTS"
        assert g.sent == [] and g.refreshed == []
        untouched(s, d["id"])


def test_removed_contact_recipients_changed(api_client: TestClient, db_session: Session, fixed_now):
    """CB-6: a contact deleted while the confirmation step was open: nothing is sent."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked((MERT, ""))
        mert = find(s, MERT)
        assert s.editor.delete(f"{contacts_url(s)}/{mert['id']}").status_code == 200
        resp = send(s.manager, s, d["id"], to=[EMAIL], cc=[MERT])
        assert resp.status_code == 409 and code(resp) == "RECIPIENTS_CHANGED"
        assert MERT not in resp.text
        assert g.sent == [] and g.refreshed == []
        untouched(s, d["id"])
        # chosen again from the current list, it goes
        assert send(s.manager, s, d["id"], to=[EMAIL], cc=[]).status_code == 200


def test_edited_address_recipients_changed(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked((MERT, "Mert"))
        mert = find(s, MERT)
        s.editor.patch(f"{contacts_url(s)}/{mert['id']}", json={"email": "mert.yeni@lavanta-ornek.com"})
        resp = send(s.manager, s, d["id"], to=[MERT], cc=[])
        assert resp.status_code == 409 and code(resp) == "RECIPIENTS_CHANGED"
        # an address that was never a contact is refused the same way
        stranger = send(s.manager, s, d["id"], to=[EMAIL], cc=["yabanci@ornek.com"])
        assert stranger.status_code == 409 and code(stranger) == "RECIPIENTS_CHANGED"
        assert g.sent == []
        untouched(s, d["id"])


def test_requires_to(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, ""))
        resp = send(s.manager, s, d["id"], to=[], cc=[EMAIL, AYSE])
        assert resp.status_code == 422
        assert resp.json()["error"]["details"][0]["code"] == "RECIPIENTS_TO_REQUIRED"
        assert g.sent == []
        untouched(s, d["id"])


def test_max_five(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        extra = [(f"k{i}@lavanta-ornek.com", "") for i in range(4)]
        s, d = linked(*extra)
        five = [EMAIL] + [a for a, _ in extra]
        resp = send(s.manager, s, d["id"], to=five[:3], cc=five[3:] + ["fazla@ornek.com"])
        assert resp.status_code == 422
        assert resp.json()["error"]["details"][0]["code"] == "RECIPIENTS_TOO_MANY"
        assert g.sent == []
        untouched(s, d["id"])
        ok = send(s.manager, s, d["id"], to=five[:3], cc=five[3:])
        assert ok.status_code == 200, ok.text
        msg = parsed(g.sent[0])
        assert len(msg["To"].addresses) + len(msg["Cc"].addresses) == 5


def test_duplicate_refused(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked()
        for to, cc in (([EMAIL, EMAIL], []), ([EMAIL], [f" {EMAIL.upper()} "])):
            resp = send(s.manager, s, d["id"], to=to, cc=cc)
            assert resp.status_code == 422
            assert resp.json()["error"]["details"][0]["code"] == "RECIPIENTS_DUPLICATE"
        assert g.sent == []
        untouched(s, d["id"])


def test_draft_stays_approved_on_refusal(api_client: TestClient, db_session: Session, fixed_now):
    """Every recipient refusal leaves the draft approved and sendable; the editor and viewer still
    have no send (PB-1)."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, ""))
        refusals = [
            send(s.manager, s, d["id"], to=[], cc=[AYSE]),
            send(s.manager, s, d["id"], to=["yok@ornek.com"], cc=[]),
            send(s.manager, s, d["id"], to=[AYSE], cc=[AYSE]),
        ]
        assert [r.status_code for r in refusals] == [422, 409, 422]
        for c in (s.editor, s.viewer):
            assert code(send(c, s, d["id"], to=[EMAIL], cc=[])) == "ROLE_FORBIDDEN"
        untouched(s, d["id"])
        assert send(s.manager, s, d["id"], to=[AYSE], cc=[EMAIL]).status_code == 200
        assert len(g.sent) == 1


def test_sent_record_keeps_to_cc_after_contact_change(api_client: TestClient, db_session: Session, fixed_now):
    """C-6: the record keeps the addresses as they were at send time."""
    with fake_ai(), fake_gmail():
        s, d = linked((AYSE, "Ayşe"))
        assert send(s.manager, s, d["id"], to=[EMAIL], cc=[AYSE]).status_code == 200
        ayse, primary = find(s, AYSE), find(s, EMAIL)
        s.editor.delete(f"{contacts_url(s)}/{ayse['id']}")
        s.editor.patch(f"{contacts_url(s)}/{primary['id']}", json={"email": "yeni@lavanta-ornek.com"})
        for c in (s.manager, s.viewer):
            seen = c.get(f"{s.base}/{d['id']}").json()["draft"]
            assert (seen["sentTo"], seen["sentCc"]) == ([EMAIL], [AYSE])
            row = next(r for r in c.get(s.base).json()["drafts"] if r["id"] == d["id"])
            assert (row["sentTo"], row["sentCc"]) == ([EMAIL], [AYSE])


def test_mark_sent_keeps_attempt_recipients(api_client: TestClient, db_session: Session, fixed_now):
    """G-4: "Gönderildi olarak işaretle" records the unknown attempt's recipients as they are."""
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, ""))
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, d["id"], to=[EMAIL], cc=[AYSE])
        unknown = draft(s, d["id"])
        assert (unknown["sendState"], unknown["sentTo"], unknown["sentCc"]) == ("unknown", [EMAIL], [AYSE])
        s.editor.delete(f"{contacts_url(s)}/{find(s, AYSE)['id']}")
        out = s.manager.post(f"{s.base}/{d['id']}/mark-sent").json()["draft"]
        assert (out["sendState"], out["sentManually"], out["sentTo"], out["sentCc"]) == ("sent", True, [EMAIL], [AYSE])
        assert len(g.sent) == 0


def test_force_uses_attempt_recipients_and_revalidates(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, ""), (MERT, ""))
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, d["id"], to=[EMAIL, AYSE], cc=[MERT])
        g.send_error = None
        # To and CC always come together
        half = send(s.manager, s, d["id"], force=True, to=[EMAIL])
        assert half.status_code == 422 and g.sent == []
        # naming none: the attempt's own recipients go
        out = send(s.manager, s, d["id"], force=True)
        assert out.status_code == 200, out.text
        msg = parsed(g.sent[0])
        assert (addrs(msg["To"]), addrs(msg["Cc"])) == ([EMAIL, AYSE], [MERT])
        assert (out.json()["draft"]["sentTo"], out.json()["draft"]["sentCc"]) == ([EMAIL, AYSE], [MERT])
        # a contact of the attempt removed meanwhile: nothing goes, the draft stays unknown
        other = approved_email(s)
        g.send_error = "GMAIL_SEND_UNKNOWN"
        send(s.manager, s, other["id"], to=[EMAIL], cc=[MERT])
        g.send_error = None
        s.editor.delete(f"{contacts_url(s)}/{find(s, MERT)['id']}")
        refused = send(s.manager, s, other["id"], force=True)
        assert refused.status_code == 409 and code(refused) == "RECIPIENTS_CHANGED"
        assert len(g.sent) == 1
        assert draft(s, other["id"])["sendState"] == "unknown"
        # plan A-1: chosen again from the current list, the forced send goes to the new choice, checked
        stale = send(s.manager, s, other["id"], force=True, to=[EMAIL], cc=[MERT])
        assert stale.status_code == 409 and code(stale) == "RECIPIENTS_CHANGED"
        again = send(s.manager, s, other["id"], force=True, to=[EMAIL], cc=[AYSE])
        assert again.status_code == 200, again.text
        msg = parsed(g.sent[1])
        assert (addrs(msg["To"]), addrs(msg["Cc"])) == ([EMAIL], [AYSE])
        assert (again.json()["draft"]["sentTo"], again.json()["draft"]["sentCc"]) == ([EMAIL], [AYSE])
        # a forced send still needs the unknown state
        third = approved_email(s)
        assert code(send(s.manager, s, third["id"], force=True, to=[EMAIL], cc=[])) == "DRAFT_NOT_UNKNOWN"


def test_recipients_never_logged(
    api_client: TestClient, db_session: Session, fixed_now, caplog: pytest.LogCaptureFixture
):
    """PB-5, CB-8: no address or name of a recipient in a log line or a refusal."""
    caplog.set_level(logging.DEBUG)
    with fake_ai(), fake_gmail() as g:
        s, d = linked((AYSE, "Ayşe Yılmaz — PR"), (MERT, "Mert Kaya"))
        refusals = [
            send(s.manager, s, d["id"], to=["yabanci.kisi@ornek.com"], cc=[]),
            send(s.manager, s, d["id"], to=[AYSE], cc=[AYSE]),
            send(s.manager, s, d["id"], to=[], cc=[MERT]),
        ]
        for r in refusals:
            assert r.status_code >= 400
            for value in ("yabanci.kisi", "ayse@", "mert@", "Ayşe", "Mert Kaya"):
                assert value not in r.text, (value, r.text)
        g.send_error = "GMAIL_REJECTED"
        send(s.manager, s, d["id"], to=[AYSE], cc=[MERT])
        g.send_error = None
        assert send(s.manager, s, d["id"], to=[AYSE], cc=[MERT]).status_code == 200
    for value in ("yabanci.kisi", "ayse@", "mert@", "gizli.kisi", "Ayşe", "Mert Kaya"):
        assert value not in caplog.text, value
