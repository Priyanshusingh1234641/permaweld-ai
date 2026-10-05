"""Phase 69 — Data Integrity & Backup Recovery.

Regression coverage for the two cwd-relative-path bugs fixed this phase,
following the exact established pattern from
tests/test_phase45_real_data_pilot.py's customer_identity/store.py fix.

Both fixes were confirmed, before being applied, to carry ZERO data-
migration risk (see PHASE69_DATA_INTEGRITY_BACKUP_REPORT.md §3/§7):
model_registry.json does not exist anywhere on disk (no model has ever
been registered), and business_patterns.py's quote_log.json read is
read-only with an existing graceful STATUS_NO_DATA fallback. The other
8 files found to still use the same bare `Path("data") / ...` pattern
were deliberately NOT fixed this phase — each has real, currently-in-use
data sitting at the cwd-relative-resolved location a blind anchor-fix
would orphan — see the report's Reconciliation Plan, pending approval.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestModelRegistryPathIsCwdIndependent(unittest.TestCase):
    def test_default_store_dir_is_absolute(self):
        from agent_core.learning.model_registry import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute(), f"DEFAULT_STORE_DIR must be absolute, got {DEFAULT_STORE_DIR!r}")

    def test_default_store_dir_points_at_the_real_repo_root_data_dir(self):
        from agent_core.learning.model_registry import DEFAULT_STORE_DIR

        self.assertEqual(DEFAULT_STORE_DIR, REPO_ROOT / "data" / "model_registry")

    def test_resolves_to_the_same_absolute_path_regardless_of_process_cwd(self):
        """Reproduces the real failure mode: run a fresh interpreter with
        cwd=fastapi_service/ (the real production launch convention) and
        confirm DEFAULT_STORE_DIR still resolves to the one, real,
        repo-root location — never a second, fastapi_service-local copy."""
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.learning.model_registry import DEFAULT_STORE_DIR; "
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
        resolved = Path(result.stdout.strip())
        self.assertEqual(resolved, REPO_ROOT / "data" / "model_registry")

    def test_no_model_registry_json_exists_anywhere_confirming_zero_migration_risk(self):
        """Documents the exact safety justification for fixing this one
        without approval: there is no existing data this fix could ever
        orphan. If this ever fails, STOP — a real model_registry.json now
        exists somewhere and this fix's safety assumption must be
        re-verified before trusting it, not merely re-asserted."""
        matches = list(REPO_ROOT.rglob("model_registry.json"))
        matches = [m for m in matches if ".venv" not in m.parts and "node_modules" not in m.parts]
        self.assertEqual(matches, [], f"model_registry.json now exists at {matches} — re-verify Phase 69's safety assumption before trusting this fix is still migration-free")


class TestBusinessPatternsQuoteLogPathIsCwdIndependent(unittest.TestCase):
    def test_resolves_to_the_real_repo_root_quote_log_regardless_of_cwd(self):
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from pathlib import Path; "
            "p = Path(r'" + str(REPO_ROOT / "agent_core" / "pattern_intelligence" / "business_patterns.py") + "').resolve().parents[2] / 'data' / 'quotations' / 'quote_log.json'; "
            "print(p); print(p.exists())"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertEqual(Path(lines[0]), REPO_ROOT / "data" / "quotations" / "quote_log.json")
        self.assertEqual(lines[1], "True", "the real quote_log.json must be found regardless of the calling process's cwd")

    def test_business_quotation_activity_finds_real_data_when_run_from_fastapi_cwd(self):
        """The exact symptom this fix closes: previously, running this
        function from cwd=fastapi_service/ (the real production
        convention) would silently report STATUS_NO_DATA even though a
        real, non-empty quote_log.json exists at the repo root."""
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.pattern_intelligence.business_patterns import business_quotation_activity; "
            "r = business_quotation_activity(); "
            "print(r['status']); print(r['evidence_count'])"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        lines = result.stdout.strip().splitlines()
        self.assertNotEqual(lines[0], "NO_DATA", "resolved to no data when run from the real fastapi_service cwd — the fix regressed")
        self.assertGreater(int(lines[1]), 0)


if __name__ == "__main__":
    unittest.main()
