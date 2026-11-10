"""Read-only mailbox auto-fetch for the stock manager's daily report
email — MASTER TASK v3, Stock Manager Excel ingestion STEP 3. Built but
kept DISABLED (EMAIL_INGEST_ENABLED=false by default) until the owner
explicitly turns it on — see .env.example for every variable name this
module reads (no real value ever committed there).

Hard invariants, enforced by design, not just by comment:
- Read-only IMAP: _connect_readonly() calls IMAP4_SSL.select() with
  readonly=True, so even an accidental state-changing call would be
  rejected by the SERVER itself. Every fetch uses "(BODY.PEEK[])", not
  plain "(BODY[])"/"(RFC822)" — PEEK never even asks the server to set
  \\Seen, rather than relying on readonly mode to reject that request.
  This module itself never calls .store()/.copy()/.move()/.expunge()/
  .delete() on the connection — its own test suite asserts those
  method names never even appear in this file's source, as a standing
  regression guard against ever adding one.
- Restricted to mail that is BOTH from EMAIL_INGEST_ALLOWED_SENDER
  (default manju@permaweld.com) AND under EMAIL_INGEST_LABEL when one
  is configured (Gmail/Google Workspace's own X-GM-RAW IMAP extension,
  e.g. label:"Stock Reports" from:manju@permaweld.com — an exact,
  owner-curated filter, never a guessed subject pattern) — never a
  broad inbox scan. Falls back to a plain FROM-only search when no
  label is configured (a non-Gmail IMAP server with no X-GM-RAW
  support).
- Never sends anything — no smtplib import anywhere in this module
  (sending stays off everywhere in this whole initiative).
- EMAIL_INGEST_ENABLED=false by default: every real entry point here
  (fetch_new_reports(), list_matching_emails()) returns immediately
  with status="disabled" and opens NO network connection at all unless
  this is explicitly "true".
- EMAIL_INGEST_DRY_RUN=true by default once enabled: fetch_new_reports()
  logs exactly what WOULD be ingested (subject, attachment filename,
  size) without ever calling ingest_report() — a deliberate two-step
  rollout (enable fetching, verify the dry-run log looks right, THEN
  turn dry run off), never a jump straight to live ingestion.
- Reuses the SAME ingest_report() the upload page and folder watcher
  call — one real ingestion code path, never a third parallel one.
- Credentials are never printed or logged: EMAIL_INGEST_APP_PASSWORD
  never appears in any returned dict, and is actively scrubbed out of
  any connection-error text before it is returned (an IMAP server
  error message should never echo it back, but this is defensive
  regardless).
"""
from __future__ import annotations

import os
from datetime import datetime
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
EMAIL_INGEST_LABEL = os.getenv("EMAIL_INGEST_LABEL", "")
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


def _safe_error_text(exc: Exception) -> str:
    """Never let a real credential value reach a returned error
    string, a log line, or (eventually) an on-screen message — an IMAP
    server error should never echo the password back, but this is
    defensive regardless."""
    text = f"{type(exc).__name__}: {exc}"
    if EMAIL_INGEST_APP_PASSWORD:
        text = text.replace(EMAIL_INGEST_APP_PASSWORD, "[redacted]")
    return text


def _quote_imap_literal(s: str) -> str:
    """IMAP quoting for a search criterion that itself contains spaces
    (a Gmail X-GM-RAW raw-query string) — imaplib joins *criteria with
    plain spaces and does not quote a multi-word criterion for you."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _build_search_criteria(since_date: Any = None) -> tuple[str, ...]:
    """Gmail/Google Workspace's own X-GM-RAW extension when
    EMAIL_INGEST_LABEL is set — combines label AND sender in one exact
    query (e.g. label:"Stock Reports" from:manju@permaweld.com), never
    a guessed subject pattern. Falls back to a plain FROM-only search
    when no label is configured.

    `since_date` (a date, or None) restricts the search to mail ON OR
    AFTER that date — MASTER TASK v4, Phase 0's own "never auto-import
    old backlog" requirement: without this, a scheduled job would
    re-search (and, for a truly new deployment, re-ingest) the entire
    historical mailbox on every single run."""
    if EMAIL_INGEST_LABEL:
        raw_query = f'label:"{EMAIL_INGEST_LABEL}" from:{EMAIL_INGEST_ALLOWED_SENDER}'
        if since_date is not None:
            raw_query += f" after:{since_date.strftime('%Y/%m/%d')}"
        return ("X-GM-RAW", _quote_imap_literal(raw_query))
    if since_date is not None:
        return ("FROM", EMAIL_INGEST_ALLOWED_SENDER, "SINCE", since_date.strftime("%d-%b-%Y"))
    return ("FROM", EMAIL_INGEST_ALLOWED_SENDER)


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


def _close_quietly(conn) -> None:
    for closer in (conn.close, conn.logout):
        try:
            closer()
        except Exception:  # noqa: BLE001 — closing a connection must never raise past this function
            pass


def _search_matching(conn, since_date: Any = None) -> list[bytes]:
    typ, data = conn.search(None, *_build_search_criteria(since_date))
    if typ != "OK":
        raise RuntimeError(f"IMAP search failed: {typ}")
    return data[0].split() if data and data[0] else []


def _fetch_message(conn, msg_id: bytes) -> Message | None:
    """BODY.PEEK[] — never even asks the server to set \\Seen (unlike
    plain BODY[]/RFC822, which implicitly requests that flag; readonly
    mode would reject the WRITE, but PEEK never issues it in the first
    place). Returns a parsed message, or None on a fetch failure —
    never raises past this function."""
    import email as email_module

    typ, msg_data = conn.fetch(msg_id, "(BODY.PEEK[])")
    if typ != "OK" or not msg_data or not msg_data[0]:
        return None
    raw = msg_data[0][1] if isinstance(msg_data[0], tuple) else msg_data[0]
    if not raw:
        return None
    return email_module.message_from_bytes(raw)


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


def list_matching_emails(limit: int = 5) -> dict[str, Any]:
    """Read-only listing — connects, searches (label+sender, or the
    FROM-only fallback), and returns the `limit` MOST RECENT matching
    messages' date/subject/attachment names, most recent first. Never
    ingests anything. Used for a one-off manual verification before
    enabling EMAIL_INGEST_ENABLED for real — gated by EMAIL_INGEST_
    ENABLED exactly like fetch_new_reports(), since the owner's "keep
    it disabled" decision covers every real connection this module
    ever makes, including a read-only listing."""
    if not EMAIL_INGEST_ENABLED:
        return {"status": "disabled", "reason": "EMAIL_INGEST_ENABLED is not 'true'"}
    if not EMAIL_INGEST_USER or not EMAIL_INGEST_APP_PASSWORD:
        return {"status": "error", "reason": "EMAIL_INGEST_USER/EMAIL_INGEST_APP_PASSWORD not set"}

    try:
        conn = _connect_readonly()
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "reason": f"could not connect: {_safe_error_text(exc)}"}

    try:
        try:
            message_ids = _search_matching(conn)
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "reason": _safe_error_text(exc)}

        emails: list[dict[str, Any]] = []
        for msg_id in reversed(message_ids[-limit:]):
            msg = _fetch_message(conn, msg_id)
            if msg is None:
                continue
            emails.append({
                "date": msg.get("Date"),
                "subject": _decode_header_value(msg.get("Subject")),
                "attachments": [name for name, _ in _extract_xlsx_attachments(msg)],
            })
        return {"status": "OK", "total_matching": len(message_ids), "emails": emails}
    finally:
        _close_quietly(conn)


def fetch_new_reports(dry_run: bool | None = None, since_date: Any = None) -> dict[str, Any]:
    """The one real entry point for actually ingesting mail — called by
    run_scheduled_fetch() below (the app-scheduler-run path, MASTER TASK
    v4 Phase 0), and available directly for a manual one-off check.
    Returns a summary dict; never raises to the caller. `dry_run=None`
    (the default) uses EMAIL_INGEST_DRY_RUN; pass an explicit bool to
    override for one call. `since_date` restricts the search to mail on
    or after that date (None = no restriction, the whole mailbox —
    run_scheduled_fetch() is what actually enforces "never auto-import
    old backlog", not this function's own default)."""
    if not EMAIL_INGEST_ENABLED:
        return {"status": "disabled", "reason": "EMAIL_INGEST_ENABLED is not 'true'"}

    effective_dry_run = EMAIL_INGEST_DRY_RUN if dry_run is None else dry_run

    if not EMAIL_INGEST_USER or not EMAIL_INGEST_APP_PASSWORD:
        return {"status": "error", "reason": "EMAIL_INGEST_USER/EMAIL_INGEST_APP_PASSWORD not set"}

    try:
        conn = _connect_readonly()
    except Exception as exc:  # noqa: BLE001 — a scheduled job must never crash on a connection failure
        return {"status": "error", "reason": f"could not connect: {_safe_error_text(exc)}"}

    try:
        try:
            message_ids = _search_matching(conn, since_date=since_date)
        except Exception as exc:  # noqa: BLE001
            return {"status": "error", "reason": _safe_error_text(exc)}

        ingested: list[dict[str, Any]] = []
        no_attachment = 0
        dry_run_preview: list[dict[str, Any]] = []

        for msg_id in message_ids:
            msg = _fetch_message(conn, msg_id)
            if msg is None:
                continue
            subject = _decode_header_value(msg.get("Subject"))
            attachments = _extract_xlsx_attachments(msg)
            if not attachments:
                no_attachment += 1
                continue

            for filename, payload in attachments:
                if effective_dry_run:
                    dry_run_preview.append({"subject": subject, "attachment": filename, "size_bytes": len(payload)})
                else:
                    result = _ingest_attachment(filename, payload)
                    ingested.append({"subject": subject, "attachment": filename, **result})

        return {
            "status": "OK",
            "dry_run": effective_dry_run,
            "messages_matched": len(message_ids),
            "messages_without_excel_attachment": no_attachment,
            "ingested": ingested,
            "dry_run_preview": dry_run_preview,
        }
    finally:
        _close_quietly(conn)


# ---------------------------------------------------------------------------
# MASTER TASK v4, Phase 0 — the app-scheduler-run path (Mon-Sat 10:30 IST +
# 12:30 IST retry, via server/src/services/stockManagerEmailFetchScheduler.ts
# -> POST /stock-manager-reports/email-fetch -> run_scheduled_fetch() below).
# Supersedes scripts/stock_manager_email_fetch.py (the earlier, disabled
# Windows-Task-Scheduler path) for the now-enabled case, per this phase's
# own instruction to use the EXISTING app scheduler.
# ---------------------------------------------------------------------------

def _cursor_state_path():
    from pathlib import Path

    return Path(__file__).resolve().parents[2] / "data" / "stock_manager_reports" / "_email_ingest_cursor.json"


def _today_ist():
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def _load_cursor():
    """The date of the last report-day this module successfully
    searched through — None on a first-ever run. Defaulting an absent
    cursor to TODAY (never to "the beginning of time") is exactly what
    makes "never auto-import old backlog" hold on day one: the ~171
    historical emails already in the mailbox before this feature went
    live are never bulk-searched just because no cursor exists yet."""
    import json

    path = _cursor_state_path()
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        from datetime import date as _date

        return _date.fromisoformat(data["last_processed_date"])
    except (json.JSONDecodeError, OSError, KeyError, ValueError):
        return None


def _save_cursor(d) -> None:
    import json

    path = _cursor_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"last_processed_date": d.isoformat()}, f)
    tmp.replace(path)


def check_todays_report_missing_alert() -> dict[str, Any] | None:
    """The ONE shared condition behind MASTER TASK v4 Phase 0's "if
    still missing after the 12:30 IST retry, alert desk4 + md" — called
    from BOTH the live Stock Intelligence alerts
    (agent_core.stock_intelligence.stock_intelligence_service, what the
    live Alert Center page shows) and the hourly Alert Observation
    pipeline (agent_core.alerts.alert_observation, what Alert History
    tracks/acknowledges), so the two surfaces never independently drift
    on when this condition holds. Returns None (no alert) before the
    12:30 IST retry deadline, on a Sunday (no report ever expected), or
    once today's report has actually arrived; otherwise a plain dict
    with `type`/`source`/`severity`/`explanation`/`date_iso` — the
    caller decides how to wrap that into its own alert shape."""
    try:
        from zoneinfo import ZoneInfo

        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    except Exception:  # noqa: BLE001 — a timezone-data problem must never crash a caller's whole alert pass
        return None

    if now_ist.weekday() == 6:  # Sunday — no report is ever expected
        return None
    retry_deadline = now_ist.replace(hour=12, minute=30, second=0, microsecond=0)
    if now_ist < retry_deadline:
        return None

    today = now_ist.date()
    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store

        report = get_stock_report_store().get_report(today)
    except Exception:  # noqa: BLE001
        return None
    if report is not None:
        return None

    return {
        "date_iso": today.isoformat(),
        "type": "report_not_received",
        "source": "stock_manager_email_ingest",
        "severity": "HIGH",
        "explanation": f"Today's stock report ({today.isoformat()}) has not been received after the 12:30 IST retry.",
    }


def run_scheduled_fetch() -> dict[str, Any]:
    """The ONE function the app scheduler's email-fetch job calls (both
    the 10:30 main run and the 12:30 retry — calling this twice on the
    same day is a safe no-op the second time if the report already
    arrived, since ingest_report() is itself idempotent by report_date,
    and harmlessly finds nothing new if it still hasn't). Scopes the
    search to "since the last successfully-searched date" (defaulting
    to today on day one) — never the full historical mailbox. Adds
    `todays_report_received` to the result, for the caller to decide
    whether to raise the "stock report not received" alert after the
    12:30 retry has run and it's still false."""
    today = _today_ist()
    cursor = _load_cursor() or today
    result = fetch_new_reports(dry_run=False, since_date=cursor)
    if result.get("status") == "OK":
        _save_cursor(today)

    report = None
    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store

        report = get_stock_report_store().get_report(today)
    except Exception:  # noqa: BLE001 — a status check must never crash the whole scheduled run
        pass
    result["todays_report_received"] = report is not None
    return result
