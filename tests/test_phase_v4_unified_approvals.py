"""MASTER TASK v4, Phase 7 — unified /approvals aggregation.

Every underlying draft store is pointed at a tmp_path; the
ApprovalEngine uses its own default in-memory store so a fresh instance
per test never touches the real persisted approval records.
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

from agent_core.collection_intelligence import payment_chaser_draft_store
from agent_core.document_intake import challan_draft_store
from agent_core.quotation import rfq_draft_store
from agent_core.tender_parser import tender_draft_store
from agent_core.whatsapp_cloud import outbound_draft_store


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


class TestListUnifiedPending:
    def test_wrong_role_is_rejected(self):
        from services.unified_approvals_service import list_unified_pending

        with pytest.raises(PermissionError):
            list_unified_pending("desk1")

    def test_empty_when_nothing_is_pending(self):
        from services.unified_approvals_service import list_unified_pending

        result = list_unified_pending("md")
        assert result["pending"] == []
        assert result["total_pending"] == 0

    def test_includes_a_real_rfq_draft(self):
        from services.unified_approvals_service import list_unified_pending

        rfq_draft_store.get_rfq_draft_store().save_draft(
            {"status": "OK", "customer_name": "ABC Corp", "line_items": []}, "quote 5kg omega", created_by="desk1",
        )
        result = list_unified_pending("md")
        assert result["total_pending"] == 1
        assert result["pending"][0]["source_type"] == "rfq"
        assert "ABC Corp" in result["pending"][0]["title"]
        assert result["pending"][0]["related_page"] == "/quotations?tab=rfq"

    def test_includes_a_real_payment_chaser_draft(self):
        from services.unified_approvals_service import list_unified_pending

        chaser = {"client_name": "XYZ Traders", "risk": "HIGH", "total_outstanding": 50000.0, "overdue_days": 10, "tier": 1, "variants": {}}
        payment_chaser_draft_store.get_payment_chaser_draft_store().save_draft(chaser, "xyz traders", created_by="desk3")
        result = list_unified_pending("md")
        assert result["counts_by_source"]["payment_chaser"] == 1

    def test_includes_a_real_challan_draft(self):
        from services.unified_approvals_service import list_unified_pending

        extraction = {"customer_name": {"value": "ABC Corp", "confidence": "high"}, "items": [{"description": "x"}]}
        challan_draft_store.get_challan_draft_store().save_draft(extraction, {}, "scan.jpg", created_by="desk4")
        result = list_unified_pending("md")
        assert result["counts_by_source"]["challan"] == 1

    def test_includes_a_real_tender_draft(self):
        from services.unified_approvals_service import list_unified_pending

        extraction = {"tender_no": {"value": "GEM/1", "confidence": "high"}, "buyer": {"value": "Railways", "confidence": "high"}}
        tender_draft_store.get_tender_draft_store().save_draft(extraction, "tender.pdf", created_by="desk2")
        result = list_unified_pending("md")
        assert result["counts_by_source"]["tender"] == 1

    def test_includes_a_real_whatsapp_outbound_draft(self):
        from services.unified_approvals_service import list_unified_pending

        outbound_draft_store.get_whatsapp_outbound_draft_store().save_draft("rfq_acknowledgement", "919999999999", {}, created_by="md")
        result = list_unified_pending("md")
        assert result["counts_by_source"]["whatsapp_outbound"] == 1

    def test_decided_drafts_are_never_shown_as_pending(self):
        from services.unified_approvals_service import list_unified_pending

        store = rfq_draft_store.get_rfq_draft_store()
        record = store.save_draft({"status": "OK", "line_items": []}, "x", created_by="desk1")
        store.decide(record["draft_id"], rfq_draft_store.STATUS_REJECTED, decided_by="md")
        result = list_unified_pending("md")
        assert result["total_pending"] == 0

    def test_a_pending_approval_engine_record_is_included(self):
        from agent_core.approval.approval_engine import get_approval_engine
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory
        from services.unified_approvals_service import list_unified_pending

        candidate = ApprovalCandidate(event_id="evt1", recommended_action="Contact ABC Corp", risk_level=RiskCategory.HIGH, reason="overdue")
        get_approval_engine().create(candidate)
        result = list_unified_pending("md")
        assert result["counts_by_source"]["management_action"] == 1


class TestRejectUnifiedItem:
    def test_rejects_a_real_rfq_draft(self):
        from services.unified_approvals_service import reject_unified_item

        record = rfq_draft_store.get_rfq_draft_store().save_draft({"status": "OK", "line_items": []}, "x", created_by="desk1")
        decided = reject_unified_item("rfq", record["draft_id"], "md", "md_user", reason="wrong items")
        assert decided["status"] == "rejected"

    def test_rejects_a_real_payment_chaser_draft(self):
        from services.unified_approvals_service import reject_unified_item

        chaser = {"client_name": "XYZ", "risk": "HIGH", "total_outstanding": 1.0, "overdue_days": 1, "tier": 1, "variants": {}}
        record = payment_chaser_draft_store.get_payment_chaser_draft_store().save_draft(chaser, "xyz", created_by="desk3")
        decided = reject_unified_item("payment_chaser", record["draft_id"], "md", "md_user")
        assert decided["status"] == "rejected"

    def test_rejects_a_real_challan_draft(self):
        from services.unified_approvals_service import reject_unified_item

        record = challan_draft_store.get_challan_draft_store().save_draft({"items": []}, {}, "scan.jpg", created_by="desk4")
        decided = reject_unified_item("challan", record["draft_id"], "md", "md_user")
        assert decided["status"] == "rejected"

    def test_rejects_a_real_tender_draft(self):
        from services.unified_approvals_service import reject_unified_item

        record = tender_draft_store.get_tender_draft_store().save_draft({}, "t.pdf", created_by="desk2")
        decided = reject_unified_item("tender", record["draft_id"], "md", "md_user")
        assert decided["status"] == "rejected"

    def test_rejects_a_real_whatsapp_outbound_draft(self):
        from services.unified_approvals_service import reject_unified_item

        record = outbound_draft_store.get_whatsapp_outbound_draft_store().save_draft("rfq_acknowledgement", "919999999999", {}, created_by="md")
        decided = reject_unified_item("whatsapp_outbound", record["draft_id"], "md", "md_user")
        assert decided["status"] == "rejected"

    def test_unknown_source_type_raises(self):
        from services.unified_approvals_service import reject_unified_item

        with pytest.raises(ValueError):
            reject_unified_item("not_a_real_type", "some-id", "md", "md_user")

    def test_wrong_role_is_rejected(self):
        from services.unified_approvals_service import reject_unified_item

        record = rfq_draft_store.get_rfq_draft_store().save_draft({"status": "OK", "line_items": []}, "x", created_by="desk1")
        with pytest.raises(PermissionError):
            reject_unified_item("rfq", record["draft_id"], "desk1", "desk1_user")
