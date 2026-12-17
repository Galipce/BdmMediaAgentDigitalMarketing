"""Shared steps for spec 0020 tests (not a test module): a fake ai-engine for brand discovery on top of the
0019 world (a creator company whose Instagram is connected and analysed through the real routes). The
fake analysis names the categories "Kahvaltılık ürünler", "Kahve" and "Mutfak gereçleri"."""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from app.ai_client import AIFailure, get_discovery_ai_client
from app.main import app
from tests.proposal_flow import World, json_copy, world

CATEGORIES = ["Kahvaltılık ürünler", "Kahve", "Mutfak gereçleri"]

FOUND = {
    "brands": [
        {
            "name": "Kahve Durağı",
            "instagram": "kahveduragi",
            "website": "https://kahveduragi.example",
            "why": "Türkiye'de üretilen filtre kahve; creator iş birlikleri yapıyor.",
            "sources": ["https://kahveduragi.example/hakkimizda"],
        },
        {
            "name": "Sabah Çekirdek",
            "instagram": None,
            "website": "https://sabahcekirdek.example",
            "why": "Kahvaltıyla eşleşen öğütülmüş kahve serisi.",
            "sources": ["https://sabahcekirdek.example", "https://haber.example/sabah"],
        },
    ]
}


class FakeDiscoveryAI:
    """Records every payload; answers `answer` (FOUND by default), or raises `error`; can hold a call
    until released, or sleep."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []
        self.timeouts: list[float] = []
        self.answer: Any = None
        self.error: str | None = None
        self.gate: threading.Event | None = None
        self.entered = threading.Event()
        self.sleep = 0.0

    def discover(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        self.payloads.append(payload)
        self.timeouts.append(timeout)
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.sleep:
            time.sleep(self.sleep)
        if self.error:
            raise AIFailure(self.error)
        return json_copy(FOUND if self.answer is None else self.answer)


@dataclass
class DiscoveryWorld:
    w: World
    ai: FakeDiscoveryAI

    @property
    def ws_id(self) -> str:
        return self.w.ws_id

    @property
    def url(self) -> str:
        return f"/api/workspaces/{self.ws_id}/creator/discovery"

    def search(self, category: Any = "Kahve", client: Any = None):
        return (client or self.w.s.editor).post(self.url, json={"category": category})

    def read(self, client: Any = None) -> dict[str, Any]:
        resp = (client or self.w.s.viewer).get(self.url)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def category(self, name: str, client: Any = None) -> dict[str, Any]:
        return next(c for c in self.read(client)["categories"] if c["category"] == name)

    def reanalyse(self, categories: list[str]) -> None:
        """A new analysis of the same account naming other categories (R-7)."""
        first = self.w.analysis_ai.payloads[0]
        ranks = sorted(p["rank"] for p in first["posts"] if p["rank"] is not None)
        self.w.analysis_ai.answer = {
            "niche": "Ev yapımı kahvaltı ve hafta sonu keşifleri.",
            "topics": ["Kahvaltı tarifleri", "Mekân önerileri"],
            "tone": "Samimi ve kısa cümleli.",
            "audience": "Genç yetişkin, büyük şehirlerde.",
            "categories": categories,
            "topPosts": [{"rank": r, "why": f"Sıra {r}: güçlü açılış."} for r in ranks],
        }
        self.w.analyse()


@contextmanager
def discovery_world(*, analysed: bool = True) -> Iterator[DiscoveryWorld]:
    with world(analysed=analysed) as w:
        fake = FakeDiscoveryAI()
        app.dependency_overrides[get_discovery_ai_client] = lambda: fake
        try:
            yield DiscoveryWorld(w, fake)
        finally:
            app.dependency_overrides.pop(get_discovery_ai_client, None)
