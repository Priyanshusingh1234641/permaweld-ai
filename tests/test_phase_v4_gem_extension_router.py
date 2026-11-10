"""MASTER TASK v4, Phase 5 — fastapi_service/routers/gem_extension.py.

Mounts ONLY this router on a fresh FastAPI() app.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent_core.gem_tender_extension import keyword_store, tender_lead_store
from routers import gem_extension as gem_extension_module


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    with patch.object(keyword_store, "_STORE", keyword_store.GemKeywordStore(store_dir=tmp_path / "kw")), \
         patch.object(tender_lead_store, "_STORE", tender_lead_store.GemTenderLeadStore(store_dir=tmp_path / "leads")):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(gem_extension_module.router, prefix="/gem-extension")
    return TestClient(app)


class TestKeywordsEndpoints:
    def test_get_keywords_is_public_and_seeded(self, client):
        resp = client.get("/gem-extension/keywords")
        assert resp.status_code == 200
        assert len(resp.json()["keywords"]) > 0

    def test_md_can_add_a_keyword(self, client):
        resp = client.post("/gem-extension/keywords", json={"role": "md", "username": "md_user", "keyword": "steam trap"})
        assert resp.status_code == 200
        keywords = client.get("/gem-extension/keywords").json()["keywords"]
        assert "steam trap" in {k["keyword"] for k in keywords}

    def test_non_md_cannot_add_a_keyword(self, client):
        resp = client.post("/gem-extension/keywords", json={"role": "desk2", "username": "desk2_user", "keyword": "steam trap"})
        assert resp.status_code == 403

    def test_md_can_remove_a_keyword(self, client):
        resp = client.delete("/gem-extension/keywords/grease", params={"role": "md"})
        assert resp.status_code == 200

    def test_non_md_cannot_remove_a_keyword(self, client):
        resp = client.delete("/gem-extension/keywords/grease", params={"role": "desk2"})
        assert resp.status_code == 403

    def test_md_can_confirm_a_keyword(self, client):
        resp = client.post("/gem-extension/keywords/grease/confirm", json={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["owner_confirmed"] is True


class TestLeadsEndpoints:
    def test_desk2_can_add_a_lead(self, client):
        resp = client.post(
            "/gem-extension/leads",
            json={"role": "desk2", "username": "desk2_user", "offer_no": "GEM/1", "client_name": "ABC Corp", "link": "https://x"},
        )
        assert resp.status_code == 200
        leads = client.get("/gem-extension/leads", params={"role": "md"}).json()["leads"]
        assert len(leads) == 1
        assert leads[0]["link"] == "https://x"

    def test_non_tender_role_cannot_add_a_lead(self, client):
        resp = client.post(
            "/gem-extension/leads",
            json={"role": "desk1", "username": "u", "offer_no": "GEM/1", "client_name": "ABC Corp"},
        )
        assert resp.status_code == 403

    def test_mark_reviewed(self, client):
        client.post("/gem-extension/leads", json={"role": "md", "username": "u", "offer_no": "GEM/1", "client_name": "ABC Corp"})
        lead_id = client.get("/gem-extension/leads", params={"role": "md"}).json()["leads"][0]["lead_id"]
        resp = client.post(f"/gem-extension/leads/{lead_id}/mark-reviewed", json={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "reviewed"
