"""Batch 2 — fastapi_service/routers/live_sync.py (the "Sync" page's
backend). Imports the router module directly (same sys.path convention
tests/accuracy_benchmark/fixtures.py already uses for fastapi_service
routers) and mocks every real-data function it calls — never touches
live Tally or the real analytics store.
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (REPO_ROOT, FASTAPI_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import routers.live_sync as live_sync  # noqa: E402


class TestGenerateRealAlerts(unittest.TestCase):
    def test_empty_when_everything_unavailable(self):
        with patch("utils.stock_loader.get_stock_summary", side_effect=RuntimeError("no store")), \
             patch("utils.outstanding_loader.load_outstanding", side_effect=RuntimeError("no store")):
            self.assertEqual(live_sync._generate_real_alerts(), [])

    def test_real_stock_and_outstanding_alerts(self):
        stock_summary = {"out_of_stock": 3, "low_stock": 5}
        outstanding_df = pd.DataFrame([
            {"client_name": "Acme Ltd", "total_outstanding": 50000.0, "aging_category": "Critical (>360 days)"},
            {"client_name": "Beta Co", "total_outstanding": 1000.0, "aging_category": "Normal (<60 days)"},
        ])
        with patch("utils.stock_loader.get_stock_summary", return_value=stock_summary), \
             patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": outstanding_df}):
            alerts = live_sync._generate_real_alerts()
        types = {a["type"] for a in alerts}
        self.assertIn("OUT_OF_STOCK", types)
        self.assertIn("LOW_STOCK", types)
        self.assertIn("PAYMENT_CRITICAL", types)
        self.assertNotIn("Beta Co", str(alerts))

    def test_critical_count_never_fabricated_from_empty_alerts(self):
        with patch("utils.stock_loader.get_stock_summary", return_value={"out_of_stock": 0, "low_stock": 0}), \
             patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}):
            self.assertEqual(live_sync._generate_real_alerts(), [])


class TestStatusEndpoint(unittest.TestCase):
    def test_status_shape_and_as_of(self):
        with patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-12-01"), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store, \
             patch.object(live_sync, "_generate_real_alerts", return_value=[{"priority": "CRITICAL"}, {"priority": "HIGH"}]):
            mock_store.return_value.get_all.return_value = {
                "tally_ingestion": {"completed_at": "2026-12-02T10:00:00+00:00"},
                "stock_master_sync": {"completed_at": "2026-12-02T09:00:00+00:00"},
            }
            result = live_sync.status()
        self.assertEqual(result["as_of"], "2026-12-01")
        self.assertEqual(result["critical_count"], 1)
        self.assertEqual(result["high_count"], 1)
        self.assertEqual(result["last_sync"], "2026-12-02T10:00:00+00:00")

    def test_never_synced_reports_last_sync_never(self):
        with patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value=None), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store, \
             patch.object(live_sync, "_generate_real_alerts", return_value=[]):
            mock_store.return_value.get_all.return_value = {}
            result = live_sync.status()
        self.assertEqual(result["last_sync"], "Never")
        self.assertIsNone(result["as_of"])


class TestTodaySummaryEndpoint(unittest.TestCase):
    def test_all_none_when_sales_empty(self):
        with patch("utils.sales_loader.load_all_years", return_value=pd.DataFrame()):
            result = live_sync.today_summary()
        self.assertIsNone(result["today_revenue"])
        self.assertIsNone(result["today_txns"])
        self.assertIsNone(result["usd_inr"])
        self.assertEqual(result["recent_sales"], [])

    def test_usd_inr_always_none_no_fabricated_fx_rate(self):
        # The date must be TODAY's, computed — today_summary() filters on
        # today, so a hardcoded literal (this said "2026-12-02") passes on
        # the day it is written and then fails from the next midnight
        # onwards, with today_revenue coming back 0.0 instead of 1000.0.
        today = datetime.now().strftime("%Y-%m-%d")
        df = pd.DataFrame([{"date": today, "client_name": "Acme", "gross_total": 1000.0}])
        with patch("utils.sales_loader.load_all_years", return_value=df), \
             patch("utils.outstanding_loader.get_outstanding_summary", return_value={"total_outstanding": 5000.0}):
            result = live_sync.today_summary()
        self.assertIsNone(result["usd_inr"])
        self.assertEqual(result["today_revenue"], 1000.0)
        self.assertEqual(result["total_outstanding"], 5000.0)


class TestSyncEndpoint(unittest.TestCase):
    def test_sync_runs_all_three_jobs_and_rebuilds_analytics(self):
        """Added 2026-12-04 (TASK BATCH item 1 follow-up) — a manual "Run
        Sync Now" must also refresh ledger_master via run_master_sync(),
        not just tally_ingestion/stock_master_sync, or the manual path
        reintroduces the exact staleness gap the scheduled job fixes."""
        results = {"tally_ingestion": "running", "stock_master_sync": "running", "master_data_sync": "running"}

        def fake_get_all():
            return {k: {"status": v, "result": {"status": "OK"}} for k, v in results.items()}

        with patch("agent_core.tally_history.sync_run_status.try_start_run", side_effect=lambda job, fn: results.update({job: "success"}) or True) as mock_start, \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store, \
             patch("agent_core.tally_history.master_sync.run_stock_and_outstanding_sync"), \
             patch("agent_core.tally_history.master_sync.run_master_sync"), \
             patch("agent_core.tally_history.voucher_detail_ingestion.run_scheduled_ingestion"), \
             patch("agent_core.analytics_store.build.rebuild_analytics_store", return_value={"status": "OK"}), \
             patch("time.sleep"):
            mock_store.return_value.get_all.side_effect = fake_get_all
            result = live_sync.sync()
        self.assertEqual(mock_start.call_count, 3)
        self.assertEqual(result["status"], "success")
        self.assertIn("master_data_sync", result)
        self.assertEqual(result["analytics_rebuild"]["status"], "OK")

    def test_already_running_job_is_not_a_failure(self):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=False), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as mock_store, \
             patch("agent_core.tally_history.master_sync.run_stock_and_outstanding_sync"), \
             patch("agent_core.tally_history.master_sync.run_master_sync"), \
             patch("agent_core.tally_history.voucher_detail_ingestion.run_scheduled_ingestion"), \
             patch("agent_core.analytics_store.build.rebuild_analytics_store", return_value={"status": "OK"}):
            mock_store.return_value.get_all.return_value = {}
            result = live_sync.sync()
        self.assertEqual(result["tally_ingestion"]["status"], "already_running")
        self.assertEqual(result["master_data_sync"]["status"], "already_running")
        self.assertEqual(result["status"], "success")


if __name__ == "__main__":
    unittest.main()
