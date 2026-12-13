"""The synchronous ingest route must hold the same lock as the rest.

Hermetic: the lock file and the status store both live in a temp
directory, the "work" is a stub that never touches Tally or any real
store, and nothing here makes a network call.

The real incident, 2026-12-13: POST /tally-connect/ingest-historical took
NO lock at all. A 10-minute HTTP client timeout on that route prompted a
re-run while the first call was still working server-side (an HTTP
client's timeout abandons the wait, it does not cancel the work), so two
full ingestions ran concurrently against Tally's single HTTP worker and
the same historical store.
"""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
# fastapi_service/ on the path so the router's own `from core import config`
# resolves — the same two lines every other router-importing test uses.
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.tally_history import sync_run_status as srs
from agent_core.tally_history.sync_run_status import (
    JOB_STOCK_MASTER_SYNC,
    JOB_TALLY_INGESTION,
    STATUS_ERROR,
    STATUS_RUNNING,
    STATUS_SUCCESS,
    SyncRunStatusStore,
    run_under_sync_lock,
    try_start_run,
)


class SyncLockTestCase(unittest.TestCase):
    def setUp(self):
        # ignore_cleanup_errors: a daemon sync-run thread may still hold the
        # lock file open for a moment after the test releases it, and a
        # Windows rmtree then raises. The test's assertions are already done
        # by that point; a teardown race must not be reported as a failure.
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        # Registered AFTER the tmp cleanup so it runs BEFORE it (LIFO):
        # give any background sync-run thread a chance to finish first.
        self.addCleanup(self._join_sync_run_threads)
        self.store = SyncRunStatusStore(store_dir=self._tmp.name, store_file="sync_run_status.json")
        patcher = patch.object(srs, "_lock_dir_for_tests", Path(self._tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def _join_sync_run_threads() -> None:
        for thread in threading.enumerate():
            if thread.name.startswith("sync-run-"):
                thread.join(timeout=10)


class RunUnderSyncLockTests(SyncLockTestCase):
    def test_it_runs_the_work_and_returns_its_result(self):
        ran, result = run_under_sync_lock(
            JOB_TALLY_INGESTION, lambda: {"status": "OK", "records_added": 7}, status_store=self.store
        )
        self.assertTrue(ran)
        self.assertEqual(result, {"status": "OK", "records_added": 7})

    def test_the_work_runs_inline_on_the_calling_thread(self):
        """Not incidental: filelock's Windows backend does not fully
        release a lock acquired on another thread, so a synchronous
        caller MUST acquire and release on its own thread."""
        caller = threading.get_ident()
        seen: dict[str, int] = {}

        def work():
            seen["thread"] = threading.get_ident()
            return {"status": "OK"}

        run_under_sync_lock(JOB_TALLY_INGESTION, work, status_store=self.store)
        self.assertEqual(seen["thread"], caller)

    def test_status_is_recorded_exactly_as_a_background_run_would(self):
        run_under_sync_lock(JOB_TALLY_INGESTION, lambda: {"status": "OK"}, status_store=self.store)
        entry = self.store.get_all()[JOB_TALLY_INGESTION]
        self.assertEqual(entry["status"], STATUS_SUCCESS)
        self.assertEqual(entry["result"], {"status": "OK"})
        self.assertIsNotNone(entry["started_at"])
        self.assertIsNotNone(entry["completed_at"])

    def test_the_lock_is_released_afterwards(self):
        run_under_sync_lock(JOB_TALLY_INGESTION, lambda: {"status": "OK"}, status_store=self.store)
        ran, _ = run_under_sync_lock(JOB_TALLY_INGESTION, lambda: {"status": "OK"}, status_store=self.store)
        self.assertTrue(ran, "a second run must be possible once the first has released the lock")

    def test_a_raising_work_fn_records_the_failure_and_releases(self):
        with self.assertRaises(ValueError):
            run_under_sync_lock(
                JOB_TALLY_INGESTION, lambda: (_ for _ in ()).throw(ValueError("boom")), status_store=self.store
            )
        entry = self.store.get_all()[JOB_TALLY_INGESTION]
        self.assertEqual(entry["status"], STATUS_ERROR)
        self.assertIn("boom", entry["error"])
        ran, _ = run_under_sync_lock(JOB_TALLY_INGESTION, lambda: {"status": "OK"}, status_store=self.store)
        self.assertTrue(ran, "the lock must be released even when the work raised")


class MutualExclusionTests(SyncLockTestCase):
    """The point of the change: no two ingestions, in any combination."""

    def test_a_synchronous_run_is_refused_while_a_background_run_holds_the_lock(self):
        release = threading.Event()
        running = threading.Event()

        def slow_background():
            running.set()
            release.wait(timeout=10)
            return {"status": "OK"}

        started = try_start_run(JOB_TALLY_INGESTION, slow_background, status_store=self.store)
        self.assertTrue(started)
        self.assertTrue(running.wait(timeout=5))
        try:
            ran, result = run_under_sync_lock(
                JOB_TALLY_INGESTION, lambda: {"status": "SHOULD NOT RUN"}, status_store=self.store
            )
            self.assertFalse(ran, "the synchronous route must NOT run alongside a background sync")
            self.assertIsNone(result)
        finally:
            release.set()

    def test_a_background_run_is_refused_while_a_synchronous_run_holds_the_lock(self):
        """The reverse direction — the scheduled background job must not
        start on top of a manual synchronous resync."""
        outcome: dict[str, bool] = {}

        def work_that_checks_mid_flight():
            outcome["background_started"] = try_start_run(
                JOB_STOCK_MASTER_SYNC, lambda: {"status": "SHOULD NOT RUN"}, status_store=self.store
            )
            return {"status": "OK"}

        ran, _ = run_under_sync_lock(JOB_TALLY_INGESTION, work_that_checks_mid_flight, status_store=self.store)
        self.assertTrue(ran)
        self.assertFalse(outcome["background_started"])

    def test_two_synchronous_runs_cannot_overlap(self):
        """Exactly the 2026-12-13 incident: the same route called twice
        because the first client gave up waiting."""
        outcome: dict[str, bool] = {}

        def first_call():
            second_ran, _ = run_under_sync_lock(
                JOB_TALLY_INGESTION, lambda: {"status": "SHOULD NOT RUN"}, status_store=self.store
            )
            outcome["second_ran"] = second_ran
            return {"status": "OK"}

        ran, _ = run_under_sync_lock(JOB_TALLY_INGESTION, first_call, status_store=self.store)
        self.assertTrue(ran)
        self.assertFalse(outcome["second_ran"], "a re-run must be refused while the first is still working")

    def test_the_work_is_never_called_when_the_lock_is_refused(self):
        calls: list[int] = []
        release = threading.Event()
        running = threading.Event()

        def slow_background():
            running.set()
            release.wait(timeout=10)
            return {"status": "OK"}

        try_start_run(JOB_TALLY_INGESTION, slow_background, status_store=self.store)
        self.assertTrue(running.wait(timeout=5))
        try:
            run_under_sync_lock(JOB_TALLY_INGESTION, lambda: calls.append(1) or {}, status_store=self.store)
            self.assertEqual(calls, [], "a refused run must not touch Tally at all")
        finally:
            release.set()

    def test_a_refused_run_does_not_overwrite_the_running_job_s_status(self):
        release = threading.Event()
        running = threading.Event()

        def slow_background():
            running.set()
            release.wait(timeout=10)
            return {"status": "OK"}

        try_start_run(JOB_TALLY_INGESTION, slow_background, status_store=self.store)
        self.assertTrue(running.wait(timeout=5))
        try:
            run_under_sync_lock(JOB_TALLY_INGESTION, lambda: {"status": "X"}, status_store=self.store)
            self.assertEqual(self.store.get_all()[JOB_TALLY_INGESTION]["status"], STATUS_RUNNING)
        finally:
            release.set()


class RouteResponseTests(unittest.TestCase):
    """The route's reply when the lock is held, without FastAPI/Tally."""

    def test_already_running_names_the_job_actually_holding_the_lock(self):
        from fastapi_service.routers.tally_connect import _already_running_response

        fake = {JOB_STOCK_MASTER_SYNC: {"status": STATUS_RUNNING, "started_at": "2026-12-13T09:00:00+00:00"}}

        class FakeStore:
            def get_all(self):
                return fake

        with patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store", return_value=FakeStore()):
            response = _already_running_response(JOB_TALLY_INGESTION)

        self.assertEqual(response["status"], "already_running")
        self.assertEqual(response["running_job_type"], JOB_STOCK_MASTER_SYNC)
        self.assertEqual(response["started_at"], "2026-12-13T09:00:00+00:00")

    def test_a_tight_race_reports_unknown_rather_than_guessing(self):
        class FakeStore:
            def get_all(self):
                return {JOB_TALLY_INGESTION: {"status": STATUS_SUCCESS}}

        from fastapi_service.routers.tally_connect import _already_running_response

        with patch("agent_core.tally_history.sync_run_status.get_sync_run_status_store", return_value=FakeStore()):
            response = _already_running_response(JOB_TALLY_INGESTION)

        self.assertEqual(response["status"], "already_running")
        self.assertIsNone(response["running_job_type"])
        self.assertIsNone(response["started_at"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
