"""Quotation Follow-up — orchestration, Phase 58.

Lives in fastapi_service (not agent_core) because it composes the Kill
Switch and (for the customer-intelligence panel) agent_core.customer_history
— agent_core.quotation_followup.* itself stays free of any
fastapi_service import, the same standing boundary Phase 55-57 respected.
"""
from __future__ import annotations

from datetime import date as date_cls
from typing import Any

ALLOWED_ROLES = frozenset({"md", "desk1", "desk2"})


def _require_allowed(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action}")


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def get_dashboard(role: str) -> dict[str, Any]:
    _require_allowed(role, "view the quotation follow-up dashboard")
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store
    from agent_core.quotation_followup.followup_engine import build_followup_dashboard
    from agent_core.quotation_followup.followup_task_store import get_followup_task_store
    from agent_core.quotation_followup.quotation_status_store import get_quotation_status_store
    from agent_core.quotation_followup.report_date import today_ist

    config = get_followup_config_store().get()
    return build_followup_dashboard(config, today_ist(), get_quotation_status_store(), get_followup_task_store())


def get_quotation_detail(quote_no: str, role: str) -> dict[str, Any]:
    _require_allowed(role, "view quotation follow-up detail")
    from agent_core.customer_history.context import build_customer_context
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.quotation_followup import quotation_source
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store
    from agent_core.quotation_followup.followup_task_store import get_followup_task_store
    from agent_core.quotation_followup.quotation_status_store import get_quotation_status_store
    from agent_core.quotation_followup.report_date import today_ist

    quotation = quotation_source.get_quotation(quote_no)
    if quotation is None:
        raise KeyError(f"Unknown quotation: {quote_no}")

    config = get_followup_config_store().get()
    status_record = get_quotation_status_store().get(quote_no)
    validity_date = quotation_source.implied_validity_date(quotation, config.default_validity_days)
    tasks = get_followup_task_store().list_for_quote(quote_no)

    client_name = quotation.get("client_name", quotation.get("client", ""))
    customer_key = compute_customer_key(client_name)
    # Read-only lookup only — Section 1/5: "Do not automatically merge
    # customer identities" / "Do not invent customer intent." This is the
    # exact same aggregation Customer History's own page already exposes,
    # not a new identity or prediction system.
    customer_context = build_customer_context(customer_key) if customer_key else None

    today = today_ist()
    days_to_expiry = (validity_date - today).days if validity_date else None

    return {
        "quotation": quotation,
        "status": status_record.to_dict() if status_record else {"status": "PENDING", "history": []},
        "validity_date": validity_date.isoformat() if validity_date else None,
        "days_to_expiry": days_to_expiry,
        "tasks": [t.to_dict() for t in tasks],
        "customer_context": customer_context,
    }


def draft_followups(role: str) -> dict[str, Any]:
    """MASTER TASK v3, Part 8 — Tender & Quotation Agent. Read-only:
    reuses the exact same "pending, no recorded follow-up within the
    configured window" detection sweep_now() above already uses — no
    new staleness rule, no write, no send."""
    _require_allowed(role, "draft quotation follow-up messages")
    from agent_core.quotation_followup import quotation_source
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store
    from agent_core.quotation_followup.followup_draft import build_quotation_followup_drafts
    from agent_core.quotation_followup.quotation_status_store import get_quotation_status_store
    from agent_core.quotation_followup.report_date import today_ist

    config = get_followup_config_store().get()
    status_store = get_quotation_status_store()
    all_quotations = quotation_source.load_quotations()
    excluded = quotation_source.duplicate_quote_nos(all_quotations)
    candidates = [q for q in all_quotations if q.get("quote_no") not in excluded]

    def is_pending(quote_no: str) -> bool:
        record = status_store.get(quote_no)
        return record is None or record.status == "PENDING"

    drafts = build_quotation_followup_drafts(
        candidates, quotation_source.parse_date, today_ist(), config.auto_task_days_after_send, is_pending
    )
    return {"status": "OK", "drafts": drafts}


def queue_followup_drafts(role: str) -> dict[str, Any]:
    """TEST MODE only — same guarantee as collection_intelligence_
    service.py's own queue_followup_drafts(): no code path to a real
    sender, `to` is the real customer name, never a real address."""
    result = draft_followups(role)  # re-checks the role gate itself
    from agent_core.notifications.test_mode_outbox import send_test_mode

    queued = []
    for d in result["drafts"]:
        record = send_test_mode(channel="email", to=[d["client_name"]], subject=d["subject"], body=d["body"], source="quotation_followup_agent")
        queued.append({"quote_no": d["quote_no"], "client_name": d["client_name"], "outbox_id": record["id"]})
    return {"status": "OK", "queued": queued}


def sweep_now(role: str, username: str) -> dict[str, Any]:
    """Section 6's automated rule — expires stale quotations, creates
    eligible follow-up tasks, and fires internal (never customer-facing)
    notifications. Kill-Switch gated (Section 8), idempotent (Section 2/6:
    a quotation with an already-open task is skipped; an already-expired
    quotation is a real no-op via the status store's own guard), and
    itself gated by `auto_task_creation_enabled` for the TASK-CREATION
    half specifically — the expiry sweep always runs (it is a pure,
    reversible, read-mostly classification), but automatic task creation
    (a real new record with an assigned employee) defaults to off until
    an MD explicitly enables it, matching Section 10's own safety-default
    convention from Phase 57."""
    from agent_core.operations.kill_switch import get_kill_switch

    if get_kill_switch().is_active:
        return {"status": "skipped", "reason": "Automation kill switch is active.", "expired": [], "tasks_created": [], "notifications_sent": []}

    from agent_core.quotation_followup import quotation_source
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store
    from agent_core.quotation_followup.followup_engine import sweep_expire_stale_quotations
    from agent_core.quotation_followup.followup_task_store import get_followup_task_store
    from agent_core.quotation_followup.internal_notifications import push_internal_notification
    from agent_core.quotation_followup.quotation_status_store import get_quotation_status_store
    from agent_core.quotation_followup.report_date import today_ist
    from datetime import timedelta

    config = get_followup_config_store().get()
    today = today_ist()
    status_store = get_quotation_status_store()
    task_store = get_followup_task_store()

    expired = sweep_expire_stale_quotations(config, today, status_store)
    for quote_no in expired:
        q = quotation_source.get_quotation(quote_no)
        push_internal_notification(
            to_desks=["desk1", "desk2"], ntype="quotation_expired",
            title=f"Quotation expired — {q.get('client_name', '') if q else quote_no}",
            message=f"Quotation {quote_no} passed its implied validity date with no recorded response.",
            data={"quote_no": quote_no},
            dedup_key=f"expired:{quote_no}:{today.isoformat()}",
        )

    tasks_created: list[str] = []
    notifications_sent: list[str] = []
    if config.auto_task_creation_enabled:
        all_quotations = quotation_source.load_quotations()
        excluded = quotation_source.duplicate_quote_nos(all_quotations)
        for q in all_quotations:
            quote_no = q.get("quote_no")
            if not quote_no or quote_no in excluded:
                continue
            status_record = status_store.get(quote_no)
            if status_record is not None and status_record.status != "PENDING":
                continue
            quote_date = quotation_source.parse_date(q.get("date"))
            if quote_date is None:
                continue
            if (today - quote_date).days < config.auto_task_days_after_send:
                continue
            if task_store.has_open_task_for_quote(quote_no):
                continue  # Section 2 — never a second task for the same open cycle

            client_name = q.get("client_name", q.get("client", ""))
            due = today + timedelta(days=1)
            task = task_store.create_task(
                quote_no=quote_no, customer_name=client_name, customer_key=None,
                assigned_to="desk1", due_date=due.isoformat(), priority="MEDIUM",
                reason="Automatic — no recorded follow-up within the configured window",
                notes="", requires_external_contact=False,
                username="system", role="md", source="system:auto_rule",
            )
            tasks_created.append(task.task_id)
            notif = push_internal_notification(
                to_desks=["desk1"], ntype="followup_task_created",
                title=f"Follow-up needed — {client_name}",
                message=f"Quotation {quote_no} for {client_name} has no recorded follow-up. A task has been created.",
                data={"quote_no": quote_no, "task_id": task.task_id},
                dedup_key=f"task_created:{quote_no}:{today.isoformat()}",
            )
            if notif:
                notifications_sent.append(notif["id"])

    return {"status": "completed", "expired": expired, "tasks_created": tasks_created, "notifications_sent": notifications_sent}
