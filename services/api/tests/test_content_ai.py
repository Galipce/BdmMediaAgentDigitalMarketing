"""Spec 0023 (plan 0023 step 4): the AI preparation of a draft — caption and hashtags, only the allowed
fields reach ai-engine, hand edits are never lost unasked, 30 a day, one at a time, 60 seconds, a failure
costs nothing, a result is dropped when the draft changed meanwhile (AC-3, AC-4, AC-5; M-9)."""

import base64
import json
import time
from pathlib import Path
from typing import Any

import pytest

import app.routes_content as routes
from app.ai_client import AIFailure, get_content_ai_client
from app.db import get_session_factory
from app.main import app
from app.models import ContentDailyUsage
from app.outreach_rules import turkey_day
from app.clock import now_utc
from tests.content_flow import Company, draft_body, media

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "content-caption-request.json"
REQUEST: dict[str, Any] = json.loads(CONTRACT.read_text(encoding="utf-8"))
ANSWER = {"caption": "Sabahın en güzel sesi: tavada cızırdayan menemen.", "hashtags": ["menemen", "#kahvaltı", "#haftasonu"]}
JPEG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 60).decode()


class FakeContentAI:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.answer: dict[str, Any] = ANSWER
        self.error: str | None = None
        self.during: Any = None  # a callable run while "the model thinks"
        self.sleep = 0.0

    def caption(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        self.calls.append(payload)
        if self.during:
            self.during()
        if self.sleep:
            time.sleep(self.sleep)
        if self.error:
            raise AIFailure(self.error)
        return self.answer


@pytest.fixture
def ai():
    fake = FakeContentAI()
    app.dependency_overrides[get_content_ai_client] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_content_ai_client, None)


def _draft(c: Company, kind: str = "post", **kw: Any) -> dict[str, Any]:
    ids = [media(c.id, kind="video", seconds=20.0)] if kind == "reels" else [media(c.id)]
    resp = c.editor.post(c.url("content"), json=draft_body(ids, kind=kind, **kw))
    assert resp.status_code == 201, resp.text
    return resp.json()["item"]


def _prepare(c: Company, item: dict[str, Any], client=None, **body: Any):
    return (client or c.editor).post(c.url(f"content/{item['id']}/prepare"), json={"images": [JPEG], **body})


def test_prepare_caption_and_tags(api_client, ai):
    """AC-3: caption + normalised hashtags written to the draft; version grows; one slot used."""
    c = Company()
    item = _draft(c)
    resp = _prepare(c, item)
    assert resp.status_code == 200, resp.text
    got = resp.json()["item"]
    assert got["caption"] == ANSWER["caption"] and got["hashtags"] == ["#menemen", "#kahvaltı", "#haftasonu"]
    assert got["version"] == item["version"] + 1 and got["captionEdited"] is False
    assert resp.json()["remainingToday"] == 29
    assert c.viewer.post(c.url(f"content/{item['id']}/prepare"), json={"images": []}).status_code == 403


def test_payload_only_allowed_fields(api_client, ai):
    """R-4: the body is exactly the contract's (shared with ai-engine's test)."""
    c = Company("Badem Kahvaltı & Gözleme Evi")
    c.manager.put(c.url("brand-voice"), json=REQUEST["brandVoice"])
    item = _draft(c, kind="reels", note=REQUEST["note"])
    assert c.editor.post(c.url(f"content/{item['id']}/prepare"), json={"images": REQUEST["images"]}).status_code == 200
    assert ai.calls[0] == REQUEST
    text = json.dumps(ai.calls[0])
    assert "@ornek.com" not in text and item["mediaIds"][0] not in text


def test_story_has_no_text(api_client, ai):
    c = Company()
    item = _draft(c, kind="story")
    assert _prepare(c, item).json()["error"]["code"] == "CONTENT_STORY_NO_TEXT"
    assert ai.calls == []


def test_image_count_format_size_refused(api_client, ai):
    c = Company()
    item = _draft(c)
    png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20).decode()
    big = base64.b64encode(b"\xff\xd8\xff" + b"\x00" * 1_500_000).decode()
    for images in ([JPEG] * 5, [png], [big], ["bu base64 değil"], "tek"):
        resp = c.editor.post(c.url(f"content/{item['id']}/prepare"), json={"images": images})
        assert resp.json()["error"]["code"] == "CONTENT_AI_IMAGES_INVALID"
    assert ai.calls == []


def test_reprepare_needs_confirm_after_edit(api_client, ai):
    """AC-4: after a hand edit, preparing again asks first; with the confirmation it overwrites."""
    c = Company()
    item = _draft(c)
    c.editor.patch(c.url(f"content/{item['id']}"), json={"caption": "Elle yazdım"})
    assert _prepare(c, item).json()["error"]["code"] == "CONTENT_OVERWRITE_CONFIRM"
    assert ai.calls == []
    assert c.editor.get(c.url(f"content/{item['id']}")).json()["item"]["caption"] == "Elle yazdım"
    assert _prepare(c, item, confirmOverwrite=True).json()["item"]["caption"] == ANSWER["caption"]


def test_prepare_result_discarded_when_edited_or_shared_meanwhile(api_client, ai):
    """M-9: the draft changed while the model worked — the result is dropped, no slot is used."""
    c = Company()
    item = _draft(c)
    ai.during = lambda: c.manager.patch(c.url(f"content/{item['id']}"), json={"caption": "Bu arada yazdım"})
    resp = _prepare(c, item)
    assert resp.json()["error"]["code"] == "CONTENT_CHANGED"
    now = c.editor.get(c.url(f"content/{item['id']}")).json()["item"]
    assert now["caption"] == "Bu arada yazdım" and now["aiRunning"] is False
    with get_session_factory()() as db:
        assert db.get(ContentDailyUsage, (c.id, turkey_day(now_utc()))) is None


def test_daily_limit(api_client, ai):
    c = Company()
    item = _draft(c)
    with get_session_factory()() as db:
        db.add(ContentDailyUsage(workspace_id=c.id, day=turkey_day(now_utc()), used=30))
        db.commit()
    assert _prepare(c, item).json()["error"]["code"] == "CONTENT_AI_DAILY_LIMIT"
    assert ai.calls == []


def test_one_at_a_time(api_client, ai):
    c = Company()
    item = _draft(c)
    seen: list[str] = []
    ai.during = lambda: seen.append(_prepare(c, item, client=c.manager).json()["error"]["code"])
    assert _prepare(c, item).status_code == 200
    assert seen == ["CONTENT_AI_BUSY"]


def test_timeout_60s_saves_nothing(api_client, ai, monkeypatch):
    c = Company()
    item = _draft(c)
    monkeypatch.setattr(routes, "AI_TIMEOUT_SECONDS", 2.5)  # 0.5 s budget after the save margin
    ai.sleep = 0.8
    assert _prepare(c, item).json()["error"]["code"] == "CONTENT_AI_FAILED"
    assert c.editor.get(c.url(f"content/{item['id']}")).json()["item"]["caption"] == ""


def test_failure_keeps_quota_and_draft(api_client, ai):
    c = Company()
    item = _draft(c, caption="", hashtags=[])
    for error, answer in (("AI_UNAVAILABLE", ANSWER), (None, {"caption": "", "hashtags": []}),
                          (None, {"caption": "x", "hashtags": ["#a"]}), (None, {"caption": "x" * 2300, "hashtags": ["#a", "#b", "#c"]})):
        ai.error, ai.answer = error, answer
        assert _prepare(c, item).json()["error"]["code"] == "CONTENT_AI_FAILED"
    now = c.editor.get(c.url(f"content/{item['id']}")).json()["item"]
    assert now["caption"] == "" and now["version"] == item["version"] and now["aiRunning"] is False
    with get_session_factory()() as db:
        assert db.get(ContentDailyUsage, (c.id, turkey_day(now_utc()))) is None


def test_empty_brand_voice_still_prepares(api_client, ai):
    """AC-1: with no brand voice at all the AI still prepares (empty voice in the payload)."""
    c = Company()
    item = _draft(c)
    assert _prepare(c, item).status_code == 200
    assert ai.calls[0]["brandVoice"] == {"tone": "", "avoid": "", "examples": []}
