"""Tender Parser — in-app deadline reminders, MASTER TASK v4, Phase 4.

Scans APPROVED tender drafts (an approved draft = a human confirmed this
is a real tender being tracked) for the three deadline fields a tender
notice carries — pre-bid, bid end, opening — and reuses the EXISTING
internal cross-desk notification channel
(agent_core.quotation_followup.internal_notifications.push_internal_
notification, the same one Phase 59/Phase 0/Phase 2 already reuse) to
push a reminder once a deadline is within the reminder window. In-app
only — no email/WhatsApp, matching the task's own "deadline reminders
(in-app)" instruction exactly.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

DEFAULT_REMINDER_WINDOW_DAYS = 3

_DEADLINE_FIELDS = ("pre_bid_date", "bid_end_date", "opening_date")
_DEADLINE_LABELS = {
    "pre_bid_date": "pre-bid meeting/query date",
    "bid_end_date": "bid submission deadline",
    "opening_date": "bid opening date",
}


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def check_upcoming_tender_deadlines(today: date | None = None, window_days: int = DEFAULT_REMINDER_WINDOW_DAYS) -> list[dict[str, Any]]:
    """Real, read-only scan — never writes anything. Returns one entry
    per (draft, deadline field) that is today or up to `window_days`
    ahead and not already past; a deadline that has already passed is
    never reported as "upcoming"."""
    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    reference = today or date.today()
    upcoming: list[dict[str, Any]] = []

    for record in get_tender_draft_store().list_all(status="approved"):
        extraction = record.get("extraction") or {}
        tender_no = (extraction.get("tender_no") or {}).get("value")
        buyer = (extraction.get("buyer") or {}).get("value")
        for field in _DEADLINE_FIELDS:
            deadline = _parse_date((extraction.get(field) or {}).get("value"))
            if deadline is None:
                continue
            days_remaining = (deadline - reference).days
            if 0 <= days_remaining <= window_days:
                upcoming.append({
                    "draft_id": record["draft_id"],
                    "tender_no": tender_no,
                    "buyer": buyer,
                    "deadline_type": field,
                    "deadline_label": _DEADLINE_LABELS[field],
                    "deadline_date": deadline.isoformat(),
                    "days_remaining": days_remaining,
                })

    return upcoming


def push_tender_deadline_notifications(today: date | None = None, window_days: int = DEFAULT_REMINDER_WINDOW_DAYS) -> list[dict[str, Any]]:
    """Pushes one internal (desk2/md-facing) notification per upcoming
    deadline found by check_upcoming_tender_deadlines(), deduped per
    (draft, deadline type, day) — the same dedup convention
    check_todays_report_missing_alert()'s own observer and the
    collection sweep's own auto-task-creation already use, so a reminder
    recurs once per day as the deadline approaches but never twice on
    the same day for the same deadline."""
    from agent_core.quotation_followup.internal_notifications import push_internal_notification

    reference = today or date.today()
    pushed: list[dict[str, Any]] = []

    for item in check_upcoming_tender_deadlines(today=reference, window_days=window_days):
        label = item["deadline_label"]
        tender_desc = item["tender_no"] or "an unnamed tender"
        buyer_clause = f" ({item['buyer']})" if item.get("buyer") else ""
        when = "today" if item["days_remaining"] == 0 else f"in {item['days_remaining']} day(s)"
        notif = push_internal_notification(
            to_desks=["desk2", "md"],
            ntype="tender_deadline_reminder",
            title=f"Tender deadline approaching — {tender_desc}",
            message=f"{label.capitalize()} for tender {tender_desc}{buyer_clause} is {when} ({item['deadline_date']}).",
            data={"draft_id": item["draft_id"], "deadline_type": item["deadline_type"], "deadline_date": item["deadline_date"]},
            dedup_key=f"tender_deadline:{item['draft_id']}:{item['deadline_type']}:{reference.isoformat()}",
            from_desk="tender_parser", id_prefix="TDR",
        )
        if notif:
            pushed.append(notif)

    return pushed
