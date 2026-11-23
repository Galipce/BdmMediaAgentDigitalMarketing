"""Plan 0009 R-2: the Python brief rules give the same result and reason code as the
TS `transitionBrief` for every case in the shared fixture table."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.brief_rules import BriefState, RuleError, apply_transition

FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "packages"
    / "shared"
    / "tests"
    / "fixtures"
    / "brief-transitions.json"
)
CASES: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def test_fixture_is_shared_table() -> None:
    assert len(CASES) >= 30


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_every_fixture_case(case: dict[str, Any]) -> None:
    brief = BriefState(
        status=case["brief"]["status"],
        brand_id="brand-a",
        assigned_creator_id=case["brief"].get("assignedCreatorId"),
        deliverable_url=case["brief"].get("deliverableUrl"),
    )
    payload = case.get("payload", {})
    expect = case["expect"]
    kwargs = {
        "actor_role": case["actor"]["role"],
        "actor_id": case["actor"]["userId"],
        "assigned_creator_id": payload.get("assignedCreatorId"),
        "deliverable_url": payload.get("deliverableUrl"),
    }
    if "code" in expect:
        with pytest.raises(RuleError) as exc:
            apply_transition(brief, case["to"], **kwargs)
        assert exc.value.code == expect["code"]
        assert exc.value.message.strip()
    else:
        out = apply_transition(brief, case["to"], **kwargs)
        assert out.status == expect["status"]
        assert out.assigned_creator_id == expect.get("assignedCreatorId")
        assert out.deliverable_url == expect.get("deliverableUrl")
