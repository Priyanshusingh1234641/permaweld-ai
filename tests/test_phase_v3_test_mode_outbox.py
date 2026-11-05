"""MASTER TASK v3, Parts 4/6/8 — agent_core/notifications/test_mode_outbox.py.

The hard safety rule this module exists to enforce: no real email/
WhatsApp/SMS is ever sent by anything built in this session's own work.
This test file includes a static-source-scan guard so a future edit that
accidentally wires in a real sender is caught immediately, not just a
behavioral check.
"""
from __future__ import annotations

import inspect
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.notifications.test_mode_outbox as outbox_module
from agent_core.notifications.test_mode_outbox import list_outbox, send_test_mode


class TestSendTestMode(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._dir = Path(self._tmp.name)

    def test_invalid_channel_raises(self):
        with self.assertRaises(ValueError):
            send_test_mode("carrier_pigeon", "md@example.com", "s", "b", "stock_alert", outbox_dir=self._dir)

    def test_record_is_always_mode_test_mode(self):
        record = send_test_mode("email", "md@example.com", "Stock alert", "body", "stock_alert", outbox_dir=self._dir)
        self.assertEqual(record["mode"], "TEST_MODE")

    def test_email_round_trips(self):
        send_test_mode("email", "md@example.com", "Stock alert: OMEGA low", "2 days of cover left", "stock_alert", outbox_dir=self._dir)
        results = list_outbox(channel="email", outbox_dir=self._dir)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["subject"], "Stock alert: OMEGA low")
        self.assertEqual(results[0]["source"], "stock_alert")
        self.assertEqual(results[0]["to"], ["md@example.com"])

    def test_to_can_be_a_list(self):
        send_test_mode("email", ["md@example.com", "desk4@example.com"], "s", "b", "stock_alert", outbox_dir=self._dir)
        results = list_outbox(outbox_dir=self._dir)
        self.assertEqual(results[0]["to"], ["md@example.com", "desk4@example.com"])

    def test_whatsapp_and_email_are_separate_channels(self):
        send_test_mode("email", "md@example.com", "s", "b", "stock_alert", outbox_dir=self._dir)
        send_test_mode("whatsapp", "+911234567890", None, "b", "stock_alert", outbox_dir=self._dir)
        self.assertEqual(len(list_outbox(channel="email", outbox_dir=self._dir)), 1)
        self.assertEqual(len(list_outbox(channel="whatsapp", outbox_dir=self._dir)), 1)
        self.assertEqual(len(list_outbox(outbox_dir=self._dir)), 2)  # all channels

    def test_list_is_most_recent_first_across_channels(self):
        send_test_mode("email", "a", "s1", "b", "src", outbox_dir=self._dir)
        send_test_mode("whatsapp", "b", None, "b", "src", outbox_dir=self._dir)
        results = list_outbox(outbox_dir=self._dir)
        self.assertEqual(results[0]["channel"], "whatsapp")
        self.assertEqual(results[1]["channel"], "email")

    def test_list_respects_limit(self):
        for i in range(5):
            send_test_mode("email", "a", f"s{i}", "b", "src", outbox_dir=self._dir)
        self.assertEqual(len(list_outbox(limit=2, outbox_dir=self._dir)), 2)

    def test_list_on_missing_outbox_returns_empty_never_raises(self):
        self.assertEqual(list_outbox(outbox_dir=self._dir), [])

    def test_attachment_name_is_optional(self):
        record = send_test_mode("email", "a", "s", "b", "daily_business_report", attachment_name="report.pdf", outbox_dir=self._dir)
        self.assertEqual(record["attachment_name"], "report.pdf")


class TestNeverSendsForReal(unittest.TestCase):
    """Static-source-scan guard: this module's own source must never
    reference a real sender, so a future edit that accidentally wires
    one in is caught immediately."""

    def test_module_source_never_calls_a_real_sender(self):
        """Checks for an actual CALL/import pattern, not a docstring
        mention (this module's own docstring explains what it does NOT
        call, by name, for documentation — that is not a wiring risk)."""
        source = inspect.getsource(outbox_module)
        for forbidden in ("smtplib.", "send_email_with_pdf(", "send_whatsapp(", "import smtplib", "SMTP_SSL", "SMTP("):
            self.assertNotIn(forbidden, source, f"test_mode_outbox.py must never call/import {forbidden!r}")

    def test_module_does_not_import_report_sender_or_whatsapp_sender(self):
        import agent_core.notifications.test_mode_outbox as mod

        module_globals = vars(mod)
        self.assertNotIn("report_sender", module_globals)
        self.assertNotIn("send_email_with_pdf", module_globals)
        self.assertNotIn("send_whatsapp", module_globals)


if __name__ == "__main__":
    unittest.main()
