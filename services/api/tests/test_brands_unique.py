"""Spec 0012 AC-4: one name and one Instagram handle per workspace (R-5)."""

import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.brand_rules import name_key
from app.clock import now_utc
from app.db import get_engine
from app.models import Brand
from tests.org_flow import OWNER_EMAIL, OWNER_PASSWORD, code, create_workspace, login, owner_client


def test_same_name_or_handle_rejected(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"
    first = owner.post(base, json={"name": "IŞIK Optik", "instagram": "isikoptik"}).json()["brand"]
    other = owner.post(base, json={"name": "Kuzey Kahve"}).json()["brand"]

    for body, field in (
        ({"name": "  ışık optik "}, "name"),  # Turkish case and spaces
        ({"name": "Işık Optik"}, "name"),
        ({"name": "Başka", "instagram": "@IsikOptik"}, "instagram"),  # @ and case
    ):
        resp = owner.post(base, json=body)
        assert resp.status_code == 409 and code(resp) == "BRAND_TAKEN", body
        d = resp.json()["error"]["details"][0]
        assert (d["field"], d["brandId"], d["brandName"]) == (field, first["id"], "IŞIK Optik")

    # editing into a clash is refused the same way; editing a brand to its own name is fine
    clash = owner.patch(f"{base}/{other['id']}", json={"instagram": "ISIKOPTIK"})
    assert clash.status_code == 409 and code(clash) == "BRAND_TAKEN"
    assert owner.patch(f"{base}/{first['id']}", json={"name": "ışık optik"}).status_code == 200
    assert db_session.query(Brand).count() == 2


def test_other_workspace_same_brand(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    a = create_workspace(owner, "thedidivibe")
    b = create_workspace(owner, "ikinci creator")
    for ws in (a, b):
        resp = owner.post(f"/api/workspaces/{ws['id']}/brands", json={"name": "Lavanta", "instagram": "lavanta"})
        assert resp.status_code == 201, resp.text
    assert db_session.query(Brand).count() == 2


def _lock_waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def test_concurrent_adds_one_row(api_client: TestClient, db_session: Session, fixed_now):
    """Two identical adds at the same moment leave one brand and answer 201 + 409, never a 500. A row with
    the same key is held uncommitted on another connection until both requests wait on the unique index
    (the 0009/0010 concurrency pattern), then rolled back."""
    owner = owner_client()
    second = login(OWNER_EMAIL, OWNER_PASSWORD)
    ws = create_workspace(owner, "thedidivibe")
    base = f"/api/workspaces/{ws['id']}/brands"

    engine = get_engine()
    holder = engine.connect()
    tx = holder.begin()
    holder.execute(
        text(
            "INSERT INTO brands (id, workspace_id, name, name_key, stage, created_at, updated_at) "
            "VALUES ('00000000-0000-7000-8000-00000000000a', :w, 'Lavanta', :k, 'candidate', :t, :t)"
        ),
        {"w": ws["id"], "k": name_key("Lavanta"), "t": now_utc()},
    )
    results: list = [None, None]
    calls = [lambda: owner.post(base, json={"name": "Lavanta"}), lambda: second.post(base, json={"name": "lavanta"})]

    def run(i: int) -> None:
        results[i] = calls[i]()

    threads = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(2)]
    watcher = engine.connect()
    try:
        for t in threads:
            t.start()
        deadline = time.monotonic() + 20
        while _lock_waiters(watcher) < 2:
            assert time.monotonic() < deadline, f"requests never blocked; results={results}"
            time.sleep(0.05)
    finally:
        tx.rollback()
        holder.close()
        watcher.close()
    for t in threads:
        t.join(timeout=20)
        assert not t.is_alive()

    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    assert [code(r) for r in results if r.status_code == 409] == ["BRAND_TAKEN"]
    assert db_session.query(Brand).count() == 1
