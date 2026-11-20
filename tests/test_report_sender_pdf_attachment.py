"""Real bug fix, 2026-11-20 — the owner reported the test email's
attachment would not open in Gmail (web + phone). Root cause: (1) the
generic POST /notifications/send-email path always called
send_email_with_pdf() with pdf_bytes=b"" (an empty, 0-byte file) and a
hardcoded "report.pdf" filename — not a real PDF at all; (2) even when
real bytes ARE given, the attachment's Content-Type was the generic
"application/octet-stream" rather than "application/pdf", regardless of
content, and nothing ever validated the bytes before attaching them.

Every test here either calls _validate_pdf_bytes() directly, or builds
the REAL MIME message through send_email_with_pdf() (SMTP mocked — see
tests/test_live_send_safety_net.py's own convention) and parses the
message back apart to inspect exactly what would have been sent over
the wire, including extracting the attachment's bytes and confirming
they still open with pypdf and hash-match the original file.
"""
from __future__ import annotations

import hashlib
import io
import sys
import unittest
from email import message_from_string
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _build_real_pdf_bytes(num_pages: int = 1) -> bytes:
    """A genuinely valid, minimal PDF — built with pypdf's own writer
    (already a real dependency; see requirements.txt), not reportlab,
    so this test doesn't depend on report_sender.py's own PDF-building
    code to prove its PDF-validation/attachment code is correct."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _mock_smtp_server():
    server = MagicMock()
    server.mail.return_value = (250, b"OK")
    server.rcpt.return_value = (250, b"OK")
    server.data.return_value = (250, b"2.0.0 OK  1700000000 test123 - gsmtp")
    return server


def _extract_attachment_part(sent_mime_string: str):
    """Parses the exact string that was handed to smtplib's DATA
    command and returns the first part with Content-Disposition:
    attachment, or None if there isn't one."""
    parsed = message_from_string(sent_mime_string)
    for part in parsed.walk():
        if part.get_content_disposition() == "attachment":
            return part
    return None


class TestValidatePdfBytes(unittest.TestCase):
    def test_empty_bytes_is_invalid(self):
        import report_sender

        ok, reason = report_sender._validate_pdf_bytes(b"")
        self.assertFalse(ok)
        self.assertIn("empty", reason)

    def test_html_saved_as_pdf_is_invalid(self):
        import report_sender

        fake = b"<html><body>this is not a pdf</body></html>"
        ok, reason = report_sender._validate_pdf_bytes(fake)
        self.assertFalse(ok)
        self.assertIn("magic bytes", reason)

    def test_truncated_pdf_header_only_is_invalid(self):
        """Has the right magic bytes but is corrupt/truncated — the
        header check alone would have falsely passed this; pypdf
        actually opening it is what catches it."""
        import report_sender

        ok, reason = report_sender._validate_pdf_bytes(b"%PDF-1.4\n% truncated garbage, not a real xref table")
        self.assertFalse(ok)

    def test_a_real_valid_pdf_passes(self):
        import report_sender

        ok, reason = report_sender._validate_pdf_bytes(_build_real_pdf_bytes())
        self.assertTrue(ok, reason)


class TestAttachmentOmittedRatherThanBroken(unittest.TestCase):
    """Owner request, 2026-11-20, item 5: "If a report job has no real
    PDF to attach, send the email WITHOUT an attachment rather than a
    broken one." """

    def test_empty_pdf_bytes_sends_with_no_attachment_at_all(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(to_emails=["md@example.com"], subject="s", body_text="b", pdf_bytes=b"", pdf_filename="report.pdf")
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertTrue(result["success"])
        self.assertFalse(result["attachment_included"])
        self.assertIn("no PDF bytes", result["attachment_skip_reason"])
        sent_mime = mock_server.data.call_args[0][0]
        self.assertIsNone(_extract_attachment_part(sent_mime))

    def test_invalid_pdf_bytes_sends_with_no_attachment_not_a_broken_one(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["md@example.com"], subject="s", body_text="b",
                pdf_bytes=b"<html>not really a pdf</html>", pdf_filename="report.pdf",
            )
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertTrue(result["success"])  # the EMAIL still sends — just without the broken attachment
        self.assertFalse(result["attachment_included"])
        self.assertIn("magic bytes", result["attachment_skip_reason"])
        sent_mime = mock_server.data.call_args[0][0]
        self.assertIsNone(_extract_attachment_part(sent_mime))


class TestRealAttachmentRoundTrip(unittest.TestCase):
    """Owner request, 2026-11-20, item 3: build the real message, pull
    the attachment bytes back out, and confirm they open (pypdf) and
    hash-match the original file."""

    def test_attachment_bytes_round_trip_and_hash_match(self):
        import report_sender

        original_pdf = _build_real_pdf_bytes(num_pages=2)
        original_hash = hashlib.sha256(original_pdf).hexdigest()

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["md@example.com"], subject="s", body_text="b",
                pdf_bytes=original_pdf, pdf_filename="Permaweld_Stock_Report_20261120.pdf",
            )
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        self.assertTrue(result["success"])
        self.assertTrue(result["attachment_included"])

        sent_mime = mock_server.data.call_args[0][0]
        part = _extract_attachment_part(sent_mime)
        self.assertIsNotNone(part, "no attachment part found in the sent MIME message at all")

        # Content-Type: the real bug — this used to be the generic
        # application/octet-stream regardless of content.
        self.assertEqual(part.get_content_type(), "application/pdf")
        self.assertEqual(part.get("Content-Transfer-Encoding", "").lower(), "base64")
        self.assertEqual(part.get_filename(), "Permaweld_Stock_Report_20261120.pdf")

        # get_payload(decode=True) base64-decodes exactly once — if the
        # bytes were ever double-encoded, this would NOT come back to
        # the original raw PDF bytes.
        extracted_bytes = part.get_payload(decode=True)
        self.assertEqual(hashlib.sha256(extracted_bytes).hexdigest(), original_hash)

        # And it must actually open, with the right page count — not
        # merely byte-identical by coincidence.
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(extracted_bytes))
        self.assertEqual(len(reader.pages), 2)

    def test_filename_without_pdf_extension_gets_one_appended(self):
        import report_sender

        mock_server = _mock_smtp_server()
        with patch.dict("os.environ", {"LIVE_SEND_ENABLED": "true", "LIVE_SEND_ALLOWED_RECIPIENTS": "md@example.com"}), \
             patch("smtplib.SMTP_SSL") as mock_smtp:
            mock_smtp.return_value.__enter__.return_value = mock_server
            result = report_sender.send_email_with_pdf(
                to_emails=["md@example.com"], subject="s", body_text="b",
                pdf_bytes=_build_real_pdf_bytes(), pdf_filename="report_no_extension",
            )
        if result["message"] == "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env":
            self.skipTest("GMAIL_USER/GMAIL_APP_PASSWORD not configured in this environment")
        sent_mime = mock_server.data.call_args[0][0]
        part = _extract_attachment_part(sent_mime)
        self.assertEqual(part.get_filename(), "report_no_extension.pdf")


if __name__ == "__main__":
    unittest.main()
