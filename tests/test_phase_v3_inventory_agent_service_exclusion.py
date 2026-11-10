"""MASTER TASK v3, Item 6 (2026-11-10) — service items (surveys, audits,
demo, maintenance charges — see reference/SERVICE_ITEMS.json) must never
appear as an "excess stock" or "reorder" candidate. InventoryAgent's
_excess_stock()/_reorder_recommendations() both read combined_df
directly (utils.stock_loader.get_combined_stock_df(), which carries
is_service_item on the Tally path) with no filter — the real gap this
pass found and fixed.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.agents.inventory_agent import InventoryAgent


def _combined_df(rows):
    return pd.DataFrame(rows)


class TestExcessStockExcludesServiceItems(unittest.TestCase):
    def test_service_item_with_high_stock_and_no_dispatch_is_never_flagged_excess(self):
        df = _combined_df([
            {"product_name": "OMEGA 77", "category": "OMEGA", "current_stock": 500, "is_service_item": False},
            {"product_name": "Charges for Mobilisation & Demo", "category": "SERVICES", "current_stock": 500, "is_service_item": True},
        ])
        result = InventoryAgent._excess_stock(df, dispatch_totals={})
        names = [p["product"] for p in result["products"]]
        self.assertIn("OMEGA 77", names)
        self.assertNotIn("Charges for Mobilisation & Demo", names)

    def test_no_is_service_item_column_behaves_exactly_as_before_the_fix(self):
        df = _combined_df([{"product_name": "Legacy Item", "category": "OMEGA", "current_stock": 500}])
        result = InventoryAgent._excess_stock(df, dispatch_totals={})
        self.assertEqual([p["product"] for p in result["products"]], ["Legacy Item"])


class TestReorderRecommendationsExcludeServiceItems(unittest.TestCase):
    def test_out_of_stock_service_item_never_becomes_a_reorder_candidate(self):
        df = _combined_df([
            {"product_name": "OMEGA 35", "category": "OMEGA", "current_stock": 0, "is_service_item": False},
            {"product_name": "System Sustenance Audit", "category": "CTRL", "current_stock": 0, "is_service_item": True},
        ])
        result = InventoryAgent._reorder_recommendations(summary=None, combined_df=df, dispatch_totals={"OMEGA 35": 10.0})
        all_candidates = result["strong_candidates"] + result["weak_candidates"]
        self.assertIn("OMEGA 35", all_candidates)
        self.assertNotIn("System Sustenance Audit", all_candidates)

    def test_no_is_service_item_column_behaves_exactly_as_before_the_fix(self):
        df = _combined_df([{"product_name": "Legacy Item", "category": "OMEGA", "current_stock": 0}])
        result = InventoryAgent._reorder_recommendations(summary=None, combined_df=df, dispatch_totals={})
        self.assertIn("Legacy Item", result["weak_candidates"])


if __name__ == "__main__":
    unittest.main()
