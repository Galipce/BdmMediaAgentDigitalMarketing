"""Spec 0019 (plan step 5): the collaboration proposal — prepared, read, replaced, warned, kept or
dropped (AC-2, AC-3, AC-4) and the tab's brand list."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock
from app.models import BrandProposal, CreatorAnalysis, ProposalDailyUsage
from tests.proposal_flow import GOOD, world

SECTIONS = {"fit", "ideas", "format", "metrics"}
META = {"generatedAt", "generatedBy", "analysisGeneratedAt", "basedOnPreviousAnalysis"}


def test_editor_and_manager_prepare_every_role_reads(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        analysis_at = w.s.viewer.get(f"/api/workspaces/{w.ws_id}/creator/analysis").json()["analysis"]["generatedAt"]
        assert w.read() == {
            "proposal": None,
            "analysisGeneratedAt": analysis_at,
            "analysisOld": False,
            "remainingToday": 10,
            "running": False,
        }
        r = w.prepare()
        assert r.status_code == 200, r.text
        body = r.json()
        p = body["proposal"]
        assert set(p) == SECTIONS | META  # four sections, no price, budget or fee field (R-5)
        assert {k: p[k] for k in SECTIONS} == GOOD
        assert len(p["ideas"]) == 3 and 2 <= len(p["metrics"]) <= 4
        assert any(c.isdigit() for c in p["fit"])
        assert p["generatedBy"] == "mert@ornek.com" and p["generatedAt"] == fixed_now.isoformat()
        assert p["analysisGeneratedAt"] == analysis_at and p["basedOnPreviousAnalysis"] is False
        assert body["remainingToday"] == 9 and body["running"] is False
        for c in (w.s.owner, w.s.manager, w.s.viewer):
            assert w.read(c)["proposal"] == p
        advance_clock(60)
        again = w.prepare(w.s.manager)
        assert again.status_code == 200 and again.json()["proposal"]["generatedBy"] == "ayse@ornek.com"
        assert again.json()["remainingToday"] == 8


def test_no_analysis_asks_nothing_of_the_model(api_client: TestClient, db_session: Session, fixed_now):
    with world(analysed=False) as w:
        assert w.read()["analysisGeneratedAt"] is None
        r = w.prepare()
        assert r.status_code == 409
        err = r.json()["error"]
        assert err["code"] == "ANALYSIS_MISSING"
        assert err["message"] == "Önce creator analizini başlatın. Öneri, creator analizindeki sayılara dayanır."
        assert w.ai.payloads == []
        assert w.read()["remainingToday"] == 10
        db_session.expire_all()
        assert db_session.query(ProposalDailyUsage).count() == 0


def test_analysis_older_than_30_days_warns_and_still_prepares(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        row = db_session.get(CreatorAnalysis, w.ws_id)
        assert row is not None
        row.generated_at = fixed_now - timedelta(days=29)
        db_session.commit()
        assert w.read()["analysisOld"] is False
        row.generated_at = fixed_now - timedelta(days=31)
        db_session.commit()
        assert w.read()["analysisOld"] is True
        r = w.prepare()
        assert r.status_code == 200, r.text
        assert r.json()["analysisOld"] is True
        assert r.json()["proposal"]["analysisGeneratedAt"] == (fixed_now - timedelta(days=31)).isoformat()


def test_a_new_proposal_replaces_the_old_and_goes_with_the_brand(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        assert w.prepare().status_code == 200
        w.ai.answer = {**GOOD, "fit": "Takipçi sayısı 18400; kitle markayla örtüşüyor."}
        advance_clock(60)
        second = w.prepare().json()["proposal"]
        assert second["fit"] == "Takipçi sayısı 18400; kitle markayla örtüşüyor."
        db_session.expire_all()
        assert db_session.query(BrandProposal).count() == 1
        assert w.read()["proposal"] == second
        assert w.s.manager.delete(f"/api/workspaces/{w.ws_id}/brands/{w.s.brand_id}").status_code == 204
        db_session.expire_all()
        assert db_session.query(BrandProposal).count() == 0


def test_same_account_refresh_keeps_proposals_with_a_note(api_client: TestClient, db_session: Session, fixed_now):
    """G-2: the analysis refreshed with the same account: the proposal stays, marked."""
    with world() as w:
        prepared = w.prepare().json()["proposal"]
        advance_clock(60)
        w.analyse()
        after = w.read()["proposal"]
        assert after["basedOnPreviousAnalysis"] is True
        assert {k: after[k] for k in SECTIONS} == {k: prepared[k] for k in SECTIONS}
        row = next(b for b in w.s.viewer.get(f"/api/workspaces/{w.ws_id}/creator/brands").json()["brands"] if b["id"] == w.s.brand_id)
        assert row["basedOnPreviousAnalysis"] is True
        # a new proposal is built on the current analysis
        assert w.prepare().json()["proposal"]["basedOnPreviousAnalysis"] is False


def test_tab_lists_brands_with_their_proposal_state(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        other = w.add_brand("Kahve Durağı")
        assert w.prepare().status_code == 200
        rows = w.s.viewer.get(f"/api/workspaces/{w.ws_id}/creator/brands").json()["brands"]
        by_id = {r["id"]: r for r in rows}
        assert set(by_id) == {w.s.brand_id, other}
        assert by_id[w.s.brand_id] == {
            "id": w.s.brand_id,
            "name": "Lavanta Kozmetik",
            "proposalAt": fixed_now.isoformat(),
            "basedOnPreviousAnalysis": False,
        }
        assert by_id[other] == {"id": other, "name": "Kahve Durağı", "proposalAt": None, "basedOnPreviousAnalysis": False}
        # names only: no note, contact or other brand field (contact-data)
        text = str(rows)
        assert "GIZLI-NOT" not in text and "gizli.kisi" not in text
