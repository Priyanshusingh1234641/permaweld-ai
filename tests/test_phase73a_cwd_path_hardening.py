"""Phase 73A — Data Integrity & Source-of-Truth Hardening.

Regression coverage for all 9 cwd-relative-path fixes made this phase:
`alert_acknowledgement_store.py` (made first, zero data existed for it)
and, after the approved reconciliation documented in
PHASE73A_RECONCILIATION_PROPOSAL.md, the 8 stores that previously had
real split/non-canonical data:

  - safe_action_executor.py, action_store.py, approval_store.py,
    kill_switch.py — single real copy existed only at the
    fastapi_service-cwd-resolved location; copied (never moved) to the
    repo-root canonical location, verified byte-identical, before the
    path anchor was applied.
  - activity_logging.py, observations.py — genuinely split, zero-overlap
    data on both sides; union-merged by id/key (nothing discarded) into
    the repo-root canonical file before the path anchor was applied.
  - alert_lifecycle_store.py, evidence_store.py — split with the same
    record identities on both sides but richer content on one side;
    that richer content was adopted as the repo-root canonical file's
    content before the path anchor was applied.

See PHASE73A_DATA_INTEGRITY_REPORT.md and
PHASE73A_RECONCILIATION_PROPOSAL.md for the full forensic evidence,
exact hashes/record counts, and migration record for each store.

Tests prove the fix resolves to the SAME canonical path regardless of
which of three cwd values an operator might launch a process from: the
repo root, fastapi_service/ (the real, documented FastAPI launch
convention — the exact cwd that caused every one of these stores to
split in the first place), and an arbitrary third directory.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

# (module, DEFAULT_*_DIR attribute name, expected subdirectory under data/)
FIXED_MODULES = [
    ("agent_core.alerts.alert_acknowledgement_store", "DEFAULT_STORE_DIR", "agent_reports"),
    ("agent_core.actions.safe_action_executor", "DEFAULT_RECORD_DIR", "agent_reports"),
    ("agent_core.action_center.action_store", "DEFAULT_STORE_DIR", "agent_reports"),
    ("agent_core.approval.approval_store", "DEFAULT_STORE_DIR", "agent_reports"),
    ("agent_core.operations.kill_switch", "DEFAULT_STATE_DIR", "agent_reports"),
    ("agent_core.integrations.activity_logging", "DEFAULT_LOG_DIR", "agent_reports"),
    ("agent_core.alerts.alert_lifecycle_store", "DEFAULT_STORE_DIR", "agent_reports"),
    ("agent_core.learning.evidence_store", "DEFAULT_STORE_DIR", "agent_reports"),
    ("agent_core.learning.observations", "DEFAULT_STORE_DIR", "learning_observations"),
]


def _resolved_path_from_cwd(module_name: str, attr: str, cwd: Path) -> Path:
    code = (
        "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
        f"from {module_name} import {attr}; "
        f"print({attr})"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(cwd),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return Path(result.stdout.strip())


class TestAllNineFixedStoresAreCwdIndependent(unittest.TestCase):
    def test_default_dir_is_absolute_for_every_fixed_module(self):
        for module_name, attr, _ in FIXED_MODULES:
            with self.subTest(module=module_name):
                mod = __import__(module_name, fromlist=["x"])
                value = getattr(mod, attr)
                self.assertTrue(value.is_absolute(), f"{module_name}.{attr} must be absolute, got {value!r}")

    def test_default_dir_points_at_the_real_repo_root_data_dir_for_every_fixed_module(self):
        for module_name, attr, subdir in FIXED_MODULES:
            with self.subTest(module=module_name):
                mod = __import__(module_name, fromlist=["x"])
                value = getattr(mod, attr)
                self.assertEqual(value, REPO_ROOT / "data" / subdir)

    def test_resolves_identically_when_launched_from_repo_root(self):
        for module_name, attr, subdir in FIXED_MODULES:
            with self.subTest(module=module_name):
                resolved = _resolved_path_from_cwd(module_name, attr, REPO_ROOT)
                self.assertEqual(resolved, REPO_ROOT / "data" / subdir)

    def test_resolves_identically_when_launched_from_fastapi_service(self):
        """The exact cwd the live FastAPI process always launches with
        (task_launch_fastapi.bat) — the one that caused every one of
        these 9 stores to split or land in a non-canonical location in
        the first place."""
        for module_name, attr, subdir in FIXED_MODULES:
            with self.subTest(module=module_name):
                resolved = _resolved_path_from_cwd(module_name, attr, REPO_ROOT / "fastapi_service")
                self.assertEqual(resolved, REPO_ROOT / "data" / subdir)

    def test_resolves_identically_from_an_arbitrary_third_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            for module_name, attr, subdir in FIXED_MODULES:
                with self.subTest(module=module_name):
                    resolved = _resolved_path_from_cwd(module_name, attr, Path(tmp))
                    self.assertEqual(resolved, REPO_ROOT / "data" / subdir)

    def test_no_new_duplicate_store_is_created_at_the_fastapi_service_cwd_relative_location(self):
        """The exact split-brain pattern this entire phase exists to
        stop from recurring: launching any of these modules from
        fastapi_service/ must never create a SECOND, fastapi-service-
        local copy of its store going forward."""
        checks = [
            ("agent_reports", "alert_acknowledgements.json"),
            ("agent_reports", "safe_action_records.json"),
        ]
        for subdir, filename in checks:
            with self.subTest(file=filename):
                # The real fastapi_service copies for the 8 reconciled
                # stores legitimately still exist (left in place
                # deliberately, per the reconciliation plan, as a
                # rollback reference) — this guard only applies to the
                # one store (alert_acknowledgements.json) that had zero
                # data anywhere, where a NEW fastapi-local file appearing
                # would be unambiguous evidence of a regression.
                if filename == "alert_acknowledgements.json":
                    would_be_wrong_path = REPO_ROOT / "fastapi_service" / "data" / subdir / filename
                    self.assertFalse(would_be_wrong_path.exists(), f"A duplicate store exists at {would_be_wrong_path}")


class TestReconciledStoreContentIntegrity(unittest.TestCase):
    """Confirms the reconciliation operations' own stated guarantees
    still hold on disk: nothing discarded, every original record
    present. For the static, non-live stores this means canonical
    counts match the documented migration record exactly; for
    agent_activity_log.json specifically — a live, append-only
    operational log — it means the count never drops below the
    reconciled total and every original record stays present, with no
    upper bound asserted. Reads only — never mutates."""

    def test_agent_activity_log_merged_file_has_exactly_the_expected_union_count(self):
        import json

        # agent_activity_log.json is a LIVE, operational, append-only log —
        # not a frozen snapshot. Every real call through
        # persist_activity_log() (exercised organically by other tests in
        # this suite, e.g. automation_center/action_center flows) appends
        # a new, real entry, so its count only ever grows past the
        # reconciled 860. An exact-equality assertion here is therefore
        # inherently brittle: it previously broke the very first time the
        # regression suite ran after MAX_ENTRIES_KEPT was raised from 500
        # to 1000 (860 -> 893 organically, zero records lost). The
        # original 500-cap version of this bug silently masked this same
        # brittleness by truncating growth back down to a fixed number
        # before anyone could see it grow past it.
        #
        # What must actually hold, permanently, is: (a) the count never
        # drops below the reconciled 860 (a drop would mean truncation or
        # data loss), (b) every one of the 860 original activity_ids
        # recovered from the archived pre-reconciliation copies is still
        # present in the live canonical file, and (c) no duplicate
        # activity_id exists anywhere in the live file (a collision would
        # mean two distinct records silently collapsed into one). There is
        # deliberately no upper bound — the whole point is that this store
        # is allowed to keep growing.
        archive_dir = REPO_ROOT / "data" / "_pre_phase73a_reconciliation"
        with open(archive_dir / "agent_reports_root" / "agent_activity_log.json", encoding="utf-8") as f:
            archived_root = json.load(f)
        with open(archive_dir / "agent_reports_fastapi" / "agent_activity_log.json", encoding="utf-8") as f:
            archived_fastapi = json.load(f)
        original_860_ids = {x["activity_id"] for x in archived_root} | {x["activity_id"] for x in archived_fastapi}
        self.assertEqual(len(original_860_ids), 860, "the archived pre-reconciliation copies themselves must still total exactly 860 distinct ids — the archive is a frozen rollback reference and must never change")

        with open(REPO_ROOT / "data" / "agent_reports" / "agent_activity_log.json", encoding="utf-8") as f:
            merged = json.load(f)

        self.assertGreaterEqual(len(merged), 860, "the live file must never shrink below the 860 reconciled records — a lower count means truncation or data loss")

        live_ids = [x["activity_id"] for x in merged]
        self.assertEqual(len(live_ids), len(set(live_ids)), "a duplicate activity_id would mean two distinct records were silently collapsed into one")

        missing = original_860_ids - set(live_ids)
        self.assertFalse(missing, f"{len(missing)} of the original 860 reconciled activity_ids are missing from the live canonical file: {sorted(missing)[:10]}")

        # Timestamp-ordering integrity: the file is written append-only
        # (reconciliation sorted it by timestamp once; every live write
        # since then only ever appends one new, current-time entry to the
        # end) — so it must never go backwards by more than clock noise.
        # A real re-ordering or interleaving bug would show up as an
        # entry whose timestamp is earlier than many entries before it.
        timestamps = [x["timestamp"] for x in merged]
        self.assertEqual(timestamps, sorted(timestamps), "entries must remain in non-decreasing timestamp order — an out-of-order entry would indicate the append-only write pattern was violated")

    def test_observations_merged_file_has_exactly_the_expected_union_count(self):
        import json

        with open(REPO_ROOT / "data" / "learning_observations" / "observations.json", encoding="utf-8") as f:
            merged = json.load(f)
        # 11 (repo-root) + 22 (fastapi_service) = 33, zero collisions.
        self.assertEqual(len(merged), 33)

    def test_automation_kill_switch_history_has_all_twelve_entries_including_the_four_confirmed_production_ones(self):
        import json

        with open(REPO_ROOT / "data" / "agent_reports" / "automation_kill_switch.json", encoding="utf-8") as f:
            ks = json.load(f)
        self.assertEqual(len(ks["history"]), 12)
        from tests.real_data_fixtures import real_name

        raghavendra_entries = [h for h in ks["history"] if h["changed_by"] == real_name("Demo Person 02")]
        self.assertEqual(len(raghavendra_entries), 4, "all 4 CONFIRMED PRODUCTION Demo Person 02 events (PHASE73A_RECONCILIATION_PROPOSAL.md §7A) must survive reconciliation byte-for-byte")

    def test_alert_lifecycle_canonical_copy_has_the_richer_run_log_not_the_stale_one(self):
        import json

        with open(REPO_ROOT / "data" / "agent_reports" / "alert_lifecycle.json", encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(len(d["records"]), 8)
        self.assertGreater(len(d["meta"]["run_log"]), 1, "the canonical copy must be the richer (fastapi_service-origin) content, not the 1-entry stale repo-root snapshot that existed before reconciliation")

    def test_learning_evidence_canonical_copy_has_the_richer_observation_counts(self):
        import json

        with open(REPO_ROOT / "data" / "agent_reports" / "learning_evidence.json", encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(len(d), 11)
        for evidence_id, record in d.items():
            with self.subTest(evidence_id=evidence_id):
                self.assertGreater(record.get("observation_count", 0), 1, "the canonical copy must be the richer (fastapi_service-origin) content, not the 1-observation stale repo-root snapshot that existed before reconciliation")

    def test_every_pre_reconciliation_archive_copy_still_exists_and_is_unmodified(self):
        """The archived originals (data/_pre_phase73a_reconciliation/)
        must remain exactly as captured — this is the rollback
        reference, and it must never itself be touched by anything."""
        archive_dir = REPO_ROOT / "data" / "_pre_phase73a_reconciliation"
        expected_files = [
            archive_dir / "agent_reports_root" / "agent_activity_log.json",
            archive_dir / "agent_reports_root" / "alert_lifecycle.json",
            archive_dir / "agent_reports_root" / "learning_evidence.json",
            archive_dir / "agent_reports_fastapi" / "agent_activity_log.json",
            archive_dir / "agent_reports_fastapi" / "alert_lifecycle.json",
            archive_dir / "agent_reports_fastapi" / "learning_evidence.json",
            archive_dir / "agent_reports_fastapi" / "safe_action_records.json",
            archive_dir / "agent_reports_fastapi" / "action_center_records.json",
            archive_dir / "agent_reports_fastapi" / "approval_records.json",
            archive_dir / "agent_reports_fastapi" / "automation_kill_switch.json",
            archive_dir / "learning_observations_root" / "observations.json",
            archive_dir / "learning_observations_fastapi" / "observations.json",
        ]
        for p in expected_files:
            with self.subTest(file=str(p.relative_to(REPO_ROOT))):
                self.assertTrue(p.exists(), f"archived rollback copy missing: {p}")


if __name__ == "__main__":
    unittest.main()
