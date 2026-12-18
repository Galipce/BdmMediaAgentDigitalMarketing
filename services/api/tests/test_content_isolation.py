"""Spec 0023 R-12, AC-11: another company's drafts, media and brand voice are never seen or used; a company
the member has no role in answers exactly like a missing one (0010)."""

from tests.content_flow import Company, draft_body, media


def test_other_company_drafts_and_voice_invisible(api_client):
    c = Company()
    other = Company("Başka Şirket", owner=c.owner)
    item = c.editor.post(c.url("content"), json=draft_body([media(c.id)])).json()["item"]
    for client in (other.manager, other.editor, other.viewer):
        for method, path in (("get", "content"), ("get", f"content/{item['id']}"), ("patch", f"content/{item['id']}"),
                             ("delete", f"content/{item['id']}"), ("get", "brand-voice"), ("put", "brand-voice"),
                             ("post", "content")):
            kwargs = {"json": {}} if method in ("patch", "put", "post") else {}
            resp = getattr(client, method)(c.url(path), **kwargs)
            assert resp.status_code == 404 and resp.json()["error"]["code"] == "WORKSPACE_NOT_FOUND", (method, path)
    # an item id of company A through company B's own route is "not found", never A's item
    resp = other.manager.get(other.url(f"content/{item['id']}"))
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "CONTENT_NOT_FOUND"
    assert other.manager.get(other.url("content")).json()["items"] == []


def test_creator_and_local_business_both_work(api_client):
    """R-12: content is open to both company kinds."""
    local = Company()
    creator = Company("TheDidiVibe", kind="creator", owner=local.owner)
    for c in (local, creator):
        resp = c.editor.post(c.url("content"), json=draft_body([media(c.id)]))
        assert resp.status_code == 201, resp.text
