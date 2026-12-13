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
  3. Check real data freshness for the sources this report depends on
     (_freshness_snapshot() — the real Tally sync date for outstanding/
     sales, the real stock-manager report store for stock; fixed
     2026-11-20, previously checked two permanently-absent Excel files
     under DATA_SOURCE=tally). Genuine staleness is disclosed as a
     "data as of <date>" exception with the real date, never used to
     silently skip a real send — owner's own explicit instruction.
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

# This job's key in agent_core.operations.automation_config.KNOWN_JOB_KEYS,
# and therefore the name the Kill Switch's per-job allow-list matches on.
# Named here rather than inlined so the gate and the status payload below
# can never drift apart, and so a rename shows up as one edit.
DAILY_REPORT_JOB_KEY = "dailyReport"

# Removed 2026-12-06: _LEGACY_SOURCES_FOR_DAILY_REPORT, which named
# sales_data.xlsx / outstanding_data.xlsx / stock_data.xlsx. It had
# already been dead since 2026-11-20 (kept only as a note of what this
# used to check), and the files themselves are now archived outside the
# repository — see reference/EXCEL_REMOVAL_INVENTORY.md. Daily-report
# freshness comes from the real Tally sync state, below.

# No numeric "Rule 4" freshness-threshold document exists anywhere in
# this repo (checked). These day-based cutoffs reuse the SAME AMBER/RED
# thresholds agent_core/stock_manager_reports/freshness.py already
# established for the stock side (24h / 7 days), expressed in whole
# days since a Tally voucher date is date-only, not a timestamp.
TALLY_FRESH_WITHIN_DAYS = 1
TALLY_STALE_WITHIN_DAYS = 7


def _tally_sync_freshness(display_name: str) -> dict[str, Any]:
    """Real bug fix, 2026-11-20 — outstanding and sales are both
    Tally-sourced today (smart_accounts.calculate_outstanding_analysis()
    is explicitly tagged "tally_balance_sheet_group"); freshness for
    both must be checked against the REAL Tally sync state —
    agent_core.tally_history.data_as_of.get_tally_data_as_of_date(), the
    one function every other Tally-freshness consumer in this app
    already uses — never a file that is permanently absent under
    DATA_SOURCE=tally. Owner's own explicit instruction: genuine
    staleness must show a "data as of <date>" warning, never silently
    block the real send — see send_daily_report()."""
    from datetime import date

    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    as_of = get_tally_data_as_of_date()
    if as_of is None:
        return {
            "source_id": display_name.lower().replace(" ", "_"),
            "display_name": display_name,
            "status": "NEVER_SYNCED",
            "data_as_of": None,
            "last_error": "Tally has never successfully synced any voucher.",
        }
    age_days = (date.today() - date.fromisoformat(as_of)).days
    if age_days <= TALLY_FRESH_WITHIN_DAYS:
        status = "FRESH"
    elif age_days <= TALLY_STALE_WITHIN_DAYS:
        status = "STALE"
    else:
        status = "FAILED"
    return {
        "source_id": display_name.lower().replace(" ", "_"),
        "display_name": display_name,
        "status": status,
        "data_as_of": as_of,
        "last_error": None,
    }


def _stock_manager_report_freshness() -> dict[str, Any]:
    """Real bug fix, 2026-11-20 — stock freshness must be checked
    against the REAL stock-manager report store (the same source the
    Stock Overview page already uses), never the permanently-absent
    stock_data.xlsx."""
    from datetime import date

    from agent_core.stock_manager_reports.freshness import compute_freshness
    from agent_core.stock_manager_reports.store import get_stock_report_store

    latest = get_stock_report_store().get_latest_report()
    if latest is None:
        return {
            "source_id": "stock_manager_report",
            "display_name": "Stock (stock-manager report)",
            "status": "NEVER_SYNCED",
            "data_as_of": None,
            "last_error": "No stock-manager report has ever been received.",
        }
    report_date = latest["report_date"]
    if not isinstance(report_date, date):
        report_date = date.fromisoformat(str(report_date))
    fresh = compute_freshness(report_date, latest.get("ingested_at"))
    status = {"ok": "FRESH", "amber": "STALE", "red": "FAILED"}[fresh["status"]]
    return {
        "source_id": "stock_manager_report",
        "display_name": "Stock (stock-manager report)",
        "status": status,
        "data_as_of": fresh["report_date"],
        "last_error": None,
    }


def _freshness_snapshot() -> list[dict[str, Any]]:
    return [
        _tally_sync_freshness("Outstanding (Tally sync)"),
        _tally_sync_freshness("Sales (Tally sync)"),
        _stock_manager_report_freshness(),
    ]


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

    # Owner request, 2026-11-25 — the redesigned PDF/email content
    # (agent_core.daily_reporting.report_engine_v2), computed alongside
    # (not instead of) the existing shape above: the on-screen Daily
    # Report page still reads the legacy top-level keys and is out of
    # scope for this change. generate_pdf_for_report()/_send_email()
    # read report["v2"] exclusively.
    from agent_core.daily_reporting.report_engine_v2 import compute_report_v2

    report["v2"] = compute_report_v2(report_date)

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
        # 2026-12-13 — `kill_switch_active` alone is now misleading for
        # this report: the switch can be ACTIVE while THIS job holds an
        # explicit per-job exception (see kill_switch.py's own
        # "PER-JOB ALLOW-LIST" note). Both are reported so the UI can say
        # "automation off, daily report allowed" rather than implying the
        # report is blocked.
        "kill_switch_job_allowed": get_kill_switch().is_job_allowed(DAILY_REPORT_JOB_KEY),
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

    # 2026-12-13 — honours a per-job allow so the 7 PM daily report can
    # run while the kill switch stays ACTIVE for every other automation.
    # Owner request; granted explicitly and audit-logged, never implied.
    if not get_kill_switch().is_job_allowed(DAILY_REPORT_JOB_KEY):
        for channel in channels or ["email"]:
            delivery_store.record(report_date_str, channel, recipients or [], "SKIPPED", "Automation kill switch is active.", username, is_test)
        return {**results, "status": "skipped", "reason": "Automation kill switch is active."}

    if not is_test and not config.enabled:
        for channel in channels or ["email"]:
            delivery_store.record(report_date_str, channel, recipients or [], "SKIPPED", "Daily reporting is disabled in configuration.", username, is_test)
        return {**results, "status": "skipped", "reason": "Daily reporting is disabled in configuration."}

    # Real bug fix, 2026-11-20 — this used to silently SKIP the real
    # send whenever a source wasn't fresh (per the Section 7 comment
    # this block used to carry). That block was refusing EVERY real
    # send, forever, because the underlying freshness check was looking
    # at two Excel files that no longer exist under DATA_SOURCE=tally
    # (see _freshness_snapshot()'s own fix). Owner's own explicit
    # instruction: "If a source is genuinely stale, still send but show
    # a clear 'data as of <date>' warning instead of silently
    # blocking." report["exceptions"] (now sourced from the real Tally
    # sync date / stock-manager report freshness) already carries that
    # warning text with the real as-of date — generate_pdf_for_report()
    # already renders it in the Exceptions section, and it is never
    # used here to block a send.
    report = compute_and_persist_report(report_date, role)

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


def _email_body_text(v2: dict[str, Any], report_date_str: str) -> str:
    """Plain-text fallback part of the email (every real mail client
    renders body_html below; this is only for a client that can't)."""
    from agent_core.daily_reporting.pdf_report import _amount_or_na, _count_or_na
    from agent_core.daily_reporting.report_engine_v2 import todays_actions_heading

    h = v2["headline"]
    lines = [
        f"Daily Business Report for {report_date_str}", "",
        f"Sales this month: {_amount_or_na(h['sales_month_to_date']['total'], h['sales_month_to_date']['data_as_of'])}",
        f"Sales FY to date: {_amount_or_na(h['sales_fy_to_date']['total'], h['sales_fy_to_date']['data_as_of'])}",
        f"Outstanding total: {_amount_or_na(h['outstanding_total'], h['outstanding_data_as_of'])}",
        f"Overdue > 90 days: {_amount_or_na(h['overdue_90_plus'], h['outstanding_data_as_of'])}",
        f"Stock value: {_amount_or_na(h['stock_value'], h['stock_value_as_of'])}",
        f"Critical stock items: {_count_or_na(h['critical_stock_items'])}", "",
        # REAL BUG FIX, 2026-12-13 (owner report): this said "Today's 3
        # actions:" over however many the engine actually found — two, in
        # the 13-Dec report. Same shared heading function the PDF uses.
        f"{todays_actions_heading(v2['todays_actions'])}:",
    ]
    if v2["todays_actions"]:
        lines.extend(f"- {a['action']} — {a['why']}" for a in v2["todays_actions"])
    else:
        lines.append("- No specific action items stand out today.")
    lines.extend(["", "Full report attached."])
    return "\n".join(lines)


def _email_body_html(v2: dict[str, Any], report_date_str: str) -> str:
    """Owner request, 2026-11-25 — clean HTML, not a code block (the
    previous body had no body_html at all, so report_sender.py's own
    auto-wrap fallback rendered the plain text inside a <pre> block).
    Only the 6 headline numbers + today's 3 actions + a pointer to the
    attached PDF — the full detail stays in the PDF, never duplicated
    here."""
    from agent_core.daily_reporting.pdf_report import _amount_or_na, _count_or_na
    from agent_core.daily_reporting.report_engine_v2 import todays_actions_heading

    h = v2["headline"]
    tiles = [
        ("Sales this month", _amount_or_na(h["sales_month_to_date"]["total"], h["sales_month_to_date"]["data_as_of"])),
        ("Sales FY to date", _amount_or_na(h["sales_fy_to_date"]["total"], h["sales_fy_to_date"]["data_as_of"])),
        ("Outstanding total", _amount_or_na(h["outstanding_total"], h["outstanding_data_as_of"])),
        ("Overdue &gt; 90 days", _amount_or_na(h["overdue_90_plus"], h["outstanding_data_as_of"])),
        ("Stock value", _amount_or_na(h["stock_value"], h["stock_value_as_of"])),
        ("Critical stock items", _count_or_na(h["critical_stock_items"])),
    ]
    def _tile_td(label: str, value: str) -> str:
        return (
            '<td style="padding:10px;width:33%;">'
            '<div style="background:#F5F5F5;border:1px solid #e0e0e0;border-radius:6px;padding:10px;text-align:center;">'
            f'<div style="font-size:15px;font-weight:bold;color:#1B5E20;">{value}</div>'
            f'<div style="font-size:11px;color:#757575;margin-top:4px;">{label}</div>'
            "</div></td>"
        )

    tile_rows = "".join(
        "<tr>" + "".join(_tile_td(label, value) for label, value in tiles[i : i + 3]) + "</tr>"
        for i in range(0, len(tiles), 3)
    )

    if v2["todays_actions"]:
        actions_html = "".join(
            f'<li style="margin-bottom:6px;"><b>{a["action"]}</b> &mdash; {a["why"]}</li>' for a in v2["todays_actions"]
        )
    else:
        actions_html = '<li style="margin-bottom:6px;">No specific action items stand out today.</li>'

    return f"""<html><body style="font-family:Arial,sans-serif;max-width:650px;margin:auto;">
<div style="background:#1B5E20;padding:16px 20px;border-radius:8px 8px 0 0;">
  <h2 style="color:white;margin:0;font-size:18px;">Permaweld Pvt Ltd</h2>
  <p style="color:#A5D6A7;margin:4px 0 0;font-size:12px;">Daily Business Report &mdash; {report_date_str}</p>
</div>
<div style="padding:20px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 8px 8px;">
  <table style="width:100%;border-collapse:collapse;">{tile_rows}</table>
  <h3 style="font-size:14px;color:#1A237E;margin:18px 0 8px;">{todays_actions_heading(v2["todays_actions"])}</h3>
  <ul style="font-size:13px;color:#424242;padding-left:20px;margin:0;">{actions_html}</ul>
  <p style="font-size:13px;color:#424242;margin-top:18px;">Full report attached.</p>
  <hr style="border:none;border-top:1px solid #e0e0e0;margin:16px 0;">
  <p style="font-size:11px;color:#888;">This is an automated report from Permaweld AI Dashboard.</p>
</div></body></html>"""


def _send_email(report: dict[str, Any], pdf_bytes: bytes, recipients: list[str], report_date_str: str) -> dict[str, Any]:
    from report_sender import send_email_with_pdf

    v2 = report["v2"]
    subject = f"Permaweld Daily Business Report — {report_date_str}"
    body_text = _email_body_text(v2, report_date_str)
    body_html = _email_body_html(v2, report_date_str)
    return send_email_with_pdf(recipients, subject, body_text, pdf_bytes, f"daily_report_{report_date_str}.pdf", body_html)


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
