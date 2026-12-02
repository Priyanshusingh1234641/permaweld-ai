"""MD-priority reconciliation pass (2026-12-02) —
fastapi_service/routers/outstanding_intelligence.py's new /payables
endpoint (Sundry Creditors, the counterpart to /current's receivables).
Same direct-import convention test_live_sync_router.py already uses for
fastapi_service routers; mocks the real-data builder it calls.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (REPO_ROOT, FASTAPI_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import routers.outstanding_intelligence as oi  # noqa: E402


class TestPayablesEndpoint(unittest.TestCase):
    def test_rejects_role_not_md_or_desk3(self):
        with self.assertRaises(Exception):
            oi.payables("desk1")

    def test_real_rows_produce_totals_and_top_list(self):
        rows = [
            {"ledger_name": "Vendor A", "closing_balance": 50000.0, "gstin": None, "state": "Gujarat"},
            {"ledger_name": "Vendor B", "closing_balance": 10000.0, "gstin": "33AAACV1234Z1Z1", "state": "Tamil Nadu"},
        ]
        with patch("agent_core.tally_history.outstanding_rollup.build_ledger_level_outstanding_from_store", return_value=rows), \
             patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-12-01"):
            result = oi.payables("md")
        self.assertEqual(result["total_payables"], 60000.0)
        self.assertEqual(result["total_vendors"], 2)
        self.assertEqual(result["top_payables"][0]["vendor"], "Vendor A")
        self.assertFalse(result["ageing_available"])
        self.assertEqual(result["as_of"], "2026-12-01")

    def test_empty_rows_never_fabricate_a_zero_total(self):
        with patch("agent_core.tally_history.outstanding_rollup.build_ledger_level_outstanding_from_store", return_value=[]), \
             patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value=None):
            result = oi.payables("desk3")
        self.assertIsNone(result["total_payables"])
        self.assertIsNone(result["total_vendors"])
        self.assertEqual(result["top_payables"], [])


if __name__ == "__main__":
    unittest.main()
