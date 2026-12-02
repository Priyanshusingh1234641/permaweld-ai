"""MASTER TASK v4, Phase 4 — the Tender Parser endpoints added to
fastapi_service/routers/tender.py.

Mounts ONLY this router on a fresh FastAPI() app. modules_data.TENDER_FILE
is pointed at a tmp path. The real Claude call is always mocked.
"""
from __future__ import annotations

import io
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

from agent_core.tender_parser import tender_draft_store
from routers import tender as tender_module

TENDER_EXTRACTION = {
    "tender_no": {"value": "GEM/2026/B/1001", "confidence": "high"},
    "buyer": {"value": "Indian Railways", "confidence": "high"},
    "emd_amount": {"value": 50000, "confidence": "medium"},
    "bid_end_date": {"value": "2026-11-20", "confidence": "high"},
    "pre_bid_date": {"value": None, "confidence": "low"},
    "opening_date": {"value": "2026-11-21", "confidence": "high"},
    "eligibility_notes": {"value": "MSME registered vendors preferred", "confidence": "medium"},
    "boq_items": [{"description": "Industrial lubricant supply", "qty": 500, "unit": "KG", "confidence": "high"}],
}


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    """Patching modules_data.TENDER_FILE alone stopped being enough on
    2026-12-03, when save_tender_entry() moved onto agent_core.portal's
    PortalStore — it reads its path from portal.config.DEFAULT_PATHS, so
    the write slipped out from under this fixture and a fake "Indian
    Railways" tender landed in the REAL data/tenders.json."""
    import modules_data
    from agent_core.portal.config import PortalPaths

    with patch.object(tender_draft_store, "_STORE", tender_draft_store.TenderDraftStore(store_dir=tmp_path / "drafts")), \
         patch.object(modules_data, "TENDER_FILE", str(tmp_path / "tenders.json")),          patch("agent_core.portal.config.DEFAULT_PATHS", PortalPaths.under(tmp_path)),          patch("agent_core.portal.linking.DEFAULT_PATHS", PortalPaths.under(tmp_path)):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(tender_module.router, prefix="/tender")
    return TestClient(app)


class TestParseEndpoint:
    def test_parses_and_creates_a_draft(self, client):
        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            resp = client.post(
                "/tender/parse",
                params={"role": "desk2", "username": "desk2_user"},
                files={"file": ("tender.pdf", io.BytesIO(b"fake-pdf-bytes"), "application/pdf")},
            )
        assert resp.status_code == 200
        assert resp.json()["extraction"]["tender_no"]["value"] == "GEM/2026/B/1001"

    def test_unsupported_extension_is_400(self, client):
        resp = client.post(
            "/tender/parse",
            params={"role": "desk2", "username": "desk2_user"},
            files={"file": ("tender.docx", io.BytesIO(b"bytes"), "application/octet-stream")},
        )
        assert resp.status_code == 400

    def test_wrong_role_is_403(self, client):
        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            resp = client.post(
                "/tender/parse",
                params={"role": "attacker_role", "username": "x"},
                files={"file": ("tender.pdf", io.BytesIO(b"bytes"), "application/pdf")},
            )
        assert resp.status_code == 403


class TestListAndGetDraftEndpoints:
    def _create_draft(self, client):
        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            resp = client.post(
                "/tender/parse",
                params={"role": "desk2", "username": "desk2_user"},
                files={"file": ("tender.pdf", io.BytesIO(b"bytes"), "application/pdf")},
            )
        return resp.json()["draft_id"]

    def test_list_then_get(self, client):
        draft_id = self._create_draft(client)
        listed = client.get("/tender/drafts", params={"role": "desk2"})
        assert len(listed.json()["drafts"]) == 1
        fetched = client.get(f"/tender/drafts/{draft_id}", params={"role": "desk2"})
        assert fetched.json()["draft_id"] == draft_id

    def test_get_unknown_draft_is_404(self, client):
        resp = client.get("/tender/drafts/nonexistent", params={"role": "desk2"})
        assert resp.status_code == 404


class TestApproveAndRejectEndpoints:
    def _create_draft(self, client):
        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            resp = client.post(
                "/tender/parse",
                params={"role": "desk2", "username": "desk2_user"},
                files={"file": ("tender.pdf", io.BytesIO(b"bytes"), "application/pdf")},
            )
        return resp.json()["draft_id"]

    def test_approve_saves_a_real_entry(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(
            f"/tender/drafts/{draft_id}/approve",
            json={"role": "desk2", "username": "desk2_user", "entry": {"offer_no": "OFFER-1", "client_name": "Indian Railways"}},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "approved"

    def test_approve_twice_is_409(self, client):
        draft_id = self._create_draft(client)
        body = {"role": "desk2", "username": "desk2_user", "entry": {"offer_no": "OFFER-1", "client_name": "Indian Railways"}}
        client.post(f"/tender/drafts/{draft_id}/approve", json=body)
        resp = client.post(f"/tender/drafts/{draft_id}/approve", json=body)
        assert resp.status_code == 409

    def test_reject_works(self, client):
        draft_id = self._create_draft(client)
        resp = client.post(f"/tender/drafts/{draft_id}/reject", json={"role": "desk2", "username": "desk2_user"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"


class TestDeadlineEndpoints:
    def test_upcoming_deadlines_endpoint(self, client):
        resp = client.get("/tender/deadlines/upcoming", params={"role": "desk2"})
        assert resp.status_code == 200
        assert resp.json() == {"upcoming": []}

    def test_run_reminder_sweep_endpoint(self, client):
        resp = client.post("/tender/deadlines/run-reminder-sweep")
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"
