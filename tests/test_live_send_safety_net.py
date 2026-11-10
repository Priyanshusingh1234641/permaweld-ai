"""Real incident, 2026-11-10 — see conftest.py's own docstring and
agent_core/notifications/live_send_gate.py for the full story: pytest's
own test collection sent 6 real emails + 6 real Twilio WhatsApp messages
overnight. This file proves the fix actually works: every real-send
function in this app is gated by LIVE_SEND_ENABLED (default false,
forced false for the whole test session by the root conftest.py), and
the conftest.py safety net itself raises loudly if anything ever tries
to construct a real SMTP connection or reach a real send endpoint
regardless of the gate.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.notifications.live_send_gate import is_live_send_enabled
from agent_core.notifications.test_mode_outbox import list_outbox


class TestLiveSendGateDefault(unittest.TestCase):
    def test_default_is_disabled(self):
        self.assertFalse(is_live_send_enabled())

    def test_only_the_literal_string_true_enables_it(self):
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "TRUE"}):
            self.assertTrue(is_live_send_enabled())
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "1"}):
            self.assertFalse(is_live_send_enabled())  # "1" is not "true" — never ambiguous
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "false"}):
            self.assertFalse(is_live_send_enabled())


class TestAlertAgentSendEmailGated(unittest.TestCase):
    def test_blocked_by_default_writes_to_test_mode_outbox_not_a_real_send(self):
        from alerts.alert_agent import AlertAgent

        agent = AlertAgent()
        sent = agent.send_email("Test subject", "Test body")
        self.assertFalse(sent)
        self.assertEqual(agent.alerts_sent[-1]["blocked"], "live_send_disabled")


class TestRunDailyAlertsSendEmailGated(unittest.TestCase):
    def test_blocked_by_default(self):
        # MASTER TASK v3, Item 8e (2026-11-10) — moved to legacy/
        # (dead/unregistered, no scheduled task ever runs it).
        from legacy import run_daily_alerts

        sent = run_daily_alerts.send_email("Test subject", "<p>body</p>")
        self.assertFalse(sent)


class TestRunEveningSummarySendEmailGated(unittest.TestCase):
    def test_blocked_by_default(self):
        # MASTER TASK v3, Item 8e (2026-11-10) — moved to legacy/
        # (dead/unregistered, no scheduled task ever runs it).
        from legacy import run_evening_summary

        sent = run_evening_summary.send_email("<p>body</p>", {"sale_total": 0, "out_count": 0})
        self.assertFalse(sent)


class TestReportSenderGated(unittest.TestCase):
    def test_send_email_with_pdf_blocked_by_default(self):
        import report_sender

        result = report_sender.send_email_with_pdf(
            to_emails=["someone@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4",
        )
        self.assertFalse(result["success"])
        self.assertIn("blocked", result["message"])

    def test_send_whatsapp_callmebot_blocked_by_default(self):
        import report_sender

        result = report_sender.send_whatsapp("911234567890", "hello", "fakeapikey")
        self.assertFalse(result["success"])
        self.assertIn("blocked", result["message"])

    def test_send_whatsapp_twilio_blocked_by_default(self):
        import report_sender

        result = report_sender.send_whatsapp_twilio("911234567890", "hello")
        self.assertFalse(result["success"])
        self.assertIn("blocked", result["message"])


class TestWhatsappSenderGated(unittest.TestCase):
    def test_send_whatsapp_blocked_by_default(self):
        from utils.whatsapp_sender import send_whatsapp

        result = send_whatsapp("hello", to_number="911234567890")
        self.assertFalse(result["success"])
        self.assertEqual(result["provider"], "none")
        self.assertIn("blocked", result["message"])

    def test_send_whatsapp_with_pdf_blocked_by_default(self):
        from utils.whatsapp_sender import send_whatsapp_with_pdf

        result = send_whatsapp_with_pdf("some/path.pdf", caption="hi", to_number="911234567890")
        self.assertFalse(result["success"])
        self.assertIn("blocked", result["message"])

    def test_upload_pdf_never_uploads_anywhere(self):
        """Real safety fix, 2026-11-10 — public PDF upload (file.io,
        0x0.st, gofile.io) removed entirely, not just gated."""
        from utils.whatsapp_sender import _upload_pdf

        self.assertEqual(_upload_pdf("anything.pdf"), "")


class TestLiveSendNeverWrittenToOutboxAsIfReal(unittest.TestCase):
    def test_blocked_sends_land_in_the_test_mode_outbox_with_mode_test_mode(self):
        """Confirms the blocked-send path genuinely reuses the existing
        TEST MODE outbox convention — a real operator can see what WOULD
        have been sent, without anything having actually been sent."""
        from alerts.alert_agent import AlertAgent

        AlertAgent().send_email("Safety net check", "body text")
        records = list_outbox(channel="email", limit=5)
        self.assertTrue(any(r["subject"] == "Safety net check" and r["mode"] == "TEST_MODE" for r in records))


class TestConftestSafetyNetItself(unittest.TestCase):
    """Proves the belt-and-suspenders guard in conftest.py fires even if
    a real-send function's own gate were somehow bypassed or missing."""

    def test_constructing_smtp_ssl_directly_raises(self):
        import smtplib

        from agent_core.notifications.live_send_gate import LiveSendBlockedInTestsError

        with self.assertRaises(LiveSendBlockedInTestsError):
            smtplib.SMTP_SSL("smtp.gmail.com", 465)

    def test_constructing_smtp_directly_raises(self):
        import smtplib

        from agent_core.notifications.live_send_gate import LiveSendBlockedInTestsError

        with self.assertRaises(LiveSendBlockedInTestsError):
            smtplib.SMTP("smtp.gmail.com", 587)

    def test_urlopen_to_twilio_raises(self):
        import urllib.request

        from agent_core.notifications.live_send_gate import LiveSendBlockedInTestsError

        with self.assertRaises(LiveSendBlockedInTestsError):
            urllib.request.urlopen("https://api.twilio.com/2010-04-01/Accounts/x/Messages.json")

    def test_urlopen_to_an_unrelated_host_is_not_blocked(self):
        """The guard is scoped to known send/upload hosts only — it must
        not become a blanket network block that breaks unrelated tests."""
        import urllib.request

        from agent_core.notifications.live_send_gate import LiveSendBlockedInTestsError

        try:
            urllib.request.urlopen("http://127.0.0.1:1", timeout=0.01)
        except LiveSendBlockedInTestsError:
            self.fail("an unrelated host must never be blocked by this guard")
        except Exception:
            pass  # a real connection error to a closed local port is expected and fine

    def test_a_tests_own_mock_overrides_the_guard_for_its_own_scope(self):
        """A test that explicitly wants to verify SMTP-calling behavior
        must still be able to mock it itself — the global guard must not
        prevent that, only the absence of one."""
        import smtplib
        from unittest.mock import MagicMock

        with patch.object(smtplib, "SMTP_SSL", MagicMock()) as mock_smtp:
            smtplib.SMTP_SSL("smtp.gmail.com", 465)
        mock_smtp.assert_called_once()


if __name__ == "__main__":
    unittest.main()
