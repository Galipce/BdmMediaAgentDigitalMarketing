"""Spec 0019 (plan step 6): drafts based on the brand's proposal (AC-8, AC-9). With "Öneriye dayandır"
the model also gets the proposal's fit summary and three ideas and the draft records which proposal it
was based on; without it — or with no proposal — the request is exactly 0013's."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.clock import advance_clock, now_utc
from app.models import OutreachDailyUsage
from app.outreach_rules import turkey_day
from tests.org_flow import code
from tests.proposal_flow import GOOD, PRODUCT, shape, world

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
PLAIN = json.loads((CONTRACTS / "outreach-draft-request.json").read_text(encoding="utf-8"))
BASED = json.loads((CONTRACTS / "outreach-draft-request-proposal.json").read_text(encoding="utf-8"))


def test_based_on_the_proposal_the_model_gets_fit_and_ideas(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        proposal_at = w.prepare().json()["proposal"]["generatedAt"]
        drafts = w.s.viewer.get(w.s.base).json()
        assert drafts["proposalAt"] == proposal_at
        advance_clock(60)
        resp = w.s.generate(useProposal=True, language="en", instruction="Yaz koleksiyonu için reels öner.")
        assert resp.status_code == 201, resp.text
        draft = resp.json()["draft"]
        assert draft["basedOnProposalAt"] == proposal_at
        assert draft["status"] == "draft" and draft["language"] == "en"
        payload = w.draft_ai.payloads[0]
        assert payload["proposal"] == {"fit": GOOD["fit"], "ideas": GOOD["ideas"]}
        assert shape(payload) == shape(BASED)
        # G-6: the brand's new fields go to the proposal only, never to a draft
        assert set(payload["brand"]) == {"name", "category", "instagram", "website"}
        assert PRODUCT not in json.dumps(payload, ensure_ascii=False)
        assert w.s.viewer.get(f"{w.s.base}/{draft['id']}").json()["draft"]["basedOnProposalAt"] == proposal_at


def test_unchecked_or_no_proposal_is_exactly_0013(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        # no proposal yet: asking for it changes nothing and the list says there is none
        assert w.s.viewer.get(w.s.base).json()["proposalAt"] is None
        first = w.s.generate(useProposal=True).json()["draft"]
        assert first["basedOnProposalAt"] is None
        assert w.prepare().status_code == 200
        second = w.s.generate(useProposal=False).json()["draft"]
        third = w.s.generate().json()["draft"]
        assert second["basedOnProposalAt"] is None and third["basedOnProposalAt"] is None
        for payload in w.draft_ai.payloads:
            assert "proposal" not in payload
            assert shape(payload) == shape(PLAIN)
        assert w.draft_ai.payloads[0] == w.draft_ai.payloads[1] == w.draft_ai.payloads[2]


def test_a_refreshed_proposal_never_changes_an_existing_draft(api_client: TestClient, db_session: Session, fixed_now):
    with world() as w:
        first_at = w.prepare().json()["proposal"]["generatedAt"]
        draft = w.s.generate(useProposal=True).json()["draft"]
        advance_clock(60)
        w.ai.answer = {**GOOD, "fit": "Takipçi 18400; kitle markayla örtüşüyor."}
        second_at = w.prepare().json()["proposal"]["generatedAt"]
        assert second_at != first_at
        again = w.s.viewer.get(f"{w.s.base}/{draft['id']}").json()["draft"]
        assert again["basedOnProposalAt"] == first_at and again["body"] == draft["body"]
        # a copy keeps the basis of the text it copies
        copy = w.s.editor.post(f"{w.s.base}/{draft['id']}/duplicate").json()["draft"]
        assert copy["basedOnProposalAt"] == first_at


def test_status_approval_and_the_shared_30_a_day(api_client: TestClient, db_session: Session, fixed_now):
    """AC-9: born a draft, only a manager approves, the 0013 daily 30 is shared; the proposal's own 10
    are untouched; nothing is sent."""
    with world() as w:
        assert w.prepare().status_code == 200
        db_session.add(OutreachDailyUsage(workspace_id=w.ws_id, day=turkey_day(now_utc()), used=29))
        db_session.commit()
        draft = w.s.generate(useProposal=True).json()["draft"]
        assert draft["status"] == "draft" and draft["sendState"] is None
        refused = w.s.generate(useProposal=True)
        assert refused.status_code == 429 and code(refused) == "DAILY_LIMIT_REACHED"
        refused = w.s.generate()
        assert code(refused) == "DAILY_LIMIT_REACHED"
        assert w.read()["remainingToday"] == 9
        path = f"{w.s.base}/{draft['id']}/approve"
        assert w.s.editor.post(path, json={"expectedVersion": 1}).status_code == 403
        approved = w.s.manager.post(path, json={"expectedVersion": 1}).json()["draft"]
        assert approved["status"] == "approved" and approved["sendState"] is None
        assert approved["basedOnProposalAt"] == draft["basedOnProposalAt"]


def test_use_proposal_must_be_true_or_false(api_client: TestClient, db_session: Session, fixed_now):
    with world(analysed=False) as w:
        for value, reason in ((None, "FIELD_NULL"), ("true", "FIELD_TYPE"), (1, "FIELD_TYPE")):
            resp = w.s.generate(useProposal=value)
            assert resp.status_code == 422, value
            assert [d["code"] for d in resp.json()["error"]["details"]] == [reason], value
        assert w.draft_ai.payloads == []
