"""Phase 73A — Data Integrity & Source-of-Truth Hardening.

Regression coverage for the one cwd-relative-path fix made this phase
(alert_acknowledgement_store.py), following the exact established pattern
from tests/test_phase45_real_data_pilot.py / test_phase69_cwd_path_fixes.py.

Confirmed, before being applied, to carry ZERO data-migration risk (see
PHASE73A_DATA_INTEGRITY_REPORT.md): alert_acknowledgements.json does not
exist anywhere on disk at either the repo-root or the fastapi_service-cwd-
resolved location — no alert has ever been acknowledged through this
store yet. The other 8 files found to still use the same bare
`Path("data") / ...` pattern were deliberately NOT fixed this phase —
each has real, currently-in-use data sitting at the cwd-relative-resolved
location a blind anchor-fix would orphan, or is otherwise the real single
copy of an un-reconciled store — see the report's forensic tables and
reconciliation plan, pending approval.

Tests prove the fix resolves to the SAME canonical path regardless of
which of the three cwd values an operator might actually launch a process
from: the repo root (how tests/most scripts run), fastapi_service/ (the
real, documented FastAPI launch convention), and an arbitrary third
directory (proving this isn't accidentally anchored to one specific
known-good cwd).
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestAlertAcknowledgementStorePathIsCwdIndependent(unittest.TestCase):
    def test_default_store_dir_is_absolute(self):
        from agent_core.alerts.alert_acknowledgement_store import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute(), f"DEFAULT_STORE_DIR must be absolute, got {DEFAULT_STORE_DIR!r}")

    def test_default_store_dir_points_at_the_real_repo_root_agent_reports_dir(self):
        from agent_core.alerts.alert_acknowledgement_store import DEFAULT_STORE_DIR

        self.assertEqual(DEFAULT_STORE_DIR, REPO_ROOT / "data" / "agent_reports")

    def _resolved_path_from_cwd(self, cwd: Path) -> Path:
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.alerts.alert_acknowledgement_store import DEFAULT_STORE_DIR; "
            "print(DEFAULT_STORE_DIR)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(cwd),
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return Path(result.stdout.strip())

    def test_resolves_to_the_same_absolute_path_when_launched_from_repo_root(self):
        resolved = self._resolved_path_from_cwd(REPO_ROOT)
        self.assertEqual(resolved, REPO_ROOT / "data" / "agent_reports")

    def test_resolves_to_the_same_absolute_path_when_launched_from_fastapi_service(self):
        """Reproduces the real failure mode: the live FastAPI process
        always launches with cwd=fastapi_service/ (the documented
        convention — see task_launch_fastapi.bat) — this is the exact
        cwd that caused every other agent_reports store to silently
        split in the first place."""
        resolved = self._resolved_path_from_cwd(REPO_ROOT / "fastapi_service")
        self.assertEqual(resolved, REPO_ROOT / "data" / "agent_reports")

    def test_resolves_to_the_same_absolute_path_from_an_arbitrary_third_directory(self):
        """Proves the anchor is genuinely file-location-based, not
        accidentally correct only for the two cwd values this project
        happens to use today."""
        with tempfile.TemporaryDirectory() as tmp:
            resolved = self._resolved_path_from_cwd(Path(tmp))
            self.assertEqual(resolved, REPO_ROOT / "data" / "agent_reports")

    def test_no_duplicate_store_is_created_at_either_old_cwd_relative_location(self):
        """Regression guard: launching from fastapi_service/ must never
        create a SECOND, fastapi-service-local alert_acknowledgements.json
        — the exact split-brain pattern this entire phase exists to stop
        from spreading to a new store."""
        would_be_wrong_path = REPO_ROOT / "fastapi_service" / "data" / "agent_reports" / "alert_acknowledgements.json"
        self.assertFalse(would_be_wrong_path.exists(), f"A duplicate store exists at {would_be_wrong_path} — the cwd-relative bug has resurfaced or a prior run created one.")

    def test_no_alert_acknowledgements_json_exists_anywhere_confirming_zero_migration_risk(self):
        """If this ever fails, STOP — a real alert_acknowledgements.json
        now exists somewhere and this fix's safety assumption must be
        re-verified before trusting it, not merely re-asserted."""
        matches = list(REPO_ROOT.rglob("alert_acknowledgements.json"))
        matches = [m for m in matches if ".venv" not in m.parts and "node_modules" not in m.parts]
        self.assertEqual(matches, [], f"alert_acknowledgements.json now exists at {matches} — re-verify Phase 73A's safety assumption before trusting this fix is still migration-free")


class TestStillUnfixedStoresDocumentedNotAccidentallyFixed(unittest.TestCase):
    """A deliberate, narrow regression guard: confirms the 8 stores this
    phase chose NOT to fix (real data at risk — see the report's
    reconciliation plan) still use the bare, unanchored pattern, so a
    future change can't silently "fix" one of them without going through
    the same forensic review this phase did. This test is expected to
    start FAILING the moment one of these is correctly, deliberately
    fixed with real approval — that is the intended trigger to update
    this test, not a sign of a regression."""

    UNFIXED_MODULES = [
        "agent_core.actions.safe_action_executor",
        "agent_core.action_center.action_store",
        "agent_core.alerts.alert_lifecycle_store",
        "agent_core.approval.approval_store",
        "agent_core.integrations.activity_logging",
        "agent_core.learning.evidence_store",
        "agent_core.learning.observations",
        "agent_core.operations.kill_switch",
    ]

    def test_each_unfixed_store_still_resolves_relative_to_cwd_not_repo_root(self):
        for module_name in self.UNFIXED_MODULES:
            with self.subTest(module=module_name):
                mod = __import__(module_name, fromlist=["x"])
                found_a_default_dir_constant = False
                for cand in ("DEFAULT_STORE_DIR", "DEFAULT_RECORD_DIR", "DEFAULT_LOG_DIR", "DEFAULT_STATE_DIR"):
                    if hasattr(mod, cand):
                        found_a_default_dir_constant = True
                        value = getattr(mod, cand)
                        self.assertFalse(
                            value.is_absolute(),
                            f"{module_name}.{cand} is now absolute ({value!r}) — if this was a deliberate, "
                            "approved fix, update/remove this test; if not, this is an unreviewed change to "
                            "a store this phase's forensic audit found has real split data.",
                        )
                self.assertTrue(found_a_default_dir_constant, f"{module_name} has none of the expected DEFAULT_*_DIR constants — module structure changed, update this test's constant list.")


if __name__ == "__main__":
    unittest.main()
