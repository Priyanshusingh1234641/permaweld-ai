"""Owner request, 2026-11-20 — "I want to start receiving emails MYSELF
only, safely." LIVE_SEND_ALLOWED_RECIPIENTS (comma-separated, in .env)
is a second, independent gate every real-send function checks AFTER
is_live_send_enabled() passes, before touching SMTP/Twilio/Meta Cloud
API/CallMeBot/Green API at all — a recipient not on it is blocked and
recorded to the TEST MODE outbox with reason "blocked: not in
allowlist", exactly like a disabled LIVE_SEND_ENABLED gate. Unset/empty
means nobody is allowed (fails closed).

Every test here that sets LIVE_SEND_ENABLED=true scopes the override to
its own test (monkeypatch/patch.dict), matching the established
convention in tests/test_live_send_safety_net.py — the root conftest.py
forces it false for the whole session otherwise.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.notifications.live_send_gate import (
    filter_allowed_recipients,
    filter_allowed_recipients_for_login_code,
    get_allowed_recipients,
    get_login_code_allowed_recipients,
    is_recipient_allowed,
    is_recipient_allowed_for_login_code,
)
from agent_core.notifications.test_mode_outbox import list_outbox


class TestAllowlistParsing(unittest.TestCase):
    def test_unset_means_nobody_is_allowed(self):
        with patch.dict("os.environ", {}, clear=False):
            import os

            os.environ.pop("LIVE_SEND_ALLOWED_RECIPIENTS", None)
            self.assertEqual(get_allowed_recipients(), set())
            self.assertFalse(is_recipient_allowed("priyanshu@permaweld.com"))
            self.assertFalse(is_recipient_allowed(""))
            self.assertFalse(is_recipient_allowed(None))

    def test_comma_separated_case_insensitive_and_trimmed(self):
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": " Priyanshu@Permaweld.com , +911234567890 "}):
            self.assertTrue(is_recipient_allowed("priyanshu@permaweld.com"))
            self.assertTrue(is_recipient_allowed("PRIYANSHU@PERMAWELD.COM"))
            self.assertTrue(is_recipient_allowed("+911234567890"))
            self.assertFalse(is_recipient_allowed("someone-else@permaweld.com"))

    def test_filter_allowed_recipients_splits_preserving_order_and_casing(self):
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}):
            allowed, blocked = filter_allowed_recipients(["desk1@example.com", "MD@example.com", "desk2@example.com"])
        self.assertEqual(allowed, ["MD@example.com"])
        self.assertEqual(blocked, ["desk1@example.com", "desk2@example.com"])


class TestLoginCodeAllowlistUnion(unittest.TestCase):
    """Owner request, 2026-12-04 — OTP Stage 2 prep. LOGIN_CODE_ALLOWED_
    RECIPIENTS is a SECOND, narrower allowlist that ONLY the dedicated
    login-code send path may consult (the union with the general
    LIVE_SEND_ALLOWED_RECIPIENTS) — every other sender in this app must
    keep using is_recipient_allowed()/filter_allowed_recipients() above,
    which never looks at this second list."""

    def test_unset_login_code_list_contributes_nothing(self):
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com"}, clear=False):
            import os

            os.environ.pop("LOGIN_CODE_ALLOWED_RECIPIENTS", None)
            self.assertEqual(get_login_code_allowed_recipients(), set())
            self.assertTrue(is_recipient_allowed_for_login_code("priyanshu@permaweld.com"))
            self.assertFalse(is_recipient_allowed_for_login_code("lijo@permaweld.com"))

    def test_an_address_only_in_the_login_code_list_passes_the_union_check(self):
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com", "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com"}):
            self.assertTrue(is_recipient_allowed_for_login_code("lijo@permaweld.com"))
            self.assertTrue(is_recipient_allowed_for_login_code("priyanshu@permaweld.com"))  # still covered by the general list too
            self.assertFalse(is_recipient_allowed_for_login_code("manikantan@permaweld.com"))

    def test_the_general_check_never_sees_the_login_code_only_address(self):
        """The whole point: widening LOGIN_CODE_ALLOWED_RECIPIENTS must
        NEVER widen what is_recipient_allowed()/filter_allowed_recipients()
        (every other sender) considers allowed."""
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com", "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com"}):
            self.assertFalse(is_recipient_allowed("lijo@permaweld.com"))
            allowed, blocked = filter_allowed_recipients(["lijo@permaweld.com", "priyanshu@permaweld.com"])
            self.assertEqual(allowed, ["priyanshu@permaweld.com"])
            self.assertEqual(blocked, ["lijo@permaweld.com"])

    def test_filter_allowed_recipients_for_login_code_splits_using_the_union(self):
        with patch.dict("os.environ", {"LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com", "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com,manikantan@permaweld.com"}):
            allowed, blocked = filter_allowed_recipients_for_login_code(["priyanshu@permaweld.com", "lijo@permaweld.com", "jagdish@permaweld.com"])
        self.assertEqual(allowed, ["priyanshu@permaweld.com", "lijo@permaweld.com"])
        self.assertEqual(blocked, ["jagdish@permaweld.com"])


class TestReportSenderLoginCodeAllowlist(unittest.TestCase):
    """send_email_with_pdf's allow_login_code_recipients parameter —
    defaults False (every pre-existing caller, unchanged behavior);
    True is passed ONLY by the dedicated /notifications/send-login-code
    route, never settable via any other request body in this app."""

    def test_default_false_blocks_a_login_code_only_address_exactly_like_before(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com", "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com"}):
            result = report_sender.send_email_with_pdf(to_emails=["lijo@permaweld.com"], subject="Daily Report", body_text="b", pdf_bytes=b"%PDF-1.4")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])

    def test_true_allows_a_login_code_only_address_through(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com", "LOGIN_CODE_ALLOWED_RECIPIENTS": "lijo@permaweld.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_server = MagicMock()
            mock_server.mail.return_value = (250, b"OK")
            mock_server.rcpt.return_value = (250, b"OK")
            mock_server.data.return_value = (250, b"2.0.0 OK test - gsmtp")
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["lijo@permaweld.com"], subject="Your Permaweld AI login code", body_text="b", pdf_bytes=b"",
                allow_login_code_recipients=True,
            )
        if result["success"]:
            self.assertEqual(result["smtp_data_reply_code"], 250)
        else:
            # No Gmail credentials configured locally — still proves the
            # allowlist itself did not block (the real failure point is
            # the credentials check, never "not in allowlist").
            self.assertNotIn("not in allowlist", result["message"])


class TestReportSenderEmailAllowlist(unittest.TestCase):
    def test_recipient_not_in_allowlist_is_blocked_and_outboxed(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            result = report_sender.send_email_with_pdf(to_emails=["random@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])
        records = list_outbox(channel="email", limit=5)
        self.assertTrue(any(r["to"] == ["random@example.com"] and r["reason"] == "blocked: not in allowlist" for r in records))

    def test_partial_allowlist_blocks_only_the_disallowed_recipient(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "allowed@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_server = MagicMock()
            mock_server.mail.return_value = (250, b"OK")
            mock_server.rcpt.return_value = (250, b"OK")
            mock_server.data.return_value = (250, b"2.0.0 OK  1700000000 test123 - gsmtp")
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["allowed@example.com", "blocked@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4",
            )
        records = list_outbox(channel="email", limit=5)
        self.assertTrue(any(r["to"] == ["blocked@example.com"] and r["reason"] == "blocked: not in allowlist" for r in records))
        if result["success"]:
            # GMAIL_USER/GMAIL_APP_PASSWORD happened to be configured locally —
            # confirm the real send call (now the low-level mail/rcpt/data
            # transaction, not a bare sendmail()) only ever named the
            # allowed recipient.
            rcpt_addrs = [c.args[0] for c in mock_server.rcpt.call_args_list]
            self.assertEqual(rcpt_addrs, ["allowed@example.com"])
            self.assertEqual(result["smtp_data_reply_code"], 250)
        else:
            # No Gmail credentials configured locally — still proves the
            # allowlist filter itself did not block the allowed recipient
            # (it reached the credentials check, not the allowlist block).
            self.assertNotIn("not in allowlist", result["message"])

    def test_empty_allowlist_blocks_every_recipient_even_when_live_send_enabled(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true"}):
            import os

            os.environ.pop("LIVE_SEND_ALLOWED_RECIPIENTS", None)
            result = report_sender.send_email_with_pdf(to_emails=["anyone@example.com"], subject="s", body_text="b", pdf_bytes=b"%PDF-1.4")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])


class TestReportSenderWhatsappAllowlist(unittest.TestCase):
    def test_callmebot_blocked_when_not_allowlisted(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            result = report_sender.send_whatsapp("911234567890", "hello", "fakeapikey")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])

    def test_twilio_blocked_when_not_allowlisted(self):
        import report_sender

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            result = report_sender.send_whatsapp_twilio("911234567890", "hello")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])


class TestAlertAgentAllowlist(unittest.TestCase):
    def test_blocked_when_not_allowlisted(self):
        from alerts.alert_agent import AlertAgent

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            agent = AlertAgent()
            sent = agent.send_email("Test subject", "Test body", to_email="random@example.com")
        self.assertFalse(sent)
        self.assertEqual(agent.alerts_sent[-1]["blocked"], "not_in_allowlist")
        records = list_outbox(channel="email", limit=5)
        self.assertTrue(any(r["subject"] == "Test subject" and r["reason"] == "blocked: not in allowlist" for r in records))

    def test_allowed_recipient_passes_the_gate(self):
        from alerts.alert_agent import AlertAgent

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "priyanshu@permaweld.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_server = MagicMock()
            mock_smtp.return_value.__enter__.return_value = mock_server
            agent = AlertAgent()
            agent.send_email("Allowed subject", "body", to_email="priyanshu@permaweld.com")
        last = agent.alerts_sent[-1]
        self.assertNotEqual(last.get("blocked"), "not_in_allowlist")


class TestWhatsappSenderAllowlist(unittest.TestCase):
    def test_send_whatsapp_blocked_when_not_allowlisted(self):
        from utils.whatsapp_sender import send_whatsapp

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            result = send_whatsapp("hello", to_number="911234567890")
        self.assertFalse(result["success"])
        self.assertEqual(result["provider"], "none")
        self.assertIn("not in allowlist", result["message"])

    def test_send_whatsapp_with_pdf_blocked_when_not_allowlisted(self):
        from utils.whatsapp_sender import send_whatsapp_with_pdf

        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}):
            result = send_whatsapp_with_pdf("some/path.pdf", caption="hi", to_number="911234567890")
        self.assertFalse(result["success"])
        self.assertIn("not in allowlist", result["message"])


class TestOutboundTemplatesAllowlist(unittest.TestCase):
    def test_blocked_when_not_allowlisted_never_reaches_real_api(self):
        from agent_core.whatsapp_cloud.outbound_templates import send_approved_template

        fake_kill_switch = MagicMock(is_active=False)
        with patch.dict("os.environ", {"WHATSAPP_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": ""}), \
             patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_kill_switch), \
             patch("requests.post") as mock_post:
            result = send_approved_template("rfq_acknowledgement", "919999999999", {}, approved_by="md_user")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("not in allowlist", result["reason"])
        mock_post.assert_not_called()

    def test_allowed_recipient_passes_the_gate(self):
        from agent_core.whatsapp_cloud.outbound_templates import send_approved_template

        fake_kill_switch = MagicMock(is_active=False)
        with patch.dict("os.environ", {"WHATSAPP_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "919999999999"}), \
             patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_kill_switch):
            result = send_approved_template("rfq_acknowledgement", "919999999999", {}, approved_by="md_user")
        self.assertNotEqual(result.get("status"), "blocked")


class TestOutboxReasonField(unittest.TestCase):
    def test_reason_defaults_to_none_when_not_given(self):
        from agent_core.notifications.test_mode_outbox import send_test_mode

        record = send_test_mode("email", "a@example.com", "s", "b", "some_source")
        self.assertIsNone(record["reason"])

    def test_reason_is_stored_when_given(self):
        from agent_core.notifications.test_mode_outbox import send_test_mode

        record = send_test_mode("email", "a@example.com", "s", "b", "some_source", reason="blocked: not in allowlist")
        self.assertEqual(record["reason"], "blocked: not in allowlist")


if __name__ == "__main__":
    unittest.main()
