"""Owner decision (2026-11-05) — STEP 2 verification found that rebuilding
a Balance Sheet group total by summing individual records does not
reliably tie back to Tally's own report (confirmed on the Sundry Debtors/
Creditors side: chart-of-accounts sub-group nesting + a Dr/Cr polarity
issue in Tally's $ClosingBalance field, with a residual gap even after
fixing both). Owner's explicit direction: the same principle applies to
stock value — total_value must come directly from Tally's own Balance
Sheet "Closing Stock" line (agent_core/agents/_shared_inventory_data.py::
_tally_closing_stock_group_total()) when reachable, with the item-level
sum kept only as an explicit reconciliation figure, never silently
presented as the total.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.agents._shared_inventory_data as shared_inventory_data


def _summary(items):
    return {"items": items}


class TestLoadStockValueFromTallyAuthoritativeTotal(unittest.TestCase):
    def test_group_total_is_authoritative_over_item_level_sum(self):
        items = [
            {"is_service_item": False, "business_unit": "OMEGA", "value": 500.0},
            {"is_service_item": False, "business_unit": "MAGNA", "value": 500.0},
        ]
        with patch("agent_core.tally_history.stock_summary.build_stock_summary_from_store", return_value=_summary(items)), \
             patch.object(shared_inventory_data, "_tally_closing_stock_group_total", return_value=18179262.38):
            result = shared_inventory_data.load_stock_value_from_tally()

        self.assertEqual(result["total_value"], 18179262.38)
        self.assertEqual(result["source"], "tally_balance_sheet_group")
        self.assertEqual(result["item_level_sum"], 1000.0)
        self.assertAlmostEqual(result["reconciliation_diff"], 18179262.38 - 1000.0, delta=0.01)
        # Category breakdown still comes from item-level detail, not the group total.
        self.assertEqual(result["by_category"], {"OMEGA": 500.0, "MAGNA": 500.0})

    def test_falls_back_to_item_level_sum_when_group_total_unavailable(self):
        items = [{"is_service_item": False, "business_unit": "OMEGA", "value": 1234.0}]
        with patch("agent_core.tally_history.stock_summary.build_stock_summary_from_store", return_value=_summary(items)), \
             patch.object(shared_inventory_data, "_tally_closing_stock_group_total", return_value=None):
            result = shared_inventory_data.load_stock_value_from_tally()

        self.assertEqual(result["total_value"], 1234.0)
        self.assertEqual(result["source"], "tally_item_level_fallback")
        self.assertIsNone(result["reconciliation_diff"])

    def test_service_items_excluded_from_both_totals(self):
        items = [
            {"is_service_item": False, "business_unit": "OMEGA", "value": 1000.0},
            {"is_service_item": True, "business_unit": "SERVICES", "value": 9999.0},
        ]
        with patch("agent_core.tally_history.stock_summary.build_stock_summary_from_store", return_value=_summary(items)), \
             patch.object(shared_inventory_data, "_tally_closing_stock_group_total", return_value=None):
            result = shared_inventory_data.load_stock_value_from_tally()

        self.assertEqual(result["total_value"], 1000.0)
        self.assertEqual(result["row_count"], 1)

    def test_returns_none_when_no_physical_items(self):
        items = [{"is_service_item": True, "business_unit": "SERVICES", "value": 500.0}]
        with patch("agent_core.tally_history.stock_summary.build_stock_summary_from_store", return_value=_summary(items)):
            result = shared_inventory_data.load_stock_value_from_tally()

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
