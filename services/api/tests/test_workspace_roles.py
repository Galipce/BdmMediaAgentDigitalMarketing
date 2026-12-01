"""Spec 0010 AC-5: what Yönetici, Editör and İzleyici may do in a workspace; the owner's role is fixed."""

import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clock import now_utc
from app.db import get_engine
from app.models import WorkspaceMember
from tests.org_flow import OWNER_EMAIL, OWNER_PASSWORD, active_member, code, create_workspace, login, owner_client

# (actor role, action) -> expected (status, code); None = allowed
MATRIX = {
    ("manager", "list_members"): None,
    ("manager", "add"): None,
    ("manager", "change"): None,
    ("manager", "remove"): None,
    ("editor", "list_members"): (403, "ROLE_FORBIDDEN"),
    ("editor", "add"): (403, "ROLE_FORBIDDEN"),
    ("editor", "change"): (403, "ROLE_FORBIDDEN"),
    ("editor", "remove"): (403, "ROLE_FORBIDDEN"),
    ("viewer", "list_members"): (403, "ROLE_FORBIDDEN"),
    ("viewer", "add"): (403, "ROLE_FORBIDDEN"),
    ("viewer", "change"): (403, "ROLE_FORBIDDEN"),
    ("viewer", "remove"): (403, "ROLE_FORBIDDEN"),
}


@pytest.mark.parametrize(("actor_role", "action"), sorted(MATRIX))
def test_role_matrix(api_client: TestClient, db_session: Session, actor_role: str, action: str):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    actor, _ = active_member(owner, "aktor@ornek.com", [(ws["id"], actor_role)])
    _, target_in = active_member(owner, "hedef@ornek.com", [(ws["id"], "viewer")])
    _, outsider = active_member(owner, "disarida@ornek.com")
    base = f"/api/workspaces/{ws['id']}/members"

    if action == "list_members":
        resp = actor.get(base)
    elif action == "add":
        resp = actor.put(f"{base}/{outsider}", json={"role": "editor"})
    elif action == "change":
        resp = actor.put(f"{base}/{target_in}", json={"role": "manager"})
    else:
        resp = actor.delete(f"{base}/{target_in}")

    expected = MATRIX[(actor_role, action)]
    if expected is None:
        assert resp.status_code in (200, 204), resp.text
    else:
        assert (resp.status_code, code(resp)) == expected

    roles = {r.user_id: r.role for r in db_session.query(WorkspaceMember).all()}
    if expected is not None:  # a rejected request changes nothing
        assert roles.get(target_in) == "viewer" and outsider not in roles
    elif action == "add":
        assert roles[outsider] == "editor"
    elif action == "change":
        assert roles[target_in] == "manager"
    elif action == "remove":
        assert target_in not in roles


def test_manager_sees_members_and_candidates(api_client: TestClient):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    manager, _ = active_member(owner, "yonetici@ornek.com", [(ws["id"], "manager")])
    active_member(owner, "aday@ornek.com")
    data = manager.get(f"/api/workspaces/{ws['id']}/members").json()
    assert {(m["email"], m["role"], m["isOwner"]) for m in data["members"]} == {
        ("sahip@ornek.com", "manager", True),
        ("yonetici@ornek.com", "manager", False),
    }
    assert [c["email"] for c in data["candidates"]] == ["aday@ornek.com"]


def test_owner_role_protected(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    manager, _ = active_member(owner, "yonetici@ornek.com", [(ws["id"], "manager")])
    owner_id = owner.get("/api/me").json()["user"]["id"]
    for c in (manager, owner):
        for resp in (
            c.put(f"/api/workspaces/{ws['id']}/members/{owner_id}", json={"role": "viewer"}),
            c.delete(f"/api/workspaces/{ws['id']}/members/{owner_id}"),
        ):
            assert resp.status_code == 403 and code(resp) == "OWNER_PROTECTED"
    removed = owner.delete(f"/api/org/members/{owner_id}")
    assert removed.status_code == 403 and code(removed) == "OWNER_PROTECTED"
    me = owner.get("/api/me").json()
    assert me["user"]["isOwner"] is True and me["workspaces"][0]["role"] == "manager"


def test_manager_cannot_open_accounts_or_workspaces(api_client: TestClient, db_session: Session):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    manager, _ = active_member(owner, "yonetici@ornek.com", [(ws["id"], "manager")])
    acc = manager.post("/api/org/members", json={"email": "yeni@ornek.com", "temporaryPassword": "geciciSifre123"})
    assert acc.status_code == 403 and code(acc) == "OWNER_ONLY"
    new_ws = manager.post("/api/workspaces", json={"name": "Yeni", "kind": "creator"})
    assert new_ws.status_code == 403 and code(new_ws) == "OWNER_ONLY"
    # a member the organization does not have cannot be given a role
    ghost = manager.put(f"/api/workspaces/{ws['id']}/members/00000000-0000-7000-8000-000000000000", json={"role": "viewer"})
    assert ghost.status_code == 404 and code(ghost) == "MEMBER_NOT_FOUND"


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_concurrent_first_grants_one_row_no_error(api_client: TestClient, db_session: Session):
    """Review round 2 L-D: two first grants to the same member at the same moment both succeed and leave
    one membership row, never a 500. The test inserts the same row on its own connection without
    committing, waits until both requests are blocked on it, then rolls it back (the 0009 concurrency
    pattern). A read-then-insert grant lets both requests see "no row" and the second insert fails on the
    primary key; the atomic upsert makes the second request update the first one's row."""
    owner = owner_client()
    second_owner = login(OWNER_EMAIL, OWNER_PASSWORD)
    ws = create_workspace(owner, "thedidivibe")
    _, member_id = active_member(owner, "ece@ornek.com")
    path = f"/api/workspaces/{ws['id']}/members/{member_id}"

    engine = get_engine()
    holder = engine.connect()
    tx = holder.begin()
    holder.execute(
        text("INSERT INTO workspace_members (workspace_id, user_id, role, created_at) VALUES (:w, :u, 'viewer', :t)"),
        {"w": ws["id"], "u": member_id, "t": now_utc()},
    )
    results: list = [None, None]
    calls = [lambda: owner.put(path, json={"role": "editor"}), lambda: second_owner.put(path, json={"role": "manager"})]

    def run(i: int) -> None:
        results[i] = calls[i]()

    threads = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(2)]
    watcher = engine.connect()
    try:
        for t in threads:
            t.start()
        deadline = time.monotonic() + 20
        while _lock_waiters(watcher) < 2:
            assert time.monotonic() < deadline, f"requests never blocked on the row; results={results}"
            time.sleep(0.05)
    finally:
        tx.rollback()
        holder.close()
        watcher.close()
    for t in threads:
        t.join(timeout=20)
        assert not t.is_alive()

    assert [r.status_code for r in results] == [200, 200], [r.text for r in results]
    rows = db_session.query(WorkspaceMember).filter_by(workspace_id=ws["id"], user_id=member_id).all()
    assert len(rows) == 1
    assert rows[0].role in ("editor", "manager")
