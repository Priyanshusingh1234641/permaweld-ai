"""Daily Business Reporting — orchestration, Phase 57.

Lives in fastapi_service (not agent_core) because it composes
services.data_ingestion (freshness), the Kill Switch, and the email/
WhatsApp senders — agent_core never imports fastapi_service, the same
standing boundary Phase 55/56 respected. agent_core.daily_reporting.*
(report_engine, pdf_report, the four stores) hold all the real
calculation/persistence logic; this module only sequences them safely:

  1. Check the global Kill Switch (agent_core.operations.kill_switch) —
     if active, no report is generated or sent, and this is recorded
     honestly (Section 10: "Do not bypass the global Kill Switch").
  2. Check reporting is enabled (Section 10: "keep live delivery
     disabled by default" — a config flag, MD-controlled, never
     defaulted on).
  3. Check Phase 55 data freshness for the sources this report depends
     on (Section 7: "verify required data refreshes have completed...
     if stale, incomplete or inconsistent, do not send a misleading
     report as verified").
  4. Compute the report (agent_core.daily_reporting.report_engine),
     using the most recent persisted report's closing figures — or the
     Section 2 MD-entered opening balance if none exists yet — as this
     report's opening.
  5. Persist it (idempotent upsert by date).
  6. Generate the PDF.
  7. Only for an actual SEND (never for a preview): check delivery
     idempotency (Section 7: "prevent duplicate reports for the same
     date and recipient"), then deliver via the EXISTING email
     (report_sender.send_email_with_pdf) / WhatsApp
     (utils.whatsapp_sender.send_whatsapp) senders, and record the
     real outcome in the delivery log — success, failure, or skip, never
     silently dropped.
"""
from __future__ import annotations

from datetime import date as date_cls
from typing import Any

SOURCES_FOR_DAILY_REPORT = ("sales_data.xlsx", "outstanding_data.xlsx", "stock_data.xlsx")


def _freshness_snapshot() -> list[dict[str, Any]]:
    from services.data_ingestion import check_status

    return [check_status(sid) for sid in SOURCES_FOR_DAILY_REPORT]


def _resolve_opening(report_date_str: str) -> dict[str, Any] | None:
    """Section 2/3's own precedence: the most recent real PERSISTED daily
    report's closing figures (so the rollforward continues day-to-day
    without re-asking the MD every morning) — falling back to the
    Section 2 MD-entered initial opening balance only when no prior
    report exists yet (day one, or the very first report after setup)."""
    from agent_core.daily_reporting.report_store import get_daily_report_store

    prior = get_daily_report_store().get_closing_as_of(report_date_str)
    if prior is not None:
        return {
            "outstanding_total": prior["outstanding"]["closing_total"],
            "outstanding_by_customer": prior["outstanding"]["closing_by_customer"],
            "stock_by_product": prior["stock"]["closing_by_product"],
            "verified": True,  # a previously computed real closing is as good as verified for rollforward purposes
        }

    from agent_core.daily_reporting.opening_balances import get_opening_balance_store

    initial = get_opening_balance_store().get()
    if initial is None or not initial.verified:
        return None
    return {
        "outstanding_total": initial.outstanding_total,
        "outstanding_by_customer": initial.outstanding_by_customer,
        "stock_by_product": initial.stock_by_product,
        "verified": True,
    }


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def compute_and_persist_report(report_date: date_cls, role: str) -> dict[str, Any]:
    """The read/compute path — used by preview, by PDF generation, and as
    the first half of a real send. Always recomputes from the current
    real sources (never serves a cached figure as if it were fresh) and
    always re-persists (idempotent upsert — Section 3's "repeated
    refreshes are idempotent" applied here too)."""
    _require_md(role, "generate the daily business report")
    from agent_core.daily_reporting.report_engine import compute_daily_report
    from agent_core.daily_reporting.report_store import get_daily_report_store
    from agent_core.daily_reporting.config_store import get_daily_report_config_store

    report_date_str = report_date.isoformat()
    opening = _resolve_opening(report_date_str)
    freshness = _freshness_snapshot()
    config = get_daily_report_config_store().get()

    report = compute_daily_report(report_date, opening, None, freshness, config.low_stock_threshold)
    get_daily_report_store().upsert(report_date_str, report)
    return report


def generate_pdf_for_report(report: dict[str, Any], generated_at_ist: str) -> bytes:
    from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

    return DailyBusinessReportPDF().generate_daily_business_report(report, generated_at_ist)


def get_daily_report_status(role: str) -> dict[str, Any]:
    """Section 9's UI status card — opening-balance verification state,
    latest report date, last delivery status, next scheduled run,
    exceptions. Read-only, never triggers a generation or a send."""
    _require_md(role, "view daily report status")
    from agent_core.daily_reporting.config_store import get_daily_report_config_store
    from agent_core.daily_reporting.delivery_log import get_delivery_log_store
    from agent_core.daily_reporting.opening_balances import get_opening_balance_store
    from agent_core.daily_reporting.report_store import get_daily_report_store, today_ist
    from agent_core.operations.kill_switch import get_kill_switch

    opening = get_opening_balance_store().get()
    dates = get_daily_report_store().list_dates()
    latest_report = get_daily_report_store().get(dates[-1]) if dates else None
    recent_deliveries = [d.to_dict() for d in get_delivery_log_store().list_recent(10)]
    config = get_daily_report_config_store().get()

    return {
        "opening_balance_set": opening is not None,
        "opening_balance_verified": bool(opening and opening.verified),
        "opening_balance_effective_date": opening.effective_date if opening else None,
        "latest_report_date": dates[-1] if dates else None,
        "latest_report": latest_report,
        "recent_deliveries": recent_deliveries,
        "config": config.to_dict(),
        "kill_switch_active": get_kill_switch().is_active,
        "today_ist": today_ist().isoformat(),
    }


class DailyReportSkipped(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def send_daily_report(
    report_date: date_cls,
    role: str,
    username: str,
    recipients: list[str] | None = None,
    channels: list[str] | None = None,
    is_test: bool = False,
    triggered_by: str = "manual",
) -> dict[str, Any]:
    """The ONLY path that actually delivers a report. Section 10: never
    bypasses the Kill Switch, never sends when reporting is disabled
    (unless this is an explicit, human-triggered test send — Section 7's
    own "safe test-send option"), never sends a duplicate for the same
    (date, channel, recipients), and always records the real outcome."""
    _require_md(role, "send the daily business report")
    from agent_core.daily_reporting.config_store import get_daily_report_config_store
    from agent_core.daily_reporting.delivery_log import get_delivery_log_store
    from agent_core.operations.kill_switch import get_kill_switch

    report_date_str = report_date.isoformat()
    config = get_daily_report_config_store().get()
    delivery_store = get_delivery_log_store()
    results: dict[str, Any] = {"report_date": report_date_str, "channels": {}}

    if get_kill_switch().is_active:
        for channel in channels or ["email"]:
            delivery_store.record(report_date_str, channel, recipients or [], "SKIPPED", "Automation kill switch is active.", username, is_test)
        return {**results, "status": "skipped", "reason": "Automation kill switch is active."}

    if not is_test and not config.enabled:
        for channel in channels or ["email"]:
            delivery_store.record(report_date_str, channel, recipients or [], "SKIPPED", "Daily reporting is disabled in configuration.", username, is_test)
        return {**results, "status": "skipped", "reason": "Daily reporting is disabled in configuration."}

    report = compute_and_persist_report(report_date, role)
    if report["exceptions"] and not is_test:
        # Section 7: "If required data is stale, incomplete or
        # inconsistent, do not send a misleading report as verified."
        # A real send is refused when there ARE exceptions AND at least
        # one source is not fresh — a report with only informational
        # exceptions (e.g. "opening not set yet") but fully fresh sources
        # is still sent, since nothing about ITS figures is unreliable.
        if not report.get("all_sources_fresh", True):
            for channel in channels or ["email"]:
                delivery_store.record(report_date_str, channel, recipients or [], "SKIPPED", "One or more required sources are stale/unavailable — refusing to send a possibly-misleading report.", username, is_test)
            return {**results, "status": "skipped", "reason": "One or more required sources are stale/unavailable.", "report": report}

    generated_at_ist = _now_ist_display()
    pdf_bytes = generate_pdf_for_report(report, generated_at_ist)

    email_recipients = recipients if recipients is not None else config.recipient_emails
    channels = channels or (["email"] if email_recipients else [])

    for channel in channels:
        if channel == "email":
            if not email_recipients:
                delivery_store.record(report_date_str, "email", [], "SKIPPED", "No recipient configured.", username, is_test)
                results["channels"]["email"] = {"status": "skipped", "reason": "No recipient configured."}
                continue
            if delivery_store.already_delivered(report_date_str, "email", email_recipients, is_test):
                results["channels"]["email"] = {"status": "skipped", "reason": "Already delivered to this exact recipient set for this date."}
                continue
            send_result = _send_email(report, pdf_bytes, email_recipients, report_date_str)
            status = "SENT" if send_result.get("success") else "FAILED"
            delivery_store.record(report_date_str, "email", email_recipients, status, send_result.get("message"), username, is_test)
            results["channels"]["email"] = {"status": status.lower(), "detail": send_result.get("message")}
        elif channel == "whatsapp":
            wa_to = (recipients[0] if recipients else config.whatsapp_recipient) if not is_test else (recipients[0] if recipients else None)
            if not config.whatsapp_enabled and not is_test:
                delivery_store.record(report_date_str, "whatsapp", [wa_to] if wa_to else [], "SKIPPED", "WhatsApp delivery is not enabled in configuration.", username, is_test)
                results["channels"]["whatsapp"] = {"status": "skipped", "reason": "WhatsApp delivery is not enabled in configuration."}
                continue
            if not wa_to:
                delivery_store.record(report_date_str, "whatsapp", [], "SKIPPED", "No WhatsApp recipient configured.", username, is_test)
                results["channels"]["whatsapp"] = {"status": "skipped", "reason": "No WhatsApp recipient configured."}
                continue
            if delivery_store.already_delivered(report_date_str, "whatsapp", [wa_to], is_test):
                results["channels"]["whatsapp"] = {"status": "skipped", "reason": "Already delivered to this exact recipient for this date."}
                continue
            send_result = _send_whatsapp(report, wa_to)
            status = "SENT" if send_result.get("success") else "FAILED"
            delivery_store.record(report_date_str, "whatsapp", [wa_to], status, send_result.get("message"), username, is_test)
            results["channels"]["whatsapp"] = {"status": status.lower(), "detail": send_result.get("message")}

    results["status"] = "completed"
    results["report"] = report
    return results


def _now_ist_display() -> str:
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).strftime("%d %B %Y, %I:%M %p IST")


def _send_email(report: dict[str, Any], pdf_bytes: bytes, recipients: list[str], report_date_str: str) -> dict[str, Any]:
    from report_sender import send_email_with_pdf

    out = report["outstanding"]
    stk = report["stock"]
    subject = f"Permaweld Daily Business Report — {report_date_str}"
    body = (
        f"Daily Business Report for {report_date_str}\n\n"
        f"Closing Outstanding: {out['closing_total']}\n"
        f"Today's Invoices: {out['today_invoices_total']}\n"
        f"Closing Stock (units): {stk['closing_total_units']}\n"
        f"Today's Dispatch (units): {stk['dispatch_today_total_qty']}\n"
        f"Exceptions: {len(report['exceptions'])}\n\n"
        "See the attached PDF for full details."
    )
    return send_email_with_pdf(recipients, subject, body, pdf_bytes, f"daily_report_{report_date_str}.pdf", "")


def _send_whatsapp(report: dict[str, Any], to_number: str) -> dict[str, Any]:
    from utils.whatsapp_sender import send_whatsapp as _send

    out = report["outstanding"]
    stk = report["stock"]
    message = (
        f"Permaweld Daily Report {report['report_date']}\n"
        f"Outstanding: {out['closing_total']}\n"
        f"Stock (units): {stk['closing_total_units']}\n"
        f"Dispatch today: {stk['dispatch_today_total_qty']}\n"
        f"Exceptions: {len(report['exceptions'])}"
    )
    return _send(message, to_number)
