"""MASTER TASK v4, Phase 7 — the unified approvals endpoints added to
fastapi_service/routers/agent_core_approvals.py.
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

from agent_core.collection_intelligence import payment_chaser_draft_store
from agent_core.document_intake import challan_draft_store
from agent_core.quotation import rfq_draft_store
from agent_core.tender_parser import tender_draft_store
from agent_core.whatsapp_cloud import outbound_draft_store
from routers import agent_core_approvals as agent_core_approvals_module


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path):
    with patch.object(rfq_draft_store, "_STORE", rfq_draft_store.RfqDraftStore(store_dir=tmp_path / "rfq")), \
         patch.object(payment_chaser_draft_store, "_STORE", payment_chaser_draft_store.PaymentChaserDraftStore(store_dir=tmp_path / "pc")), \
         patch.object(challan_draft_store, "_STORE", challan_draft_store.ChallanDraftStore(store_dir=tmp_path / "challan")), \
         patch.object(tender_draft_store, "_STORE", tender_draft_store.TenderDraftStore(store_dir=tmp_path / "tender")), \
         patch.object(outbound_draft_store, "_STORE", outbound_draft_store.WhatsAppOutboundDraftStore(store_dir=tmp_path / "wa")):
        yield


@pytest.fixture(autouse=True)
def _isolated_approval_engine():
    from agent_core.approval import approval_engine as approval_engine_module
    from agent_core.approval.approval_engine import ApprovalEngine

    with patch.object(approval_engine_module, "_ENGINE", ApprovalEngine()):
        yield


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(agent_core_approvals_module.router, prefix="/agent-core")
    return TestClient(app)


class TestUnifiedList:
    def test_md_can_list(self, client):
        rfq_draft_store.get_rfq_draft_store().save_draft({"status": "OK", "customer_name": "ABC", "line_items": []}, "x", created_by="desk1")
        resp = client.post("/agent-core/approvals/unified/list", json={"role": "md"})
        assert resp.status_code == 200
        assert resp.json()["total_pending"] == 1

    def test_non_md_is_403(self, client):
        resp = client.post("/agent-core/approvals/unified/list", json={"role": "desk1"})
        assert resp.status_code == 403


class TestUnifiedReject:
    def test_md_can_reject_a_real_rfq_draft(self, client):
        record = rfq_draft_store.get_rfq_draft_store().save_draft({"status": "OK", "line_items": []}, "x", created_by="desk1")
        resp = client.post(
            f"/agent-core/approvals/unified/rfq/{record['draft_id']}/reject",
            json={"role": "md", "username": "md_user", "reason": "not needed"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"

    def test_unknown_item_is_404(self, client):
        resp = client.post("/agent-core/approvals/unified/rfq/nonexistent/reject", json={"role": "md", "username": "md_user"})
        assert resp.status_code == 404

    def test_unknown_source_type_is_400(self, client):
        resp = client.post("/agent-core/approvals/unified/not_a_type/some-id/reject", json={"role": "md", "username": "md_user"})
        assert resp.status_code == 400

    def test_non_md_is_403(self, client):
        record = rfq_draft_store.get_rfq_draft_store().save_draft({"status": "OK", "line_items": []}, "x", created_by="desk1")
        resp = client.post(
            f"/agent-core/approvals/unified/rfq/{record['draft_id']}/reject", json={"role": "desk1", "username": "u"}
        )
        assert resp.status_code == 403
