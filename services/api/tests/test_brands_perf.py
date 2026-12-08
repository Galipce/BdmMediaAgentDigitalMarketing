"""Spec 0012 AC-10 (plan R-6): the list of a workspace with 500 brands answers within one second."""

import time
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.brand_rules import name_key
from app.clock import now_utc
from app.models import Brand, generate_uuid7
from tests.org_flow import create_workspace, owner_client


def test_list_500_under_one_second(api_client: TestClient, db_session: Session, fixed_now):
    owner = owner_client()
    ws = create_workspace(owner, "thedidivibe")
    now = now_utc()
    stages = ("candidate", "contacted", "negotiating", "agreed", "completed", "declined")
    db_session.add_all(
        Brand(
            id=generate_uuid7(),
            workspace_id=ws["id"],
            name=f"Marka {i:03d}",
            name_key=name_key(f"Marka {i:03d}"),
            instagram=f"marka{i:03d}",
            instagram_key=f"marka{i:03d}",
            category="Kozmetik",
            note="n" * 500,
            stage=stages[i % 6],
            created_at=now,
            updated_at=now - timedelta(minutes=i),
        )
        for i in range(500)
    )
    db_session.commit()
    base = f"/api/workspaces/{ws['id']}/brands"
    owner.get(base)  # warm the connection pool
    started = time.perf_counter()
    resp = owner.get(base)
    elapsed = time.perf_counter() - started
    assert resp.status_code == 200
    brands = resp.json()["brands"]
    assert len(brands) == 500
    assert brands[0]["name"] == "Marka 000" and brands[-1]["name"] == "Marka 499"  # newest change first
    assert elapsed < 1.0, elapsed
