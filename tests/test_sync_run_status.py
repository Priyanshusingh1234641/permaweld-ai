"""agent_core.tally_history.sync_run_status — the shared cross-process
"only one Tally sync at a time" lock + per-job-type status record built
while fixing the Tally ingestion scheduler's 180s-timeout problem
(2026-11-25).
"""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history import sync_run_status as mod
from agent_core.tally_history.sync_run_status import (
    JOB_STOCK_MASTER_SYNC,
    JOB_TALLY_INGESTION,
    STATUS_ERROR,
    STATUS_IDLE,
    STATUS_RUNNING,
    STATUS_SUCCESS,
    SyncRunStatusStore,
    try_start_run,
)


class TestSyncRunStatus(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = SyncRunStatusStore(store_dir=self._tmp.name)
        # Isolate the real cross-process lock file to this test's own tmp
        # dir too — never the real data/tally_history/sync_run.lock.
        mod._lock_dir_for_tests = self._tmp.name
        self.addCleanup(setattr, mod, "_lock_dir_for_tests", None)

    def _finish(self, release_gate: threading.Event, job_type: str, timeout: float = 2.0) -> None:
        """Signals a slow_work background thread to finish, then waits
        for its status to actually leave RUNNING — never returns while
        the OS-level lock might still be held, since a test's own
        tempdir cleanup (addCleanup) would otherwise race a still-open
        lock file handle on Windows."""
        release_gate.set()
        deadline = time.monotonic() + timeout
        while self.store.get(job_type).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

    def test_idle_before_anything_runs(self):
        status = self.store.get(JOB_TALLY_INGESTION)
        self.assertEqual(status.status, STATUS_IDLE)

    def test_starts_and_records_success(self):
        started = try_start_run(JOB_TALLY_INGESTION, lambda: {"records_added": 5}, status_store=self.store)
        self.assertTrue(started)

        # The background thread runs near-instantly for a fast work_fn —
        # poll briefly rather than assume a fixed sleep is long enough.
        deadline = time.monotonic() + 2.0
        while self.store.get(JOB_TALLY_INGESTION).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

        final = self.store.get(JOB_TALLY_INGESTION)
        self.assertEqual(final.status, STATUS_SUCCESS)
        self.assertEqual(final.result, {"records_added": 5})
        self.assertIsNotNone(final.started_at)
        self.assertIsNotNone(final.completed_at)

    def test_records_a_failure_without_crashing_the_caller(self):
        def boom():
            raise RuntimeError("Tally unreachable")

        started = try_start_run(JOB_TALLY_INGESTION, boom, status_store=self.store)
        self.assertTrue(started)

        deadline = time.monotonic() + 2.0
        while self.store.get(JOB_TALLY_INGESTION).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

        final = self.store.get(JOB_TALLY_INGESTION)
        self.assertEqual(final.status, STATUS_ERROR)
        self.assertIn("Tally unreachable", final.error)

    def test_second_start_while_first_still_running_is_refused(self):
        release_gate = threading.Event()
        entered = threading.Event()

        def slow_work():
            entered.set()
            release_gate.wait(timeout=5)
            return {"ok": True}

        started_first = try_start_run(JOB_TALLY_INGESTION, slow_work, status_store=self.store)
        self.assertTrue(started_first)
        self.assertTrue(entered.wait(timeout=2), "background thread never started")

        started_second = try_start_run(JOB_TALLY_INGESTION, lambda: {"ok": True}, status_store=self.store)
        self.assertFalse(started_second)

        self._finish(release_gate, JOB_TALLY_INGESTION)

    def test_lock_is_shared_across_different_job_types(self):
        """The whole point of 'one shared lock' — a stock-master-sync
        trigger must be refused while a Tally ingestion run holds the
        lock, and vice versa, since both talk to the same Tally
        connection and the same historical store."""
        release_gate = threading.Event()
        entered = threading.Event()

        def slow_ingestion():
            entered.set()
            release_gate.wait(timeout=5)
            return {"ok": True}

        self.assertTrue(try_start_run(JOB_TALLY_INGESTION, slow_ingestion, status_store=self.store))
        self.assertTrue(entered.wait(timeout=2))

        started_master_sync = try_start_run(JOB_STOCK_MASTER_SYNC, lambda: {"ok": True}, status_store=self.store)
        self.assertFalse(started_master_sync)

        self._finish(release_gate, JOB_TALLY_INGESTION)

    def test_lock_is_released_after_a_failure_so_a_later_run_can_start(self):
        def boom():
            raise RuntimeError("transient")

        self.assertTrue(try_start_run(JOB_TALLY_INGESTION, boom, status_store=self.store))

        deadline = time.monotonic() + 2.0
        while self.store.get(JOB_TALLY_INGESTION).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

        # The lock must be free now — a fresh start must succeed, not be
        # permanently blocked by the earlier failure (OS-level lock,
        # released in the background thread's own `finally`). A tiny
        # retry window absorbs the microsecond gap between "status
        # updated" and "lock released" within that same thread.
        succeeded = False
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if try_start_run(JOB_TALLY_INGESTION, lambda: {"ok": True}, status_store=self.store):
                succeeded = True
                break
            time.sleep(0.02)
        self.assertTrue(succeeded, "a later run should have been able to start once the lock was freed")

        # Wait for this second run's own background thread to finish
        # too — otherwise tearDown's tempdir cleanup can race its lock
        # release, same reasoning as _finish() above.
        deadline = time.monotonic() + 2.0
        while self.store.get(JOB_TALLY_INGESTION).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

    def test_different_job_types_keep_independent_status_records(self):
        """Starting a NEW ingestion run must not clobber stock-master-
        sync's own last-known status (two different keys in the status
        store, even though they share one lock)."""
        self.store.mark_running(JOB_STOCK_MASTER_SYNC, "2026-11-20T00:00:00+00:00")
        self.store.mark_completed(JOB_STOCK_MASTER_SYNC, "2026-11-20T00:00:00+00:00", {"records_added": 278})

        started = try_start_run(JOB_TALLY_INGESTION, lambda: {"records_added": 1}, status_store=self.store)
        self.assertTrue(started)

        deadline = time.monotonic() + 2.0
        while self.store.get(JOB_TALLY_INGESTION).status == STATUS_RUNNING and time.monotonic() < deadline:
            time.sleep(0.02)

        stock_status = self.store.get(JOB_STOCK_MASTER_SYNC)
        self.assertEqual(stock_status.status, STATUS_SUCCESS)
        self.assertEqual(stock_status.result, {"records_added": 278})


if __name__ == "__main__":
    unittest.main()
