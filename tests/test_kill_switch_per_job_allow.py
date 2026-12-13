"""The Kill Switch's per-job allow-list.

Hermetic: the switch's state file lives in a temp directory, the audit log
is stubbed, and nothing here touches the real
data/agent_reports/automation_kill_switch.json or the real audit log.

Owner request, 2026-12-13: let the 7 PM daily business report run while
the kill switch stays ACTIVE for everything else. The danger to guard
against is scope creep — an "allow" that quietly becomes a global bypass.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_core.operations.automation_config import KNOWN_JOB_KEYS
from agent_core.operations.kill_switch import (
    AutomationDisabledError,
    AutomationKillSwitch,
    UnauthorizedKillSwitchChangeError,
    UnknownAutomationJobError,
)

DAILY_REPORT = "dailyReport"
OTHER_JOB = "tallyIngestion"


class KillSwitchAllowTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ks = AutomationKillSwitch(state_dir=self._tmp.name, state_file="kill_switch.json")
        # The audit log is a separate concern with its own tests; stubbed
        # so these never append to the real hash-chained file.
        self.audit: list[dict] = []
        patcher = patch("agent_core.integrations.audit_log.get_audit_log", return_value=self._FakeAuditLog(self.audit))
        patcher.start()
        self.addCleanup(patcher.stop)

    class _FakeAuditLog:
        def __init__(self, sink): self._sink = sink
        def append(self, actor, action, details=None):
            self._sink.append({"actor": actor, "action": action, "details": details or {}})
            return {}


class AllowSemanticsTests(KillSwitchAllowTestCase):
    def test_the_owner_s_case_daily_report_runs_while_everything_else_is_blocked(self):
        self.ks.activate("Priyanshu", "md", reason="test")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md", reason="7 PM report only")

        self.assertTrue(self.ks.is_active, "the switch itself must STAY active")
        self.assertTrue(self.ks.is_job_allowed(DAILY_REPORT))
        for job in KNOWN_JOB_KEYS:
            if job == DAILY_REPORT:
                continue
            with self.subTest(job=job):
                self.assertFalse(self.ks.is_job_allowed(job), f"{job} must stay blocked")

    def test_with_the_switch_off_every_job_is_allowed(self):
        for job in (DAILY_REPORT, OTHER_JOB):
            with self.subTest(job=job):
                self.assertTrue(self.ks.is_job_allowed(job))

    def test_an_allow_does_not_turn_the_switch_off(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertTrue(self.ks.is_active)
        self.assertTrue(self.ks.status()["active"])

    def test_disallow_revokes_it(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.ks.disallow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertFalse(self.ks.is_job_allowed(DAILY_REPORT))

    def test_allow_is_idempotent(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertEqual(self.ks.status()["allowed_jobs"], [DAILY_REPORT])

    def test_disallow_of_a_job_never_allowed_is_harmless(self):
        self.ks.activate("Priyanshu", "md")
        entry = self.ks.disallow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertFalse(entry["previous_value"])
        self.assertEqual(self.ks.status()["allowed_jobs"], [])

    def test_the_allow_survives_a_reload_from_disk(self):
        """A switch exception that silently vanished on restart would be
        exactly the safety regression this module was built to avoid —
        in reverse."""
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        reloaded = AutomationKillSwitch(state_dir=self._tmp.name, state_file="kill_switch.json")
        self.assertTrue(reloaded.is_active)
        self.assertTrue(reloaded.is_job_allowed(DAILY_REPORT))
        self.assertFalse(reloaded.is_job_allowed(OTHER_JOB))


class NotAGlobalBypassTests(KillSwitchAllowTestCase):
    def test_check_automation_allowed_with_no_job_key_is_unchanged(self):
        """Every existing caller (orchestrator, event processing,
        scheduled_test_mode) passes no job_key and must keep being
        blocked, even with an allow in place."""
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        with self.assertRaises(AutomationDisabledError):
            self.ks.check_automation_allowed()

    def test_check_automation_allowed_blocks_a_non_allowed_job_key(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        with self.assertRaises(AutomationDisabledError):
            self.ks.check_automation_allowed(OTHER_JOB)

    def test_check_automation_allowed_permits_the_allowed_job_key(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.ks.check_automation_allowed(DAILY_REPORT)  # must not raise

    def test_an_unknown_job_key_is_rejected_not_silently_stored(self):
        """A typo'd allow would otherwise sit in the state file matching
        nothing, and the job would stay blocked with no clue why."""
        self.ks.activate("Priyanshu", "md")
        for bad in ("daily_report", "DailyReport", "dailyreport", ""):
            with self.subTest(bad=bad), self.assertRaises(UnknownAutomationJobError):
                self.ks.allow_job(bad, "Priyanshu", "md")
        self.assertEqual(self.ks.status()["allowed_jobs"], [])

    def test_a_non_approver_role_cannot_allow_a_job(self):
        self.ks.activate("Priyanshu", "md")
        for role in ("desk1", "desk2", "desk3", "accounts", "viewer"):
            with self.subTest(role=role), self.assertRaises(UnauthorizedKillSwitchChangeError):
                self.ks.allow_job(DAILY_REPORT, "someone", role)
        self.assertEqual(self.ks.status()["allowed_jobs"], [])

    def test_a_non_approver_role_cannot_disallow_either(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        with self.assertRaises(UnauthorizedKillSwitchChangeError):
            self.ks.disallow_job(DAILY_REPORT, "someone", "desk1")
        self.assertTrue(self.ks.is_job_allowed(DAILY_REPORT))


class AuditTrailTests(KillSwitchAllowTestCase):
    def test_the_allow_is_recorded_in_the_switch_s_own_history(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md", reason="owner request")
        entry = self.ks.status()["history"][-1]
        self.assertEqual(entry["action"], "allow_job")
        self.assertEqual(entry["job_key"], DAILY_REPORT)
        self.assertEqual(entry["changed_by"], "Priyanshu")
        self.assertEqual(entry["role"], "md")
        self.assertEqual(entry["reason"], "owner request")
        self.assertIs(entry["new_value"], True)
        self.assertIs(entry["kill_switch_active"], True)
        self.assertIn("timestamp", entry)

    def test_the_allow_is_written_to_the_hash_chained_audit_log(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md", reason="owner request")
        kill_switch_lines = [a for a in self.audit if a["action"] == "kill_switch.job_allowed"]
        self.assertEqual(len(kill_switch_lines), 1)
        self.assertEqual(kill_switch_lines[0]["actor"], "Priyanshu")
        self.assertEqual(kill_switch_lines[0]["details"]["job_key"], DAILY_REPORT)
        self.assertEqual(kill_switch_lines[0]["details"]["reason"], "owner request")

    def test_the_disallow_is_audited_too(self):
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.ks.disallow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertEqual([a["action"] for a in self.audit],
                         ["kill_switch.job_allowed", "kill_switch.job_disallowed"])

    def test_a_failing_audit_log_never_blocks_the_change(self):
        """Same posture as every other audit call in this codebase: the
        real change must not be lost because its audit line failed."""
        self.ks.activate("Priyanshu", "md")
        with patch("agent_core.integrations.audit_log.get_audit_log", side_effect=OSError("disk full")):
            self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        self.assertTrue(self.ks.is_job_allowed(DAILY_REPORT))

    def test_status_exposes_the_allow_list_alongside_active(self):
        """`is_active` alone is now misleading; status() must show both."""
        self.ks.activate("Priyanshu", "md")
        self.ks.allow_job(DAILY_REPORT, "Priyanshu", "md")
        status = self.ks.status()
        self.assertTrue(status["active"])
        self.assertEqual(status["allowed_jobs"], [DAILY_REPORT])


class DailyReportGateTests(unittest.TestCase):
    def test_the_service_gates_on_the_job_key_not_on_is_active(self):
        """Guards the one line that changed in daily_report_service.py:
        reverting it to `is_active` would silently re-block the report."""
        import inspect
        import sys

        repo_root = Path(__file__).resolve().parents[1]
        for path in (repo_root, repo_root / "fastapi_service"):
            if str(path) not in sys.path:
                sys.path.insert(0, str(path))
        from fastapi_service.services import daily_report_service as svc

        self.assertEqual(svc.DAILY_REPORT_JOB_KEY, DAILY_REPORT)
        source = inspect.getsource(svc.send_daily_report)
        self.assertIn("is_job_allowed(DAILY_REPORT_JOB_KEY)", source)
        self.assertNotIn("get_kill_switch().is_active", source)

    def test_the_job_key_is_a_real_known_job(self):
        self.assertIn(DAILY_REPORT, KNOWN_JOB_KEYS)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
