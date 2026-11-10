"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: confirming a
dispatch row's derived Tally voucher link against real ingested Tally
sales vouchers (agent_core/stock_manager_reports/tally_link.py).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_manager_reports.tally_link import annotate_tally_link_status, get_real_sales_voucher_numbers


class GetRealSalesVoucherNumbersTests(unittest.TestCase):
    def test_extracts_voucher_no_from_real_store_shape(self):
        fake_store = type("S", (), {"list_all": lambda self, et: [
            {"data": {"voucher_no": "PMB/2026-27/1234"}},
            {"data": {"voucher_no": "PMB/2026-27/1235"}},
            {"data": {}},  # a record missing voucher_no must not crash or add None
        ]})()
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_store):
            numbers = get_real_sales_voucher_numbers()
        self.assertEqual(numbers, {"PMB/2026-27/1234", "PMB/2026-27/1235"})


class AnnotateTallyLinkStatusTests(unittest.TestCase):
    def test_confirmed_when_voucher_no_matches_a_real_one(self):
        rows = [{"tally_voucher_no": "PMB/2026-27/1234"}]
        out = annotate_tally_link_status(rows, real_voucher_numbers={"PMB/2026-27/1234"})
        self.assertTrue(out[0]["tally_link_confirmed"])

    def test_not_confirmed_when_derivation_has_no_real_match(self):
        """The deterministic derivation can still produce a voucher_no
        for an invoice this app never actually ingested — never presented
        as a confirmed link just because the string was derivable."""
        rows = [{"tally_voucher_no": "PMB/2026-27/9999"}]
        out = annotate_tally_link_status(rows, real_voucher_numbers={"PMB/2026-27/1234"})
        self.assertFalse(out[0]["tally_link_confirmed"])

    def test_never_mutates_the_input_rows(self):
        row = {"tally_voucher_no": "PMB/2026-27/1234"}
        rows = [row]
        annotate_tally_link_status(rows, real_voucher_numbers={"PMB/2026-27/1234"})
        self.assertNotIn("tally_link_confirmed", row)

    def test_empty_rows_returns_empty(self):
        self.assertEqual(annotate_tally_link_status([], real_voucher_numbers=set()), [])


if __name__ == "__main__":
    unittest.main()
