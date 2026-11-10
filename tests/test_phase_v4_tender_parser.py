"""MASTER TASK v4, Phase 4 — Tender Parser.

Covers: document_reader.py's new tender extractor, agent_core/
tender_parser/* (draft store + deadline reminders), and
fastapi_service/services/tender_parser_service.py. No real network call
to Claude — anthropic.Anthropic is always mocked. modules_data.TENDER_FILE
is pointed at a tmp path — never the real data/tenders.json.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import document_reader  # noqa: E402
from agent_core.tender_parser import tender_draft_store  # noqa: E402
from agent_core.tender_parser.deadline_reminders import (  # noqa: E402
    check_upcoming_tender_deadlines,
    push_tender_deadline_notifications,
)
from agent_core.tender_parser.tender_draft_store import TenderDraftStore  # noqa: E402


def _fake_response(json_text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=json_text)])


TENDER_JSON = """{
    "tender_no": {"value": "GEM/2026/B/1001", "confidence": "high"},
    "buyer": {"value": "Indian Railways", "confidence": "high"},
    "emd_amount": {"value": 50000, "confidence": "medium"},
    "bid_end_date": {"value": "2026-11-20", "confidence": "high"},
    "pre_bid_date": {"value": "2026-11-12", "confidence": "medium"},
    "opening_date": {"value": "2026-11-21", "confidence": "high"},
    "eligibility_notes": {"value": "MSME registered vendors preferred", "confidence": "medium"},
    "boq_items": [
        {"description": "Industrial lubricant supply", "qty": 500, "unit": "KG", "confidence": "high"}
    ]
}"""


class ExtractTenderFromPdfTests(unittest.TestCase):
    def test_parses_a_real_shaped_response(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(TENDER_JSON)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = document_reader.extract_tender_from_pdf(b"fake-pdf-bytes")
        self.assertEqual(result["tender_no"]["value"], "GEM/2026/B/1001")
        self.assertEqual(result["buyer"]["value"], "Indian Railways")
        self.assertEqual(len(result["boq_items"]), 1)

    def test_uses_the_real_current_model(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(TENDER_JSON)
        with patch("anthropic.Anthropic", return_value=mock_client):
            document_reader.extract_tender_from_pdf(b"bytes")
        _, kwargs = mock_client.messages.create.call_args
        self.assertEqual(kwargs["model"], "claude-sonnet-5")

    def test_handles_a_json_fenced_response(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(f"```json\n{TENDER_JSON}\n```")
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = document_reader.extract_tender_from_pdf(b"bytes")
        self.assertEqual(result["tender_no"]["value"], "GEM/2026/B/1001")


def _extraction(**overrides):
    # Deadline fields default to null (not fabricated) — a test that
    # wants to check one specific deadline field passes it explicitly,
    # so a shared default date can never silently leak into another
    # test's window and inflate its expected count.
    base = {
        "tender_no": {"value": "GEM/2026/B/1001", "confidence": "high"},
        "buyer": {"value": "Indian Railways", "confidence": "high"},
        "emd_amount": {"value": 50000, "confidence": "medium"},
        "bid_end_date": {"value": None, "confidence": "low"},
        "pre_bid_date": {"value": None, "confidence": "low"},
        "opening_date": {"value": None, "confidence": "low"},
        "eligibility_notes": {"value": "MSME registered vendors preferred", "confidence": "medium"},
        "boq_items": [{"description": "Industrial lubricant supply", "qty": 500, "unit": "KG", "confidence": "high"}],
    }
    base.update(overrides)
    return base


class TenderDraftStoreTests(unittest.TestCase):
    def test_save_and_get_round_trips(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = TenderDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_extraction(), "tender.pdf", created_by="desk2_user")
            self.assertEqual(store.get(record["draft_id"])["source_filename"], "tender.pdf")
            self.assertEqual(record["status"], "draft")

    def test_decide_approved_records_offer_no(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = TenderDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_extraction(), "tender.pdf", created_by="desk2_user")
            decided = store.decide(record["draft_id"], "approved", decided_by="desk2_user", saved_offer_no="OFFER-1001")
            self.assertEqual(decided["status"], "approved")
            self.assertEqual(decided["saved_offer_no"], "OFFER-1001")

    def test_cannot_decide_twice(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = TenderDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_extraction(), "tender.pdf", created_by="desk2_user")
            store.decide(record["draft_id"], "rejected", decided_by="desk2_user")
            with self.assertRaises(ValueError):
                store.decide(record["draft_id"], "approved", decided_by="desk2_user")

    def test_missing_draft_raises_keyerror(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = TenderDraftStore(store_dir=Path(tmp))
            with self.assertRaises(KeyError):
                store.decide("nonexistent", "approved", decided_by="desk2_user")

    def test_list_all_filters_by_status(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = TenderDraftStore(store_dir=Path(tmp))
            r1 = store.save_draft(_extraction(), "a.pdf", created_by="desk2_user")
            store.save_draft(_extraction(), "b.pdf", created_by="desk2_user")
            store.decide(r1["draft_id"], "approved", decided_by="desk2_user")
            self.assertEqual(len(store.list_all(status="draft")), 1)
            self.assertEqual(len(store.list_all(status="approved")), 1)
            self.assertEqual(len(store.list_all()), 2)


class CheckUpcomingTenderDeadlinesTests(unittest.TestCase):
    def test_a_draft_deadline_within_the_window_is_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(bid_end_date={"value": "2026-11-12", "confidence": "high"}), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                upcoming = check_upcoming_tender_deadlines(today=date(2026, 11, 10), window_days=3)
                bid_end_entries = [u for u in upcoming if u["deadline_type"] == "bid_end_date"]
                self.assertEqual(len(bid_end_entries), 1)
                self.assertEqual(bid_end_entries[0]["days_remaining"], 2)

    def test_a_deadline_outside_the_window_is_not_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(bid_end_date={"value": "2026-12-01", "confidence": "high"}), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                upcoming = check_upcoming_tender_deadlines(today=date(2026, 11, 10), window_days=3)
                self.assertEqual(upcoming, [])

    def test_a_deadline_already_past_is_not_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(bid_end_date={"value": "2026-11-01", "confidence": "high"}), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                upcoming = check_upcoming_tender_deadlines(today=date(2026, 11, 10), window_days=3)
                self.assertEqual(upcoming, [])

    def test_a_pending_undecided_draft_is_never_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                store.save_draft(_extraction(bid_end_date={"value": "2026-11-12", "confidence": "high"}), "t.pdf", created_by="u")

                upcoming = check_upcoming_tender_deadlines(today=date(2026, 11, 10), window_days=3)
                self.assertEqual(upcoming, [])

    def test_all_three_deadline_fields_can_be_reported_independently(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(
                    pre_bid_date={"value": "2026-11-11", "confidence": "high"},
                    bid_end_date={"value": "2026-11-12", "confidence": "high"},
                    opening_date={"value": "2026-11-13", "confidence": "high"},
                ), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                upcoming = check_upcoming_tender_deadlines(today=date(2026, 11, 10), window_days=3)
                self.assertEqual({u["deadline_type"] for u in upcoming}, {"pre_bid_date", "bid_end_date", "opening_date"})


class PushTenderDeadlineNotificationsTests(unittest.TestCase):
    def test_pushes_one_notification_per_upcoming_deadline(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(bid_end_date={"value": "2026-11-12", "confidence": "high"}), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                with tempfile.TemporaryDirectory() as notif_tmp:
                    import agent_core.quotation_followup.internal_notifications as notif_module
                    with patch.object(notif_module, "CDN_PATH", Path(notif_tmp) / "cdn.json"), \
                         patch.object(notif_module, "_DEDUP", notif_module._DedupStore(store_dir=Path(notif_tmp))):
                        pushed = push_tender_deadline_notifications(today=date(2026, 11, 10), window_days=3)
        self.assertEqual(len(pushed), 1)
        self.assertEqual(pushed[0]["to_desks"], ["desk2", "md"])

    def test_the_same_deadline_on_the_same_day_is_never_pushed_twice(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tender_draft_store, "_STORE", TenderDraftStore(store_dir=Path(tmp))):
                store = tender_draft_store.get_tender_draft_store()
                record = store.save_draft(_extraction(bid_end_date={"value": "2026-11-12", "confidence": "high"}), "t.pdf", created_by="u")
                store.decide(record["draft_id"], "approved", decided_by="u")

                with tempfile.TemporaryDirectory() as notif_tmp:
                    import agent_core.quotation_followup.internal_notifications as notif_module
                    with patch.object(notif_module, "CDN_PATH", Path(notif_tmp) / "cdn.json"), \
                         patch.object(notif_module, "_DEDUP", notif_module._DedupStore(store_dir=Path(notif_tmp))):
                        first = push_tender_deadline_notifications(today=date(2026, 11, 10), window_days=3)
                        second = push_tender_deadline_notifications(today=date(2026, 11, 10), window_days=3)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 0)


if __name__ == "__main__":
    unittest.main()
