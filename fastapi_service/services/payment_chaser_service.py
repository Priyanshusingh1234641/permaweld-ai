"""Payment Chaser — orchestration, MASTER TASK v4, Phase 2.

Lives in fastapi_service (not agent_core), mirroring
collection_intelligence_service.py exactly: this is where RBAC, the
existing Outstanding Intelligence composition, and the TEST MODE outbox
handoff happen. agent_core.collection_intelligence.* itself stays free
of any fastapi_service import.

md/desk3 for viewing/generating drafts (ACCOUNTS_ROLES, same gate the
rest of Payment Collection Intelligence already uses); approve/reject
and dispute-flag changes are md-only, enforced here AND re-enforced at
the Express layer.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md", "desk3"})
DEFAULT_MIN_RISK = "HIGH"


def _require_allowed(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action}")


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def generate_drafts(role: str, username: str, min_risk: str = DEFAULT_MIN_RISK, cooldown_days: int | None = None) -> dict[str, Any]:
    """Builds one payment-chaser draft per eligible, already-priority
    customer (read-only aside from writing the new draft records
    themselves — never sends anything). Skips: customers below
    `min_risk`, customers with a dispute flag, a recent recorded receipt,
    a customer still in its own cooldown window, or a customer that
    already has an undecided draft pending."""
    _require_allowed(role, "generate payment chaser drafts")
    from agent_core.collection_intelligence.chaser_cooldown_store import DEFAULT_COOLDOWN_DAYS, get_chaser_cooldown_store
    from agent_core.collection_intelligence.chaser_eligibility import check_chaser_eligibility
    from agent_core.collection_intelligence.payment_chaser import build_payment_chaser_variants
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

    _RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    cooldown = cooldown_days if cooldown_days is not None else DEFAULT_COOLDOWN_DAYS
    min_rank = _RISK_RANK.get(min_risk, _RISK_RANK[DEFAULT_MIN_RISK])

    outstanding_intel = get_current_outstanding_intelligence(role)
    store = get_payment_chaser_draft_store()

    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for c in outstanding_intel["customers"]:
        risk = c.get("risk")
        if _RISK_RANK.get(risk, -1) < min_rank:
            continue
        client_name = c.get("client")
        total_outstanding = c.get("total_outstanding")
        if not client_name or not isinstance(total_outstanding, (int, float)):
            continue
        customer_key = compute_customer_key(client_name)
        if customer_key and store.has_open_draft_for_customer(customer_key):
            skipped.append({"client_name": client_name, "reason": "draft_already_pending"})
            continue
        eligibility = check_chaser_eligibility(client_name, customer_key, cooldown_days=cooldown)
        if not eligibility["eligible"]:
            skipped.append({"client_name": client_name, "reason": eligibility["reason"]})
            continue
        chaser = build_payment_chaser_variants(client_name, risk, total_outstanding, c.get("overdue_days"))
        record = store.save_draft(chaser, customer_key, created_by=username)
        created.append(record)

    return {"status": "OK", "created": created, "skipped": skipped}


def list_drafts(role: str, status: str | None = None) -> dict[str, Any]:
    _require_allowed(role, "view payment chaser drafts")
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store

    return {"drafts": get_payment_chaser_draft_store().list_all(status)}


def get_draft(draft_id: str, role: str) -> dict[str, Any]:
    _require_allowed(role, "view payment chaser drafts")
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store

    record = get_payment_chaser_draft_store().get(draft_id)
    if record is None:
        raise KeyError(f"no payment chaser draft with id {draft_id!r}")
    return record


def approve_draft(draft_id: str, role: str, username: str, channel: str, language: str) -> dict[str, Any]:
    """md-only. Queues the chosen (language, channel) variant to the
    local TEST MODE outbox — the exact same, structurally send-proof
    helper the existing Collections Agent draft flow already uses — then
    records the per-party cooldown so the next generate pass skips this
    customer until it elapses."""
    _require_md(role, "approve a payment chaser draft")
    if channel not in ("email", "whatsapp"):
        raise ValueError(f"channel must be 'email' or 'whatsapp', got {channel!r}")
    if language not in ("en", "hi"):
        raise ValueError(f"language must be 'en' or 'hi', got {language!r}")

    from agent_core.collection_intelligence.chaser_cooldown_store import get_chaser_cooldown_store
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store
    from agent_core.notifications.test_mode_outbox import send_test_mode

    store = get_payment_chaser_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no payment chaser draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")

    variant_key = f"{language}_{channel}"
    variant = record["chaser"]["variants"][variant_key]
    outbox_record = send_test_mode(
        channel=channel,  # type: ignore[arg-type]
        to=[record["chaser"]["client_name"]],
        subject=variant.get("subject"),
        body=variant["body"],
        source="payment_chaser",
    )
    decided = store.decide(draft_id, "approved", decided_by=username, sent_channel=channel, sent_language=language, outbox_id=outbox_record["id"])

    customer_key = record.get("customer_key")
    if customer_key:
        get_chaser_cooldown_store().record_sent(customer_key)

    from agent_core.integrations.audit_log import record_decision

    record_decision("payment_chaser", draft_id, "approved", username, extra={"channel": channel, "language": language, "outbox_id": outbox_record["id"]})
    return decided


def reject_draft(draft_id: str, role: str, username: str, reason: str | None = None) -> dict[str, Any]:
    _require_md(role, "reject a payment chaser draft")
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store

    store = get_payment_chaser_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no payment chaser draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")
    decided = store.decide(draft_id, "rejected", decided_by=username)

    from agent_core.integrations.audit_log import record_decision

    record_decision("payment_chaser", draft_id, "rejected", username, reason=reason)
    return decided


def set_dispute_flag(role: str, username: str, client_name: str, flagged: bool, reason: str) -> dict[str, Any]:
    _require_md(role, "change a customer's dispute flag")
    from agent_core.collection_intelligence.dispute_flag_store import get_dispute_flag_store
    from agent_core.customer_history.keys import compute_customer_key

    customer_key = compute_customer_key(client_name)
    if not customer_key:
        raise ValueError("client_name is required")
    return get_dispute_flag_store().set_flag(customer_key, client_name, flagged, reason, username).to_dict()


def list_dispute_flags(role: str) -> dict[str, Any]:
    _require_allowed(role, "view dispute flags")
    from agent_core.collection_intelligence.dispute_flag_store import get_dispute_flag_store

    return {"flags": get_dispute_flag_store().list_all()}
