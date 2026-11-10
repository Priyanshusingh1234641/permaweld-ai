"""MASTER TASK v3, Part 4 — agent_core/stock_intelligence/smart_stock_calculator.py.

Pure-function tests, no real Tally/store data touched. Every expected
figure here is computed by hand against the fixture, not copied from the
module under test.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_intelligence.smart_stock_calculator import (
    BUCKET_CRITICAL,
    BUCKET_NO_RECENT_MOVEMENT,
    BUCKET_NOT_ENOUGH_DATA,
    BUCKET_OK,
    BUCKET_WATCH,
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_NOT_AVAILABLE,
    STATUS_CRITICAL,
    STATUS_OK,
    STATUS_OUT_OF_STOCK,
    STATUS_WATCH,
    build_smart_stock_plan,
    bucket_for_item,
    compute_item_stock_plan,
    load_lead_time_overrides,
    summarize_buckets,
)
from datetime import date


def _sales_rows(item_name: str, qty_by_date: dict[str, float]) -> list[dict]:
    return [{"stock_item_name": item_name, "date": d, "actual_qty": q} for d, q in qty_by_date.items()]


class TestComputeItemStockPlan(unittest.TestCase):
    def test_steady_consumption_gives_expected_days_of_cover(self):
        # 10 units/day for 10 real sale days inside a 10-day effective
        # window -> avg_daily_qty = 10. current_stock=25 -> 2.5 days of
        # cover -> CRITICAL (<=3).
        rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("OMEGA 77", 25, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertAlmostEqual(plan["avg_daily_qty"], 10.0)
        self.assertAlmostEqual(plan["days_of_cover"], 2.5)
        self.assertEqual(plan["status"], STATUS_CRITICAL)
        self.assertEqual(plan["confidence"], CONFIDENCE_HIGH)

    def test_watch_threshold_boundary(self):
        # avg_daily_qty = 10, current_stock = 70 -> exactly 7.0 days -> WATCH (<=7).
        rows = _sales_rows("MAGNA 405 8G", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("MAGNA 405 8G", 70, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertAlmostEqual(plan["days_of_cover"], 7.0)
        self.assertEqual(plan["status"], STATUS_WATCH)

    def test_healthy_cover_is_ok(self):
        rows = _sales_rows("VALVE X", {f"2026-10-{d:02d}": 1 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("VALVE X", 500, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["status"], STATUS_OK)

    def test_zero_or_negative_stock_is_out_of_stock_regardless_of_movement(self):
        rows = _sales_rows("OMEGA 85", {"2026-10-05": 3})
        as_of = date(2026, 10, 10)
        for stock in (0, -4):
            plan = compute_item_stock_plan("OMEGA 85", stock, rows, as_of, lead_time_days=14, lead_time_is_default=True)
            self.assertEqual(plan["status"], STATUS_OUT_OF_STOCK)
            self.assertEqual(plan["days_of_cover"], 0.0)

    def test_no_recent_movement_is_not_fabricated_as_a_runout_risk(self):
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("DEAD STOCK ITEM", 50, [], as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertIsNone(plan["avg_daily_qty"])
        self.assertIsNone(plan["days_of_cover"])
        self.assertEqual(plan["status"], STATUS_OK)
        self.assertEqual(plan["movement_classification"], "NO RECENT MOVEMENT")
        self.assertEqual(plan["confidence"], CONFIDENCE_NOT_AVAILABLE)

    def test_thin_data_confidence_is_low_not_hidden(self):
        # Only 2 real sale days in the window -> LOW confidence, even
        # though a days_of_cover number is still returned.
        rows = _sales_rows("THIN ITEM", {"2026-10-01": 5, "2026-10-02": 5})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("THIN ITEM", 20, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["confidence"], CONFIDENCE_LOW)
        self.assertIsNotNone(plan["days_of_cover"])  # not hidden, just flagged

    def test_pending_orders_always_data_not_available(self):
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("ANY ITEM", 10, [], as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["pending_orders"]["status"], "DATA_NOT_AVAILABLE")

    def test_reorder_point_and_qty_use_the_given_lead_time(self):
        rows = _sales_rows("OMEGA 22", {f"2026-10-{d:02d}": 4 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("OMEGA 22", 100, rows, as_of, lead_time_days=10, lead_time_is_default=False)
        self.assertAlmostEqual(plan["avg_daily_qty"], 4.0)
        self.assertAlmostEqual(plan["reorder_point"], 40.0)  # 4 * 10
        # target_cover = 4 * (10 + 30) = 160; reorder_qty = 160 - 100 = 60
        self.assertAlmostEqual(plan["reorder_qty"], 60.0)
        self.assertFalse(plan["lead_time_is_default"])

    def test_reorder_qty_never_negative(self):
        rows = _sales_rows("OVERSTOCKED ITEM", {f"2026-10-{d:02d}": 1 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("OVERSTOCKED ITEM", 100_000, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["reorder_qty"], 0.0)

    def test_seasonality_requires_a_full_year_of_history(self):
        # Only ~10 days of history total -> can't possibly cover a window
        # one year back -> DATA_NOT_AVAILABLE, never guessed.
        rows = _sales_rows("NEW ITEM", {f"2026-10-{d:02d}": 2 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("NEW ITEM", 10, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["seasonality"]["status"], "DATA_NOT_AVAILABLE")

    def test_seasonality_observed_when_a_full_prior_year_exists(self):
        # A far-past row (2024-01-01) establishes real history starts
        # well before the prior-year window even opens, so that window's
        # own totals (2025-10-01..10 below) are trusted as complete, not
        # partial. It falls outside every window computed here, so it
        # never perturbs either total.
        rows = _sales_rows("OLD ITEM", {"2024-01-01": 1})
        rows += _sales_rows("OLD ITEM", {f"2025-10-{d:02d}": 6 for d in range(1, 11)})
        rows += _sales_rows("OLD ITEM", {f"2026-10-{d:02d}": 12 for d in range(1, 11)})
        as_of = date(2026, 10, 10)
        plan = compute_item_stock_plan("OLD ITEM", 1000, rows, as_of, lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["seasonality"]["status"], "OBSERVED")
        self.assertAlmostEqual(plan["seasonality"]["ratio_vs_last_year"], 2.0)


class TestBuildSmartStockPlan(unittest.TestCase):
    def _records(self):
        current = [
            {"data": {"name": "OMEGA 77", "closing_balance": "25 No's"}},
            {"data": {"name": "Air Leak Survey", "closing_balance": "(-)5 Survey"}},
        ]
        master = [
            {"data": {"name": "OMEGA 77", "parent": "OMEGA"}},
            {"data": {"name": "Air Leak Survey", "parent": "Services"}},
        ]
        return current, master

    def test_service_items_excluded_from_the_plan(self):
        current, master = self._records()
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = build_smart_stock_plan(current, master, sales_rows, as_of_date="2026-10-10")
        names = [i["product_name"] for i in plan["items"]]
        self.assertIn("OMEGA 77", names)
        self.assertNotIn("Air Leak Survey", names)
        self.assertEqual(plan["service_item_count_excluded"], 1)

    def test_no_as_of_date_is_honest_not_a_guess(self):
        current, master = self._records()
        plan = build_smart_stock_plan(current, master, [], as_of_date=None)
        self.assertEqual(plan["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(plan["items"], [])

    def test_counts_roll_up_correctly(self):
        current, master = self._records()
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = build_smart_stock_plan(current, master, sales_rows, as_of_date="2026-10-10")
        self.assertEqual(plan["critical_count"], 1)  # 25 stock / 10 per day = 2.5 days
        self.assertEqual(plan["watch_count"], 0)

    def test_lead_time_override_applied_by_name(self):
        current, master = self._records()
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 2 for d in range(1, 11)})
        plan = build_smart_stock_plan(current, master, sales_rows, as_of_date="2026-10-10", lead_time_overrides={"OMEGA 77": 5})
        item = next(i for i in plan["items"] if i["product_name"] == "OMEGA 77")
        self.assertEqual(item["lead_time_days"], 5)
        self.assertFalse(item["lead_time_is_default"])


class TestBucketClassification(unittest.TestCase):
    def test_out_of_stock_folds_into_critical_bucket(self):
        plan = compute_item_stock_plan("X", 0, [], date(2026, 10, 10), lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["status"], STATUS_OUT_OF_STOCK)
        self.assertEqual(bucket_for_item(plan), BUCKET_CRITICAL)

    def test_critical_status_buckets_as_critical(self):
        rows = _sales_rows("X", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = compute_item_stock_plan("X", 25, rows, date(2026, 10, 10), lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(bucket_for_item(plan), BUCKET_CRITICAL)

    def test_watch_status_buckets_as_watch(self):
        rows = _sales_rows("X", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = compute_item_stock_plan("X", 70, rows, date(2026, 10, 10), lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["status"], STATUS_WATCH)
        self.assertEqual(bucket_for_item(plan), BUCKET_WATCH)

    def test_zero_movement_with_real_stock_buckets_as_no_recent_movement_not_critical(self):
        # current_stock > 0, no real sales at all -> status falls back to OK
        # internally (never flagged as a runout risk with no demand signal),
        # but the reporting bucket should surface the real "nothing moving"
        # signal rather than hiding it under a bare "ok".
        plan = compute_item_stock_plan("X", 50, [], date(2026, 10, 10), lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["status"], STATUS_OK)
        self.assertEqual(plan["movement_classification"], "NO RECENT MOVEMENT")
        self.assertEqual(bucket_for_item(plan), BUCKET_NO_RECENT_MOVEMENT)

    def test_healthy_moving_item_buckets_as_ok(self):
        rows = _sales_rows("X", {f"2026-10-{d:02d}": 1 for d in range(1, 11)})
        plan = compute_item_stock_plan("X", 100, rows, date(2026, 10, 10), lead_time_days=14, lead_time_is_default=True)
        self.assertEqual(plan["status"], STATUS_OK)
        self.assertEqual(bucket_for_item(plan), BUCKET_OK)

    def test_not_enough_data_bucket_reachable_even_without_movement_classification(self):
        # bucket_for_item() must honor confidence==DATA_NOT_AVAILABLE on its
        # own terms too, not only via movement_classification — exercised
        # directly here since the real calculator currently always sets
        # both together, which would otherwise leave this branch untested.
        plan = {"status": STATUS_OK, "movement_classification": None, "confidence": CONFIDENCE_NOT_AVAILABLE}
        self.assertEqual(bucket_for_item(plan), BUCKET_NOT_ENOUGH_DATA)

    def test_summarize_buckets_counts_every_item_exactly_once(self):
        plans = [
            compute_item_stock_plan("A", 0, [], date(2026, 10, 10), 14, True),  # critical (out of stock)
            compute_item_stock_plan("B", 50, [], date(2026, 10, 10), 14, True),  # no_recent_movement
            compute_item_stock_plan("C", 100, _sales_rows("C", {f"2026-10-{d:02d}": 1 for d in range(1, 11)}), date(2026, 10, 10), 14, True),  # ok
        ]
        counts = summarize_buckets(plans)
        self.assertEqual(sum(counts.values()), 3)
        self.assertEqual(counts[BUCKET_CRITICAL], 1)
        self.assertEqual(counts[BUCKET_NO_RECENT_MOVEMENT], 1)
        self.assertEqual(counts[BUCKET_OK], 1)
        self.assertEqual(counts[BUCKET_WATCH], 0)
        self.assertEqual(counts[BUCKET_NOT_ENOUGH_DATA], 0)

    def test_build_smart_stock_plan_includes_bucket_counts(self):
        current = [{"data": {"name": "OMEGA 77", "closing_balance": "25 No's"}}]
        master = [{"data": {"name": "OMEGA 77", "parent": "OMEGA"}}]
        sales_rows = _sales_rows("OMEGA 77", {f"2026-10-{d:02d}": 10 for d in range(1, 11)})
        plan = build_smart_stock_plan(current, master, sales_rows, as_of_date="2026-10-10")
        self.assertEqual(plan["bucket_counts"][BUCKET_CRITICAL], 1)
        self.assertEqual(sum(plan["bucket_counts"].values()), len(plan["items"]))


class TestLoadLeadTimeOverrides(unittest.TestCase):
    def test_missing_file_returns_empty_dict(self):
        self.assertEqual(load_lead_time_overrides("Z:\\definitely\\not\\a\\real\\path.json"), {})


if __name__ == "__main__":
    unittest.main()
