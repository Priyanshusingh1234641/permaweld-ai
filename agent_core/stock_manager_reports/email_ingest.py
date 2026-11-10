"""Read-only mailbox auto-fetch for the stock manager's daily report
email — MASTER TASK v3, Stock Manager Excel ingestion STEP 3. Built but
kept DISABLED (EMAIL_INGEST_ENABLED=false by default) until the owner
explicitly turns it on — see .env.example for every variable name this
module reads (no real value ever committed there).

Hard invariants, enforced by design, not just by comment:
- Read-only IMAP: _connect_readonly() calls IMAP4_SSL.select() with
  readonly=True, so even an accidental state-changing call would be
  rejected by the SERVER itself. This module itself never calls
  .store()/.copy()/.move()/.expunge()/.delete() on the connection — its
  own test suite asserts those method names never even appear in this
  file's source, as a standing regression guard against ever adding one.
- Only ever searches for mail FROM EMAIL_INGEST_ALLOWED_SENDER (default
  manju@permaweld.com) — never a broad inbox scan.
- Never sends anything — no smtplib import anywhere in this module
  (sending stays off everywhere in this whole initiative).
- EMAIL_INGEST_ENABLED=false by default: fetch_new_reports() returns
  immediately with status="disabled" and opens NO network connection
  at all unless this is explicitly "true".
- EMAIL_INGEST_DRY_RUN=true by default once enabled: logs exactly what
  WOULD be ingested (sender, subject, attachment filename, size)
  without ever calling ingest_report() — a deliberate two-step rollout
  (enable fetching, verify the dry-run log looks right, THEN turn dry
  run off), never a jump straight to live ingestion.
- Reuses the SAME ingest_report() the upload page and folder watcher
  call — one real ingestion code path, never a third parallel one.

The real subject line of manju@permaweld.com's actual daily email has
never been seen by this analysis (only the Excel attachments
themselves, via the 3 sample files in data/incoming/stock_manager/) —
EMAIL_INGEST_SUBJECT_PATTERN defaults to a reasonable guess from the
sample filenames' own "Daily Stock Billing Details" wording, but this
is explicitly NOT a confirmed pattern. Correct it via .env (no code
change needed) once a real sample email is seen.
"""
from __future__ import annotations

import os
import re
from email.message import Message
from typing import Any

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover — dotenv is already a real dependency elsewhere in this app
    pass

EMAIL_INGEST_ENABLED = os.getenv("EMAIL_INGEST_ENABLED", "false").strip().lower() == "true"
EMAIL_INGEST_HOST = os.getenv("EMAIL_INGEST_HOST", "imap.gmail.com")
EMAIL_INGEST_PORT = int(os.getenv("EMAIL_INGEST_PORT", "993") or "993")
EMAIL_INGEST_USER = os.getenv("EMAIL_INGEST_USER", "")
EMAIL_INGEST_APP_PASSWORD = os.getenv("EMAIL_INGEST_APP_PASSWORD", "")
EMAIL_INGEST_ALLOWED_SENDER = os.getenv("EMAIL_INGEST_ALLOWED_SENDER", "manju@permaweld.com")
EMAIL_INGEST_SUBJECT_PATTERN = os.getenv("EMAIL_INGEST_SUBJECT_PATTERN", r"(?i)daily\s+stock")
EMAIL_INGEST_DRY_RUN = os.getenv("EMAIL_INGEST_DRY_RUN", "true").strip().lower() != "false"
EMAIL_INGEST_MAILBOX = os.getenv("EMAIL_INGEST_MAILBOX", "INBOX")


def _decode_header_value(raw: str | None) -> str:
    if not raw:
        return ""
    from email.header import decode_header

    decoded = ""
    for text, enc in decode_header(raw):
        if isinstance(text, bytes):
            decoded += text.decode(enc or "utf-8", errors="replace")
        else:
            decoded += text
    return decoded


def _extract_xlsx_attachments(msg: Message) -> list[tuple[str, bytes]]:
    """Returns [(filename, bytes), ...] for every .xlsx attachment on
    this message — never any other attachment type, even if present."""
    out: list[tuple[str, bytes]] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        filename = _decode_header_value(part.get_filename())
        if filename and filename.lower().endswith(".xlsx"):
            payload = part.get_payload(decode=True)
            if payload:
                out.append((filename, payload))
    return out


def _connect_readonly():
    """Opens a READ-ONLY IMAP connection. `readonly=True` on select()
    means the SERVER itself refuses any state-changing operation for
    this session, not merely this code choosing not to issue one.
    Raises on any connection failure — the caller turns that into a
    clean status dict, never lets a raw exception reach the scheduler."""
    import imaplib

    conn = imaplib.IMAP4_SSL(EMAIL_INGEST_HOST, EMAIL_INGEST_PORT)
    conn.login(EMAIL_INGEST_USER, EMAIL_INGEST_APP_PASSWORD)
    conn.select(EMAIL_INGEST_MAILBOX, readonly=True)
    return conn


def _ingest_attachment(filename: str, payload: bytes) -> dict[str, Any]:
    """Writes the attachment to a TEMP file and runs it through the
    same ingest_report() the upload page and folder watcher use.
    Returns a result dict; a format rejection is reported, never raised
    past this function."""
    import tempfile
    from pathlib import Path

    from agent_core.stock_manager_reports.ingestion import ingest_report
    from agent_core.stock_manager_reports.validation import StockManagerFormatError

    suffix = Path(filename).suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(payload)
        tmp_path = tmp.name
    try:
        return ingest_report(tmp_path, source_file_name=filename, uploaded_by="email_ingest")
    except StockManagerFormatError as exc:
        return {"status": "rejected", "reason": str(exc)}
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def fetch_new_reports(dry_run: bool | None = None) -> dict[str, Any]:
    """The one real entry point — called by scripts/stock_manager_email_
    fetch.py (Task-Scheduler-run, same convention as the folder
    watcher). Returns a summary dict; never raises to the caller.
    `dry_run=None` (the default) uses EMAIL_INGEST_DRY_RUN; pass an
    explicit bool to override for one call (used by tests and by a
    manual on-demand check)."""
    if not EMAIL_INGEST_ENABLED:
        return {"status": "disabled", "reason": "EMAIL_INGEST_ENABLED is not 'true'"}

    effective_dry_run = EMAIL_INGEST_DRY_RUN if dry_run is None else dry_run

    if not EMAIL_INGEST_USER or not EMAIL_INGEST_APP_PASSWORD:
        return {"status": "error", "reason": "EMAIL_INGEST_USER/EMAIL_INGEST_APP_PASSWORD not set"}

    try:
        conn = _connect_readonly()
    except Exception as exc:  # noqa: BLE001 — a scheduled job must never crash on a connection failure
        return {"status": "error", "reason": f"could not connect: {type(exc).__name__}: {exc}"}

    try:
        import email as email_module

        subject_re = re.compile(EMAIL_INGEST_SUBJECT_PATTERN)
        typ, data = conn.search(None, "FROM", EMAIL_INGEST_ALLOWED_SENDER)
        if typ != "OK":
            return {"status": "error", "reason": f"IMAP search failed: {typ}"}

        message_ids = data[0].split() if data and data[0] else []
        ingested: list[dict[str, Any]] = []
        skipped_subject = 0
        dry_run_preview: list[dict[str, Any]] = []

        for msg_id in message_ids:
            typ, msg_data = conn.fetch(msg_id, "(RFC822)")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            raw = msg_data[0][1] if isinstance(msg_data[0], tuple) else msg_data[0]
            msg = email_module.message_from_bytes(raw)
            subject = _decode_header_value(msg.get("Subject"))

            if not subject_re.search(subject):
                skipped_subject += 1
                continue

            for filename, payload in _extract_xlsx_attachments(msg):
                if effective_dry_run:
                    dry_run_preview.append({"subject": subject, "attachment": filename, "size_bytes": len(payload)})
                else:
                    result = _ingest_attachment(filename, payload)
                    ingested.append({"subject": subject, "attachment": filename, **result})

        return {
            "status": "OK",
            "dry_run": effective_dry_run,
            "messages_from_sender": len(message_ids),
            "skipped_subject_mismatch": skipped_subject,
            "ingested": ingested,
            "dry_run_preview": dry_run_preview,
        }
    finally:
        for closer in (conn.close, conn.logout):
            try:
                closer()
            except Exception:  # noqa: BLE001 — closing a connection must never raise past this function
                pass
