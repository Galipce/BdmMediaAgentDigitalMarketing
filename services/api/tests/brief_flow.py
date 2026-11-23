"""Shared steps for spec 0009 brief tests (not a test module)."""

from typing import Any

from tests.conftest import valid_brief_body


def create(actor, now, *, publish: bool = False, **kw) -> dict[str, Any]:
    body = valid_brief_body(now, **kw)
    if publish:
        body["publish"] = True
    resp = actor.client.post("/api/briefs", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["brief"]


def transition(actor, brief_id: str, to: str, expected: str, **payload):
    return actor.client.post(
        f"/api/briefs/{brief_id}/transitions",
        json={"to": to, "expectedStatus": expected, **payload},
    )


def ok_transition(actor, brief_id: str, to: str, expected: str, **payload) -> dict[str, Any]:
    resp = transition(actor, brief_id, to, expected, **payload)
    assert resp.status_code == 200, resp.text
    return resp.json()["brief"]


def apply(actor, brief_id: str):
    return actor.client.post(f"/api/briefs/{brief_id}/applications")


def withdraw(actor, brief_id: str):
    return actor.client.delete(f"/api/briefs/{brief_id}/applications/me")


def get(actor, brief_id: str):
    return actor.client.get(f"/api/briefs/{brief_id}")


def outcomes(actor) -> dict[str, dict[str, Any]]:
    resp = actor.client.get("/api/me/applications")
    assert resp.status_code == 200, resp.text
    return {a["title"]: a for a in resp.json()["applications"]}


def assigned_brief(brand, creator, now, **kw) -> dict[str, Any]:
    p = create(brand, now, publish=True, **kw)
    assert apply(creator, p["id"]).status_code == 201
    return ok_transition(brand, p["id"], "assigned", "published", assignedCreatorId=creator.id)


def submitted_brief(brand, creator, now, **kw) -> dict[str, Any]:
    a = assigned_brief(brand, creator, now, **kw)
    return ok_transition(
        creator, a["id"], "submitted", "assigned", deliverableUrl="https://example.com/v1"
    )


def error_code(resp) -> str:
    return resp.json()["error"]["code"]
