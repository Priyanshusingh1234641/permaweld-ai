"""Owner decision (2026-11-05) — STEP 2/3. utils/stock_loader.py::
get_stock_summary() (feeds the dashboard and /stock via fastapi_service/
routers/overview.py and stock.py) used to sum total_value from individual
stock items — the same "rebuild a total from records" pattern already
found unreliable for Sundry Debtors/Creditors. total_value now comes
directly from Tally's own plain "Stock Summary" report
(tally_mcp.get_stock_summary_total_value(), confirmed correctly
date-scoped, unlike the Balance Sheet's "Closing Stock" line this app
briefly used and then corrected) — the SAME figure JARVIS
(agent_core/agents/_shared_inventory_data.py) and the STEP 3 P&L
annotation (smart_accounts.py) already show.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import utils.stock_loader as stock_loader


def _df(rows):
    return pd.DataFrame(rows)


class TestGetStockSummaryAuthoritativeValue(unittest.TestCase):
    def test_authoritative_tally_value_used_over_item_level_sum(self):
        df = _df([
            {"current_stock": 10, "value": 500.0, "category": "OMEGA"},
            {"current_stock": 20, "value": 500.0, "category": "MAGNA"},
        ])
        with patch.object(stock_loader, "load_stock_data", return_value=df), \
             patch.object(stock_loader, "_tally_authoritative_stock_value", return_value=5433694.46):
            result = stock_loader.get_stock_summary()

        self.assertEqual(result["total_value"], 5433694.46)
        self.assertEqual(result["value_source"], "tally_stock_summary")
        self.assertEqual(result["item_level_sum"], 1000.0)
        self.assertAlmostEqual(result["reconciliation_diff"], 5433694.46 - 1000.0, delta=0.01)

    def test_falls_back_to_item_level_sum_when_tally_unavailable(self):
        df = _df([{"current_stock": 10, "value": 1234.0, "category": "OMEGA"}])
        with patch.object(stock_loader, "load_stock_data", return_value=df), \
             patch.object(stock_loader, "_tally_authoritative_stock_value", return_value=None):
            result = stock_loader.get_stock_summary()

        self.assertEqual(result["total_value"], 1234.0)
        self.assertEqual(result["value_source"], "item_level_fallback")
        self.assertIsNone(result["reconciliation_diff"])

    def test_empty_dataframe_short_circuits_before_any_tally_call(self):
        with patch.object(stock_loader, "load_stock_data", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_tally_authoritative_stock_value") as mock_tally:
            result = stock_loader.get_stock_summary()

        self.assertEqual(result["total_value"], 0)
        mock_tally.assert_not_called()

    def test_no_value_column_item_level_sum_is_zero_not_authoritative(self):
        df = _df([{"current_stock": 10, "category": "OMEGA"}])
        with patch.object(stock_loader, "load_stock_data", return_value=df), \
             patch.object(stock_loader, "_tally_authoritative_stock_value", return_value=None):
            result = stock_loader.get_stock_summary()

        self.assertEqual(result["total_value"], 0)
        self.assertEqual(result["item_level_sum"], 0)


if __name__ == "__main__":
    unittest.main()
