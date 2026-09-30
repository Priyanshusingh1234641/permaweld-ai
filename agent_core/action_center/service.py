"""Management Action Center — Phase 38.

Evolves Phase 37's Unified Business Intelligence ("what happened / what
needs attention") into a controlled action workflow:

    Evidence -> Insight -> Recommendation -> Action Proposal -> Human
    Approval -> Safe Execution -> Outcome -> Learning

This module NEVER executes a business side effect itself. It only:
  1. Turns a Phase 37 insight into one or more ActionIntent dicts — a
     PROPOSAL, never an execution (generate_action_intents /
     get_action_center).
  2. Adapts those proposals onto the EXISTING Approval Center
     (agent_core.approval.approval_engine) and EXISTING Safe Action
     Framework (agent_core.actions.safe_action_executor) for approval and
     execution — no parallel approval or execution mechanism is created
     here.

Action types:
  - REVIEW_* (REVIEW_CUSTOMER / REVIEW_OUTSTANDING / REVIEW_QUOTATION /
    REVIEW_STOCK / REVIEW_SALES / REVIEW_DATA_QUALITY / REVIEW_TALLY) —
    always REVIEW_ONLY. No approval, no execution, no side effect — the
    only "action" is opening the real source page (`related_page`), which
    this module reuses from the exact same category->page mapping
    next-app/components/dashboard/business-intelligence-panel.tsx already
    uses (CATEGORY_META).
  - CONTACT_CUSTOMER / CREATE_FOLLOW_UP — the only two action types with a
    genuine, already-existing side-effect capability: creating an internal
    record via agent_core.actions.action_types.SafeActionType
    (GENERATE_FOLLOWUP_REMINDER / CREATE_INTERNAL_TASK respectively).
    Neither one contacts a customer for real — no WhatsApp/SMS/email/CRM
    integration exists in this codebase, so CONTACT_CUSTOMER only ever
    proposes an internal reminder record, worded so it never implies a
    real customer contact happened (Phase 38 Section F).

Identity safety: a customer-specific side-effect action (CONTACT_CUSTOMER)
is only ever proposed when the raw name attached to an insight's evidence
resolves, via a plain EXACT-match lookup
(CustomerIdentityStore.find_by_normalized_name_or_alias — Tier 1/2 only,
never fuzzy, never auto-created), to a real canonical customer record —
which by construction (see agent_core.customer_identity.service) only ever
exists for a VERIFIED identity. A name that only matches a
MATCH_REVIEW_REQUIRED or CONFLICT review candidate, or that matches
nothing at all (UNMATCHED), is never found by this lookup, so it silently
falls through to the safe default: REVIEW_ONLY. No per-category special
casing is needed for the three unsafe states — the safety property is a
structural consequence of only ever reading the canonical-customer half of
the identity store.

Performance: this module never loops every VERIFIED customer through
Customer 360 or Pattern Intelligence — it only ever resolves the bounded
handful of customer names already present in Phase 37's
`what_needs_attention` evidence (typically single digits), one dict lookup
each. See agent_core/business_intelligence/service.py's own module
docstring for why a full-store customer scan is avoided in this codebase.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from agent_core.actions.action_types import SafeActionType

# ---------------------------------------------------------------------------
# Action types
# ---------------------------------------------------------------------------
REVIEW_ONLY_ACTION_TYPES = (
    "REVIEW_CUSTOMER",
    "REVIEW_OUTSTANDING",
    "REVIEW_QUOTATION",
    "REVIEW_STOCK",
    "REVIEW_SALES",
    "REVIEW_DATA_QUALITY",
    "REVIEW_TALLY",
)
SIDE_EFFECT_ACTION_TYPES = ("CONTACT_CUSTOMER", "CREATE_FOLLOW_UP")

# Same category -> page mapping business-intelligence-panel.tsx already
# uses (CATEGORY_META) — not a second, possibly-diverging copy of routing
# knowledge, just this module's own read of the same real pages.
_CATEGORY_TO_REVIEW_ACTION: dict[str, tuple[str, str]] = {
    "REVENUE_SALES_ATTENTION": ("REVIEW_SALES", "/sales-intelligence"),
    "OUTSTANDING_CASH_ATTENTION": ("REVIEW_OUTSTANDING", "/outstanding"),
    "CUSTOMER_ATTENTION": ("REVIEW_CUSTOMER", "/recommendations"),
    "QUOTATION_ATTENTION": ("REVIEW_QUOTATION", "/quotations"),
    "STOCK_ATTENTION": ("REVIEW_STOCK", "/stock-intelligence"),
    "DATA_QUALITY_ATTENTION": ("REVIEW_DATA_QUALITY", "/customer-identity"),
    "TALLY_ATTENTION": ("REVIEW_TALLY", "/tally-connect"),
    "BUSINESS_PERFORMANCE_ATTENTION": ("REVIEW_SALES", "/sales-intelligence"),  # Phase 60
}

_SIDE_EFFECT_SAFE_ACTION_TYPE = {
    "CONTACT_CUSTOMER": SafeActionType.GENERATE_FOLLOWUP_REMINDER.value,
    "CREATE_FOLLOW_UP": SafeActionType.CREATE_INTERNAL_TASK.value,
}

_SEVERITY_TO_RISK = {"CRITICAL": "critical", "HIGH": "high", "MEDIUM": "medium", "LOW": "low"}
# Escalation-worthy severities — the only ones that ever get a side-effect
# action proposed alongside their REVIEW_ONLY action. Reuses the exact same
# CRITICAL/HIGH tier Phase 37 already assigns via each source agent's own
# existing risk classification — no new threshold invented here.
_SIDE_EFFECT_SEVERITIES = ("CRITICAL", "HIGH")

ALLOWED_ROLES = ("md",)


class UnauthorizedActionCenterError(Exception):
    pass


class ReviewOnlyActionError(Exception):
    """Raised when approve/reject/execute is attempted on a REVIEW_ONLY
    action — no approval is ever implied or possible for these."""


class ActionNotFoundError(Exception):
    """The action_id does not correspond to any currently-generated action
    intent — most often because its source insight has since resolved."""


def _require_md(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedActionCenterError(f"role {role!r} is not permitted to access the Action Center (md only)")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stable_action_id(action_type: str, source_insight_id: str) -> str:
    """Deterministic — the same insight + action_type always yields the
    same action_id across requests, so approve/reject/execute (issued
    against a freshly regenerated list) target the exact same underlying
    ApprovalRecord as the one a prior GET showed the user."""
    raw = f"{action_type}|{source_insight_id}"
    return "act_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _recommendation_reference_id(existing_ref: dict[str, Any] | None) -> str | None:
    if not existing_ref:
        return None
    raw = f"{existing_ref.get('source', '')}|{existing_ref.get('recommendation', '')}"
    return "rec_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _risk_from_severity(severity: str | None) -> str:
    # No severity (e.g. Tally's "not connected" insight) is treated as the
    # least urgent bucket — never fabricated as CRITICAL/HIGH.
    return _SEVERITY_TO_RISK.get((severity or "").upper(), "low")


def _resolve_verified_customer(raw_name: str | None, store: Any) -> Any:
    """Thin delegate — Phase 40 moved the real, safety-critical lookup to
    agent_core.customer_identity.lookup.resolve_verified_customer_by_name
    so agent_core.business_intelligence's stable-identity layer can reuse
    the exact same function rather than a second copy. Behavior unchanged."""
    from agent_core.customer_identity.lookup import resolve_verified_customer_by_name

    return resolve_verified_customer_by_name(raw_name, store)


def _base_fields(insight: dict[str, Any], action_type: str) -> dict[str, Any]:
    source_insight_id = insight["insight_id"]
    existing_ref = insight.get("existing_recommendation_reference")
    return {
        "action_id": _stable_action_id(action_type, source_insight_id),
        "action_type": action_type,
        "source_insight_id": source_insight_id,
        # Phase 40 — the human-readable canonical key behind source_insight_id
        # (agent_core.business_intelligence.identity), carried through so the
        # persisted action record can migrate/verify identity without
        # re-running Business Intelligence — see action_store.py's
        # migrate-legacy-record logic.
        "source_issue_key": insight.get("issue_key"),
        "source_recommendation_id": _recommendation_reference_id(existing_ref),
        "source_recommendation_reference": existing_ref,
        "source_modules": list(insight.get("source_modules") or []),
        "canonical_customer_id": None,
        "customer_display_name": None,
        "required_role": "md",
        "risk_level": _risk_from_severity(insight.get("severity")),
        "data_quality": insight.get("data_quality"),
        "created_at": _now(),
    }


def _review_intent(insight: dict[str, Any], action_type: str, related_page: str) -> dict[str, Any]:
    fields = _base_fields(insight, action_type)
    fields.update(
        {
            "title": f"Review: {insight['title']}",
            "reason": insight["summary"],
            "approval_required": False,
            "execution_status": "REVIEW_ONLY",
            "safe_action_type": None,
            "related_page": related_page,
        }
    )
    return fields


def _contact_customer_intent(insight: dict[str, Any], canonical_record: Any, related_page: str) -> dict[str, Any]:
    fields = _base_fields(insight, "CONTACT_CUSTOMER")
    fields.update(
        {
            "title": f"Create a follow-up reminder to contact {canonical_record.display_name}",
            "reason": insight["summary"],
            "canonical_customer_id": canonical_record.canonical_customer_id,
            "customer_display_name": canonical_record.display_name,
            "approval_required": True,
            "execution_status": "PROPOSED",
            "safe_action_type": _SIDE_EFFECT_SAFE_ACTION_TYPE["CONTACT_CUSTOMER"],
            "related_page": related_page,
        }
    )
    return fields


def _follow_up_intent(insight: dict[str, Any], related_page: str) -> dict[str, Any]:
    fields = _base_fields(insight, "CREATE_FOLLOW_UP")
    fields.update(
        {
            "title": f"Create an internal follow-up task: {insight['title']}",
            "reason": insight["summary"],
            "approval_required": True,
            "execution_status": "PROPOSED",
            "safe_action_type": _SIDE_EFFECT_SAFE_ACTION_TYPE["CREATE_FOLLOW_UP"],
            "related_page": related_page,
        }
    )
    return fields


def _intents_for_insight(insight: dict[str, Any], store: Any) -> list[dict[str, Any]]:
    mapping = _CATEGORY_TO_REVIEW_ACTION.get(insight.get("category"))
    if mapping is None:
        return []  # unknown/unsupported category — never invent an action for it
    review_action_type, related_page = mapping
    intents = [_review_intent(insight, review_action_type, related_page)]

    severity = (insight.get("severity") or "").upper()
    if severity in _SIDE_EFFECT_SEVERITIES:
        evidence = insight.get("evidence")
        raw_name = evidence.get("client") if isinstance(evidence, dict) else None
        canonical = _resolve_verified_customer(raw_name, store)
        if canonical is not None:
            intents.append(_contact_customer_intent(insight, canonical, related_page))
        intents.append(_follow_up_intent(insight, related_page))

    return intents


def generate_action_intents(bi_result: dict[str, Any], store: Any = None) -> list[dict[str, Any]]:
    """Pure proposal generation — never executes anything, never creates an
    ApprovalRecord. `bi_result` is Phase 37's own
    unified_business_intelligence()/management_business_intelligence()
    output, passed in by the caller exactly like
    fastapi_service/routers/business_intelligence.py already threads
    quotation_summary/recommendation_feed into that layer — this module
    never recomputes Business Intelligence itself."""
    if store is None:
        from agent_core.customer_identity.store import get_customer_identity_store

        store = get_customer_identity_store()

    insights = bi_result.get("what_needs_attention") or bi_result.get("insights") or []
    intents: list[dict[str, Any]] = []
    for insight in insights:
        intents.extend(_intents_for_insight(insight, store))
    return intents


# ---------------------------------------------------------------------------
# Lifecycle — a thin read-only mapping over the EXISTING ApprovalState
# machine (agent_core.approval.approval_models.ApprovalState). Phase 38/39
# introduce no parallel state machine; PROPOSED/PENDING_APPROVAL/APPROVED/
# EXECUTED/REJECTED/FAILED/CANCELLED/REVIEW_ONLY are labels over that real
# (now durable — see agent_core.approval.approval_store) state, never a
# second source of truth.
# ---------------------------------------------------------------------------
def _lifecycle_status(action_id: str, approval_required: bool, engine: Any = None) -> tuple[str, dict[str, Any] | None]:
    if not approval_required:
        return "REVIEW_ONLY", None

    from agent_core.approval.approval_engine import ApprovalNotFoundError, get_approval_engine
    from agent_core.approval.approval_models import ApprovalState

    engine = engine or get_approval_engine()
    try:
        record = engine.get(action_id)
    except ApprovalNotFoundError:
        return "PROPOSED", None

    mapping = {
        ApprovalState.PENDING: "PENDING_APPROVAL",
        ApprovalState.UNDER_REVIEW: "PENDING_APPROVAL",
        ApprovalState.APPROVED: "APPROVED",
        ApprovalState.EXECUTED: "EXECUTED",
        ApprovalState.REJECTED: "REJECTED",
        ApprovalState.EXPIRED: "CANCELLED",
        ApprovalState.FAILED: "FAILED",
    }
    return mapping[record.state], record.to_dict()


def _default_action_store() -> Any:
    from agent_core.action_center.action_store import get_action_record_store

    return get_action_record_store()


def get_action_center(
    bi_result: dict[str, Any],
    role: str = "md",
    store: Any = None,
    engine: Any = None,
    kill_switch: Any = None,
    action_store: Any = None,
) -> dict[str, Any]:
    """Phase 39: reads persisted action state (agent_core.action_center.
    action_store), not just the ephemeral regeneration Phase 38 used alone.
    Every currently-generated proposal is upserted (create-if-new; a
    decided record is left untouched — see action_store.py), then EVERY
    persisted record is listed and labeled ACTIVE (its source insight is
    present in this response) or HISTORICAL (it isn't, most often because
    the underlying issue resolved) — so an approved/executed action no
    longer disappears from the list just because its insight resolved
    (Phase 38's known limitation, closed here)."""
    _require_md(role)
    from agent_core.operations.kill_switch import get_kill_switch

    action_store = action_store or _default_action_store()

    intents = generate_action_intents(bi_result, store=store)
    active_ids: set[str] = set()
    for intent in intents:
        action_store.upsert_proposal(intent)
        active_ids.add(intent["action_id"])

    actions: list[dict[str, Any]] = []
    for record in action_store.list_all():
        status, approval = _lifecycle_status(record["action_id"], bool(record.get("approval_required")), engine=engine)
        if status != record.get("status"):
            action_store.mark_status(record["action_id"], status)
        actions.append(
            {
                **record,
                "execution_status": status,
                "approval": approval,
                "source_status": "ACTIVE" if record["action_id"] in active_ids else "HISTORICAL",
            }
        )
    actions.sort(key=lambda a: a.get("created_at") or "", reverse=True)

    counts_by_status: dict[str, int] = {}
    for a in actions:
        counts_by_status[a["execution_status"]] = counts_by_status.get(a["execution_status"], 0) + 1

    return {
        "generated_at": _now(),
        "actions": actions,
        "total_actions": len(actions),
        "counts_by_status": counts_by_status,
        "kill_switch_active": (kill_switch or get_kill_switch()).is_active,
    }


# ---------------------------------------------------------------------------
# Approval / execution adapters — every mutation goes through the EXISTING
# ApprovalEngine / SafeActionExecutor. This module creates an
# ApprovalCandidate with candidate_id == action_id (so approval_id ==
# action_id, a clean 1:1 mapping — see ApprovalRecord.__post_init__),
# never a second id space.
# ---------------------------------------------------------------------------
def _build_candidate(intent: dict[str, Any]):
    from agent_core.approvals.approval_candidate import ApprovalCandidate
    from agent_core.approvals.approval_types import RiskCategory

    return ApprovalCandidate(
        event_id=intent["source_insight_id"],
        recommended_action=intent["title"],
        risk_level=RiskCategory(intent["risk_level"]),
        reason=intent["reason"],
        supporting_agents=intent["source_modules"],
        candidate_id=intent["action_id"],
    )


def approve_action(
    intent: dict[str, Any], username: str, role: str, note: str | None = None, engine: Any = None, action_store: Any = None
) -> dict[str, Any]:
    if intent["execution_status"] == "REVIEW_ONLY" or not intent["approval_required"]:
        raise ReviewOnlyActionError(f"{intent['action_id']} is REVIEW_ONLY — it never requires or accepts approval.")

    action_store = action_store or _default_action_store()
    action_store.upsert_proposal(intent)  # guarantees the durable row exists before recording a decision on it

    from agent_core.approval.approval_engine import get_approval_engine

    engine = engine or get_approval_engine()
    engine.create(_build_candidate(intent), data_quality=intent.get("data_quality"))
    record = engine.approve(intent["action_id"], username, role, note=note)
    action_store.mark_status(intent["action_id"], "APPROVED")
    return record.to_dict()


def reject_action(
    intent: dict[str, Any], username: str, role: str, note: str | None = None, engine: Any = None, action_store: Any = None
) -> dict[str, Any]:
    if intent["execution_status"] == "REVIEW_ONLY" or not intent["approval_required"]:
        raise ReviewOnlyActionError(f"{intent['action_id']} is REVIEW_ONLY — it never requires or accepts approval.")

    action_store = action_store or _default_action_store()
    action_store.upsert_proposal(intent)

    from agent_core.approval.approval_engine import get_approval_engine

    engine = engine or get_approval_engine()
    engine.create(_build_candidate(intent), data_quality=intent.get("data_quality"))
    record = engine.reject(intent["action_id"], username, role, note=note)
    action_store.mark_status(intent["action_id"], "REJECTED", failure_reason=note)
    return record.to_dict()


def execute_action(
    intent: dict[str, Any],
    role: str,
    idempotency_key: str | None = None,
    executor: Any = None,
    engine: Any = None,
    action_store: Any = None,
) -> dict[str, Any]:
    if intent["execution_status"] == "REVIEW_ONLY" or not intent["approval_required"]:
        raise ReviewOnlyActionError(f"{intent['action_id']} is REVIEW_ONLY — nothing to execute.")

    action_store = action_store or _default_action_store()
    action_store.upsert_proposal(intent)

    from agent_core.actions.safe_action_executor import get_safe_action_executor

    executor = executor or get_safe_action_executor()
    exec_record = executor.execute(
        approval_id=intent["action_id"],
        action_type_value=intent["safe_action_type"],
        executed_by_role=role,
        idempotency_key=idempotency_key,
    )
    result = exec_record.to_dict()

    # The authoritative post-attempt status is re-derived from the
    # ApprovalEngine (unchanged by a blocked attempt — e.g. still APPROVED
    # after a kill-switch-blocked execute, correctly allowing a later
    # retry), not hand-mapped from the executor's own separate vocabulary.
    status, _ = _lifecycle_status(intent["action_id"], approval_required=True, engine=engine)
    action_store.mark_status(
        intent["action_id"],
        status,
        execution_result=result.get("result_summary") or None,
        failure_reason=result.get("error"),
    )
    return result


def find_intent(bi_result: dict[str, Any], action_id: str, store: Any = None, action_store: Any = None) -> dict[str, Any]:
    for intent in generate_action_intents(bi_result, store=store):
        if intent["action_id"] == action_id:
            return intent

    # Not among the freshly-regenerated (ACTIVE) proposals — fall back to a
    # persisted (possibly HISTORICAL) record, so a decision already in
    # flight, or a historical action's real state, remains reachable even
    # after its source insight resolves. Reconstructed, never re-derived —
    # canonical_customer_id and every other field come from the frozen
    # persisted row, never a fresh identity resolution (Section Q).
    action_store = action_store or _default_action_store()
    record = action_store.get(action_id)
    if record is not None:
        return {**record, "execution_status": record["status"]}

    raise ActionNotFoundError(
        f"No action with id {action_id!r} — it was never proposed, or its source insight resolved before any decision was recorded on it."
    )
