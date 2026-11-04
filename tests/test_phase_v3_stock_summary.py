"""MASTER TASK v3 — Tally stock summary (owner decision: exclude service
items from physical stock counts/value, flag negative stock, never hide
it).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.stock_summary import _parse_qty, build_stock_summary


def _current(name, closing_balance, closing_value=None):
    return {"entity_type": "stock_item_current", "data": {
        "name": name, "closing_balance": closing_balance, "closing_value": closing_value,
    }}


def _master(name, parent):
    return {"entity_type": "stock_item_master", "data": {"name": name, "parent": parent}}


class TestParseQty(unittest.TestCase):
    def test_parses_plain_positive_quantity(self):
        self.assertEqual(_parse_qty("20 Kgs"), 20.0)

    def test_parses_parenthesized_negative_convention(self):
        self.assertEqual(_parse_qty("(-)116 Each"), -116.0)

    def test_parses_leading_minus(self):
        self.assertEqual(_parse_qty("-5 KGS"), -5.0)

    def test_none_is_zero(self):
        self.assertEqual(_parse_qty(None), 0.0)

    def test_blank_is_zero(self):
        self.assertEqual(_parse_qty(""), 0.0)

    def test_handles_comma_formatted_quantity(self):
        self.assertEqual(_parse_qty("1,234 KGS"), 1234.0)


class TestBuildStockSummary(unittest.TestCase):
    def test_separates_service_items_from_physical_products(self):
        current = [
            _current("OMEGA 58 5KG", "10 KGS", "1000.00"),
            _current("Air Leak Survey", "(-)32 Survey", "0.00"),
        ]
        master = [_master("OMEGA 58 5KG", "OMEGA"), _master("Air Leak Survey", "Services")]
        summary = build_stock_summary(current, master)
        self.assertEqual(summary["physical_product_count"], 1)
        self.assertEqual(summary["service_item_count"], 1)
        self.assertEqual(summary["service_items"][0]["product_name"], "Air Leak Survey")

    def test_negative_stock_is_flagged_not_hidden(self):
        current = [
            _current("OMEGA 58 5KG", "(-)15.00 KGS", "0.00"),
            _current("OMEGA 71 5KG", "5 KGS", "500.00"),
        ]
        master = [_master("OMEGA 58 5KG", "OMEGA"), _master("OMEGA 71 5KG", "OMEGA")]
        summary = build_stock_summary(current, master)
        self.assertEqual(summary["negative_stock_count"], 1)
        self.assertEqual(summary["negative_stock_items"][0]["product_name"], "OMEGA 58 5KG")
        # Never hidden from the full items list either.
        names = [i["product_name"] for i in summary["items"]]
        self.assertIn("OMEGA 58 5KG", names)

    def test_a_negative_service_item_is_excluded_from_negative_stock_count(self):
        """A negative service-item balance (e.g. a survey billed more
        than entered) is not "negative PHYSICAL stock" — this is the
        real finding that motivated this fix (previously conflated)."""
        current = [_current("Condition Monitoring Servey", "(-)116 Each", "0.00")]
        master = [_master("Condition Monitoring Servey", "Services")]
        summary = build_stock_summary(current, master)
        self.assertEqual(summary["negative_stock_count"], 0)
        self.assertEqual(summary["service_item_count"], 1)

    def test_physical_total_value_excludes_service_items(self):
        current = [
            _current("OMEGA 58 5KG", "10 KGS", "1000.00"),
            _current("Air Leak Survey", "(-)32 Survey", "500.00"),
        ]
        master = [_master("OMEGA 58 5KG", "OMEGA"), _master("Air Leak Survey", "Services")]
        summary = build_stock_summary(current, master)
        self.assertEqual(summary["physical_total_value"], 1000.0)

    def test_unknown_item_not_in_master_index_is_unclassified_not_dropped(self):
        current = [_current("Mystery Item", "5 Each", "100.00")]
        summary = build_stock_summary(current, [])
        self.assertEqual(summary["total_items"], 1)
        self.assertFalse(summary["items"][0]["is_service_item"])


if __name__ == "__main__":
    unittest.main()
