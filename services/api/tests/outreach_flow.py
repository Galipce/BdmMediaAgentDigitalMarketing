"""Shared steps for spec 0013 tests (not a test module): a fake AI client in place of ai-engine, and a
creator workspace with a brand and members in every role."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.ai_client import AIFailure, get_ai_client
from app.main import app
from tests.org_flow import active_member, create_workspace, owner_client

EMAIL = "gizli.kisi@lavanta-ornek.com"
NOTE = "GIZLI-NOT-7731 telefonu 0555"
EMAIL_TEXT = {"subject": "Yaz koleksiyonu için iş birliği", "body": "Merhaba Lavanta Kozmetik ekibi,\n\nthedidivibe ekibi"}


class FakeAI:
    """Records every payload; answers `result`, or raises `error`; can hold a call until released."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.result: dict[str, str] = dict(EMAIL_TEXT)
        self.error: str | None = None
        self.gate: threading.Event | None = None
        self.entered = threading.Event()

    def draft(self, payload: dict[str, Any]) -> dict[str, str]:
        self.payloads.append(payload)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.error:
            raise AIFailure(self.error)
        return dict(self.result)


@contextmanager
def fake_ai() -> Iterator[FakeAI]:
    fake = FakeAI()
    app.dependency_overrides[get_ai_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_ai_client, None)


class Setup:
    def __init__(self, description: str = "Günlük yaşam ve bakım rutinleri üzerine kısa videolar.") -> None:
        self.owner: TestClient = owner_client()
        self.ws = create_workspace(self.owner, "thedidivibe", description=description)
        self.editor, _ = active_member(self.owner, "mert@ornek.com", [(self.ws["id"], "editor")])
        self.manager, _ = active_member(self.owner, "ayse@ornek.com", [(self.ws["id"], "manager")])
        self.viewer, _ = active_member(self.owner, "izleyici@ornek.com", [(self.ws["id"], "viewer")])
        brand = self.owner.post(
            f"/api/workspaces/{self.ws['id']}/brands",
            json={
                "name": "Lavanta Kozmetik",
                "instagram": "lavantakozmetik",
                "email": EMAIL,
                "website": "https://lavanta-ornek.com",
                "category": "Kozmetik",
                "note": NOTE,
            },
        ).json()["brand"]
        self.brand_id = brand["id"]
        self.base = f"/api/workspaces/{self.ws['id']}/brands/{self.brand_id}/drafts"

    def generate(self, client: TestClient | None = None, **body: Any):
        return (client or self.editor).post(self.base, json={"channel": "email", **body})

    def draft(self, **body: Any) -> dict[str, Any]:
        resp = self.generate(**body)
        assert resp.status_code == 201, resp.text
        return resp.json()["draft"]
