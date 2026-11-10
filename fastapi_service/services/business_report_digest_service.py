"""Daily Business Report digest orchestration — MASTER TASK v3, Part 6.

Gathers the real inputs `agent_core.daily_reporting.business_report_digest`'s
pure functions need, then (for the actual scheduled/test send) queues the
rendered email through `agent_core.notifications.test_mode_outbox` ONLY —
this module has no import of `report_sender.send_email_with_pdf` or
`utils.whatsapp_sender.send_whatsapp`, and never will (same structural
guarantee test_mode_outbox.py's own docstring describes).

Scheduled for 7 PM Mon-Sat per the task's own instruction — that day-of-
week restriction lives in the Express scheduler
(server/src/services/businessReportDigestScheduler.ts), not here: this
service itself is a plain, safe-to-call-anytime compute+preview+queue
function, so a manual on-demand preview (any day, any time) behaves
identically to the real scheduled run.
"""
from __future__ import annotations

from typing import Any


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def _pending_approval_reasons() -> list[str]:
    from agent_core.approval.approval_models import ApprovalState
    from agent_core.approval.approval_store import get_approval_record_store

    records = get_approval_record_store().list_all()
    return [r.context.reason for r in records if r.state == ApprovalState.PENDING]


def _tender_summary() -> dict[str, Any]:
    try:
        from utils.tender_loader import get_tender_summary

        return get_tender_summary()
    except Exception:  # noqa: BLE001 — tender data is a nice-to-have section, never fatal to the whole report
        return {"total_tenders": 0}


def _real_dispatch_rows_for_most_recent_day() -> tuple[list[dict[str, Any]], str | None]:
    """MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — replaces the
    former sales-by-state proxy with the stock manager's own real
    dispatch rows (DispatchStore), scoped to the most recent real
    inv_date actually on file (never "today", which may have no real
    dispatch rows yet)."""
    from agent_core.stock_manager_reports.dispatch_store import get_dispatch_store

    rows = get_dispatch_store().list_all()
    if not rows:
        return [], None
    most_recent_date = max(r["inv_date"] for r in rows if r.get("inv_date"))
    return rows, most_recent_date


def build_todays_digest(role: str) -> dict[str, Any]:
    """The read/compute path — used by the preview endpoint and as the
    first half of a test-send. Always recomputes from current real
    sources, same convention as daily_report_service.compute_and_persist_
    report()."""
    _require_md(role, "generate the daily business report")

    from datetime import datetime, timezone

    from agent_core.daily_reporting.business_report_digest import build_extended_daily_report, format_extended_daily_report_email
    from routers.agent_core_test import DailySummaryRequest, daily_summary

    summary = daily_summary(DailySummaryRequest(role="md"))
    dispatch_rows, dispatch_as_of = _real_dispatch_rows_for_most_recent_day()

    report = build_extended_daily_report(
        briefing=summary["briefing"],
        outstanding_data=(summary.get("outstanding") or {}).get("data") or {},
        tender_summary=_tender_summary(),
        pending_approval_reasons=_pending_approval_reasons(),
        dispatch_rows=dispatch_rows,
        dispatch_as_of_date=dispatch_as_of,
        recommendation_feed=summary.get("recommendation_feed") or [],
    )
    generated_at = datetime.now(timezone.utc).isoformat()
    report_date_label = generated_at[:10]
    subject, body_text = format_extended_daily_report_email(report, generated_at, report_date_label)

    return {"status": "OK", "report": report, "generated_at": generated_at, "subject": subject, "body_text": body_text}


# Role identifiers, NOT real email addresses — same honest convention as
# agent_core/stock_intelligence/stock_alert_notifier.py's DEFAULT_RECIPIENTS
# (this app has no per-role contact-email lookup for desk roles beyond MD's
# own legacy ALERT_TO_EMAIL, a separate, unused-here pathway).
DEFAULT_RECIPIENTS = ("md",)


def queue_test_send(role: str, recipients: tuple[str, ...] = DEFAULT_RECIPIENTS) -> dict[str, Any]:
    """TEST MODE only — queues the rendered digest to the local outbox via
    agent_core.notifications.test_mode_outbox.send_test_mode(). Never a
    real send, regardless of `role`/`recipients`."""
    digest = build_todays_digest(role)

    from agent_core.notifications.test_mode_outbox import send_test_mode

    record = send_test_mode(
        channel="email",
        to=list(recipients),
        subject=digest["subject"],
        body=digest["body_text"],
        source="business_report_digest",
    )
    return {"status": "OK", "outbox_id": record["id"], "queued_at": record["queued_at"]}
