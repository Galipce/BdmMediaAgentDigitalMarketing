"""Shared steps for spec 0019 tests (not a test module): a fake ai-engine for the proposal, and a creator
company whose Instagram is connected and analysed through the real routes, with a brand carrying the
three proposal fields (and a note and a contact that must never reach the model)."""

import threading
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import Any

from app.ai_client import AIFailure, get_proposal_ai_client
from app.main import app
from tests.instagram_flow import FakeCreatorAI, FakeInstagram, analysis_url, connect, fake_creator_ai, fake_instagram
from tests.outreach_flow import FakeAI, Setup, fake_ai

PRODUCT = "Vegan cilt bakım serisi; serum ve nemlendirici"
AUDIENCE = "25–34 yaş, şehirde yaşayan, sade rutin arayan kadınlar"
TONE = "Samimi, bilimsel ama sade; hayvan deneyi yok"

GOOD = {
    "fit": "Kitlenin %46'sı 25–34 yaşta ve %71'i kadın; markanın hedef kitlesiyle örtüşüyor.",
    "ideas": [
        {"title": "3 adımlık sabah rutini", "detail": "Serumu gerçek bir sabah akışında göster."},
        {"title": "İçindekiler okuma", "detail": "Etiketi birlikte oku; vegan ne demek."},
        {"title": "4 hafta sonra", "detail": "Aynı ışıkta önce/sonra, abartısız."},
    ],
    "format": "4 haftada 3 Reels/video + 1 carousel",
    "metrics": ["Gönderi başına etkileşim", "Kaydetme sayısı", "Profil ziyareti"],
}


class FakeProposalAI:
    """Records every payload; answers `answer` (GOOD by default), or raises `error`; can hold a call
    until released, or sleep."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.timeouts: list[float] = []
        self.answer: Any = None
        self.error: str | None = None
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self.sleep = 0.0

    def propose(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        self.payloads.append(payload)
        self.timeouts.append(timeout)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.sleep:
            time.sleep(self.sleep)
        if self.error:
            raise AIFailure(self.error)
        return json_copy(GOOD if self.answer is None else self.answer)


def json_copy(value: Any) -> Any:
    import json

    return json.loads(json.dumps(value))


@contextmanager
def fake_proposal_ai() -> Iterator[FakeProposalAI]:
    fake = FakeProposalAI()
    app.dependency_overrides[get_proposal_ai_client] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.pop(get_proposal_ai_client, None)


@dataclass
class World:
    s: Setup
    ig: FakeInstagram
    analysis_ai: FakeCreatorAI
    ai: FakeProposalAI
    draft_ai: FakeAI

    @property
    def ws_id(self) -> str:
        return self.s.ws["id"]

    def url(self, brand_id: str | None = None) -> str:
        return f"/api/workspaces/{self.ws_id}/brands/{brand_id or self.s.brand_id}/proposal"

    def prepare(self, client: Any = None, brand_id: str | None = None):
        return (client or self.s.editor).post(self.url(brand_id))

    def read(self, client: Any = None, brand_id: str | None = None) -> dict[str, Any]:
        resp = (client or self.s.viewer).get(self.url(brand_id))
        assert resp.status_code == 200, resp.text
        return resp.json()

    def analyse(self) -> None:
        resp = self.s.editor.post(analysis_url(self.ws_id))
        assert resp.status_code == 200, resp.text

    def add_brand(self, name: str) -> str:
        resp = self.s.editor.post(f"/api/workspaces/{self.ws_id}/brands", json={"name": name})
        assert resp.status_code == 201, resp.text
        return resp.json()["brand"]["id"]


@contextmanager
def world(*, analysed: bool = True) -> Iterator[World]:
    """Fakes for Instagram, the analysis, the proposal and the drafts; the brand gets the three fields."""
    with ExitStack() as stack:
        ig = stack.enter_context(fake_instagram())
        analysis_ai = stack.enter_context(fake_creator_ai())
        ai = stack.enter_context(fake_proposal_ai())
        draft_ai = stack.enter_context(fake_ai())
        s = Setup()
        resp = s.editor.patch(
            f"/api/workspaces/{s.ws['id']}/brands/{s.brand_id}",
            json={"product": PRODUCT, "audience": AUDIENCE, "tone": TONE},
        )
        assert resp.status_code == 200, resp.text
        w = World(s, ig, analysis_ai, ai, draft_ai)
        connect(s.manager, w.ws_id)
        if analysed:
            w.analyse()
        yield w


def shape(value: Any) -> Any:
    """The key structure of a JSON value (lists by their first item)."""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shape(value[0])] if value else []
    return None
