"""MASTER TASK v4, Phase 3 — the Challan Vision OCR endpoints added to
fastapi_service/routers/doc_reader.py.

Mounts ONLY this router on a fresh FastAPI() app. STOCK_ENTRIES_FILE is
pointed at a tmp path and the real audit-log persist call is mocked —
never the real data/stock/stock_entries.xlsx. The real Claude call is
always mocked.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent_core.document_intake import challan_draft_store
from routers import doc_reader as doc_reader_module

CHALLAN_EXTRACTION = {
    "challan_no": {"value": "CH-101", "confidence": "high"},
    "challan_date": {"value": "2026-11-05", "confidence": "high"},
    "customer_name": {"value": "ABC Corp", "confidence": "medium"},
    "vehicle_no": {"value": "KA-01-AB-1234", "confidence": "low"},
    "transporter": {"value": "Speedy Logistics", "confidence": "high"},
    "lr_no": {"value": "LR-9", "confidence": "medium"},
    "items": [{"description": "OMEGA 77 5KG", "qty": 10, "unit": "KG", "confidence": "high"}],
}


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    import routers.data_entry as data_entry_module

    with patch.object(challan_draft_store, "_STORE", challan_draft_store.ChallanDraftStore(store_dir=tmp_path / "drafts")), \
         patch.object(data_entry_module, "STOCK_ENTRIES_FILE", str(tmp_path / "stock_entries.xlsx")), \
         patch("agent_core.integrations.activity_logging.persist_activity_log", MagicMock()), \
         patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(doc_reader_module.router, prefix="/doc-reader")
    return TestClient(app)


class TestExtractChallanEndpoint:
    def test_extracts_and_creates_a_draft(self, client):
        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION):
            resp = client.post(
                "/doc-reader/extract-challan",
                params={"role": "desk4", "username": "desk4_user"},
                files={"file": ("scan.jpg", io.BytesIO(b"fake-bytes"), "image/jpeg")},
            )
        assert resp.status_code == 200
        assert resp.json()["extraction"]["challan_no"]["value"] == "CH-101"

    def test_unsupported_extension_is_400(self, client):
        resp = client.post(
            "/doc-reader/extract-challan",
            params={"role": "desk4", "username": "desk4_user"},
            files={"file": ("scan.docx", io.BytesIO(b"bytes"), "application/octet-stream")},
        )
        assert resp.status_code == 400

    def test_wrong_role_is_403(self, client):
        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION):
            resp = client.post(
                "/doc-reader/extract-challan",
                params={"role": "attacker_role", "username": "x"},
                files={"file": ("scan.jpg", io.BytesIO(b"bytes"), "image/jpeg")},
            )
        assert resp.status_code == 403


class TestListAndGetDraftEndpoints:
    def _create_draft(self, client):
        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION):
            resp = client.post(
                "/doc-reader/extract-challan",
                params={"role": "desk4", "username": "desk4_user"},
                files={"file": ("scan.jpg", io.BytesIO(b"bytes"), "image/jpeg")},
            )
        return resp.json()["draft_id"]

    def test_list_then_get(self, client):
        draft_id = self._create_draft(client)
        listed = client.get("/doc-reader/challan-drafts", params={"role": "desk4"})
        assert len(listed.json()["drafts"]) == 1
        fetched = client.get(f"/doc-reader/challan-drafts/{draft_id}", params={"role": "desk4"})
        assert fetched.json()["draft_id"] == draft_id

    def test_get_unknown_draft_is_404(self, client):
        resp = client.get("/doc-reader/challan-drafts/nonexistent", params={"role": "desk4"})
        assert resp.status_code == 404


class TestApproveAndRejectEndpoints:
    def _create_draft(self, client):
        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION):
            resp = client.post(
                "/doc-reader/extract-challan",
                params={"role": "desk4", "username": "desk4_user"},
                files={"file": ("scan.jpg", io.BytesIO(b"bytes"), "image/jpeg")},
            )
        return resp.json()["draft_id"]

    def test_approve_saves_a_real_entry(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/doc-reader/challan-drafts/{draft_id}/approve",
            json={
                "role": "desk4", "username": "desk4_user",
                "entries": [{"date": "2026-11-05", "product": "OMEGA 77 5KG", "client_name": "ABC Corp", "qty_dispatched": 10.0}],
            },
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

    def test_approve_with_no_entries_is_400(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/doc-reader/challan-drafts/{draft_id}/approve",
            json={"role": "desk4", "username": "desk4_user", "entries": []},
        )
        assert resp.status_code == 400

    def test_approve_twice_is_409(self, client):
        draft_id = self._create_draft(client)
        body = {
            "role": "desk4", "username": "desk4_user",
            "entries": [{"date": "2026-11-05", "product": "OMEGA 77 5KG", "client_name": "ABC Corp", "qty_dispatched": 10.0}],
        }
        client.post(f"/doc-reader/challan-drafts/{draft_id}/approve", json=body)
        resp = client.post(f"/doc-reader/challan-drafts/{draft_id}/approve", json=body)
        assert resp.status_code == 409

    def test_reject_works(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(f"/doc-reader/challan-drafts/{draft_id}/reject", json={"role": "desk4", "username": "desk4_user"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"
