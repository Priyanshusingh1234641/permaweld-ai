"""Real bug fix, 2026-11-20 — the owner reported a test email that came
back `{"success": True}` from report_sender.send_email_with_pdf() but
never arrived. Root cause: smtplib.SMTP.sendmail()'s own return value
(the dict of REFUSED recipients — empty only if every recipient was
genuinely accepted) was being discarded, and the message had no Date or
Message-ID header at all (a near-universal spam-filter signal). Neither
of those is fixable by catching an exception — sendmail() only raises
when EVERY recipient is refused, not when some are; a partial refusal,
or a header-missing message a receiving mailbox silently routes to
Spam, both look exactly like "success" to a caller that never inspects
the return value or the SMTP conversation itself.

Every test here mocks smtplib.SMTP_SSL — none ever opens a real SMTP
connection (same convention as tests/test_live_send_safety_net.py).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _mock_smtp_server(data_reply=(250, b"2.0.0 OK  1700000000 test123 - gsmtp"), rcpt_reply=(250, b"OK"), mail_reply=(250, b"OK")):
    server = MagicMock()
    server.mail.return_value = mail_reply
    server.rcpt.return_value = rcpt_reply
    server.data.return_value = data_reply
    return server


class TestSuccessOnlyWhenSmtpActuallyAcceptsTheRecipient(unittest.TestCase):
    def test_success_true_when_rcpt_and_data_are_both_accepted(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertTrue(result["success"])
        self.assertEqual(result["smtp_data_reply_code"], 250)
        self.assertEqual(result["refused_recipients"], {})

    def test_success_false_when_the_recipient_is_refused_by_rcpt(self):
        """The exact bug: a refused RCPT must never be reported as
        success just because sendmail()'s raised-or-not behavior was
        the only thing ever checked."""
        import report_sender
        import smtplib

        mock_server = _mock_smtp_server(rcpt_reply=(550, b"5.1.1 No such user"))
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        # A single, fully-refused recipient raises SMTPRecipientsRefused
        # (the real sendmail()'s own behavior, preserved exactly) —
        # caught by the existing except-clause, never a false success.
        self.assertFalse(result["success"])

    def test_success_false_when_one_of_two_recipients_is_refused(self):
        """A PARTIAL refusal never raises in real smtplib (sendmail()
        only raises when ALL recipients are refused) — this is the
        specific silent-failure shape the old code could never detect
        because it never inspected sendmail()'s own return value."""
        import report_sender

        server = MagicMock()
        server.mail.return_value = (250, b"OK")
        server.rcpt.side_effect = [(250, b"OK"), (550, b"5.1.1 No such user")]
        server.data.return_value = (250, b"2.0.0 OK  1700000000 test123 - gsmtp")
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "good@example.com,bad@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = server
            result = report_sender.send_email_with_pdf(to_emails=["good@example.com", "bad@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertFalse(result["success"])
        self.assertIn("refused", result["message"].lower())
        self.assertEqual(len(result["refused_recipients"]), 1)

    def test_debug_fields_never_expose_a_real_unmasked_address(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "someone@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["someone@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertNotIn("someone@example.com", result["to_masked"][0])
        self.assertTrue(result["to_masked"][0].endswith("@example.com"))
        self.assertNotIn(report_sender.GMAIL_USER, result["from_masked"])


class TestMessageHasDateAndMessageIdHeaders(unittest.TestCase):
    def test_sent_message_includes_date_and_message_id(self):
        """The real missing-header bug — Date/Message-ID are now always
        set, and the data() payload (what actually goes to Gmail's
        SMTP) is inspected directly, not just the returned dict."""
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        sent_payload = mock_server.data.call_args[0][0]
        self.assertIn("Date:", sent_payload)
        self.assertIn("Message-ID:", sent_payload)
        self.assertIn("message_id", result)
        self.assertTrue(result["message_id"].startswith("<"))
        self.assertIn("date_header", result)


class TestFromDisplayName(unittest.TestCase):
    """Owner request, 2026-11-27 — the login-code email (server/src/
    services/notify.ts) needs a distinct "Permaweld Security" From name
    without changing any existing report-sending caller's own "Permaweld
    Reports" name. send_email_with_pdf() takes an optional `from_name`
    param, defaulted to "Permaweld Reports" — the real GMAIL_USER address
    itself is always unchanged, only the display name in front of it."""

    def test_default_from_name_is_unchanged_for_every_existing_caller(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        sent_payload = mock_server.data.call_args[0][0]
        self.assertIn("From: Permaweld Reports <", sent_payload)

    def test_custom_from_name_is_used_when_passed(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4", from_name="Permaweld Security"
            )
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        sent_payload = mock_server.data.call_args[0][0]
        self.assertIn("From: Permaweld Security <", sent_payload)
        self.assertNotIn("From: Permaweld Reports <", sent_payload)


if __name__ == "__main__":
    unittest.main()
