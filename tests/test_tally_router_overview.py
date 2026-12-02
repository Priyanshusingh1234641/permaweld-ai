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


def _call_compute(route_fn):
    """get_or_set caches real results under a real cache key — tests must
    bypass that cache entirely and call the route's own inner compute()
    directly. services.cache.get_or_set is patched to just call its
    loader and skip caching, the simplest way to do that without reaching
    into the real cache store."""
    with patch.object(tally_router, "get_or_set", side_effect=lambda key, ttl, loader: (loader(), False)):
        return route_fn()


if __name__ == "__main__":
    unittest.main()
