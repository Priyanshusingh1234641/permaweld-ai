"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: re-running
Smart Stock Calculator on the Excel-sourced stock quantity
(agent_core/stock_manager_reports/smart_stock_bridge.py), using the
report's own date as "as of" rather than today's wall-clock date.

Pure-function tests against a hand-built report dict — no real store
touched.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_intelligence.smart_stock_calculator import BUCKET_CRITICAL, BUCKET_OK
from agent_core.stock_manager_reports.smart_stock_bridge import (
    build_smart_stock_plan_from_latest_report,
    build_smart_stock_plan_from_report,
)


def _sales_rows(item_name: str, qty_by_date: dict[str, float]) -> list[dict]:
    return [{"stock_item_name": item_name, "date": d, "actual_qty": q} for d, q in qty_by_date.items()]


def _report(report_date: str, items: list[dict]) -> dict:
    return {"report_date": report_date, "items": items}


class BuildSmartStockPlanFromReportTests(unittest.TestCase):
    def test_uses_report_date_as_of_not_todays_date(self):
        # 10/day consumption ending 2026-10-10 -> if as_of were "today"
        # (long after this fixture's dates), the window would show zero
        # recent sales; using the report's own date correctly finds them.
        report = _report("2026-10-10", [{"tally_item_name": "OMEGA 77", "current_qty": 25, "is_service_item": False}])
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = build_smart_stock_plan_from_report(report, sales_rows)
        self.assertEqual(plan["data_as_of"], "2026-10-10")
        item = plan["items"][0]
        self.assertAlmostEqual(item["avg_daily_qty"], 10.0)
        self.assertEqual(item["days_of_cover"], 2.5)
        self.assertEqual(plan["bucket_counts"][BUCKET_CRITICAL], 1)

    def test_service_items_excluded(self):
        report = _report("2026-10-10", [
            {"tally_item_name": "OMEGA 77", "current_qty": 100, "is_service_item": False},
            {"tally_item_name": "Air Leak Survey", "current_qty": 5, "is_service_item": True},
        ])
        plan = build_smart_stock_plan_from_report(report, [])
        names = [i["product_name"] for i in plan["items"]]
        self.assertIn("OMEGA 77", names)
        self.assertNotIn("Air Leak Survey", names)
        self.assertEqual(plan["service_item_count_excluded"], 1)

    def test_unresolved_items_reported_separately_not_silently_dropped_or_guessed(self):
        report = _report("2026-10-10", [
            {"tally_item_name": None, "excel_label": "TLV MYSTERY ITEM", "current_qty": 42, "is_service_item": False},
        ])
        plan = build_smart_stock_plan_from_report(report, [])
        self.assertEqual(plan["items"], [])
        self.assertEqual(plan["unmatched_item_count"], 1)
        self.assertEqual(plan["unmatched_items"][0]["excel_label"], "TLV MYSTERY ITEM")
        self.assertEqual(plan["unmatched_items"][0]["current_qty"], 42)

    def test_no_report_date_is_honest_not_a_guess(self):
        plan = build_smart_stock_plan_from_report({"items": []}, [])
        self.assertEqual(plan["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(plan["items"], [])

    def test_bucket_counts_sum_to_item_count(self):
        report = _report("2026-10-10", [
            {"tally_item_name": "A", "current_qty": 0, "is_service_item": False},
            {"tally_item_name": "B", "current_qty": 100, "is_service_item": False},
        ])
        plan = build_smart_stock_plan_from_report(report, [])
        self.assertEqual(sum(plan["bucket_counts"].values()), 2)
        self.assertEqual(plan["bucket_counts"][BUCKET_CRITICAL], 1)  # A is out of stock
        self.assertEqual(plan["bucket_counts"][BUCKET_OK] + plan["bucket_counts"]["no_recent_movement"], 1)

    def test_lead_time_override_applied_by_tally_item_name(self):
        report = _report("2026-10-10", [{"tally_item_name": "OMEGA 77", "current_qty": 50, "is_service_item": False}])
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 2 for d in range(1, 11)})
        plan = build_smart_stock_plan_from_report(report, sales_rows, lead_time_overrides={"OMEGA 77": 5})
        item = plan["items"][0]
        self.assertEqual(item["lead_time_days"], 5)
        self.assertFalse(item["lead_time_is_default"])


class BuildSmartStockPlanFromLatestReportTests(unittest.TestCase):
    def test_no_report_ever_received_is_honest_not_a_guess(self):
        import agent_core.stock_manager_reports.store as store_mod
        from agent_core.stock_manager_reports.store import StockReportStore

        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            store_mod._STORE = StockReportStore(store_dir=tmp)
            try:
                plan = build_smart_stock_plan_from_latest_report()
                self.assertEqual(plan["status"], "DATA_NOT_AVAILABLE")
                self.assertIn("no stock manager report", plan["reason"])
            finally:
                store_mod.reset_stock_report_store()


if __name__ == "__main__":
    unittest.main()
