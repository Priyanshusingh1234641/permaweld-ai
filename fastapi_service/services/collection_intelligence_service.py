"""Payment Collection Intelligence — orchestration, Phase 59.

Lives in fastapi_service (not agent_core), mirroring
fastapi_service/services/quotation_followup_service.py exactly: this is
where the Kill Switch, customer_history composition, and
agent_core.outstanding_intelligence composition happen.
agent_core.collection_intelligence.* itself stays free of any
fastapi_service import.

md/desk3 only — the same real RBAC gate the existing Outstanding page and
agent_core/outstanding_intelligence/outstanding_intelligence_service.py
already use (ACCOUNTS_ROLES). This module never broadens that gate.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md", "desk3"})

_RISK_TO_TASK_PRIORITY = {"CRITICAL": "HIGH", "HIGH": "HIGH", "MEDIUM": "MEDIUM", "LOW": "LOW"}
_RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def _require_allowed(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action}")


def get_dashboard(role: str) -> dict[str, Any]:
    """Section 2/6 — built entirely on the EXISTING Outstanding Intelligence
    composition (collection priority, risk, aging — never recomputed here)
    plus this phase's own new, additive layers: near-term cash visibility
    and per-customer open-collection-task status."""
    _require_allowed(role, "view the collection intelligence dashboard")
    from agent_core.collection_intelligence.cash_visibility import compute_near_term_cash_visibility
    from agent_core.collection_intelligence.collection_config_store import get_collection_config_store
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
        get_current_outstanding_intelligence,
    )
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store
    from agent_core.quotation_followup.report_date import today_ist

    outstanding_intel = get_current_outstanding_intelligence(role)
    task_store = get_followup_task_store()

    priorities: list[dict[str, Any]] = []
    for c in outstanding_intel["customers"]:
        customer_key = compute_customer_key(c["client"])
        priorities.append({
            **c,
            "customer_key": customer_key,
            "has_open_collection_task": bool(customer_key) and task_store.has_open_task_for_customer(customer_key, COLLECTION_TASK),
        })

    cash_visibility = compute_near_term_cash_visibility(today_ist())

    # Outstanding freshness comes from the Tally bill sync, not from a
    # file's ingestion record — changed 2026-12-06. outstanding_data.xlsx
    # was archived on 2026-11-05, so this reported a stale "29 September
    # 2026" date on collection answers built from current Tally data.
    from agent_core.llm.tools import _outstanding_freshness

    outstanding_freshness = _outstanding_freshness()

    return {
        "generated_for_date": today_ist().isoformat(),
        "collection_priorities": priorities,
        "number_of_customers_with_outstanding": len(priorities),
        "cash_visibility": cash_visibility,
        "outstanding_freshness": outstanding_freshness,
        "config": get_collection_config_store().get().to_dict(),
        "data_authority_note": outstanding_intel["data_authority_note"],
    }


def get_customer_receipts(client_name: str, role: str) -> dict[str, Any]:
    _require_allowed(role, "view recorded receipts")
    from agent_core.collection_intelligence.receipts_source import get_recorded_receipts

    return get_recorded_receipts(client_name)


def list_collection_tasks(role: str) -> dict[str, Any]:
    _require_allowed(role, "view collection follow-up tasks")
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store

    tasks = [t for t in get_followup_task_store().list_all() if t.task_type == COLLECTION_TASK]
    return {"tasks": [t.to_dict() for t in tasks]}


def create_collection_task(
    *, role: str, username: str, customer_name: str, customer_key: str | None, assigned_to: str,
    due_date: str, priority: str, reason: str, notes: str, related_reference: str | None, related_amount: float | None,
) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store

    task = get_followup_task_store().create_task(
        quote_no=None, customer_name=customer_name, customer_key=customer_key, assigned_to=assigned_to,
        due_date=due_date, priority=priority, reason=reason, notes=notes, requires_external_contact=False,
        username=username, role=role, source="manual", task_type=COLLECTION_TASK,
        related_reference=related_reference, related_amount=related_amount,
    )
    return task.to_dict()


def update_collection_task(task_id: str, role: str, username: str, **changes: Any) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store

    store = get_followup_task_store()
    existing = store.get(task_id)
    if existing is None or existing.task_type != COLLECTION_TASK:
        raise KeyError(f"Unknown collection task: {task_id}")
    task = store.update_task(task_id, username, role, **changes)
    return task.to_dict()


def draft_followups(role: str) -> dict[str, Any]:
    """MASTER TASK v3, Part 8 — Collections Agent. Read-only: reuses the
    exact same real customer/risk/amount fields `get_current_outstanding_
    intelligence()` already composes (the SAME list sweep_now() above
    iterates) — no new risk calculation, no write, no send."""
    _require_allowed(role, "draft collection follow-up messages")
    from agent_core.collection_intelligence.followup_draft import build_collection_followup_drafts
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
        get_current_outstanding_intelligence,
    )

    outstanding_intel = get_current_outstanding_intelligence(role)
    drafts = build_collection_followup_drafts(outstanding_intel["customers"])
    return {"status": "OK", "drafts": drafts}


def queue_followup_drafts(role: str) -> dict[str, Any]:
    """TEST MODE only — queues each draft to the local outbox via
    agent_core.notifications.test_mode_outbox.send_test_mode(). Never a
    real send: that module has no code path to one. `to` is the real
    customer NAME, not a real email/phone — this app tracks no customer
    contact info anywhere, so there is nothing real to send to even if a
    send path existed."""
    result = draft_followups(role)  # re-checks the role gate itself
    from agent_core.notifications.test_mode_outbox import send_test_mode

    queued = []
    for d in result["drafts"]:
        record = send_test_mode(channel="email", to=[d["client_name"]], subject=d["subject"], body=d["body"], source="collections_agent")
        queued.append({"client_name": d["client_name"], "outbox_id": record["id"]})
    return {"status": "OK", "queued": queued}


def sweep_now(role: str, username: str) -> dict[str, Any]:
    """Section 8's automated rule. Kill-Switch gated. The task-creation
    loop only ever runs when `auto_task_creation_enabled` is true (default
    false) — with the default config this call is a pure, side-effect-free
    read, matching Section 8's "disabled by default" requirement exactly.
    Idempotent: has_open_task_for_customer() skips any customer that
    already has an open collection task, so a missed tick, a restart, or
    two overlapping ticks can never duplicate a task."""
    from agent_core.operations.kill_switch import get_kill_switch

    if get_kill_switch().is_active:
        return {"status": "skipped", "reason": "Automation kill switch is active.", "tasks_created": [], "notifications_sent": []}

    from agent_core.collection_intelligence.collection_config_store import get_collection_config_store
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
        get_current_outstanding_intelligence,
    )
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store
    from agent_core.quotation_followup.internal_notifications import push_internal_notification
    from agent_core.quotation_followup.report_date import today_ist
    from datetime import timedelta

    config = get_collection_config_store().get()
    tasks_created: list[str] = []
    notifications_sent: list[str] = []

    if not config.auto_task_creation_enabled:
        return {"status": "completed", "tasks_created": tasks_created, "notifications_sent": notifications_sent}

    today = today_ist()
    task_store = get_followup_task_store()
    min_rank = _RISK_RANK.get(config.auto_task_min_risk, _RISK_RANK["HIGH"])

    outstanding_intel = get_current_outstanding_intelligence("md")
    for c in outstanding_intel["customers"]:
        risk = c.get("risk")
        if _RISK_RANK.get(risk, -1) < min_rank:
            continue
        client_name = c["client"]
        customer_key = compute_customer_key(client_name)
        if not customer_key:
            continue
        if task_store.has_open_task_for_customer(customer_key, COLLECTION_TASK):
            continue  # already has an open follow-up cycle — never a second task

        due = today + timedelta(days=config.default_task_due_in_days)
        task = task_store.create_task(
            quote_no=None, customer_name=client_name, customer_key=customer_key,
            assigned_to="desk3", due_date=due.isoformat(), priority=_RISK_TO_TASK_PRIORITY.get(risk, "MEDIUM"),
            reason=f"Automatic — {risk} collection risk, outstanding {c.get('total_outstanding')}",
            notes="", requires_external_contact=False, username="system", role="md",
            source="system:auto_rule", task_type=COLLECTION_TASK,
            related_reference=None, related_amount=c.get("total_outstanding"),
        )
        tasks_created.append(task.task_id)
        notif = push_internal_notification(
            to_desks=["desk3"], ntype="collection_task_created",
            title=f"Collection follow-up needed — {client_name}",
            message=f"{client_name} is at {risk} collection risk with no open follow-up. A task has been created.",
            data={"customer_key": customer_key, "task_id": task.task_id},
            dedup_key=f"collection_task:{customer_key}:{today.isoformat()}",
            from_desk="collection_intelligence", id_prefix="COL",
        )
        if notif:
            notifications_sent.append(notif["id"])

    return {"status": "completed", "tasks_created": tasks_created, "notifications_sent": notifications_sent}
