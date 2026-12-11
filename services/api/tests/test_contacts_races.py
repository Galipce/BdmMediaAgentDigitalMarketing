"""Spec 0015 CB-2 / G-6: two contact changes at the same moment never make a sixth contact and never
save one address twice. Both requests queue on the brand row (held on another connection), then race."""

import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import BrandContact
from tests.contacts_flow import Setup, add, contacts


def _waiters(conn) -> int:
    count = conn.execute(
        text("SELECT count(DISTINCT pid) FROM pg_locks WHERE NOT granted AND pid <> pg_backend_pid()")
    ).scalar_one()
    conn.rollback()
    return count


def _race(s: Setup, bodies: list[tuple[TestClient, str]]) -> list[tuple[int, str]]:
    engine = get_engine()
    holder = engine.connect()
    tx = holder.begin()
    holder.execute(text("SELECT id FROM brands WHERE id = :b FOR UPDATE"), {"b": s.brand_id})
    results: list[tuple[int, str]] = []

    def run(client: TestClient, address: str) -> None:
        r = add(client, s, address)
        results.append((r.status_code, r.json().get("error", {}).get("code", "ok")))

    threads = [threading.Thread(target=run, args=b) for b in bodies]
    for t in threads:
        t.start()
    watcher = engine.connect()
    deadline = time.monotonic() + 10
    waiting = 0
    while waiting < len(bodies) and time.monotonic() < deadline:
        waiting = _waiters(watcher)
        time.sleep(0.02)
    watcher.close()
    assert waiting >= len(bodies), "every add must be waiting on the brand row"
    tx.rollback()
    holder.close()
    for t in threads:
        t.join(15)
    return sorted(results)


def test_two_concurrent_adds_never_six(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    for i in range(3):
        assert add(s.editor, s, f"k{i}@lavanta-ornek.com").status_code == 201
    assert len(contacts(s)) == 4
    results = _race(s, [(s.editor, "bes@lavanta-ornek.com"), (s.manager, "alti@lavanta-ornek.com")])
    assert results == [(201, "ok"), (409, "CONTACT_LIMIT")], results
    assert db_session.query(BrandContact).filter(BrandContact.brand_id == s.brand_id).count() == 5


def test_concurrent_same_email_once(api_client: TestClient, db_session: Session, fixed_now):
    s = Setup()
    results = _race(s, [(s.editor, "ayse@lavanta-ornek.com"), (s.manager, " AYSE@lavanta-ornek.com ")])
    assert results == [(201, "ok"), (409, "CONTACT_EMAIL_TAKEN")], results
    keys = [c.email_key for c in db_session.query(BrandContact).filter(BrandContact.brand_id == s.brand_id)]
    assert sorted(keys) == ["ayse@lavanta-ornek.com", "gizli.kisi@lavanta-ornek.com"]
