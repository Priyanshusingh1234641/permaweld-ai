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
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            result1 = hm.main(send_email_fn=mock_send)

        self.assertFalse(result1["results"]["express"][0])
        self.assertEqual(len(result1["transitions"]), 1)
        self.assertTrue(result1["alert_sent"])
        mock_send.assert_called_once()
        self.assertIn("DOWN", mock_send.call_args[0][0])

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
            with mock.patch.object(hm, "CHECKS", fake_checks_up):
                result2 = hm.main(send_email_fn=mock_send2)

            self.assertTrue(result2["results"]["express"][0])
            self.assertEqual(len(result2["transitions"]), 1)
            self.assertTrue(result2["alert_sent"])
            mock_send2.assert_called_once()
            self.assertIn("recovered", mock_send2.call_args[0][0])
        finally:
            srv.close()

    def test_a_third_poll_with_no_state_change_sends_no_further_alert(self):
        down_port = _closed_port()
        fake_checks_down = {"express": {"kind": "tcp", "host": "127.0.0.1", "port": down_port}}

        mock_send = mock.Mock(return_value=True)
        with mock.patch.object(hm, "CHECKS", fake_checks_down):
            hm.main(send_email_fn=mock_send)  # first poll — alerts (DOWN)
            mock_send.reset_mock()
            result = hm.main(send_email_fn=mock_send)  # second poll — still down, same state

        self.assertEqual(result["transitions"], [])
        self.assertFalse(result["alert_sent"])
        mock_send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
