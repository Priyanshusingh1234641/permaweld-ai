"""MASTER TASK v4, Phase 3 — Challan Vision OCR.

Covers: document_reader.py's new challan extractors (+ the stale
CLAUDE_MODEL fix, + the shared JSON-fence-stripping helper) and
agent_core/document_intake/* (matcher + draft store). No real network
call to Claude — anthropic.Anthropic is always mocked.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import document_reader  # noqa: E402
from agent_core.document_intake.challan_draft_store import ChallanDraftStore  # noqa: E402
from agent_core.document_intake.challan_matcher import (  # noqa: E402
    build_challan_match_report,
    compare_against_dispatch,
    compare_against_tally,
    find_dispatch_record,
    find_tally_sales_voucher,
)


def _fake_response(json_text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=json_text)])


CHALLAN_JSON = """{
    "challan_no": {"value": "CH-101", "confidence": "high"},
    "challan_date": {"value": "2026-11-05", "confidence": "high"},
    "customer_name": {"value": "ABC Corp", "confidence": "medium"},
    "vehicle_no": {"value": "KA-01-AB-1234", "confidence": "low"},
    "transporter": {"value": "Speedy Logistics", "confidence": "high"},
    "lr_no": {"value": "LR-9", "confidence": "medium"},
    "items": [
        {"description": "OMEGA 77 5KG", "qty": 10, "unit": "KG", "confidence": "high"}
    ]
}"""


class DocumentReaderModelFixTests(unittest.TestCase):
    def test_claude_model_is_the_real_current_model_not_the_stale_one(self):
        self.assertEqual(document_reader.CLAUDE_MODEL, "claude-sonnet-5")
        self.assertNotEqual(document_reader.CLAUDE_MODEL, "claude-sonnet-4-6")


class StripJsonFenceTests(unittest.TestCase):
    def test_plain_json_is_unchanged(self):
        self.assertEqual(document_reader._strip_json_fence('{"a": 1}'), '{"a": 1}')

    def test_fenced_with_json_tag(self):
        self.assertEqual(document_reader._strip_json_fence('```json\n{"a": 1}\n```'), '{"a": 1}')

    def test_fenced_without_tag(self):
        self.assertEqual(document_reader._strip_json_fence('```\n{"a": 1}\n```'), '{"a": 1}')


class ExtractChallanFromImageTests(unittest.TestCase):
    def test_parses_a_real_shaped_response(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(CHALLAN_JSON)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = document_reader.extract_challan_from_image(b"fake-bytes")
        self.assertEqual(result["challan_no"]["value"], "CH-101")
        self.assertEqual(result["challan_no"]["confidence"], "high")
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["qty"], 10)

    def test_uses_the_real_current_model(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(CHALLAN_JSON)
        with patch("anthropic.Anthropic", return_value=mock_client):
            document_reader.extract_challan_from_image(b"fake-bytes")
        _, kwargs = mock_client.messages.create.call_args
        self.assertEqual(kwargs["model"], "claude-sonnet-5")

    def test_handles_a_json_fenced_response(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(f"```json\n{CHALLAN_JSON}\n```")
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = document_reader.extract_challan_from_image(b"fake-bytes")
        self.assertEqual(result["challan_no"]["value"], "CH-101")


class ExtractChallanFromPdfTests(unittest.TestCase):
    def test_parses_a_real_shaped_response(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_response(CHALLAN_JSON)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = document_reader.extract_challan_from_pdf(b"fake-pdf-bytes")
        self.assertEqual(result["transporter"]["value"], "Speedy Logistics")


def _challan(**overrides):
    base = {
        "challan_no": {"value": "CH-101", "confidence": "high"},
        "challan_date": {"value": "2026-11-05", "confidence": "high"},
        "customer_name": {"value": "ABC Corp", "confidence": "medium"},
        "vehicle_no": {"value": "KA-01-AB-1234", "confidence": "low"},
        "transporter": {"value": "Speedy Logistics", "confidence": "high"},
        "lr_no": {"value": "LR-9", "confidence": "medium"},
        "items": [{"description": "OMEGA 77 5KG", "qty": 10, "unit": "KG", "confidence": "high"}],
    }
    base.update(overrides)
    return base


def _dispatch_row(**overrides):
    base = {
        "inv_date": "2026-11-05",
        "inv_no": "CH-101",
        "customer": "ABC Corp",
        "line_items": [{"product": "OMEGA 77 5KG", "qty_raw": "10"}],
        "transporter": "Speedy Logistics",
        "lr_no": "LR-9",
        "tally_voucher_no": "PMB/26-27/CH-101",
    }
    base.update(overrides)
    return base


class FindDispatchRecordTests(unittest.TestCase):
    def test_matches_by_invoice_number(self):
        rows = [_dispatch_row(inv_no="OTHER"), _dispatch_row(inv_no="CH-101")]
        found = find_dispatch_record(_challan(), dispatch_rows=rows)
        self.assertIsNotNone(found)
        self.assertEqual(found["inv_no"], "CH-101")

    def test_falls_back_to_customer_and_date_when_no_challan_no(self):
        challan = _challan(challan_no={"value": None, "confidence": "low"})
        rows = [_dispatch_row()]
        found = find_dispatch_record(challan, dispatch_rows=rows)
        self.assertIsNotNone(found)

    def test_no_match_returns_none(self):
        challan = _challan(challan_no={"value": "NOPE", "confidence": "high"}, customer_name={"value": "Nobody", "confidence": "high"})
        found = find_dispatch_record(challan, dispatch_rows=[_dispatch_row()])
        self.assertIsNone(found)

    def test_empty_dispatch_rows_returns_none_never_crashes(self):
        self.assertIsNone(find_dispatch_record(_challan(), dispatch_rows=[]))


class CompareAgainstDispatchTests(unittest.TestCase):
    def test_no_dispatch_record_is_no_mismatches(self):
        self.assertEqual(compare_against_dispatch(_challan(), None), [])

    def test_clean_match_has_no_mismatches(self):
        self.assertEqual(compare_against_dispatch(_challan(), _dispatch_row()), [])

    def test_customer_mismatch_is_reported_concretely(self):
        mismatches = compare_against_dispatch(_challan(), _dispatch_row(customer="XYZ Corp"))
        self.assertEqual(len(mismatches), 1)
        self.assertIn("ABC Corp", mismatches[0])
        self.assertIn("XYZ Corp", mismatches[0])

    def test_date_mismatch_is_reported(self):
        mismatches = compare_against_dispatch(_challan(), _dispatch_row(inv_date="2026-11-04"))
        self.assertTrue(any("Date" in m for m in mismatches))

    def test_item_not_found_on_dispatch_is_reported(self):
        challan = _challan(items=[{"description": "SOMETHING ELSE ENTIRELY", "qty": 5, "unit": "KG", "confidence": "high"}])
        mismatches = compare_against_dispatch(challan, _dispatch_row())
        self.assertTrue(any("SOMETHING ELSE ENTIRELY" in m for m in mismatches))


class FindTallySalesVoucherTests(unittest.TestCase):
    def test_no_dispatch_record_returns_none(self):
        self.assertIsNone(find_tally_sales_voucher(None))

    def test_no_tally_voucher_no_returns_none(self):
        self.assertIsNone(find_tally_sales_voucher(_dispatch_row(tally_voucher_no=None)))

    def test_finds_a_real_matching_voucher(self):
        fake_store = MagicMock()
        fake_store.list_all.return_value = [
            {"data": {"voucher_no": "PMB/26-27/CH-101", "party": "ABC Corp", "date": "2026-11-05", "amount": 50000}},
        ]
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_store):
            found = find_tally_sales_voucher(_dispatch_row())
        self.assertIsNotNone(found)
        self.assertEqual(found["party"], "ABC Corp")

    def test_no_matching_voucher_returns_none(self):
        fake_store = MagicMock()
        fake_store.list_all.return_value = [{"data": {"voucher_no": "PMB/26-27/OTHER"}}]
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_store):
            found = find_tally_sales_voucher(_dispatch_row())
        self.assertIsNone(found)


class CompareAgainstTallyTests(unittest.TestCase):
    def test_no_tally_record_is_no_mismatches(self):
        self.assertEqual(compare_against_tally(_challan(), None), [])

    def test_clean_match_has_no_mismatches(self):
        tally_record = {"party": "ABC Corp", "date": "2026-11-05"}
        self.assertEqual(compare_against_tally(_challan(), tally_record), [])

    def test_party_mismatch_is_reported(self):
        tally_record = {"party": "XYZ Corp", "date": "2026-11-05"}
        mismatches = compare_against_tally(_challan(), tally_record)
        self.assertEqual(len(mismatches), 1)


class BuildChallanMatchReportTests(unittest.TestCase):
    def test_composes_dispatch_and_tally_checks(self):
        fake_dispatch_store = MagicMock()
        fake_dispatch_store.list_all.return_value = [_dispatch_row()]
        fake_tally_store = MagicMock()
        fake_tally_store.list_all.return_value = [
            {"data": {"voucher_no": "PMB/26-27/CH-101", "party": "ABC Corp", "date": "2026-11-05"}},
        ]
        with patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=fake_dispatch_store), \
             patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_tally_store):
            report = build_challan_match_report(_challan())

        self.assertTrue(report["dispatch_match"]["found"])
        self.assertEqual(report["dispatch_match"]["mismatches"], [])
        self.assertTrue(report["tally_match"]["found"])
        self.assertEqual(report["tally_match"]["mismatches"], [])

    def test_no_dispatch_record_means_no_tally_lookup_either(self):
        fake_dispatch_store = MagicMock()
        fake_dispatch_store.list_all.return_value = []
        with patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store", return_value=fake_dispatch_store):
            report = build_challan_match_report(_challan())
        self.assertFalse(report["dispatch_match"]["found"])
        self.assertFalse(report["tally_match"]["found"])


class ChallanDraftStoreTests(unittest.TestCase):
    def test_save_and_get_round_trips(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ChallanDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_challan(), {"dispatch_match": {}, "tally_match": {}}, "scan1.jpg", created_by="desk4_user")
            self.assertEqual(store.get(record["draft_id"])["source_filename"], "scan1.jpg")
            self.assertEqual(record["status"], "draft")

    def test_decide_approved_records_saved_entries(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ChallanDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_challan(), {}, "scan1.jpg", created_by="desk4_user")
            decided = store.decide(record["draft_id"], "approved", decided_by="desk4_user", saved_entries=[{"product": "OMEGA 77 5KG"}])
            self.assertEqual(decided["status"], "approved")
            self.assertEqual(decided["saved_entries"], [{"product": "OMEGA 77 5KG"}])

    def test_cannot_decide_twice(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ChallanDraftStore(store_dir=Path(tmp))
            record = store.save_draft(_challan(), {}, "scan1.jpg", created_by="desk4_user")
            store.decide(record["draft_id"], "rejected", decided_by="desk4_user")
            with self.assertRaises(ValueError):
                store.decide(record["draft_id"], "approved", decided_by="desk4_user")

    def test_missing_draft_raises_keyerror(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ChallanDraftStore(store_dir=Path(tmp))
            with self.assertRaises(KeyError):
                store.decide("nonexistent", "approved", decided_by="desk4_user")

    def test_list_all_filters_by_status(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store = ChallanDraftStore(store_dir=Path(tmp))
            r1 = store.save_draft(_challan(), {}, "scan1.jpg", created_by="desk4_user")
            store.save_draft(_challan(), {}, "scan2.jpg", created_by="desk4_user")
            store.decide(r1["draft_id"], "approved", decided_by="desk4_user")
            self.assertEqual(len(store.list_all(status="draft")), 1)
            self.assertEqual(len(store.list_all(status="approved")), 1)
            self.assertEqual(len(store.list_all()), 2)


if __name__ == "__main__":
    unittest.main()
