"""Phase 47 — Live TallyPrime Integration & Validation.

TallyPrime was confirmed NOT_AVAILABLE for this phase (connection refused
on localhost:9000, verified via three independent methods — the app's own
is_tally_running(), a raw curl, and a raw socket connect_ex). Per this
phase's explicit instructions, no live sync was performed and none of
this file's tests depend on a live Tally connection.

This file covers the one genuine defect found via a proactive
architecture audit before any live attempt (Section 21's fix policy: a
real live-integration defect, found and fixed with evidence, even though
it could not be exercised end-to-end against a real Tally instance this
phase): agent_core/tally_history/store.py's DEFAULT_STORE_DIR was the
exact same bare-relative-path defect class Phase 45/46 already found and
fixed in agent_core/customer_identity/store.py and
agent_core/customer_history/timeline.py.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestTallyHistoryStorePathIsCwdIndependent(unittest.TestCase):
    def test_default_store_dir_is_absolute(self):
        from agent_core.tally_history.store import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute())

    def test_default_store_dir_points_at_the_real_repo_root_data_dir(self):
        from agent_core.tally_history.store import DEFAULT_STORE_DIR

        self.assertEqual(DEFAULT_STORE_DIR, REPO_ROOT / "data" / "tally_history")

    def test_resolves_to_the_same_path_regardless_of_process_cwd(self):
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.tally_history.store import DEFAULT_STORE_DIR; "
            "print(DEFAULT_STORE_DIR)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), str(REPO_ROOT / "data" / "tally_history"))


class TestTallyHistoryBackupCoverage(unittest.TestCase):
    def test_tally_history_directory_is_registered_for_backup(self):
        import backup_system

        self.assertIn("tally_history", backup_system.AGENT_REPORTS_DIRS)
        self.assertEqual(
            backup_system.AGENT_REPORTS_DIRS["tally_history"],
            os.path.join(backup_system.BASE_DIR, "data", "tally_history"),
        )


class TestTallyUnavailableIsHandledSafely(unittest.TestCase):
    """Architecture-level offline verification (no live Tally connection
    made or required) — confirms the existing, pre-Phase-47 safe-failure
    behavior this phase's live tests were gated behind."""

    def test_is_tally_running_returns_false_without_raising(self):
        from utils.tally_connector import get_current_config, is_tally_running

        cfg = get_current_config()
        # No live Tally in this environment — this must return False, not
        # raise, and must complete quickly (the function has its own
        # internal timeout).
        result = is_tally_running(cfg.get("host"), cfg.get("port"))
        self.assertFalse(result)

    def test_tally_intelligence_reports_not_connected_without_a_live_tally(self):
        from agent_core.business_intelligence.service import management_business_intelligence

        result = management_business_intelligence(role="md")
        self.assertEqual(result.get("tally_status"), "TALLY_NOT_CONNECTED")

    def test_core_bi_is_unaffected_by_tally_unavailability(self):
        from agent_core.business_intelligence.service import management_business_intelligence

        result = management_business_intelligence(role="md")
        self.assertEqual(result.get("status"), "OBSERVED")
        self.assertGreater(result.get("total_insights") or 0, 0)


if __name__ == "__main__":
    unittest.main()
