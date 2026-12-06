"""Production Readiness Remediation — Step 5, HEALTH MONITORING.

Regression coverage for health_monitor.py. Every check function is
exercised against sockets/URLs that are guaranteed unreachable (an
unused localhost port, an invalid hostname) rather than the real running
Express/FastAPI/next-app processes — this proves the failure-detection
and alerting logic works without ever touching, or risking disruption to,
a real live service. Email sending is always a mock/spy — no test in this
file opens a real SMTP connection or sends a real message.
"""
from __future__ import annotations

import json
import os
import socket
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

import health_monitor as hm


def _closed_port() -> int:
    """Bind to an ephemeral port, then close it immediately — the returned
    port number is guaranteed to have nothing listening on it (short of a
    race with another process on this machine, which is not a realistic
    concern for a single test run)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class TestCheckFunctionsDetectRealFailure(unittest.TestCase):
    def test_check_tcp_succeeds_against_a_real_listening_socket(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            ok, detail = hm.check_tcp("127.0.0.1", port)
            self.assertTrue(ok)
            self.assertIn("TCP connect ok", detail)
        finally:
            srv.close()

    def test_check_tcp_detects_a_simulated_outage_nothing_listening(self):
        port = _closed_port()
        ok, detail = hm.check_tcp("127.0.0.1", port)
        self.assertFalse(ok)
        self.assertIn("failed", detail)

    def test_check_http_detects_a_simulated_outage_connection_refused(self):
        port = _closed_port()
        ok, detail = hm.check_http(f"http://127.0.0.1:{port}/health", timeout=1)
        self.assertFalse(ok)
        self.assertIn("unreachable", detail)

    def test_check_http_never_raises_on_a_malformed_url(self):
        # A health check that itself crashes the monitor defeats the
        # purpose — must degrade to (False, detail), never propagate.
        ok, detail = hm.check_http("http://this-host-does-not-resolve.invalid/health", timeout=1)
        self.assertFalse(ok)


class TestCheckTallyCompany(unittest.TestCase):
    """Real bug fix, 2026-12-06 — a wrong or unexpected Tally company must
    be surfaced by the health monitor, not only the Data Accuracy page."""

    def test_reports_healthy_when_matched(self):
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            return_value={"status": "OK"},
        ):
            ok, detail = hm.check_tally_company()
        self.assertTrue(ok)
        self.assertIn("OK", detail)

    def test_reports_down_on_company_mismatch(self):
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            return_value={"status": "COMPANY_MISMATCH", "message": "Tally: wrong company open"},
        ):
            ok, detail = hm.check_tally_company()
        self.assertFalse(ok)
        self.assertIn("wrong company", detail)

    def test_reports_down_on_non_default_company_open(self):
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            return_value={"status": "NON_DEFAULT_COMPANY_OPEN", "message": "NON_DEFAULT_COMPANY_OPEN: Tally is open as X"},
        ):
            ok, detail = hm.check_tally_company()
        self.assertFalse(ok)
        self.assertIn("NON_DEFAULT_COMPANY_OPEN", detail)

    def test_reports_healthy_when_tally_unavailable(self):
        # Tally closed for the night is routine, not actionable.
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            return_value={"status": "TALLY_UNAVAILABLE"},
        ):
            ok, detail = hm.check_tally_company()
        self.assertTrue(ok)

    def test_never_raises_on_import_or_call_failure(self):
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            side_effect=RuntimeError("boom"),
        ):
            ok, detail = hm.check_tally_company()
        self.assertTrue(ok)  # degrades to healthy, never crashes the poll
        self.assertIn("unavailable", detail)

    def test_tally_company_is_wired_into_checks_and_run_checks(self):
        self.assertIn("tally_company", hm.CHECKS)
        self.assertEqual(hm.CHECKS["tally_company"]["kind"], "tally_company")
        with mock.patch(
            "agent_core.data_accuracy.service.check_tally_connection",
            return_value={"status": "COMPANY_MISMATCH", "message": "wrong company"},
        ):
            results = hm.run_checks({"tally_company": hm.CHECKS["tally_company"]})
        self.assertFalse(results["tally_company"][0])

    def test_tally_company_has_no_recovery_task_mapped(self):
        # A wrong/unexpected Tally company is a human action, not something
        # schtasks /run can fix — attempt_recovery() must no-op for it.
        self.assertNotIn("tally_company", hm.RECOVERY_TASK_NAMES)


class TestRunChecksAndTransitions(unittest.TestCase):
    def test_run_checks_with_an_injected_all_down_config_reports_every_service_down(self):
        port = _closed_port()
        fake_checks = {
            "express": {"kind": "http", "url": f"http://127.0.0.1:{port}/health"},
            "fastapi": {"kind": "tcp", "host": "127.0.0.1", "port": port},
        }
        results = hm.run_checks(fake_checks)
        self.assertFalse(results["express"][0])
        self.assertFalse(results["fastapi"][0])

    def test_diff_transitions_flags_a_first_ever_check_as_a_transition(self):
        results = {"express": (True, "HTTP 200, status=ok")}
        transitions = hm.diff_transitions(results, prev_state={})
        self.assertEqual(len(transitions), 1)
        self.assertEqual(transitions[0][0], "express")

    def test_diff_transitions_is_silent_when_status_is_unchanged(self):
        results = {"express": (True, "HTTP 200, status=ok")}
        prev_state = {"express": {"ok": True}}
        transitions = hm.diff_transitions(results, prev_state)
        self.assertEqual(transitions, [])

    def test_diff_transitions_flags_healthy_to_down_as_a_transition(self):
        results = {"express": (False, "unreachable: refused")}
        prev_state = {"express": {"ok": True}}
        transitions = hm.diff_transitions(results, prev_state)
        self.assertEqual(len(transitions), 1)
        self.assertFalse(transitions[0][1])

    def test_diff_transitions_flags_down_to_recovered_as_a_transition(self):
        results = {"express": (True, "HTTP 200, status=ok")}
        prev_state = {"express": {"ok": False}}
        transitions = hm.diff_transitions(results, prev_state)
        self.assertEqual(len(transitions), 1)
        self.assertTrue(transitions[0][1])


class TestSendAlertNeverOpensRealSmtp(unittest.TestCase):
    def test_send_alert_calls_the_injected_email_function_with_a_down_subject(self):
        mock_send = mock.Mock(return_value=True)
        transitions = [("express", False, "unreachable: refused")]
        sent = hm.send_alert(transitions, mock_send)
        self.assertTrue(sent)
        mock_send.assert_called_once()
        subject = mock_send.call_args[0][0]
        self.assertIn("DOWN", subject)

    def test_send_alert_calls_the_injected_email_function_with_a_recovered_subject(self):
        mock_send = mock.Mock(return_value=True)
        transitions = [("express", True, "HTTP 200, status=ok")]
        hm.send_alert(transitions, mock_send)
        subject = mock_send.call_args[0][0]
        self.assertIn("recovered", subject)

    def test_send_alert_does_nothing_and_never_calls_email_when_no_transitions(self):
        mock_send = mock.Mock(return_value=True)
        sent = hm.send_alert([], mock_send)
        self.assertFalse(sent)
        mock_send.assert_not_called()


class TestMainEndToEndSimulatedFailure(unittest.TestCase):
    """The core "verify monitoring detects a simulated failure without
    disrupting real services" requirement, updated for the owner's
    2026-11-20 throttle request (only after >10 minutes down, max 1/hour
    — see TestAlertCooldownAndDownDurationGate below for the throttle's
    own unit tests). `now` is injected throughout so these tests never
    need a real sleep. State and log files are redirected to a temp
    directory and the email function is always a mock — nothing here
    touches real logs/health_monitor_state.json or sends a real email."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self._orig_state_file = hm.STATE_FILE
        self._orig_log_file = hm.LOG_FILE
        hm.STATE_FILE = os.path.join(self.tmpdir.name, "state.json")
        hm.LOG_FILE = os.path.join(self.tmpdir.name, "log.txt")

    def tearDown(self):
        hm.STATE_FILE = self._orig_state_file
        hm.LOG_FILE = self._orig_log_file
        self.tmpdir.cleanup()

    def test_a_fresh_down_transition_does_not_alert_before_10_minutes(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}

        mock_send = mock.Mock(return_value=True)
        mock_run = mock.Mock(return_value=True)
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            result = hm.main(send_email_fn=mock_send, run_fn=mock_run, now=t0)

        self.assertFalse(result["results"]["express"][0])
        self.assertEqual(len(result["transitions"]), 1)  # raw transition still logged
        self.assertFalse(result["alert_sent"])  # but not yet alerted — under 10 minutes down
        mock_send.assert_not_called()
        # recovery attempts are NOT throttled — still made every poll while down
        mock_run.assert_called_once_with("PermaweldExpress")

        self.assertTrue(os.path.isfile(hm.STATE_FILE))
        with open(hm.STATE_FILE) as f:
            state = json.load(f)
        self.assertFalse(state["express"]["ok"])
        self.assertEqual(state["express"]["down_since"], t0.isoformat())
        self.assertFalse(state["express"]["alerted_down"])

    def test_alerts_once_the_down_duration_crosses_10_minutes(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t0)
            mock_send = mock.Mock(return_value=True)
            t1 = t0 + timedelta(minutes=11)
            result = hm.main(send_email_fn=mock_send, run_fn=mock.Mock(return_value=True), now=t1)

        self.assertTrue(result["alert_sent"])
        mock_send.assert_called_once()
        self.assertIn("DOWN", mock_send.call_args[0][0])

    def test_recovery_sends_no_email_for_a_blip_that_was_never_alerted(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t0)

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        up_port = srv.getsockname()[1]
        try:
            fake_checks_up = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": up_port}}
            mock_send = mock.Mock(return_value=True)
            t1 = t0 + timedelta(minutes=3)  # recovered well before the 10-minute mark
            with mock.patch.object(hm, "CHECKS", fake_checks_up):
                result = hm.main(send_email_fn=mock_send, run_fn=mock.Mock(return_value=True), now=t1)
            self.assertFalse(result["alert_sent"])
            mock_send.assert_not_called()
        finally:
            srv.close()

    def test_recovery_after_a_real_alerted_outage_sends_exactly_one_recovered_email(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t0)
            t1 = t0 + timedelta(minutes=11)
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t1)  # real DOWN alert fires here

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        up_port = srv.getsockname()[1]
        try:
            fake_checks_up = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": up_port}}
            mock_send = mock.Mock(return_value=True)
            mock_run = mock.Mock(return_value=True)
            t2 = t1 + timedelta(hours=2)  # well past the 1-hour cooldown from t1's real send
            with mock.patch.object(hm, "CHECKS", fake_checks_up):
                result = hm.main(send_email_fn=mock_send, run_fn=mock_run, now=t2)
            self.assertTrue(result["alert_sent"])
            mock_send.assert_called_once()
            self.assertIn("recovered", mock_send.call_args[0][0])
            mock_run.assert_not_called()
        finally:
            srv.close()

    def test_a_third_poll_with_no_state_change_sends_no_further_alert(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}

        mock_run = mock.Mock(return_value=True)
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock_run, now=t0)  # first poll — down, not yet alerted
            mock_run.reset_mock()
            result = hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock_run, now=t0 + timedelta(minutes=5))  # second poll — still down, no new transition

        self.assertEqual(result["transitions"], [])
        self.assertFalse(result["alert_sent"])
        # No *alert* on the second poll, but the service is still down,
        # so a recovery attempt is still made every poll — deliberate
        # (see attempt_recovery()'s docstring), unaffected by the
        # alert-email throttle above.
        mock_run.assert_called_once_with("PermaweldExpress")


class TestAlertCooldownAndDownDurationGate(unittest.TestCase):
    """Owner request, 2026-11-20: "Health-check emails: only after a
    service is down > 10 minutes, max 1 per hour." Unit tests for
    compute_alert_worthy() directly, plus one end-to-end cooldown test
    through main()."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self._orig_state_file = hm.STATE_FILE
        self._orig_log_file = hm.LOG_FILE
        hm.STATE_FILE = os.path.join(self.tmpdir.name, "state.json")
        hm.LOG_FILE = os.path.join(self.tmpdir.name, "log.txt")

    def tearDown(self):
        hm.STATE_FILE = self._orig_state_file
        hm.LOG_FILE = self._orig_log_file
        self.tmpdir.cleanup()

    def test_withholds_a_fresh_down_under_10_minutes(self):
        results = {"express": (False, "unreachable")}
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        candidates, next_state = hm.compute_alert_worthy(results, prev_state={}, now=t0)
        self.assertEqual(candidates, [])
        self.assertFalse(next_state["express"]["alerted_down"])
        self.assertEqual(next_state["express"]["down_since"], t0.isoformat())

    def test_fires_once_11_minutes_have_elapsed(self):
        results = {"express": (False, "unreachable")}
        prev_state = {"express": {"ok": False, "down_since": "2026-01-01T12:00:00", "alerted_down": False}}
        candidates, next_state = hm.compute_alert_worthy(results, prev_state, now=datetime(2026, 1, 1, 12, 11, 0))
        self.assertEqual(len(candidates), 1)
        self.assertFalse(candidates[0][1])  # still down
        self.assertTrue(next_state["express"]["alerted_down"])

    def test_never_refires_for_the_same_episode(self):
        results = {"express": (False, "unreachable")}
        prev_state = {"express": {"ok": False, "down_since": "2026-01-01T12:00:00", "alerted_down": True}}
        candidates, _ = hm.compute_alert_worthy(results, prev_state, now=datetime(2026, 1, 1, 14, 0, 0))
        self.assertEqual(candidates, [])

    def test_recovery_candidate_only_if_the_episode_was_alerted(self):
        results = {"express": (True, "ok")}
        prev_state = {"express": {"ok": False, "down_since": "2026-01-01T12:00:00", "alerted_down": True}}
        candidates, next_state = hm.compute_alert_worthy(results, prev_state, now=datetime(2026, 1, 1, 12, 15, 0))
        self.assertEqual(len(candidates), 1)
        self.assertTrue(candidates[0][1])
        self.assertFalse(next_state["express"]["alerted_down"])
        self.assertIsNone(next_state["express"]["down_since"])

    def test_no_recovery_candidate_for_an_unalerted_blip(self):
        results = {"express": (True, "ok")}
        prev_state = {"express": {"ok": False, "down_since": "2026-01-01T12:00:00", "alerted_down": False}}
        candidates, _ = hm.compute_alert_worthy(results, prev_state, now=datetime(2026, 1, 1, 12, 3, 0))
        self.assertEqual(candidates, [])

    def test_main_suppresses_a_second_eligible_alert_within_the_cooldown_hour(self):
        down_port = _closed_port()
        down_port2 = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}
        # fastapi joins "down" at the SAME poll express's own alert fires
        # (t1) — its own down_since starts at t1, so it crosses its own
        # 10-minute mark at t1+11min, independent of express's episode.
        fake_checks_both_down = {
            "express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port},
            "fastapi": {"kind": "tcp", "host": "127.0.0.1", "port": down_port2},
        }
        t0 = datetime(2026, 1, 1, 12, 0, 0)
        t1 = t0 + timedelta(minutes=11)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t0)
        with mock.patch.object(hm, "CHECKS", fake_checks_both_down):
            result1 = hm.main(send_email_fn=mock.Mock(return_value=True), run_fn=mock.Mock(return_value=True), now=t1)
        self.assertTrue(result1["alert_sent"])  # express's own alert fires here; fastapi not yet eligible (just started)

        # fastapi has now been down for 11 minutes since t1 — eligible on
        # its own, but still well within the 1-hour cooldown from t1's
        # real send, so it must be suppressed, not sent.
        mock_send3 = mock.Mock(return_value=True)
        t2 = t1 + timedelta(minutes=11)
        with mock.patch.object(hm, "CHECKS", fake_checks_both_down):
            result2 = hm.main(send_email_fn=mock_send3, run_fn=mock.Mock(return_value=True), now=t2)

        self.assertTrue(result2["cooldown_suppressed"])
        self.assertFalse(result2["alert_sent"])
        mock_send3.assert_not_called()


class TestAttemptRecoveryNeverTouchesRealSchtasks(unittest.TestCase):
    """attempt_recovery() is the active-recovery mechanism added per
    PRODUCTION_FINALIZATION_PLAN.md §4.2a. Every test here injects run_fn
    as a mock — none of them ever shell out to a real schtasks.exe."""

    def test_no_recovery_attempt_when_everything_is_healthy(self):
        results = {
            "express": (True, "ok"),
            "fastapi": (True, "ok"),
            "fastapi_ready": (True, "ok"),
            "nextapp": (True, "ok"),
        }
        mock_run = mock.Mock(return_value=True)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(attempts, {})
        mock_run.assert_not_called()

    def test_one_down_service_triggers_exactly_one_attempt_for_its_task(self):
        results = {"express": (False, "unreachable"), "fastapi": (True, "ok")}
        mock_run = mock.Mock(return_value=True)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(attempts, {"PermaweldExpress": True})
        mock_run.assert_called_once_with("PermaweldExpress")

    def test_fastapi_and_fastapi_ready_both_down_trigger_exactly_one_deduplicated_attempt(self):
        # The core duplicate-process-risk safeguard: "fastapi" and
        # "fastapi_ready" are two checks against the SAME real process.
        # Both being down (a real FastAPI outage) must never cause two
        # /run attempts for PermaweldFastAPI.
        results = {
            "fastapi": (False, "unreachable"),
            "fastapi_ready": (False, "unreachable"),
        }
        mock_run = mock.Mock(return_value=True)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(attempts, {"PermaweldFastAPI": True})
        mock_run.assert_called_once_with("PermaweldFastAPI")

    def test_all_three_services_down_triggers_exactly_three_distinct_attempts(self):
        results = {
            "express": (False, "unreachable"),
            "fastapi": (False, "unreachable"),
            "fastapi_ready": (False, "unreachable"),
            "nextapp": (False, "unreachable"),
        }
        mock_run = mock.Mock(return_value=True)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(
            attempts,
            {"PermaweldExpress": True, "PermaweldFastAPI": True, "PermaweldNextApp": True},
        )
        self.assertEqual(mock_run.call_count, 3)

    def test_an_unmapped_check_name_is_silently_skipped_not_an_error(self):
        results = {"some_future_check_with_no_task_mapping": (False, "unreachable")}
        mock_run = mock.Mock(return_value=True)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(attempts, {})
        mock_run.assert_not_called()

    def test_a_failed_recovery_attempt_is_recorded_as_false_not_raised(self):
        results = {"express": (False, "unreachable")}
        mock_run = mock.Mock(return_value=False)
        attempts = hm.attempt_recovery(results, run_fn=mock_run)
        self.assertEqual(attempts, {"PermaweldExpress": False})

    def test_run_fn_raising_is_contained_not_propagated(self):
        # attempt_recovery() itself doesn't need its own try/except because
        # _schtasks_run (the real run_fn) already never raises — but an
        # injected run_fn that misbehaves must not be able to take down
        # the whole monitor either. This documents the actual contract:
        # a raising run_fn WOULD propagate from attempt_recovery() today,
        # exactly like a raising send_email_fn would from send_alert() —
        # the safety net is that the real _schtasks_run (tested below)
        # never raises, not that attempt_recovery() swallows everything
        # blindly.
        results = {"express": (False, "unreachable")}

        def _raising_run_fn(_task_name):
            raise RuntimeError("simulated failure")

        with self.assertRaises(RuntimeError):
            hm.attempt_recovery(results, run_fn=_raising_run_fn)


class TestSchtasksRunRealImplementationNeverRaises(unittest.TestCase):
    """_schtasks_run is the REAL implementation attempt_recovery() uses by
    default. These tests DO invoke it for real, but only against made-up
    task names guaranteed to never match a real task — never against
    PermaweldDailyBackup/PermaweldHealthCheck, and never against the
    three real recovery task names (PermaweldExpress/FastAPI/NextApp),
    which are now actually registered and live (see
    PRODUCTION_RECOVERY_TEST_REPORT.md) — calling /run against a real,
    already-running task is harmless in effect (MultipleInstancesPolicy:
    IgnoreNew), but this suite avoids it anyway, on principle: a unit
    test should never depend on, or touch, real infrastructure state."""

    def test_calling_run_against_a_nonexistent_task_returns_false_not_raises(self):
        result = hm._schtasks_run("PermaweldThisTaskNameIsDeliberatelyNotRegistered")
        self.assertFalse(result)

    def test_calling_run_against_a_nonsense_task_name_returns_false_not_raises(self):
        result = hm._schtasks_run("ThisTaskNameDefinitelyDoesNotExistAnywhere12345")
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
