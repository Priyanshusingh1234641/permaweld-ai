"""MASTER TASK v4, Phase 1 — Smart RFQ Quote Agent
(agent_core/quotation/rfq_agent.py).

Every real dependency (Claude, Tally store, customer identity,
analytics-store sales lines, the stock manager report store) is
mocked — no real network call, no real on-disk store touched.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.quotation import rfq_agent


def _fake_anthropic_response(json_text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=json_text)])


def _empty_identity_store() -> CustomerIdentityStore:
    """Owner request, 2026-11-25 — extract_rfq_text() now also reads the
    customer identity store (for masking, see test_rfq_masking.py).
    Every test in THIS file passes an isolated, empty temp store rather
    than silently falling through to the real singleton (data/customer_
    identity/customer_identity_store.json) — the same "never the real
    store in a test" convention test_phase28_canonical_identity.py's own
    header already establishes."""
    tmp = tempfile.TemporaryDirectory()
    return CustomerIdentityStore(store_dir=tmp.name)


_EMPTY_KNOWN_PERSON_NAMES: set[str] = set()
"""Same isolation convention as _empty_identity_store() above, for the
person-name masking added 2026-11-25 — every test in this file passes
this instead of silently falling through to the real users.json."""


class ExtractRfqTextTests(unittest.TestCase):
    def test_empty_text_is_an_error_never_a_crash(self):
        result = rfq_agent.extract_rfq_text("", identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result["status"], "ERROR")

    def test_parses_a_real_shaped_claude_response(self):
        json_text = (
            '{"customer_name": "ABC Corp", "delivery_place": "Mumbai", '
            '"items": [{"description": "OMEGA 77 5KG grease", "qty": 10, "unit": "KG"}]}'
        )
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response(json_text)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = rfq_agent.extract_rfq_text(
                "Please quote 10 KG of OMEGA 77 5KG grease, deliver to Mumbai. - ABC Corp",
                identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES,
            )
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["customer_name"], "ABC Corp")
        self.assertEqual(result["delivery_place"], "Mumbai")
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["qty"], 10.0)

    def test_missing_qty_defaults_to_one_never_invented_higher(self):
        json_text = '{"customer_name": null, "delivery_place": null, "items": [{"description": "a widget", "qty": null, "unit": null}]}'
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response(json_text)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = rfq_agent.extract_rfq_text("need a widget", identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result["items"][0]["qty"], 1.0)

    def test_blank_item_description_is_dropped_not_kept_as_empty(self):
        json_text = '{"customer_name": null, "delivery_place": null, "items": [{"description": "", "qty": 1}]}'
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response(json_text)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = rfq_agent.extract_rfq_text("...", identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result["items"], [])

    def test_unparseable_model_output_is_an_error_not_a_crash(self):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response("not json at all")
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = rfq_agent.extract_rfq_text("some RFQ", identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result["status"], "ERROR")

    def test_api_failure_is_an_error_not_a_crash(self):
        with patch("anthropic.Anthropic", side_effect=RuntimeError("no API key")):
            result = rfq_agent.extract_rfq_text("some RFQ", identity_store=_empty_identity_store(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("no API key", result["reason"])


class MatchItemToTallyTests(unittest.TestCase):
    def test_exact_normalized_match_is_high_confidence(self):
        name, confidence = rfq_agent.match_item_to_tally("OMEGA 77 5KG STD", ["OMEGA 77 5KG STD", "OMEGA 85 5KG"])
        self.assertEqual(name, "OMEGA 77 5KG STD")
        self.assertEqual(confidence, "high")

    def test_squash_match_ignores_separators(self):
        name, confidence = rfq_agent.match_item_to_tally("TLV-JA3_16/15mm", ["TLV JA3 16 15mm"])
        self.assertEqual(name, "TLV JA3 16 15mm")
        self.assertEqual(confidence, "high")

    def test_substring_match_is_low_confidence(self):
        name, confidence = rfq_agent.match_item_to_tally("OMEGA 77", ["OMEGA 77 5KG STD"])
        self.assertEqual(name, "OMEGA 77 5KG STD")
        self.assertEqual(confidence, "low")

    def test_no_match_returns_none_never_a_fabricated_guess(self):
        name, confidence = rfq_agent.match_item_to_tally("completely unrelated widget", ["OMEGA 77 5KG STD"])
        self.assertIsNone(name)
        self.assertEqual(confidence, "none")


class ResolveItemPriceTests(unittest.TestCase):
    def _rows(self):
        return [
            {"stock_item_name": "OMEGA 77 5KG STD", "canonical_customer_id": "cust-1", "date": "2026-10-01", "actual_qty": 10, "amount": 1000},
            {"stock_item_name": "OMEGA 77 5KG STD", "canonical_customer_id": "cust-1", "date": "2026-10-15", "actual_qty": 5, "amount": 600},  # most recent to cust-1
            {"stock_item_name": "OMEGA 77 5KG STD", "canonical_customer_id": "cust-2", "date": "2026-11-01", "actual_qty": 2, "amount": 300},  # most recent overall
        ]

    def test_prefers_this_customers_most_recent_price(self):
        result = rfq_agent.resolve_item_price("OMEGA 77 5KG STD", "cust-1", self._rows())
        self.assertEqual(result["rate"], 120.0)  # 600/5
        self.assertEqual(result["source"], "last_price_to_this_customer")
        self.assertEqual(result["date"], "2026-10-15")

    def test_falls_back_to_most_recent_price_to_any_customer(self):
        result = rfq_agent.resolve_item_price("OMEGA 77 5KG STD", "cust-nonexistent", self._rows())
        self.assertEqual(result["rate"], 150.0)  # 300/2, most recent across all rows
        self.assertEqual(result["source"], "last_price_to_any_customer")

    def test_no_customer_id_still_falls_back_to_any_customer(self):
        result = rfq_agent.resolve_item_price("OMEGA 77 5KG STD", None, self._rows())
        self.assertEqual(result["source"], "last_price_to_any_customer")

    def test_zero_qty_row_is_never_used_to_derive_a_rate(self):
        rows = [{"stock_item_name": "X", "canonical_customer_id": None, "date": "2026-10-01", "actual_qty": 0, "amount": 500}]
        result = rfq_agent.resolve_item_price("X", None, rows)
        self.assertIsNone(result["rate"])

    def test_no_real_source_at_all_falls_through_to_price_list_then_none(self):
        with patch.object(rfq_agent, "_lookup_price_list_file", return_value=None):
            result = rfq_agent.resolve_item_price("NEVER SOLD ITEM", None, [])
        self.assertIsNone(result["rate"])
        self.assertIsNone(result["source"])

    def test_price_list_file_used_only_when_no_real_sale_exists(self):
        with patch.object(rfq_agent, "_lookup_price_list_file", return_value=250.0):
            result = rfq_agent.resolve_item_price("NEVER SOLD ITEM", None, [])
        self.assertEqual(result["rate"], 250.0)
        self.assertEqual(result["source"], "price_list_file")


class LookupPriceListFileTests(unittest.TestCase):
    def test_missing_file_returns_none(self):
        self.assertIsNone(rfq_agent._lookup_price_list_file("X", path=Path("does/not/exist.json")))

    def test_real_file_is_read(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "price_list.json"
            path.write_text(json.dumps({"OMEGA 77 5KG STD": 123.45}))
            self.assertEqual(rfq_agent._lookup_price_list_file("OMEGA 77 5KG STD", path=path), 123.45)
            self.assertIsNone(rfq_agent._lookup_price_list_file("NOT IN FILE", path=path))

    def test_corrupt_file_returns_none_never_raises(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "price_list.json"
            path.write_text("{not valid json")
            self.assertIsNone(rfq_agent._lookup_price_list_file("X", path=path))


class ResolveItemGstRateTests(unittest.TestCase):
    def _voucher(self, voucher_no, date, item_name, qty_amount, cgst=0.0, sgst=0.0):
        entries = [{"stock_item_name": item_name, "actual_qty": 1, "amount": -qty_amount}]
        ledger_entries = [{"ledger_name": "Customer", "amount": qty_amount + cgst + sgst, "is_party_ledger": "Yes"}]
        if cgst:
            ledger_entries.append({"ledger_name": "CGST PAYABLE", "amount": -cgst})
        if sgst:
            ledger_entries.append({"ledger_name": "SGST PAYABLE", "amount": -sgst})
        return {"data": {
            "date": date, "voucher_no": voucher_no, "vch_type": "Sales", "party": "ABC",
            "inventory_entries": entries, "ledger_entries": ledger_entries,
        }}

    def test_derives_rate_from_the_most_recent_real_voucher(self):
        records = [
            self._voucher("S-1", "2026-10-01", "OMEGA 77 5KG STD", 1000.0, cgst=90.0, sgst=90.0),  # 18%
            self._voucher("S-2", "2026-11-01", "OMEGA 77 5KG STD", 1000.0, cgst=60.0, sgst=60.0),  # 12%, more recent
        ]
        with patch("agent_core.tally_history.gst_extraction.load_gst_ledger_names_from_store", return_value={"CGST PAYABLE", "SGST PAYABLE"}):
            result = rfq_agent.resolve_item_gst_rate("OMEGA 77 5KG STD", records)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["gst_rate_percent"], 12.0)
        self.assertEqual(result["source_voucher_no"], "S-2")

    def test_no_voucher_for_this_item_is_data_not_available(self):
        records = [self._voucher("S-1", "2026-10-01", "SOME OTHER ITEM", 1000.0, cgst=90.0, sgst=90.0)]
        with patch("agent_core.tally_history.gst_extraction.load_gst_ledger_names_from_store", return_value={"CGST PAYABLE", "SGST PAYABLE"}):
            result = rfq_agent.resolve_item_gst_rate("OMEGA 77 5KG STD", records)
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_voucher_with_no_gst_lines_is_data_not_available_never_a_guessed_rate(self):
        records = [self._voucher("S-1", "2026-10-01", "OMEGA 77 5KG STD", 1000.0, cgst=0.0, sgst=0.0)]
        with patch("agent_core.tally_history.gst_extraction.load_gst_ledger_names_from_store", return_value={"CGST PAYABLE", "SGST PAYABLE"}):
            result = rfq_agent.resolve_item_gst_rate("OMEGA 77 5KG STD", records)
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")


class CheckStockAvailabilityTests(unittest.TestCase):
    def test_no_report_ever_received_is_data_not_available(self):
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            result = rfq_agent.check_stock_availability("OMEGA 77 5KG STD")
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_item_found_in_latest_report(self):
        report = {"report_date": "2026-11-09", "items": [{"tally_item_name": "OMEGA 77 5KG STD", "current_qty": 42.0}]}
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = rfq_agent.check_stock_availability("OMEGA 77 5KG STD")
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["current_qty"], 42.0)
        self.assertEqual(result["report_date"], "2026-11-09")

    def test_item_not_in_latest_report_is_data_not_available(self):
        report = {"report_date": "2026-11-09", "items": [{"tally_item_name": "SOME OTHER ITEM", "current_qty": 1.0}]}
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = rfq_agent.check_stock_availability("OMEGA 77 5KG STD")
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")


class BuildRfqDraftTests(unittest.TestCase):
    def setUp(self):
        self._patchers = []

    def tearDown(self):
        for p in self._patchers:
            p.stop()

    def _patch(self, target, **kwargs):
        p = patch(target, **kwargs)
        p.start()
        self._patchers.append(p)
        return p

    def test_role_not_in_quotation_roles_is_rejected(self):
        result = rfq_agent.build_rfq_draft("quote me 5 widgets", role="desk4")
        self.assertEqual(result["status"], "ERROR")

    def test_extraction_failure_short_circuits_cleanly(self):
        self._patch("agent_core.quotation.rfq_agent.extract_rfq_text", return_value={"status": "ERROR", "reason": "boom"})
        result = rfq_agent.build_rfq_draft("x", role="md")
        self.assertEqual(result["status"], "ERROR")

    def test_full_pipeline_with_a_matched_and_priced_item(self):
        self._patch("agent_core.quotation.rfq_agent.extract_rfq_text", return_value={
            "status": "OK", "customer_name": "ABC Corp", "delivery_place": "Mumbai",
            "items": [{"description": "OMEGA 77 5KG STD", "qty": 10.0, "unit": "KG"}],
        })
        fake_tally_store = MagicMock()
        fake_tally_store.list_all.side_effect = lambda entity_type: {
            "stock_item_master": [{"data": {"name": "OMEGA 77 5KG STD"}}],
            "sales_detail": [],
        }.get(entity_type, [])
        self._patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_tally_store)
        self._patch("agent_core.analytics_store.loaders.load_sales_detail_lines", return_value=(
            [{"stock_item_name": "OMEGA 77 5KG STD", "canonical_customer_id": "cust-1", "date": "2026-10-01", "actual_qty": 10, "amount": 1000}],
            {},
        ))
        fake_identity_store = MagicMock()
        self._patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=fake_identity_store)
        fake_match = SimpleNamespace(status="VERIFIED", canonical_customer_id="cust-1")
        self._patch("agent_core.customer_identity.matcher.match_customer", return_value=fake_match)
        self._patch("agent_core.stock_manager_reports.store.get_stock_report_store", return_value=MagicMock(get_latest_report=MagicMock(return_value=None)))

        result = rfq_agent.build_rfq_draft("quote ABC Corp for 10kg OMEGA 77 5KG STD, deliver Mumbai", role="md")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["customer_name"], "ABC Corp")
        self.assertEqual(result["customer_canonical_id"], "cust-1")
        self.assertEqual(len(result["line_items"]), 1)
        line = result["line_items"][0]
        self.assertEqual(line["tally_item_name"], "OMEGA 77 5KG STD")
        self.assertEqual(line["rate"], 100.0)
        self.assertEqual(line["price_source"], "last_price_to_this_customer")
        self.assertFalse(line["needs_review"])

    def test_unmatched_item_is_flagged_needs_review_never_silently_dropped(self):
        self._patch("agent_core.quotation.rfq_agent.extract_rfq_text", return_value={
            "status": "OK", "customer_name": None, "delivery_place": None,
            "items": [{"description": "a totally unknown widget", "qty": 1.0, "unit": None}],
        })
        fake_tally_store = MagicMock()
        fake_tally_store.list_all.side_effect = lambda entity_type: {"stock_item_master": [], "sales_detail": []}.get(entity_type, [])
        self._patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_tally_store)
        self._patch("agent_core.analytics_store.loaders.load_sales_detail_lines", return_value=([], {}))

        result = rfq_agent.build_rfq_draft("quote me a totally unknown widget", role="md")

        self.assertEqual(len(result["line_items"]), 1)
        line = result["line_items"][0]
        self.assertIsNone(line["tally_item_name"])
        self.assertTrue(line["needs_review"])
        self.assertTrue(result["any_line_needs_review"])


if __name__ == "__main__":
    unittest.main()
