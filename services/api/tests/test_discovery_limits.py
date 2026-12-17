"""Spec 0020 (plan step 4): 10 a day per company on Turkey time, 90 seconds, the reason codes, and
failures that cost nothing and keep the previous result (AC-3, AC-4)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import routes_discovery
from app.clock import now_utc, set_clock
from app.discovery_rules import model_output
from app.models import CreatorAnalysis, DiscoveryDailyUsage, DiscoveryResult, DiscoveryRun
from app.outreach_rules import turkey_day
from tests.discovery_flow import FOUND, discovery_world

FAILED = "Marka araması yapılamadı. Günlük hakkınızdan düşülmedi. Birazdan tekrar deneyin."


def _set_used(db: Session, ws_id: str, used: int) -> None:
    db.add(DiscoveryDailyUsage(workspace_id=ws_id, day=turkey_day(now_utc()), used=used))
    db.commit()


def test_ten_a_day_then_refused(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        _set_used(db_session, d.ws_id, 9)
        ok = d.search()
        assert ok.status_code == 200 and ok.json()["remainingToday"] == 0
        calls = len(d.ai.payloads)
        refused = d.search("Mutfak gereçleri")
        assert refused.status_code == 429
        assert refused.json()["error"] == {
            "details": [],
            "code": "DISCOVERY_LIMIT",
            "message": "Bugünkü 10 arama hakkı doldu. Yarın (Türkiye saatiyle 00:00'dan sonra) yeniden arayabilirsiniz.",
        }
        assert len(d.ai.payloads) == calls  # the model is not asked
        assert d.read()["remainingToday"] == 0


def test_the_day_turns_at_istanbul_midnight(api_client: TestClient, db_session: Session, fixed_now):
    """20:59 UTC is 23:59 in Istanbul (UTC+3): the same day; 21:00 UTC is the next day there."""
    day = (fixed_now + timedelta(days=1)).date()
    set_clock(datetime(day.year, day.month, day.day, 20, 59, tzinfo=UTC))
    with discovery_world() as d:
        _set_used(db_session, d.ws_id, 10)
        assert d.search().json()["error"]["code"] == "DISCOVERY_LIMIT"
        set_clock(datetime(day.year, day.month, day.day, 21, 0, tzinfo=UTC))
        assert d.read()["remainingToday"] == 10
        r = d.search()
        assert r.status_code == 200 and r.json()["remainingToday"] == 9


@pytest.mark.parametrize(
    "error,answer,status,code,message",
    [
        ("AI_TIMEOUT", None, 504, "AI_TIMEOUT", FAILED),
        ("AI_UNAVAILABLE", None, 503, "AI_UNAVAILABLE", FAILED),
        ("AI_REFUSED", None, 422, "AI_REFUSED", FAILED),
        (None, {"marka": []}, 502, "AI_BAD_OUTPUT", FAILED),
        (None, ["liste"], 502, "AI_BAD_OUTPUT", FAILED),
        (
            None,
            {"brands": []},
            409,
            "DISCOVERY_NO_RESULTS",
            "Bu kategori için kaynağıyla doğrulanan bir marka bulunamadı. Günlük hakkınızdan düşülmedi.",
        ),
        (
            None,
            {"brands": [{**FOUND["brands"][0], "sources": ["http://x.example"]}]},
            409,
            "DISCOVERY_NO_RESULTS",
            "Bu kategori için kaynağıyla doğrulanan bir marka bulunamadı. Günlük hakkınızdan düşülmedi.",
        ),
    ],
)
def test_failures_and_no_results_cost_nothing_and_keep_the_previous_result(
    api_client: TestClient, db_session: Session, fixed_now, error, answer, status, code, message
):
    """AC-3, AC-4, G-5."""
    with discovery_world() as d:
        d.search()
        before = d.category("Kahve")["result"]
        d.ai.error, d.ai.answer = error, answer
        r = d.search()
        assert r.status_code == status
        assert r.json()["error"] == {"details": [], "code": code, "message": message}
        after = d.read()
        assert d.category("Kahve")["result"] == before and after["remainingToday"] == 9
        assert all(c["running"] is False for c in after["categories"])
        db_session.expire_all()
        assert db_session.query(DiscoveryRun).count() == 0


def test_over_90_seconds_is_a_time_out_and_saves_nothing(
    api_client: TestClient, db_session: Session, fixed_now, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(routes_discovery, "TIMEOUT_SECONDS", 2.4)  # 0.4 s after the 2 s save margin
    with discovery_world() as d:
        d.ai.sleep = 0.8
        r = d.search()
        assert r.status_code == 504 and r.json()["error"]["code"] == "AI_TIMEOUT"
        assert d.read()["remainingToday"] == 10
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 0
        assert db_session.query(DiscoveryRun).count() == 0


def test_the_model_gets_at_most_88_seconds(api_client: TestClient, db_session: Session, fixed_now):
    with discovery_world() as d:
        d.search()
        assert 0 < d.ai.timeouts[0] <= 88.0


def test_no_analysis_and_unknown_category_ask_nothing(api_client: TestClient, db_session: Session, fixed_now):
    """R-1: no analysis, no category; a category the analysis does not name is refused before the model."""
    with discovery_world(analysed=False) as d:
        assert d.read() == {"categories": [], "remainingToday": 10}
        r = d.search()
        assert r.status_code == 409 and r.json()["error"]["code"] == "ANALYSIS_MISSING"
        assert r.json()["error"]["message"] == "Önce creator analizini başlatın. Kategoriler creator analiziyle gelir."
        d.w.analyse()
        for category in ("Spor giyim", "", None, 42, ["Kahve"]):
            r = d.search(category)
            assert r.status_code == 404 and r.json()["error"]["code"] == "CATEGORY_NOT_FOUND", category
        r = d.w.s.editor.post(d.url, json=["Kahve"])
        assert r.status_code == 404
        assert d.ai.payloads == []
        db_session.expire_all()
        assert db_session.query(DiscoveryDailyUsage).count() == 0


# --- the second check of the answer (pure; no database) -------------------------------------------


def test_a_good_answer_is_kept_trimmed_and_deduplicated():
    good = FOUND["brands"][0]
    out = model_output(
        {
            "brands": [
                {**good, "name": "  Kahve Durağı ", "instagram": "@kahveduragi", "why": " Neden. "},
                {**good, "name": "KAHVE DURAĞI", "instagram": "baska"},  # the same name (G-4)
                {**good, "name": "Başka", "instagram": "KahveDuragi"},  # the same handle (G-4)
                {**good, "name": "Dört Kaynak", "instagram": None, "sources": [f"https://s{i}.example" for i in range(4)]},
            ]
        }
    )
    assert out == [
        {**good, "name": "Kahve Durağı", "instagram": "kahveduragi", "why": "Neden."},
        {**good, "name": "Dört Kaynak", "instagram": None, "sources": [f"https://s{i}.example" for i in range(3)]},
    ]


@pytest.mark.parametrize(
    "item",
    [
        {"name": "", "website": "https://a.example", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://a.example", "why": "x" * 301, "sources": ["https://a.example"]},
        {"name": "A\x00", "website": "https://a.example", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "javascript:alert(1)", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://localhost", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://a.example", "why": "x", "sources": ["https://a .example"]},
        {"name": "A", "website": "https://a.example", "why": "x", "sources": "https://a.example"},
        # review F-4..F-6: a user part, an IP address, a bad port, a control character
        {"name": "A", "website": "https://paypal.example@evil.example", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://203.0.113.7", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://127.1", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://a.example", "why": "x", "sources": ["https://0x7f.1/x"]},
        {"name": "A", "website": "https://a.example:abc", "why": "x", "sources": ["https://a.example"]},
        {"name": "A", "website": "https://a.example", "why": "x", "sources": ["https://a.example:99999/x"]},
        {"name": "A\nB", "website": "https://a.example", "why": "x", "sources": ["https://a.example"]},
        {"name": "A\u0085B", "website": "https://a.example", "why": "x", "sources": ["https://a.example"]},
        {"name": "\U0001f600" * 41, "website": "https://a.example", "why": "x", "sources": ["https://a.example"]},
        "metin",
    ],
)
def test_an_item_breaking_a_rule_is_dropped(item):
    assert model_output({"brands": [item]}) == []


def test_a_reason_s_line_breaks_become_spaces_and_lengths_count_as_the_web_counts():
    """Review F-5, F-6: 80 UTF-16 units is the most a name may have (an emoji counts two)."""
    item = {**FOUND["brands"][0], "name": "\U0001f600" * 40, "why": "Filtre  kahve.\n\tİş birliği yapıyor."}
    (out,) = model_output({"brands": [item]})
    assert out["name"] == "\U0001f600" * 40
    assert out["why"] == "Filtre kahve. İş birliği yapıyor."


def test_an_unusable_stored_analysis_asks_nothing(api_client: TestClient, db_session: Session, fixed_now):
    """Review F-10: an analysis without a niche or topics is refused as missing; no model, no slot."""
    with discovery_world() as d:
        row = db_session.get(CreatorAnalysis, d.ws_id)
        body = dict(row.body)
        for broken in ({**body["text"], "topics": "Kahvaltı"}, {**body["text"], "niche": " "}):
            row.body = {**body, "text": broken}
            db_session.commit()
            r = d.search()
            assert r.status_code == 409 and r.json()["error"]["code"] == "ANALYSIS_MISSING"
        assert d.ai.payloads == []
        db_session.expire_all()
        assert db_session.query(DiscoveryDailyUsage).count() == 0
        assert db_session.query(DiscoveryRun).count() == 0


def test_a_body_that_is_not_json_is_the_general_validation_error(api_client: TestClient, db_session: Session, fixed_now):
    """Review F-12 (plan A-2): a body that is not JSON at all gets the API's general 422 before the
    route runs; JSON of the wrong shape is CATEGORY_NOT_FOUND (above). Either way the model is not asked."""
    with discovery_world() as d:
        r = d.w.s.editor.post(d.url, content=b"{kategori", headers={"Content-Type": "application/json"})
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_FAILED"
        assert d.ai.payloads == []
