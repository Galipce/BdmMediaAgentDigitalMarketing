"""Spec 0013 AC-4 (text limits), AC-5 (edit, frozen approval, duplicate), AC-6 (approval) and AC-10
(delete unapproved only)."""

import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import OutreachDraft
from tests.org_flow import code
from tests.outreach_flow import Setup, fake_ai


@pytest.mark.parametrize(
    ("channel", "body", "ok"),
    [
        ("email", {"subject": "K"}, True),
        ("email", {"subject": "k" * 150, "body": "m" * 5000}, True),
        ("email", {"subject": "  "}, False),
        ("email", {"subject": "k" * 151}, False),
        ("email", {"body": "m" * 5001}, False),
        ("email", {"body": ""}, False),
        ("dm", {"body": "m" * 1000}, True),
        ("dm", {"body": "m" * 1001}, False),
        ("dm", {"subject": "Konu"}, False),
        ("email", {"body": None}, False),
        ("email", {"body": 5}, False),
        ("email", {"body": "a\x00b"}, False),
        ("email", {"unknown": "x"}, False),
    ],
)
def test_field_limits(api_client: TestClient, db_session: Session, fixed_now, channel, body, ok):
    with fake_ai() as ai:
        s = Setup()
        if channel == "dm":
            ai.result = {"subject": "", "body": "Merhaba"}
        draft = s.draft(channel=channel)
        resp = s.editor.patch(f"{s.base}/{draft['id']}", json=body)
        if ok:
            assert resp.status_code == 200, resp.text
        else:
            assert (resp.status_code, code(resp)) == (422, "VALIDATION_FAILED"), resp.text
            assert s.editor.get(f"{s.base}/{draft['id']}").json()["draft"]["version"] == 1


def test_generate_rejections(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        for body in (
            {},
            {"channel": "sms"},
            {"channel": "email", "language": "de"},
            {"channel": None},
            {"channel": "email", "language": None},
            {"channel": "email", "instruction": "a" * 501},
            {"channel": "email", "instruction": None},
            {"channel": "email", "stage": "agreed"},
        ):
            resp = s.editor.post(s.base, json=body)
            assert (resp.status_code, code(resp)) == (422, "VALIDATION_FAILED"), body
        assert s.generate(instruction="a" * 500).status_code == 201
        assert len(ai.payloads) == 1


def test_edit_last_save_wins(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}"
        assert s.editor.patch(path, json={"body": "Mert'in metni"}).json()["draft"]["version"] == 2
        last = s.manager.patch(path, json={"body": "Ayşe'nin metni"}).json()["draft"]
        assert (last["body"], last["version"]) == ("Ayşe'nin metni", 3)
        # a save that changes nothing keeps the version (an approval in flight stays valid)
        assert s.editor.patch(path, json={"body": "Ayşe'nin metni"}).json()["draft"]["version"] == 3


def test_approved_is_frozen(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}"
        approved = s.manager.post(f"{path}/approve", json={"expectedVersion": 1}).json()["draft"]
        assert (approved["status"], approved["approvedBy"]) == ("approved", "ayse@ornek.com")
        assert approved["approvedAt"] is not None
        for resp in (s.editor.patch(path, json={"body": "değişti"}), s.editor.delete(path), s.owner.post(f"{path}/approve", json={"expectedVersion": 1})):
            assert (resp.status_code, code(resp)) == (409, "DRAFT_APPROVED")
        assert s.editor.get(path).json()["draft"]["body"] == draft["body"]


def test_duplicate_makes_draft_without_ai(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai() as ai:
        s = Setup()
        draft = s.draft()
        s.manager.post(f"{s.base}/{draft['id']}/approve", json={"expectedVersion": 1})
        copy = s.editor.post(f"{s.base}/{draft['id']}/duplicate")
        assert copy.status_code == 201
        c = copy.json()["draft"]
        assert (c["status"], c["version"], c["subject"], c["body"], c["createdBy"]) == (
            "draft", 1, draft["subject"], draft["body"], "mert@ornek.com",
        )
        assert c["id"] != draft["id"]
        assert len(ai.payloads) == 1
        assert s.editor.get(s.base).json()["quota"]["used"] == 1


def test_only_manager_approves(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}/approve"
        for client in (s.editor, s.viewer):
            resp = client.post(path, json={"expectedVersion": 1})
            assert (resp.status_code, code(resp)) == (403, "ROLE_FORBIDDEN")
        for bad in ({}, {"expectedVersion": 0}, {"expectedVersion": "1"}, {"expectedVersion": None}):
            assert code(s.manager.post(path, json=bad)) == "VALIDATION_FAILED"
        assert s.owner.post(path, json={"expectedVersion": 1}).json()["draft"]["approvedBy"] == "sahip@ornek.com"


def test_stale_version_rejected(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}"
        s.editor.patch(path, json={"body": "Mart başında görüşelim."})
        stale = s.manager.post(f"{path}/approve", json={"expectedVersion": 1})
        assert (stale.status_code, code(stale)) == (409, "DRAFT_CHANGED")
        current = stale.json()["error"]["details"][0]["draft"]
        assert (current["body"], current["version"], current["status"]) == ("Mart başında görüşelim.", 2, "draft")
        assert s.manager.post(f"{path}/approve", json={"expectedVersion": 2}).json()["draft"]["body"] == "Mart başında görüşelim."


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_concurrent_edit_and_approve(api_client: TestClient, db_session: Session, fixed_now):
    """An edit and an approval of version 1 arrive together: whichever takes the row first, the approved
    text is always the text the approver saw (R-5)."""
    import time

    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}"
        engine = get_engine()
        holder = engine.connect()
        tx = holder.begin()
        holder.execute(text("SELECT id FROM outreach_drafts WHERE id = :i FOR UPDATE"), {"i": draft["id"]})
        results: dict[str, int] = {}
        edit = threading.Thread(target=lambda: results.__setitem__("edit", s.editor.patch(path, json={"body": "Sonradan değişti."}).status_code))
        approve = threading.Thread(target=lambda: results.__setitem__("approve", s.manager.post(f"{path}/approve", json={"expectedVersion": 1}).status_code))
        edit.start()
        approve.start()
        watcher = engine.connect()
        deadline = time.monotonic() + 10
        while _lock_waiters(watcher) < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        waiting = _lock_waiters(watcher)
        watcher.close()
        tx.rollback()
        holder.close()
        edit.join(10)
        approve.join(10)
        # without both requests queued on the row the test proves nothing (VERIFY round 1 F-1)
        assert waiting >= 2
        db_session.expire_all()
        final = db_session.get(OutreachDraft, draft["id"])
        assert final is not None
        if final.status == "approved":
            assert final.body == draft["body"] and results["edit"] == 409
        else:
            assert final.body == "Sonradan değişti." and results["approve"] == 409


def test_edit_queued_first_then_approval_of_old_version_rejected(api_client: TestClient, db_session: Session, fixed_now):
    """Deterministic order (VERIFY round 1 F-1): the edit queues on the row before the approval of version 1.
    The edit lands first, so the approval must re-read the row under its lock and answer DRAFT_CHANGED;
    an approval that read without the lock would approve the new text the approver never saw (R-5)."""
    import time

    with fake_ai():
        s = Setup()
        draft = s.draft()
        path = f"{s.base}/{draft['id']}"
        engine = get_engine()
        holder = engine.connect()
        tx = holder.begin()
        holder.execute(text("SELECT id FROM outreach_drafts WHERE id = :i FOR UPDATE"), {"i": draft["id"]})
        watcher = engine.connect()

        def wait_for(n: int) -> int:
            deadline = time.monotonic() + 10
            while _lock_waiters(watcher) < n and time.monotonic() < deadline:
                time.sleep(0.02)
            return _lock_waiters(watcher)

        results: dict[str, object] = {}
        edit = threading.Thread(target=lambda: results.__setitem__("edit", s.editor.patch(path, json={"body": "Sonradan değişti."})))
        approve = threading.Thread(target=lambda: results.__setitem__("approve", s.manager.post(f"{path}/approve", json={"expectedVersion": 1})))
        edit.start()
        first = wait_for(1)
        approve.start()
        both = wait_for(2)
        watcher.close()
        tx.rollback()
        holder.close()
        edit.join(10)
        approve.join(10)
        assert (first, both) == (1, 2)
        edit_resp, approve_resp = results["edit"], results["approve"]
        assert edit_resp.status_code == 200  # type: ignore[attr-defined]
        assert (approve_resp.status_code, code(approve_resp)) == (409, "DRAFT_CHANGED")  # type: ignore[attr-defined]
        db_session.expire_all()
        final = db_session.get(OutreachDraft, draft["id"])
        assert final is not None
        assert (final.status, final.body, final.version) == ("draft", "Sonradan değişti.", 2)


def test_delete_unapproved_only(api_client: TestClient, db_session: Session, fixed_now):
    with fake_ai():
        s = Setup()
        a, b = s.draft(), s.draft()
        assert s.editor.delete(f"{s.base}/{a['id']}").status_code == 204
        s.manager.post(f"{s.base}/{b['id']}/approve", json={"expectedVersion": 1})
        resp = s.manager.delete(f"{s.base}/{b['id']}")
        assert (resp.status_code, code(resp)) == (409, "DRAFT_APPROVED")
        assert [d.id for d in db_session.query(OutreachDraft).all()] == [b["id"]]
        # a deleted draft does not give its slot back (the dialog says so)
        assert s.editor.get(s.base).json()["quota"]["used"] == 2
