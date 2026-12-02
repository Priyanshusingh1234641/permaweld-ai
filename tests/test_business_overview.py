"""Batch 2 — agent_core/analytics_store/business_overview.py.

Mocks query_metric()/get_tally_data_as_of_date() directly (both are
imported lazily inside the functions under test, so patching their
home modules is what actually takes effect) — never touches the real
analytics store or live Tally.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.analytics_store import business_overview as bo

MOD_QM = "agent_core.analytics_store.query_metric.query_metric"
MOD_AS_OF = "agent_core.tally_history.data_as_of.get_tally_data_as_of_date"


def _metric_side_effect(totals: dict[str, float]):
    def _fn(metric, dimension="none", from_date=None, to_date=None, **kwargs):
        if metric in totals:
            return {"status": "success", "total": totals[metric]}
        return {"status": "error", "message": "no such metric in this fixture"}
    return _fn


class TestMetricTotal(unittest.TestCase):
    def test_returns_none_when_query_metric_errors(self):
        with patch(MOD_QM, return_value={"status": "error", "message": "x"}):
            self.assertIsNone(bo._metric_total("sales_amount"))

    def test_returns_none_when_query_metric_raises(self):
        with patch(MOD_QM, side_effect=RuntimeError("db file missing")):
            self.assertIsNone(bo._metric_total("sales_amount"))

    def test_returns_real_float_on_success(self):
        with patch(MOD_QM, return_value={"status": "success", "total": 12345.5}):
            self.assertEqual(bo._metric_total("sales_amount"), 12345.5)


class TestLiveWorkingCapital(unittest.TestCase):
    def test_all_fields_none_when_nothing_synced(self):
        with patch(MOD_QM, return_value={"status": "error", "message": "no table"}):
            wc = bo.get_live_working_capital()
        self.assertIsNone(wc["revenue"])
        self.assertIsNone(wc["purchases"])
        self.assertIsNone(wc["receivables"])
        self.assertIsNone(wc["stock_value"])
        self.assertIsNone(wc["dso_days"])
        self.assertIsNone(wc["gross_margin_est"])

    def test_real_figures_compute_dso_and_margin(self):
        totals = {
            "sales_amount": 365000.0,   # 1000/day over the 365 fixture window
            "purchase_amount": 182500.0,  # 500/day
            "outstanding_amount": 30000.0,
            "stock_value": 15000.0,
        }
        with patch(MOD_QM, side_effect=_metric_side_effect(totals)):
            with patch.object(bo, "_current_fy_bounds", return_value=("2025-04-01", "2026-04-01")):
                wc = bo.get_live_working_capital()
        self.assertAlmostEqual(wc["dso_days"], 30000.0 / 1000.0, places=2)
        self.assertAlmostEqual(wc["gross_margin_est"], (365000.0 - 182500.0) / 365000.0 * 100, places=2)
        self.assertAlmostEqual(wc["purchase_ratio_pct"], 182500.0 / 365000.0 * 100, places=2)


class TestLivePurchaseSummary(unittest.TestCase):
    def test_everything_none_or_empty_when_table_missing(self):
        with patch(MOD_QM, return_value={"status": "error", "message": "no such table"}):
            summary = bo.get_live_purchase_summary("2026-04-01", "2026-12-02")
        self.assertIsNone(summary["total_purchases"])
        self.assertIsNone(summary["total_vendors"])
        self.assertEqual(summary["top_vendors"], [])
        self.assertEqual(summary["monthly"], [])

    def test_real_figures_populate_vendors_and_monthly(self):
        def _fn(metric, dimension="none", from_date=None, to_date=None, **kwargs):
            if dimension == "none":
                return {"status": "success", "total": 500000.0}
            if dimension == "customer":
                return {"status": "success", "rows": [
                    {"customer": "Vendor A", "value": 300000.0},
                    {"customer": "Vendor B", "value": 200000.0},
                ]}
            if dimension == "month":
                return {"status": "success", "rows": [{"month": "2026-04", "value": 500000.0}]}
            return {"status": "error"}

        with patch(MOD_QM, side_effect=_fn):
            summary = bo.get_live_purchase_summary("2026-04-01", "2026-12-02")
        self.assertEqual(summary["total_purchases"], 500000.0)
        self.assertEqual(summary["total_vendors"], 2)
        self.assertEqual(summary["top_vendors"][0]["vendor"], "Vendor A")
        self.assertEqual(summary["monthly"][0]["month"], "2026-04")


class TestLiveBusinessHealth(unittest.TestCase):
    def test_no_as_of_date_means_score_zero_and_critical(self):
        with patch(MOD_AS_OF, return_value=None):
            health = bo.get_live_business_health()
        self.assertEqual(health["score"], 0)
        self.assertEqual(health["status"], "Critical")
        self.assertIn("No synced Tally data", health["alerts"][0])

    def test_stale_data_never_reports_healthy_even_if_metrics_look_good(self):
        stale_date = (date.today() - timedelta(days=30)).isoformat()
        good_wc = {
            "period": {}, "revenue": 1_000_000.0, "purchases": 400_000.0,
            "receivables": 50_000.0, "stock_value": 100_000.0,
            "dso_days": 10.0, "days_inventory": 20.0,
            "gross_margin_est": 60.0, "purchase_ratio_pct": 40.0,
            "net_working_capital": 650_000.0, "cash_conversion_cycle": 30.0,
        }
        with patch(MOD_AS_OF, return_value=stale_date), \
             patch.object(bo, "get_live_working_capital", return_value=good_wc):
            health = bo.get_live_business_health()
        self.assertLess(health["score"], 80)
        self.assertNotEqual(health["status"], "Healthy")
        self.assertTrue(health["stale"])

    def test_fresh_and_complete_data_can_report_healthy(self):
        fresh_date = date.today().isoformat()
        good_wc = {
            "period": {}, "revenue": 1_000_000.0, "purchases": 400_000.0,
            "receivables": 50_000.0, "stock_value": 100_000.0,
            "dso_days": 10.0, "days_inventory": 20.0,
            "gross_margin_est": 60.0, "purchase_ratio_pct": 40.0,
            "net_working_capital": 650_000.0, "cash_conversion_cycle": 30.0,
        }
        with patch(MOD_AS_OF, return_value=fresh_date), \
             patch.object(bo, "get_live_working_capital", return_value=good_wc):
            health = bo.get_live_business_health()
        self.assertEqual(health["score"], 100)
        self.assertEqual(health["status"], "Healthy")
        self.assertFalse(health["stale"])

    def test_missing_core_metrics_caps_score_below_healthy(self):
        fresh_date = date.today().isoformat()
        partial_wc = {
            "period": {}, "revenue": None, "purchases": None,
            "receivables": None, "stock_value": None,
            "dso_days": None, "days_inventory": None,
            "gross_margin_est": None, "purchase_ratio_pct": None,
            "net_working_capital": None, "cash_conversion_cycle": None,
        }
        with patch(MOD_AS_OF, return_value=fresh_date), \
             patch.object(bo, "get_live_working_capital", return_value=partial_wc):
            health = bo.get_live_business_health()
        self.assertLess(health["score"], 80)
        self.assertNotEqual(health["status"], "Healthy")

    def test_high_dso_generates_alert_and_lowers_score(self):
        fresh_date = date.today().isoformat()
        wc = {
            "period": {}, "revenue": 1_000_000.0, "purchases": 400_000.0,
            "receivables": 300_000.0, "stock_value": 50_000.0,
            "dso_days": 90.0, "days_inventory": 10.0,
            "gross_margin_est": 60.0, "purchase_ratio_pct": 40.0,
            "net_working_capital": None, "cash_conversion_cycle": None,
        }
        with patch(MOD_AS_OF, return_value=fresh_date), \
             patch.object(bo, "get_live_working_capital", return_value=wc):
            health = bo.get_live_business_health()
        self.assertTrue(any("DSO" in a for a in health["alerts"]))
        self.assertLess(health["score"], 100)


if __name__ == "__main__":
    unittest.main()
