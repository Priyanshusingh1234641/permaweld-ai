"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 3: read-only
email auto-fetch (agent_core/stock_manager_reports/email_ingest.py).

NO real mailbox is ever touched by these tests — imaplib.IMAP4_SSL is
fully mocked throughout. Every test also confirms the module's own
hard safety invariants: disabled by default, no destructive IMAP verbs
anywhere in its source, never sends anything.
"""
from __future__ import annotations

import sys
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.stock_manager_reports.email_ingest as email_ingest


def _build_email_bytes(subject: str, sender: str, attachment_name: str | None = None, attachment_bytes: bytes = b"fake xlsx") -> bytes:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = "someone@permaweld.com"
    msg.set_content("See attached.")
    if attachment_name:
        msg.add_attachment(attachment_bytes, maintype="application", subtype="octet-stream", filename=attachment_name)
    return msg.as_bytes()


def _source_without_module_docstring() -> str:
    """The module's own module-level docstring explains these exact
    invariants in prose (mentioning "smtplib", ".store()", etc. as
    words, never as code) — strip it before scanning for REAL usage,
    so this guard checks the executable source, not its own writeup."""
    import ast

    source = Path(email_ingest.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    doc = ast.get_docstring(tree)
    return source.replace(doc, "", 1) if doc else source


class ModuleSourceSafetyInvariantTests(unittest.TestCase):
    """Standing regression guards — never relies on review alone."""

    def test_no_destructive_imap_verbs_anywhere_in_this_module(self):
        source = _source_without_module_docstring()
        for forbidden in (".store(", ".copy(", ".move(", ".expunge(", ".delete(", "readonly=False"):
            self.assertNotIn(forbidden, source, f"found forbidden call/flag {forbidden!r} in email_ingest.py")

    def test_never_imports_a_send_mechanism(self):
        source = _source_without_module_docstring()
        self.assertNotIn("smtplib", source)

    def test_select_is_called_readonly(self):
        source = _source_without_module_docstring()
        self.assertIn("readonly=True", source)


class FetchNewReportsDisabledByDefaultTests(unittest.TestCase):
    def test_disabled_makes_no_connection_at_all(self):
        with patch.object(email_ingest, "EMAIL_INGEST_ENABLED", False), \
             patch("imaplib.IMAP4_SSL") as mock_imap:
            result = email_ingest.fetch_new_reports()
        self.assertEqual(result["status"], "disabled")
        mock_imap.assert_not_called()

    def test_missing_credentials_is_an_error_not_a_crash(self):
        with patch.object(email_ingest, "EMAIL_INGEST_ENABLED", True), \
             patch.object(email_ingest, "EMAIL_INGEST_USER", ""), \
             patch.object(email_ingest, "EMAIL_INGEST_APP_PASSWORD", ""), \
             patch("imaplib.IMAP4_SSL") as mock_imap:
            result = email_ingest.fetch_new_reports()
        self.assertEqual(result["status"], "error")
        mock_imap.assert_not_called()

    def test_connection_failure_is_an_error_not_a_crash(self):
        with patch.object(email_ingest, "EMAIL_INGEST_ENABLED", True), \
             patch.object(email_ingest, "EMAIL_INGEST_USER", "u"), \
             patch.object(email_ingest, "EMAIL_INGEST_APP_PASSWORD", "p"), \
             patch("imaplib.IMAP4_SSL", side_effect=OSError("no route to host")):
            result = email_ingest.fetch_new_reports()
        self.assertEqual(result["status"], "error")
        self.assertIn("no route to host", result["reason"])


def _mock_connection(messages: list[bytes]):
    """A MagicMock standing in for imaplib.IMAP4_SSL's connection,
    returning real IMAP-shaped responses for search/fetch."""
    conn = MagicMock()
    ids = [str(i + 1).encode() for i in range(len(messages))]
    conn.search.return_value = ("OK", [b" ".join(ids)])

    def _fetch(msg_id, _spec):
        idx = int(msg_id) - 1
        return ("OK", [(b"1 (RFC822 {n})", messages[idx])])

    conn.fetch.side_effect = _fetch
    return conn


class FetchNewReportsEnabledTests(unittest.TestCase):
    def setUp(self):
        self._patchers = [
            patch.object(email_ingest, "EMAIL_INGEST_ENABLED", True),
            patch.object(email_ingest, "EMAIL_INGEST_USER", "inbox@permaweld.com"),
            patch.object(email_ingest, "EMAIL_INGEST_APP_PASSWORD", "fake-app-password"),
            patch.object(email_ingest, "EMAIL_INGEST_ALLOWED_SENDER", "manju@permaweld.com"),
        ]
        for p in self._patchers:
            p.start()
            self.addCleanup(p.stop)

    def test_dry_run_never_calls_ingest_report(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report") as mock_ingest:
            result = email_ingest.fetch_new_reports(dry_run=True)

        self.assertEqual(result["status"], "OK")
        self.assertTrue(result["dry_run"])
        self.assertEqual(len(result["dry_run_preview"]), 1)
        self.assertEqual(result["dry_run_preview"][0]["attachment"], "report.xlsx")
        self.assertEqual(result["ingested"], [])
        mock_ingest.assert_not_called()

    def test_live_run_calls_ingest_report_for_a_matching_subject_and_xlsx_attachment(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report", return_value={"status": "OK", "report_date": "2026-11-09"}) as mock_ingest:
            result = email_ingest.fetch_new_reports(dry_run=False)

        self.assertEqual(result["status"], "OK")
        self.assertFalse(result["dry_run"])
        self.assertEqual(len(result["ingested"]), 1)
        self.assertEqual(result["ingested"][0]["status"], "OK")
        self.assertEqual(result["ingested"][0]["report_date"], "2026-11-09")
        mock_ingest.assert_called_once()
        call_kwargs = mock_ingest.call_args.kwargs
        self.assertEqual(call_kwargs["source_file_name"], "report.xlsx")
        self.assertEqual(call_kwargs["uploaded_by"], "email_ingest")

    def test_a_rejected_format_is_reported_not_raised(self):
        from agent_core.stock_manager_reports.validation import StockManagerFormatError

        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "bad.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report", side_effect=StockManagerFormatError("missing Stock sheet")):
            result = email_ingest.fetch_new_reports(dry_run=False)

        self.assertEqual(result["ingested"][0]["status"], "rejected")
        self.assertIn("missing Stock sheet", result["ingested"][0]["reason"])

    def test_non_matching_subject_is_skipped_not_ingested(self):
        msg_bytes = _build_email_bytes("Happy Diwali from the team!", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report") as mock_ingest:
            result = email_ingest.fetch_new_reports(dry_run=False)

        self.assertEqual(result["skipped_subject_mismatch"], 1)
        self.assertEqual(result["ingested"], [])
        mock_ingest.assert_not_called()

    def test_email_with_no_xlsx_attachment_is_not_ingested(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", attachment_name=None)
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report") as mock_ingest:
            result = email_ingest.fetch_new_reports(dry_run=False)

        self.assertEqual(result["ingested"], [])
        mock_ingest.assert_not_called()

    def test_non_xlsx_attachment_is_ignored(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.pdf")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn), \
             patch("agent_core.stock_manager_reports.ingestion.ingest_report") as mock_ingest:
            result = email_ingest.fetch_new_reports(dry_run=False)

        self.assertEqual(result["ingested"], [])
        mock_ingest.assert_not_called()

    def test_search_is_scoped_to_the_allowed_sender_only(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn):
            email_ingest.fetch_new_reports(dry_run=True)
        conn.search.assert_called_once_with(None, "FROM", "manju@permaweld.com")

    def test_connection_is_always_closed_and_logged_out(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn):
            email_ingest.fetch_new_reports(dry_run=True)
        conn.close.assert_called_once()
        conn.logout.assert_called_once()

    def test_select_is_called_with_readonly_true(self):
        msg_bytes = _build_email_bytes("Daily Stock Billing Details 09-11-2026", "manju@permaweld.com", "report.xlsx")
        conn = _mock_connection([msg_bytes])
        with patch("imaplib.IMAP4_SSL", return_value=conn):
            email_ingest.fetch_new_reports(dry_run=True)
        conn.select.assert_called_once()
        self.assertTrue(conn.select.call_args.kwargs.get("readonly") or (len(conn.select.call_args.args) > 1 and conn.select.call_args.args[1]))

    def test_cleanup_happens_even_if_fetch_raises(self):
        conn = _mock_connection([_build_email_bytes("Daily Stock Billing Details", "manju@permaweld.com", "report.xlsx")])
        conn.fetch.side_effect = RuntimeError("boom")
        with patch("imaplib.IMAP4_SSL", return_value=conn):
            with self.assertRaises(RuntimeError):
                email_ingest.fetch_new_reports(dry_run=True)
        conn.close.assert_called_once()
        conn.logout.assert_called_once()


if __name__ == "__main__":
    unittest.main()
