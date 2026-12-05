"""Phase 105 — Structured GST extraction (Complete TallyPrime Data
Extraction phase, master prompt Phase 2).

Fixtures use the REAL Tally group name confirmed live this phase
("GST", under "Duties & Taxes") and the REAL false-positive case found
by direct inspection ("MYTEC PROCESS PVT. LTD." contains "CESS" as a
substring but is a Sundry Debtor, never GST) — but entirely fabricated
ledger/voucher names, never real business data. No test here touches
the real store or live Tally.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.gst_extraction import (  # noqa: E402
    build_gst_ledger_names,
    extract_gst_from_voucher_detail,
    load_gst_ledger_names_from_store,
)

FIXTURE_LEDGER_MASTER = [
    {"name": "CGST PAYABLE", "parent": "GST"},
    {"name": "SGST PAYABLE", "parent": "GST"},
    {"name": "IGST PAYABLE", "parent": "GST"},
    {"name": "Cess Payable", "parent": "GST"},
    {"name": "MYTEC PROCESS PVT. LTD.", "parent": "Sundry Debtors"},  # the real false-positive case
    {"name": "Rounded Off", "parent": "Other Expenses"},
    {"name": "MAGNA CST 5% TAX", "parent": "Duties & Taxes"},  # legacy, deliberately excluded
]


class TestBuildGstLedgerNames(unittest.TestCase):
    def test_only_the_real_gst_group_is_included(self):
        names = build_gst_ledger_names(FIXTURE_LEDGER_MASTER)
        self.assertEqual(names, {"CGST PAYABLE", "SGST PAYABLE", "IGST PAYABLE", "Cess Payable"})

    def test_cess_substring_false_positive_is_never_included(self):
        """The real bug found this phase: a party name containing "cess"
        (Pro-CESS) must never be treated as a tax ledger."""
        names = build_gst_ledger_names(FIXTURE_LEDGER_MASTER)
        self.assertNotIn("MYTEC PROCESS PVT. LTD.", names)

    def test_legacy_duty_ledger_not_in_gst_subgroup_is_excluded(self):
        names = build_gst_ledger_names(FIXTURE_LEDGER_MASTER)
        self.assertNotIn("MAGNA CST 5% TAX", names)

    def test_load_from_store_never_raises_when_unavailable(self):
        from unittest.mock import patch

        with patch("agent_core.tally_history.store.get_tally_historical_store", side_effect=RuntimeError("boom")):
            self.assertEqual(load_gst_ledger_names_from_store(), set())


class TestExtractGstFromVoucherDetail(unittest.TestCase):
    def setUp(self):
        self.gst_names = build_gst_ledger_names(FIXTURE_LEDGER_MASTER)

    def test_real_shaped_gst_sales_voucher(self):
        record = {
            "date": "2024-04-01", "voucher_no": "O-001", "vch_type": "Sales",
            "party": "Example Co", "party_gstin": "29ABCDE1234F1Z5",
            "ledger_entries": [
                {"ledger_name": "Example Co", "amount": -588861.0, "is_party_ledger": "Yes"},
                {"ledger_name": "IGST PAYABLE", "amount": 89826.3, "is_party_ledger": "No"},
                {"ledger_name": "Rounded Off", "amount": -0.3, "is_party_ledger": "No"},
            ],
            "inventory_entries": [{"stock_item_name": "Widget", "amount": 499035.0}],
        }
        result = extract_gst_from_voucher_detail(record, self.gst_names)
        self.assertEqual(result["igst"], 89826.3)
        self.assertIsNone(result["cgst"])  # never fabricated — no CGST line on this voucher
        self.assertIsNone(result["sgst"])
        self.assertAlmostEqual(result["total_gst"], 89826.3)
        self.assertEqual(result["taxable_value"], 499035.0)
        self.assertEqual(result["invoice_total"], 588861.0)
        self.assertTrue(result["has_gst"])
        self.assertEqual(len(result["gst_ledger_lines"]), 1)

    def test_cgst_sgst_split_voucher(self):
        record = {
            "date": "2024-04-01", "voucher_no": "O-002", "vch_type": "Sales", "party": "Local Co",
            "ledger_entries": [
                {"ledger_name": "Local Co", "amount": -11800.0, "is_party_ledger": "Yes"},
                {"ledger_name": "CGST PAYABLE", "amount": 900.0, "is_party_ledger": "No"},
                {"ledger_name": "SGST PAYABLE", "amount": 900.0, "is_party_ledger": "No"},
            ],
            "inventory_entries": [{"stock_item_name": "Widget", "amount": 10000.0}],
        }
        result = extract_gst_from_voucher_detail(record, self.gst_names)
        self.assertEqual(result["cgst"], 900.0)
        self.assertEqual(result["sgst"], 900.0)
        self.assertIsNone(result["igst"])
        self.assertEqual(result["total_gst"], 1800.0)

    def test_non_gst_voucher_has_gst_false_and_none_buckets(self):
        record = {
            "date": "2024-04-01", "voucher_no": "R-001", "vch_type": "Receipt", "party": "A Party",
            "ledger_entries": [
                {"ledger_name": "A Party", "amount": -5000.0, "is_party_ledger": "Yes"},
                {"ledger_name": "Bank Accounts", "amount": 5000.0, "is_party_ledger": "No"},
            ],
        }
        result = extract_gst_from_voucher_detail(record, self.gst_names)
        self.assertFalse(result["has_gst"])
        self.assertIsNone(result["cgst"])
        self.assertIsNone(result["total_gst"])
        self.assertEqual(result["gst_ledger_lines"], [])

    def test_real_false_positive_party_name_is_never_treated_as_tax(self):
        """Direct regression guard for the exact false positive found
        this phase: a REAL party ledger (Sundry Debtors) whose name
        happens to contain "cess" must contribute 0 to GST, not be
        mistaken for a cess ledger line."""
        record = {
            "date": "2024-04-01", "voucher_no": "O-003", "vch_type": "Sales", "party": "MYTEC PROCESS PVT. LTD.",
            "ledger_entries": [
                {"ledger_name": "MYTEC PROCESS PVT. LTD.", "amount": -10000.0, "is_party_ledger": "Yes"},
            ],
        }
        result = extract_gst_from_voucher_detail(record, self.gst_names)
        self.assertFalse(result["has_gst"])
        self.assertIsNone(result["cess"])

    def test_raw_record_is_never_mutated(self):
        record = {
            "date": "2024-04-01", "voucher_no": "O-004", "vch_type": "Sales", "party": "X",
            "ledger_entries": [{"ledger_name": "IGST PAYABLE", "amount": 100.0, "is_party_ledger": "No"}],
        }
        original = dict(record)
        extract_gst_from_voucher_detail(record, self.gst_names)
        self.assertEqual(record, original)


class TestBuildGstMonthlySummary(unittest.TestCase):
    """Phase B, Tally Full Accuracy (2026-12-05) — Output vs. Input tax
    per month, built on top of the already-extracted gst_detail entity.
    Uses an isolated TallyHistoricalStore, never the real one."""

    def setUp(self):
        import tempfile

        from agent_core.tally_history.store import TallyHistoricalStore

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)

    def _append_gst_detail(self, data):
        import uuid

        from agent_core.tally_history.keys import compute_stable_key

        # gst_detail's own stable key is source_stable_key alone (see
        # keys.py) — each fixture needs its own unique value here or
        # append_records() treats the second one as an already-seen
        # duplicate of the first and silently skips it.
        data = {**data, "source_stable_key": data.get("source_stable_key") or uuid.uuid4().hex}
        self._store.append_records("gst_detail", [data], [compute_stable_key("gst_detail", data)])

    def test_sales_is_output_purchase_is_input(self):
        from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

        self._append_gst_detail({"date": "2026-04-01", "total_gst": 1000.0, "source_entity_type": "sales_detail"})
        self._append_gst_detail({"date": "2026-04-05", "total_gst": 400.0, "source_entity_type": "purchase_detail"})
        rows = build_gst_monthly_summary(self._store)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["month"], "2026-04")
        self.assertEqual(row["output_tax"], 1000.0)
        self.assertEqual(row["input_tax"], 400.0)
        self.assertEqual(row["net_tax"], 600.0)
        self.assertEqual(row["output_voucher_count"], 1)
        self.assertEqual(row["input_voucher_count"], 1)

    def test_credit_note_counts_as_output_debit_note_as_input(self):
        from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

        self._append_gst_detail({"date": "2026-05-01", "total_gst": 50.0, "source_entity_type": "sales_return_detail"})
        self._append_gst_detail({"date": "2026-05-01", "total_gst": 20.0, "source_entity_type": "purchase_return_detail"})
        rows = build_gst_monthly_summary(self._store)
        self.assertEqual(rows[0]["output_tax"], 50.0)
        self.assertEqual(rows[0]["input_tax"], 20.0)

    def test_record_with_no_gst_still_counts_toward_the_month_at_zero(self):
        from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

        self._append_gst_detail({"date": "2026-06-01", "total_gst": None, "source_entity_type": "sales_detail"})
        rows = build_gst_monthly_summary(self._store)
        self.assertEqual(rows[0]["output_tax"], 0.0)
        self.assertEqual(rows[0]["output_voucher_count"], 1)

    def test_months_are_sorted_and_separate(self):
        from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

        self._append_gst_detail({"date": "2026-06-01", "total_gst": 10.0, "source_entity_type": "sales_detail"})
        self._append_gst_detail({"date": "2026-04-01", "total_gst": 20.0, "source_entity_type": "sales_detail"})
        rows = build_gst_monthly_summary(self._store)
        self.assertEqual([r["month"] for r in rows], ["2026-04", "2026-06"])

    def test_empty_store_returns_empty_list(self):
        from agent_core.tally_history.gst_extraction import build_gst_monthly_summary

        self.assertEqual(build_gst_monthly_summary(self._store), [])


if __name__ == "__main__":
    unittest.main()
