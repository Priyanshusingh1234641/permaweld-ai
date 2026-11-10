"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: "stock qty
everywhere (dashboard, /stock, Smart Stock, JARVIS, alerts) = latest
Excel report" (utils/stock_loader.py).

Every test patches utils.stock_loader's own module-level helpers
directly (never the real data/stock_manager_reports/ or Tally stores)
and resets the loader's in-process cache before/after, since
load_stock_data() is cached by design.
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


class LoadStockDataPriorityTests(unittest.TestCase):
    def setUp(self):
        stock_loader.reset_cache()
        self.addCleanup(stock_loader.reset_cache)

    def test_stock_manager_report_takes_priority_over_tally(self):
        report_df = pd.DataFrame([{"product_name": "OMEGA 77", "current_stock": 7}])
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=report_df), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=pd.DataFrame([{"product_name": "X", "current_stock": 999}])):
            df = stock_loader.load_stock_data()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["product_name"], "OMEGA 77")

    def test_falls_back_to_tally_when_no_report_ever_received(self):
        tally_df = pd.DataFrame([{"product_name": "X", "current_stock": 999}])
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=tally_df):
            df = stock_loader.load_stock_data()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["product_name"], "X")

    def test_falls_back_to_archived_excel_only_when_neither_report_nor_tally_exist(self):
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=pd.DataFrame()), \
             patch("utils.data_source_mode.is_tally_only", return_value=False), \
             patch.object(stock_loader, "_load_stock_data_from_excel", return_value=pd.DataFrame([{"product_name": "ARCHIVED"}])) as mock_excel:
            df = stock_loader.load_stock_data()
        mock_excel.assert_called_once()
        self.assertEqual(df.iloc[0]["product_name"], "ARCHIVED")

    def test_stale_report_is_still_used_never_silently_dropped_for_tally(self):
        """A report received days ago must still be the source — this
        function must never silently fall back to Tally just because
        "today's" report hasn't arrived. Freshness is a badge, not a
        reason to swap sources."""
        stale_report_df = pd.DataFrame([{"product_name": "OMEGA 77", "current_stock": 3}])
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=stale_report_df), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=pd.DataFrame([{"product_name": "FRESH TALLY ROW", "current_stock": 100}])):
            df = stock_loader.load_stock_data()
        self.assertEqual(df.iloc[0]["product_name"], "OMEGA 77")


class LoadStockFromStockManagerReportTests(unittest.TestCase):
    def test_maps_real_item_fields_onto_loader_column_names(self):
        fake_report = {
            "report_date": "2026-11-09",
            "items": [{
                "tally_item_name": "OMEGA 77 5KG STD",
                "excel_label": "OMEGA 77 5KG",
                "business_unit": "OMEGA",
                "sub_group": "GREASE & OIL",
                "pack": "5KG",
                "grade": "STD",
                "size": None,
                "opening_qty": 10.0,
                "dispatched_qty": 3.0,
                "current_qty": 7.0,
                "is_service_item": False,
            }],
        }
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = fake_report
            df = stock_loader._load_stock_from_stock_manager_report()
        row = df.iloc[0]
        self.assertEqual(row["product_name"], "OMEGA 77 5KG STD")
        self.assertEqual(row["category"], "OMEGA")
        self.assertEqual(row["current_stock"], 7.0)
        self.assertEqual(row["qty_in"], 10.0)
        self.assertEqual(row["dispatched"], 3.0)
        self.assertFalse(row["is_service_item"])

    def test_unresolved_item_falls_back_to_excel_label_not_dropped(self):
        fake_report = {"report_date": "2026-11-09", "items": [{
            "tally_item_name": None, "excel_label": "TLV MYSTERY ITEM",
            "business_unit": None, "current_qty": 5.0, "is_service_item": False,
        }]}
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = fake_report
            df = stock_loader._load_stock_from_stock_manager_report()
        self.assertEqual(df.iloc[0]["product_name"], "TLV MYSTERY ITEM")

    def test_no_report_ever_received_returns_empty_not_an_exception(self):
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            df = stock_loader._load_stock_from_stock_manager_report()
        self.assertTrue(df.empty)


class GetStockQuantityFreshnessTests(unittest.TestCase):
    def test_no_report_is_unavailable_not_fabricated(self):
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            freshness = stock_loader.get_stock_quantity_freshness()
        self.assertEqual(freshness["status"], "unavailable")
        self.assertIsNone(freshness["report_date"])

    def test_real_report_date_surfaces_in_the_badge(self):
        fake_report = {"report_date": "2026-11-09", "ingested_at": "2026-11-09T08:00:00+00:00"}
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = fake_report
            freshness = stock_loader.get_stock_quantity_freshness()
        self.assertEqual(freshness["report_date"], "2026-11-09")
        self.assertIn(freshness["status"], ("ok", "amber", "red"))


class GetStockSummaryQuantitySourceTests(unittest.TestCase):
    def setUp(self):
        stock_loader.reset_cache()
        self.addCleanup(stock_loader.reset_cache)

    def test_summary_reports_stock_manager_report_as_the_source_when_one_exists(self):
        report_df = pd.DataFrame([{"product_name": "OMEGA 77", "current_stock": 7, "is_service_item": False, "category": "OMEGA"}])
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=report_df), \
             patch.object(stock_loader, "_tally_authoritative_stock_value", return_value=None), \
             patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = {"report_date": "2026-11-09", "ingested_at": None}
            summary = stock_loader.get_stock_summary()
        self.assertEqual(summary["quantity_source"], "stock_manager_report")
        self.assertEqual(summary["quantity_freshness"]["report_date"], "2026-11-09")

    def test_summary_flags_tally_fallback_source_when_no_report_exists(self):
        tally_df = pd.DataFrame([{"product_name": "X", "current_stock": 5, "is_service_item": False, "category": "OMEGA"}])
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=tally_df), \
             patch.object(stock_loader, "_tally_stock_available", return_value=True), \
             patch.object(stock_loader, "_tally_authoritative_stock_value", return_value=None), \
             patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            summary = stock_loader.get_stock_summary()
        self.assertEqual(summary["quantity_source"], "tally_stock_item_current")
        self.assertEqual(summary["quantity_freshness"]["status"], "unavailable")

    def test_empty_stock_summary_still_carries_source_and_freshness(self):
        with patch.object(stock_loader, "_load_stock_from_stock_manager_report", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_load_stock_from_tally", return_value=pd.DataFrame()), \
             patch.object(stock_loader, "_tally_stock_available", return_value=False), \
             patch("utils.data_source_mode.is_tally_only", return_value=True), \
             patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            summary = stock_loader.get_stock_summary()
        self.assertEqual(summary["total_products"], 0)
        self.assertEqual(summary["quantity_source"], "archived_excel_register")
        self.assertEqual(summary["quantity_freshness"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
