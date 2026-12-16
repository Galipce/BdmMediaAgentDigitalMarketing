"""Spec 0020 (plan step 4): searching a category, the last result, "Markalarda var", and what deletes a
result (AC-1, AC-5, AC-6)."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import DiscoveryResult, DiscoveryRun
from tests.discovery_flow import CATEGORIES, FOUND, discovery_world
from tests.instagram_flow import connect, ig_url


def test_editor_searches_every_role_reads(api_client: TestClient, db_session: Session, fixed_now):
    """AC-1, AC-5: up to 5 brands with their fields; who and when; the categories in the analysis's order."""
    with discovery_world() as d:
        empty = d.read()
        assert empty == {
            "categories": [{"category": c, "result": None, "running": False} for c in CATEGORIES],
            "remainingToday": 10,
        }
        r = d.search("Kahve")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["remainingToday"] == 9
        kahve = next(c for c in body["categories"] if c["category"] == "Kahve")
        assert kahve["running"] is False
        assert kahve["result"] == {
            "generatedAt": fixed_now.isoformat(),
            "generatedBy": "mert@ornek.com",
            "brands": [{**b, "existingBrandId": None} for b in FOUND["brands"]],
        }
        for client in (d.w.s.owner, d.w.s.manager, d.w.s.viewer):
            assert d.category("Kahve", client) == kahve
        assert d.category("Kahvaltılık ürünler")["result"] is None
        # the manager searches too, and the category is found whatever its case (G-1)
        assert d.search("KAHVALTILIK ÜRÜNLER", d.w.s.manager).status_code == 200
        assert d.category("Kahvaltılık ürünler")["result"]["generatedBy"] == "ayse@ornek.com"


def test_only_good_brands_are_stored_at_most_five(api_client: TestClient, db_session: Session, fixed_now):
    """AC-1, AC-9: the API checks the answer again: https site and sources, a valid handle or none."""
    with discovery_world() as d:
        good = FOUND["brands"][0]
        d.ai.answer = {
            "brands": [
                {**good, "website": "http://kahveduragi.example"},
                {**good, "name": "Kaynaksız", "instagram": "kaynaksiz", "sources": []},
                {**good, "name": "Http Kaynak", "instagram": "httpkaynak", "sources": ["http://x.example"]},
                {**good, "name": "Kötü Hesap", "instagram": "kötü hesap"},
                *[{**good, "name": f"Marka {i}", "instagram": f"marka{i}"} for i in range(6)],
            ]
        }
        assert d.search().status_code == 200
        brands = d.category("Kahve")["result"]["brands"]
        assert [b["name"] for b in brands] == ["Kötü Hesap", "Marka 0", "Marka 1", "Marka 2", "Marka 3"]
        assert brands[0]["instagram"] is None


def test_a_new_search_replaces_the_last(api_client: TestClient, db_session: Session, fixed_now):
    """R-7: only the last result of a category."""
    with discovery_world() as d:
        d.search()
        d.ai.answer = {"brands": [FOUND["brands"][1]]}
        d.search(client=d.w.s.manager)
        result = d.category("Kahve")["result"]
        assert [b["name"] for b in result["brands"]] == ["Sabah Çekirdek"]
        assert result["generatedBy"] == "ayse@ornek.com"
        assert db_session.query(DiscoveryResult).count() == 1


def test_brands_already_in_the_panel_are_marked_when_read(api_client: TestClient, db_session: Session, fixed_now):
    """AC-6, G-6: the same name (Turkish fold) or the same Instagram handle; computed at read time."""
    with discovery_world() as d:
        d.search()
        assert all(b["existingBrandId"] is None for b in d.category("Kahve")["result"]["brands"])
        brands_url = f"/api/workspaces/{d.ws_id}/brands"
        by_name = d.w.s.editor.post(brands_url, json={"name": "KAHVE DURAĞI"}).json()["brand"]["id"]
        by_handle = d.w.s.editor.post(brands_url, json={"name": "Başka Ad", "instagram": "kahveduragi"})
        assert by_handle.status_code == 201
        found = d.category("Kahve")["result"]["brands"]
        assert found[0]["existingBrandId"] == by_name
        assert found[1]["existingBrandId"] is None
        d.w.s.owner.delete(f"{brands_url}/{by_name}")
        assert d.category("Kahve")["result"]["brands"][0]["existingBrandId"] == by_handle.json()["brand"]["id"]


def test_results_go_when_instagram_is_removed(api_client: TestClient, db_session: Session, fixed_now):
    """AC-5: removing Instagram deletes the results and runs."""
    with discovery_world() as d:
        d.search()
        d.w.s.manager.delete(ig_url(d.ws_id))
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 0
        assert db_session.query(DiscoveryRun).count() == 0


def test_results_go_when_another_account_is_connected(api_client: TestClient, db_session: Session, fixed_now):
    """AC-5: another account brings another analysis; the old results are deleted with it."""
    with discovery_world() as d:
        d.search()
        d.w.ig.account_id, d.w.ig.username = "17841400000000999", "baska.hesap"
        assert "instagram=connected" in connect(d.w.s.manager, d.ws_id).text
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 0


def test_same_account_refresh_keeps_named_categories_only(api_client: TestClient, db_session: Session, fixed_now):
    """AC-5, G-1: a refreshed analysis keeps the results of the categories it still names (any case),
    deletes the others."""
    with discovery_world() as d:
        d.search("Kahve")
        d.search("Mutfak gereçleri")
        d.reanalyse(["MUTFAK GEREÇLERİ", "Çay"])
        read = d.read()
        assert [c["category"] for c in read["categories"]] == ["MUTFAK GEREÇLERİ", "Çay"]
        assert read["categories"][0]["result"] is not None
        assert read["categories"][1]["result"] is None
        db_session.expire_all()
        assert db_session.query(DiscoveryResult).count() == 1
