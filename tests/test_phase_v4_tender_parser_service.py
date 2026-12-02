"""MASTER TASK v4, Phase 4 — fastapi_service/services/tender_parser_service.py.

modules_data.TENDER_FILE is pointed at a tmp path — never the real
data/tenders.json. The real Claude PDF call is always mocked.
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

from agent_core.tender_parser import tender_draft_store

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
def _isolated_store(tmp_path):
    with patch.object(tender_draft_store, "_STORE", tender_draft_store.TenderDraftStore(store_dir=tmp_path / "drafts")):
        yield


@pytest.fixture(autouse=True)
def _isolated_tender_file(tmp_path):
    """Keep the real data/tenders.json out of this suite.

    Patching modules_data.TENDER_FILE alone stopped being enough on
    2026-12-03, when save_tender_entry() moved onto agent_core.portal's
    PortalStore — that reads its path from portal.config.DEFAULT_PATHS, so
    the write slipped out from under this fixture and a fake "Indian
    Railways" tender landed in the REAL store. Both paths are isolated now.
    """
    import modules_data
    from agent_core.portal.config import PortalPaths

    with patch.object(modules_data, "TENDER_FILE", str(tmp_path / "tenders.json")),          patch("agent_core.portal.config.DEFAULT_PATHS", PortalPaths.under(tmp_path)),          patch("agent_core.portal.linking.DEFAULT_PATHS", PortalPaths.under(tmp_path)):
        yield


class TestParseTender:
    def test_wrong_role_is_rejected(self):
        from services.tender_parser_service import parse_tender

        with pytest.raises(PermissionError):
            parse_tender(b"bytes", "attacker_role", "user", "tender.pdf")

    def test_pdf_parsing_is_saved_as_a_draft(self):
        from services.tender_parser_service import parse_tender

        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            record = parse_tender(b"bytes", "desk2", "desk2_user", "tender.pdf")

        assert record["status"] == "draft"
        assert record["extraction"]["tender_no"]["value"] == "GEM/2026/B/1001"


class TestListAndGetDraft:
    def _make_draft(self):
        from services.tender_parser_service import parse_tender

        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            return parse_tender(b"bytes", "desk2", "desk2_user", "tender.pdf")

    def test_list_then_get(self):
        from services.tender_parser_service import get_draft, list_drafts

        record = self._make_draft()
        assert len(list_drafts("desk2")["drafts"]) == 1
        assert get_draft(record["draft_id"], "desk2")["draft_id"] == record["draft_id"]

    def test_get_missing_draft_raises_keyerror(self):
        from services.tender_parser_service import get_draft

        with pytest.raises(KeyError):
            get_draft("nonexistent", "desk2")


class TestApproveDraft:
    def _make_draft(self):
        from services.tender_parser_service import parse_tender

        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            return parse_tender(b"bytes", "desk2", "desk2_user", "tender.pdf")["draft_id"]

    def test_approve_saves_a_real_tender_entry(self):
        from services.tender_parser_service import approve_draft

        draft_id = self._make_draft()
        entry = {"offer_no": "OFFER-GEM-1001", "client_name": "Indian Railways", "tender_value": 50000.0, "status": "Pending"}
        decided = approve_draft(draft_id, "desk2", "desk2_user", entry)
        assert decided["status"] == "approved"
        assert decided["saved_offer_no"] == "OFFER-GEM-1001"

        import modules_data

        tenders = modules_data.load_tenders()
        assert len(tenders) == 1
        assert tenders[0]["offer_no"] == "OFFER-GEM-1001"
        assert tenders[0]["client_name"] == "Indian Railways"

    def test_cannot_approve_twice(self):
        from services.tender_parser_service import approve_draft

        draft_id = self._make_draft()
        entry = {"offer_no": "OFFER-GEM-1001", "client_name": "Indian Railways"}
        approve_draft(draft_id, "desk2", "desk2_user", entry)
        with pytest.raises(ValueError):
            approve_draft(draft_id, "desk2", "desk2_user", entry)

    def test_wrong_role_is_rejected(self):
        from services.tender_parser_service import approve_draft

        draft_id = self._make_draft()
        with pytest.raises(PermissionError):
            approve_draft(draft_id, "attacker_role", "x", {"offer_no": "O-1", "client_name": "C"})

    def test_missing_draft_raises_keyerror(self):
        from services.tender_parser_service import approve_draft

        with pytest.raises(KeyError):
            approve_draft("nonexistent", "desk2", "u", {"offer_no": "O-1", "client_name": "C"})


class TestRejectDraft:
    def test_reject_works(self):
        from services.tender_parser_service import parse_tender, reject_draft

        with patch("document_reader.extract_tender_from_pdf", return_value=TENDER_EXTRACTION):
            draft_id = parse_tender(b"bytes", "desk2", "desk2_user", "tender.pdf")["draft_id"]

        decided = reject_draft(draft_id, "desk2", "desk2_user")
        assert decided["status"] == "rejected"

    def test_wrong_role_is_rejected(self):
        from services.tender_parser_service import reject_draft

        with pytest.raises(PermissionError):
            reject_draft("whatever", "attacker_role", "x")


class TestDeadlineReminderSweep:
    def test_run_deadline_reminder_sweep_returns_completed(self):
        from services.tender_parser_service import run_deadline_reminder_sweep

        result = run_deadline_reminder_sweep()
        assert result["status"] == "completed"
        assert result["notifications_sent"] == []

    def test_list_upcoming_deadlines_wrong_role_is_rejected(self):
        from services.tender_parser_service import list_upcoming_deadlines

        with pytest.raises(PermissionError):
            list_upcoming_deadlines("attacker_role")
