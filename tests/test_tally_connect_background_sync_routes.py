"""fastapi_service/routers/tally_connect.py's new background-sync
routes — owner request, 2026-11-25, added alongside agent_core.
tally_history.sync_run_status (the shared lock + status store; see
tests/test_sync_run_status.py for the lock/thread-safety tests).

Mounts ONLY this router on a fresh FastAPI() app, same convention as
tests/test_phase_v4_gem_extension_router.py. The real try_start_run()
and the real Tally connector are never exercised here — these tests
only check the ROUTE's own contract (what it returns for started/
already_running, and what /sync-status reports), via monkeypatching the
exact module attributes the route handlers' own lazy imports resolve.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import tally_connect as tally_connect_module


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(tally_connect_module.router)
    return TestClient(app)


class TestIngestHistoricalBackground:
    def test_returns_started_when_the_lock_is_free(self, client):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=True), \
             patch("agent_core.tally_history.voucher_detail_ingestion.run_scheduled_ingestion"):
            resp = client.post("/ingest-historical/background")
        assert resp.status_code == 200
        assert resp.json() == {"status": "started"}

    def test_returns_already_running_when_the_lock_is_held(self, client):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=False), \
             patch("agent_core.tally_history.voucher_detail_ingestion.run_scheduled_ingestion"), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as get_store:
            get_store.return_value.get_all.return_value = {
                "tally_ingestion": {"status": "running", "started_at": "2026-11-25T08:00:00+00:00"},
            }
            resp = client.post("/ingest-historical/background")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "already_running"
        assert body["started_at"] == "2026-11-25T08:00:00+00:00"

    def test_already_running_reports_the_job_type_actually_holding_the_lock(self, client):
        """Real bug found live, 2026-11-25: a stock-master-sync request
        refused while Tally ingestion holds the lock must say THAT
        (tally_ingestion is running), not report its own (empty) status."""
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=False), \
             patch("agent_core.tally_history.master_sync.run_stock_and_outstanding_sync"), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as get_store:
            get_store.return_value.get_all.return_value = {
                "tally_ingestion": {"status": "running", "started_at": "2026-11-25T05:30:00+00:00"},
                "stock_master_sync": {"status": "idle"},
            }
            resp = client.post("/stock-master-sync/background")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "already_running"
        assert body["running_job_type"] == "tally_ingestion"
        assert body["started_at"] == "2026-11-25T05:30:00+00:00"

    def test_never_calls_the_real_ingestion_function_directly_from_the_route(self, client):
        """The route only passes a closure to try_start_run — it must
        not call run_scheduled_ingestion() itself before/instead of
        going through the lock."""
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=True) as started, \
             patch("agent_core.tally_history.voucher_detail_ingestion.run_scheduled_ingestion") as ingest:
            client.post("/ingest-historical/background")
        started.assert_called_once()
        ingest.assert_not_called()  # only the closure PASSED to try_start_run would call it


class TestStockMasterSyncBackground:
    def test_returns_started_when_the_lock_is_free(self, client):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=True), \
             patch("agent_core.tally_history.master_sync.run_stock_and_outstanding_sync"):
            resp = client.post("/stock-master-sync/background")
        assert resp.status_code == 200
        assert resp.json() == {"status": "started"}

    def test_uses_override_existing_true(self, client):
        """The 2026-11-25 investigation's own manual run used
        override_existing=True so the live company's current data wins
        over the stale snapshot — the scheduled job must do the same."""
        captured = {}

        def fake_try_start_run(job_type, work_fn):
            captured["job_type"] = job_type
            work_fn()  # run it inline here just to observe the call args below
            return True

        with patch("agent_core.tally_history.sync_run_status.try_start_run", side_effect=fake_try_start_run), \
             patch("agent_core.tally_history.master_sync.run_stock_and_outstanding_sync") as sync_fn:
            client.post("/stock-master-sync/background")

        sync_fn.assert_called_once_with(override_existing=True)
        from agent_core.tally_history.sync_run_status import JOB_STOCK_MASTER_SYNC

        assert captured["job_type"] == JOB_STOCK_MASTER_SYNC


class TestMasterDataSyncBackground:
    """Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
    (ledgers/groups/stock items/etc.) was never on any schedule at all,
    unlike run_stock_and_outstanding_sync() above. Same route contract,
    same shared lock, same override_existing=True reasoning."""

    def test_returns_started_when_the_lock_is_free(self, client):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=True), \
             patch("agent_core.tally_history.master_sync.run_master_sync"):
            resp = client.post("/master-data-sync/background")
        assert resp.status_code == 200
        assert resp.json() == {"status": "started"}

    def test_uses_override_existing_true(self):
        captured = {}

        def fake_try_start_run(job_type, work_fn):
            captured["job_type"] = job_type
            work_fn()
            return True

        app = FastAPI()
        app.include_router(tally_connect_module.router)
        client = TestClient(app)

        with patch("agent_core.tally_history.sync_run_status.try_start_run", side_effect=fake_try_start_run), \
             patch("agent_core.tally_history.master_sync.run_master_sync") as sync_fn:
            client.post("/master-data-sync/background")

        sync_fn.assert_called_once_with(override_existing=True)
        from agent_core.tally_history.sync_run_status import JOB_MASTER_DATA_SYNC

        assert captured["job_type"] == JOB_MASTER_DATA_SYNC

    def test_already_running_reports_the_job_type_actually_holding_the_lock(self, client):
        with patch("agent_core.tally_history.sync_run_status.try_start_run", return_value=False), \
             patch("agent_core.tally_history.master_sync.run_master_sync"), \
             patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as get_store:
            get_store.return_value.get_all.return_value = {
                "stock_master_sync": {"status": "running", "started_at": "2026-12-04T05:05:00+00:00"},
                "master_data_sync": {"status": "idle"},
            }
            resp = client.post("/master-data-sync/background")

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "already_running"
        assert body["running_job_type"] == "stock_master_sync"
        assert body["started_at"] == "2026-12-04T05:05:00+00:00"


class TestSyncStatus:
    def test_reports_both_job_types(self, client):
        fake_status = {
            "tally_ingestion": {"status": "success", "started_at": "2026-11-25T02:30:00+00:00"},
            "stock_master_sync": {"status": "idle"},
        }
        with patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store") as get_store:
            get_store.return_value.get_all.return_value = fake_status
            resp = client.get("/sync-status")
        assert resp.status_code == 200
        assert resp.json() == fake_status
