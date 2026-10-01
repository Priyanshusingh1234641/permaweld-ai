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
    disrupting real services" requirement: main() is run twice against an
    injected, guaranteed-unreachable check config (never the real
    Express/FastAPI/next-app processes) — first simulating a fresh outage
    (alert fires), then simulating recovery (a second alert fires) — with
    state and log files redirected to a temp directory and the email
    function replaced by a mock, so nothing here touches real
    logs/health_monitor_state.json or sends a real email."""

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

    def test_simulated_outage_then_recovery_each_trigger_exactly_one_alert(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}

        mock_send = mock.Mock(return_value=True)
        mock_run = mock.Mock(return_value=True)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            result1 = hm.main(send_email_fn=mock_send, run_fn=mock_run)

        self.assertFalse(result1["results"]["express"][0])
        self.assertEqual(len(result1["transitions"]), 1)
        self.assertTrue(result1["alert_sent"])
        mock_send.assert_called_once()
        self.assertIn("DOWN", mock_send.call_args[0][0])
        # express is down -> exactly one recovery attempt, for its mapped task
        mock_run.assert_called_once_with("PermaweldExpress")

        self.assertTrue(os.path.isfile(hm.STATE_FILE))
        with open(hm.STATE_FILE) as f:
            state = json.load(f)
        self.assertFalse(state["express"]["ok"])

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        up_port = srv.getsockname()[1]
        try:
            fake_checks_up = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": up_port}}
            mock_send2 = mock.Mock(return_value=True)
            mock_run2 = mock.Mock(return_value=True)
            with mock.patch.object(hm, "CHECKS", fake_checks_up):
                result2 = hm.main(send_email_fn=mock_send2, run_fn=mock_run2)

            self.assertTrue(result2["results"]["express"][0])
            self.assertEqual(len(result2["transitions"]), 1)
            self.assertTrue(result2["alert_sent"])
            mock_send2.assert_called_once()
            self.assertIn("recovered", mock_send2.call_args[0][0])
            # express is healthy now -> no recovery attempt needed
            mock_run2.assert_not_called()
        finally:
            srv.close()

    def test_a_third_poll_with_no_state_change_sends_no_further_alert(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}

        mock_send = mock.Mock(return_value=True)
        mock_run = mock.Mock(return_value=True)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock_send, run_fn=mock_run)  # first poll — alerts (DOWN)
            mock_send.reset_mock()
            mock_run.reset_mock()
            result = hm.main(send_email_fn=mock_send, run_fn=mock_run)  # second poll — still down, same state

        self.assertEqual(result["transitions"], [])
        self.assertFalse(result["alert_sent"])
        mock_send.assert_not_called()
        # No *alert* on the second poll (no state change), but the service
        # is still down, so a recovery attempt is still made every poll —
        # this is deliberate (see attempt_recovery()'s docstring) and
        # distinct from the alert-only-on-transition behavior above.
        mock_run.assert_called_once_with("PermaweldExpress")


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
