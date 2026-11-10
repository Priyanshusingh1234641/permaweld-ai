"""MASTER TASK v4, Phase 3 — fastapi_service/services/challan_intake_service.py.

STOCK_ENTRIES_FILE is pointed at a tmp path and the real audit-log
persist call is mocked out — never the real data/stock/stock_entries.xlsx
or data/agent_reports/agent_activity_log.json. The real Claude Vision/PDF
call is always mocked — no real network call to Claude.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.document_intake import challan_draft_store


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path):
    with patch.object(challan_draft_store, "_STORE", challan_draft_store.ChallanDraftStore(store_dir=tmp_path / "drafts")):
        yield


@pytest.fixture(autouse=True)
def _isolated_stock_entries_file(tmp_path):
    import routers.data_entry as data_entry_module

    with patch.object(data_entry_module, "STOCK_ENTRIES_FILE", str(tmp_path / "stock_entries.xlsx")), \
         patch("agent_core.integrations.activity_logging.persist_activity_log", MagicMock()):
        yield


CHALLAN_EXTRACTION = {
    "challan_no": {"value": "CH-101", "confidence": "high"},
    "challan_date": {"value": "2026-11-05", "confidence": "high"},
    "customer_name": {"value": "ABC Corp", "confidence": "medium"},
    "vehicle_no": {"value": "KA-01-AB-1234", "confidence": "low"},
    "transporter": {"value": "Speedy Logistics", "confidence": "high"},
    "lr_no": {"value": "LR-9", "confidence": "medium"},
    "items": [{"description": "OMEGA 77 5KG", "qty": 10, "unit": "KG", "confidence": "high"}],
}


class TestExtractChallan:
    def test_wrong_role_is_rejected(self):
        from services.challan_intake_service import extract_challan

        with pytest.raises(PermissionError):
            extract_challan(b"bytes", "jpg", "attacker_role", "user", "scan.jpg")

    def test_image_extraction_is_saved_as_a_draft_with_match_report(self):
        from services.challan_intake_service import extract_challan

        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION), \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            record = extract_challan(b"bytes", "jpg", "desk4", "desk4_user", "scan.jpg")

        assert record["status"] == "draft"
        assert record["extraction"]["challan_no"]["value"] == "CH-101"
        assert "dispatch_match" in record["match_report"]

    def test_pdf_extraction_uses_the_pdf_extractor(self):
        from services.challan_intake_service import extract_challan

        with patch("document_reader.extract_challan_from_pdf", return_value=CHALLAN_EXTRACTION) as mock_pdf, \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            extract_challan(b"pdf-bytes", "pdf", "md", "md_user", "scan.pdf")
        mock_pdf.assert_called_once_with(b"pdf-bytes")

    def test_unsupported_extension_raises_value_error(self):
        from services.challan_intake_service import extract_challan

        with pytest.raises(ValueError):
            extract_challan(b"bytes", "docx", "md", "md_user", "scan.docx")


class TestListAndGetDraft:
    def _make_draft(self):
        from services.challan_intake_service import extract_challan

        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION), \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            return extract_challan(b"bytes", "jpg", "desk4", "desk4_user", "scan.jpg")

    def test_list_then_get(self):
        from services.challan_intake_service import get_draft, list_drafts

        record = self._make_draft()
        assert len(list_drafts("desk4")["drafts"]) == 1
        assert get_draft(record["draft_id"], "desk4")["draft_id"] == record["draft_id"]

    def test_get_missing_draft_raises_keyerror(self):
        from services.challan_intake_service import get_draft

        with pytest.raises(KeyError):
            get_draft("nonexistent", "desk4")


class TestApproveDraft:
    def _make_draft(self):
        from services.challan_intake_service import extract_challan

        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION), \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            return extract_challan(b"bytes", "jpg", "desk4", "desk4_user", "scan.jpg")["draft_id"]

    def test_approve_saves_a_real_stock_dispatch_entry(self):
        from services.challan_intake_service import approve_draft

        draft_id = self._make_draft()
        entries = [{
            "date": "2026-11-05", "product": "OMEGA 77 5KG", "client_name": "ABC Corp",
            "qty_dispatched": 10.0, "invoice_no": "CH-101", "courier": "Speedy Logistics", "docket_no": "LR-9",
        }]
        decided = approve_draft(draft_id, "desk4", "desk4_user", entries)
        assert decided["status"] == "approved"
        assert len(decided["saved_entries"]) == 1

        import routers.data_entry as data_entry_module
        import openpyxl

        wb = openpyxl.load_workbook(data_entry_module.STOCK_ENTRIES_FILE)
        ws = wb["Stock Entries"]
        rows = list(ws.iter_rows(values_only=True))
        assert rows[1][2] == "OMEGA 77 5KG"  # Product column
        assert rows[1][6] == "ABC Corp"  # Client column

    def test_a_false_positive_item_can_be_left_out_of_entries(self):
        from services.challan_intake_service import approve_draft

        extraction_with_two_items = {**CHALLAN_EXTRACTION, "items": [
            {"description": "OMEGA 77 5KG", "qty": 10, "unit": "KG", "confidence": "high"},
            {"description": "a misread smudge", "qty": None, "unit": None, "confidence": "low"},
        ]}
        from services.challan_intake_service import extract_challan

        with patch("document_reader.extract_challan_from_image", return_value=extraction_with_two_items), \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            draft_id = extract_challan(b"bytes", "jpg", "desk4", "desk4_user", "scan.jpg")["draft_id"]

        entries = [{"date": "2026-11-05", "product": "OMEGA 77 5KG", "client_name": "ABC Corp", "qty_dispatched": 10.0}]
        decided = approve_draft(draft_id, "desk4", "desk4_user", entries)
        assert len(decided["saved_entries"]) == 1

    def test_empty_entries_is_rejected(self):
        from services.challan_intake_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(ValueError):
            approve_draft(draft_id, "desk4", "desk4_user", [])

    def test_cannot_approve_twice(self):
        from services.challan_intake_service import approve_draft

        draft_id = self._make_draft()
        entries = [{"date": "2026-11-05", "product": "OMEGA 77 5KG", "client_name": "ABC Corp", "qty_dispatched": 10.0}]
        approve_draft(draft_id, "desk4", "desk4_user", entries)
        with pytest.raises(ValueError):
            approve_draft(draft_id, "desk4", "desk4_user", entries)

    def test_wrong_role_is_rejected(self):
        from services.challan_intake_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(PermissionError):
            approve_draft(draft_id, "attacker_role", "x", [{"date": "2026-11-05", "product": "p", "client_name": "c", "qty_dispatched": 1.0}])


class TestRejectDraft:
    def test_reject_works(self):
        from services.challan_intake_service import extract_challan, reject_draft

        with patch("document_reader.extract_challan_from_image", return_value=CHALLAN_EXTRACTION), \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=MagicMock(list_all=MagicMock(return_value=[]))):
            draft_id = extract_challan(b"bytes", "jpg", "desk4", "desk4_user", "scan.jpg")["draft_id"]

        decided = reject_draft(draft_id, "desk4", "desk4_user")
        assert decided["status"] == "rejected"

    def test_wrong_role_is_rejected(self):
        from services.challan_intake_service import reject_draft

        with pytest.raises(PermissionError):
            reject_draft("whatever", "attacker_role", "x")
