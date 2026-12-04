"""Batch 2 — fastapi_service/routers/tally.py's /overview endpoint
(the "Live Tally" page). Same direct-import convention as
test_live_sync_router.py; mocks every real-data function it calls.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (REPO_ROOT, FASTAPI_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import routers.tally as tally_router  # noqa: E402


class TestSafe(unittest.TestCase):
    def test_returns_value_on_success(self):
        self.assertEqual(tally_router._safe(lambda: 42), 42)

    def test_returns_none_on_exception(self):
        def _boom():
            raise RuntimeError("no store")
        self.assertIsNone(tally_router._safe(_boom))


class TestSalesSummary(unittest.TestCase):
    def test_none_when_empty(self):
        self.assertIsNone(tally_router._sales_summary(pd.DataFrame()))

    def test_none_when_no_gross_total_column(self):
        self.assertIsNone(tally_router._sales_summary(pd.DataFrame([{"foo": 1}])))

    def test_real_summary_shape(self):
        df = pd.DataFrame([
            {"gross_total": 100.0, "client_name": "Acme"},
            {"gross_total": 200.0, "client_name": "Acme"},
            {"gross_total": 50.0, "client_name": "Beta"},
        ])
        summary = tally_router._sales_summary(df)
        self.assertEqual(summary["total_revenue"], 350.0)
        self.assertEqual(summary["total_transactions"], 3)
        self.assertEqual(summary["total_clients"], 2)


class TestOverviewEndpoint(unittest.TestCase):
    def test_overview_degrades_gracefully_when_summaries_unavailable(self):
        with patch("agent_core.analytics_store.business_overview.get_live_business_health",
                   return_value={"score": 0, "status": "Critical", "alerts": ["No synced Tally data is available yet — business health cannot be assessed."], "as_of": None, "stale": True, "staleness_days": None}), \
             patch("agent_core.analytics_store.business_overview.get_live_working_capital",
                   return_value={"revenue": None, "purchases": None}), \
             patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value=None), \
             patch("utils.sales_loader.load_all_years", side_effect=RuntimeError("no store")), \
             patch("utils.stock_loader.get_stock_summary", side_effect=RuntimeError("no store")), \
             patch("utils.outstanding_loader.get_outstanding_summary", side_effect=RuntimeError("no store")):
            result = _call_compute(tally_router.overview)
        self.assertEqual(result["health"]["status"], "Critical")
        self.assertIsNone(result["sales_summary"])
        self.assertIsNone(result["stock_summary"])
        self.assertIsNone(result["outstanding_summary"])
        self.assertIsNone(result["as_of"])

    def test_overview_never_reports_healthy_with_stale_data(self):
        with patch("agent_core.analytics_store.business_overview.get_live_business_health",
                   return_value={"score": 79, "status": "Watch", "alerts": [], "as_of": "2026-11-01", "stale": True, "staleness_days": 31}), \
             patch("agent_core.analytics_store.business_overview.get_live_working_capital", return_value={}), \
             patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-11-01"), \
             patch("utils.sales_loader.load_all_years", return_value=pd.DataFrame()), \
             patch("utils.stock_loader.get_stock_summary", return_value={}), \
             patch("utils.outstanding_loader.get_outstanding_summary", return_value={}):
            result = _call_compute(tally_router.overview)
        self.assertNotEqual(result["health"]["status"], "Healthy")
        self.assertEqual(result["as_of"], "2026-11-01")


def _call_compute(route_fn, *args, **kwargs):
    """get_or_set caches real results under a real cache key — tests must
    bypass that cache entirely and call the route's own inner compute()
    directly. services.cache.get_or_set is patched to just call its
    loader and skip caching, the simplest way to do that without reaching
    into the real cache store."""
    with patch.object(tally_router, "get_or_set", side_effect=lambda key, ttl, loader: (loader(), False)):
        return route_fn(*args, **kwargs)


class TestOverviewPeriodFilter(unittest.TestCase):
    """Added 2026-12-04 (global period selector) — overview()'s
    from_date/to_date scope ONLY sales_summary; health/working_capital/
    stock_summary/outstanding_summary must stay exactly as they are
    regardless (current-balance/current-FY snapshot concepts, not
    historically filterable)."""

    def _patched(self, df):
        return (
            patch("agent_core.analytics_store.business_overview.get_live_business_health", return_value={"score": 50, "status": "Watch", "alerts": [], "as_of": "2026-12-01", "stale": False, "staleness_days": 0}),
            patch("agent_core.analytics_store.business_overview.get_live_working_capital", return_value={"revenue": 999.0}),
            patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-12-01"),
            patch("utils.sales_loader.load_all_years", return_value=df),
            patch("utils.stock_loader.get_stock_summary", return_value={}),
            patch("utils.outstanding_loader.get_outstanding_summary", return_value={}),
        )

    def test_no_period_given_keeps_full_history_unchanged(self):
        df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"},
            {"date": pd.Timestamp("2026-11-01"), "gross_total": 200.0, "client_name": "Beta"},
        ])
        patches = self._patched(df)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
            result = _call_compute(tally_router.overview)
        self.assertEqual(result["sales_summary"]["total_revenue"], 300.0)
        self.assertEqual(result["period"], {"from": None, "to": None})
        # working_capital/health are untouched by the (absent) period filter
        self.assertEqual(result["working_capital"]["revenue"], 999.0)

    def test_period_filters_only_sales_summary(self):
        df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"},
            {"date": pd.Timestamp("2026-11-01"), "gross_total": 200.0, "client_name": "Beta"},
        ])
        patches = self._patched(df)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
            result = _call_compute(tally_router.overview, from_date="2026-11-01", to_date="2026-11-30")
        self.assertEqual(result["sales_summary"]["total_revenue"], 200.0)
        self.assertEqual(result["sales_summary"]["total_transactions"], 1)
        self.assertEqual(result["period"], {"from": "2026-11-01", "to": "2026-11-30"})
        # health/working_capital are still the SAME mocked values — never
        # recomputed or scoped by the period filter.
        self.assertEqual(result["working_capital"]["revenue"], 999.0)
        self.assertEqual(result["health"]["status"], "Watch")

    def test_a_period_with_no_matching_rows_reports_none_never_zero(self):
        df = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"}])
        patches = self._patched(df)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
            result = _call_compute(tally_router.overview, from_date="2099-01-01", to_date="2099-01-31")
        self.assertIsNone(result["sales_summary"])


class TestSalesEndpointPeriodFilter(unittest.TestCase):
    def test_no_period_returns_full_history(self):
        df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"},
            {"date": pd.Timestamp("2026-11-01"), "gross_total": 200.0, "client_name": "Beta"},
        ])
        with patch("utils.sales_loader.load_all_years", return_value=df):
            result = _call_compute(tally_router.sales)
        self.assertEqual(result["total_revenue"], 300.0)
        self.assertEqual(result["period"], {"from": None, "to": None})

    def test_period_filters_the_dataset(self):
        df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"},
            {"date": pd.Timestamp("2026-11-01"), "gross_total": 200.0, "client_name": "Beta"},
        ])
        with patch("utils.sales_loader.load_all_years", return_value=df):
            result = _call_compute(tally_router.sales, from_date="2026-11-01", to_date="2026-11-30")
        self.assertEqual(result["total_revenue"], 200.0)
        self.assertEqual(result["total_transactions"], 1)
        self.assertEqual(result["period"], {"from": "2026-11-01", "to": "2026-11-30"})

    def test_a_period_with_no_matching_rows_reports_none_never_zero(self):
        df = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "gross_total": 100.0, "client_name": "Acme"}])
        with patch("utils.sales_loader.load_all_years", return_value=df):
            result = _call_compute(tally_router.sales, from_date="2099-01-01", to_date="2099-01-31")
        self.assertIsNone(result["total_revenue"])
        self.assertIsNone(result["total_clients"])
        self.assertEqual(result["total_transactions"], 0)
        self.assertEqual(result["rows"], [])


class TestFreshnessEndpoint(unittest.TestCase):
    def test_combines_sync_freshness_with_the_most_recently_completed_jobs_company(self):
        with patch("agent_core.tally_history.sync_cursor.get_overall_sync_freshness",
                   return_value={"last_successful_sync_at": "2026-12-04T08:00:00+00:00", "hours_since_last_successful_sync": 2.0, "status": "fresh"}), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store:
            mock_store.return_value.get_all.return_value = {
                "tally_ingestion": {"completed_at": "2026-12-04T08:00:00+00:00", "result": {"actual_company": "Permaweld Private Limited 2026-27"}},
                "stock_master_sync": {"completed_at": "2026-12-03T10:00:00+00:00", "result": {"source_company": "Permaweld Private Limited 2025-2026"}},
            }
            result = _call_compute(tally_router.freshness)
        self.assertEqual(result["status"], "fresh")
        # tally_ingestion completed MOST recently -> its company wins.
        self.assertEqual(result["company"], "Permaweld Private Limited 2026-27")

    def test_company_is_none_when_no_job_has_ever_reported_one(self):
        with patch("agent_core.tally_history.sync_cursor.get_overall_sync_freshness",
                   return_value={"last_successful_sync_at": None, "hours_since_last_successful_sync": None, "status": "never_synced"}), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store:
            mock_store.return_value.get_all.return_value = {}
            result = _call_compute(tally_router.freshness)
        self.assertIsNone(result["company"])
        self.assertEqual(result["status"], "never_synced")


class TestPurchasesEndpointPeriodPassthrough(unittest.TestCase):
    def test_from_date_to_date_are_passed_through_to_get_live_purchase_summary(self):
        with patch("agent_core.analytics_store.business_overview.get_live_purchase_summary") as mock_summary, \
             patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_summary.return_value = {"period": {"from": "2026-11-01", "to": "2026-11-30"}, "total_purchases": 500.0}
            mock_store.return_value.list_all.return_value = [
                {"data": {"date": "2026-11-15", "amount": 500.0}},
                {"data": {"date": "2026-04-01", "amount": 999.0}},
            ]
            result = _call_compute(tally_router.purchases, from_date="2026-11-01", to_date="2026-11-30")
        mock_summary.assert_called_once_with("2026-11-01", "2026-11-30")
        # rows are filtered to the same period as the summary itself —
        # the out-of-period row must never leak into "rows".
        self.assertEqual(result["rows"], [{"date": "2026-11-15", "amount": 500.0}])

    def test_no_period_keeps_default_current_fy_behavior(self):
        with patch("agent_core.analytics_store.business_overview.get_live_purchase_summary") as mock_summary, \
             patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_summary.return_value = {"period": {"from": "2026-04-01", "to": "2026-12-04"}, "total_purchases": 100.0}
            mock_store.return_value.list_all.return_value = []
            _call_compute(tally_router.purchases)
        mock_summary.assert_called_once_with(None, None)


if __name__ == "__main__":
    unittest.main()
