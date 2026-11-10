"""Action Firewall — MASTER TASK v4, Phase 7.

Classifies every real mutating action this app can take into exactly
one of three tiers, by a stable string id:

  SAFE — writes only to this app's own draft/review store (RFQ drafts,
  challan drafts, tender drafts, payment-chaser drafts, WhatsApp
  outbound drafts, a manual desk data-entry row). Reversible, internal,
  no customer-facing or Tally-facing effect. No approval required —
  matches how these already behave today.

  CONSEQUENTIAL — touches something real outside this app's own draft
  stores: generates/saves a real quotation PDF, writes a real Stock
  Register row, saves a real tracked tender, queues a real outbound
  message (even gated further by the kill switch/WHATSAPP_ENABLED),
  or executes one of the existing SafeActionType records. Every one of
  these ALREADY requires md approval in the code that implements it
  (ApprovalEngine, or this phase's own draft-store `approve_*`
  functions) — this registry documents that requirement in one place
  and makes it assertable/testable, it does not re-implement the gate.

  FORBIDDEN — a direct Tally write, or a direct payout/bank transfer.
  Neither exists anywhere in this codebase (every real Tally call is
  TALLYREQUEST=Export/EXPORT, never Import; there is no bank-transfer/
  payout/payment-gateway code path at all) — confirmed by the static
  scan in tests/test_phase_v4_action_firewall.py, not merely asserted
  here. `enforce()` raises unconditionally for a forbidden action_id,
  for every role, including md — there is no bypass.
"""
from __future__ import annotations

from enum import Enum


class ActionTier(str, Enum):
    SAFE = "safe"
    CONSEQUENTIAL = "consequential"
    FORBIDDEN = "forbidden"


class ForbiddenActionError(Exception):
    """Raised by enforce() for any FORBIDDEN action_id — never a bypass,
    never role-dependent."""


class UnknownActionError(Exception):
    """Raised by classify()/enforce() for an action_id not in the
    registry — an unrecognized action is never silently treated as
    SAFE; the caller must register it first."""


# ---------------------------------------------------------------------------
# SAFE — writes only to this app's own draft/review stores.
# ---------------------------------------------------------------------------
_SAFE_ACTIONS = frozenset({
    "rfq.save_draft",
    "rfq.reject_draft",
    "payment_chaser.generate_drafts",
    "payment_chaser.reject_draft",
    "payment_chaser.set_dispute_flag",
    "challan.extract",
    "challan.reject_draft",
    "tender.parse",
    "tender.reject_draft",
    "whatsapp_outbound.queue_draft",
    "whatsapp_outbound.reject_draft",
    "whatsapp_inbound.receive",  # the webhook itself only ever creates drafts via the SAFE actions above
    "gem_extension.capture_lead",
    "gem_extension.edit_keywords",
    "data_entry.sales",
    "data_entry.billing",
    "data_entry.stock_in",
    "data_entry.stock_dispatch",
    "data_entry.outstanding_update",
    "data_entry.tender",
})

# ---------------------------------------------------------------------------
# CONSEQUENTIAL — real effect outside this app's own draft stores;
# every one of these already requires md approval in the code that
# implements it today.
# ---------------------------------------------------------------------------
_CONSEQUENTIAL_ACTIONS = frozenset({
    "rfq.approve_draft",  # generates a real quotation PDF via the existing /generate pipeline
    "payment_chaser.approve_draft",  # queues a real (TEST MODE) outbound message + records cooldown
    "challan.approve_draft",  # writes a real row into the Stock Register
    "tender.approve_draft",  # saves a real tracked tender (tenders.json)
    "whatsapp_outbound.approve_draft",  # the one real outbound WhatsApp send path (still blocked by WHATSAPP_ENABLED + kill switch)
    "approval_engine.approve",
    "approval_engine.reject",
    "approval_engine.execute",
    "safe_action.create_internal_task",
    "safe_action.create_review_item",
    "safe_action.generate_report",
    "safe_action.generate_followup_reminder",
    "safe_action.mark_followup_required",
    "safe_action.create_action_draft",
})

# ---------------------------------------------------------------------------
# FORBIDDEN — structurally impossible, not merely blocked by a role
# check. See FORBIDDEN_ACTION_TYPES (agent_core/actions/action_types.py)
# for the pre-existing, narrower set this phase's registry is a superset
# of — never a second, conflicting definition of what's forbidden.
# ---------------------------------------------------------------------------
_FORBIDDEN_ACTIONS = frozenset({
    "tally.write",
    "tally.alter_voucher",
    "tally.create_voucher",
    "tally.delete_voucher",
    "payout.bank_transfer",
    "payout.disburse",
    "payout.direct_payment",
})


def classify(action_id: str) -> ActionTier:
    if action_id in _FORBIDDEN_ACTIONS:
        return ActionTier.FORBIDDEN
    if action_id in _CONSEQUENTIAL_ACTIONS:
        return ActionTier.CONSEQUENTIAL
    if action_id in _SAFE_ACTIONS:
        return ActionTier.SAFE

    from agent_core.actions.action_types import FORBIDDEN_ACTION_TYPES

    if action_id.upper() in FORBIDDEN_ACTION_TYPES:
        return ActionTier.FORBIDDEN

    raise UnknownActionError(f"{action_id!r} is not registered in the action firewall — classify it before use")


def is_forbidden(action_id: str) -> bool:
    try:
        return classify(action_id) is ActionTier.FORBIDDEN
    except UnknownActionError:
        return False  # unknown is reported, not silently treated as forbidden or safe


def enforce(action_id: str) -> None:
    """Raises ForbiddenActionError for any FORBIDDEN action_id,
    regardless of role — call this before any new action is wired up,
    in addition to (never instead of) the real role/approval checks
    each action's own service module already performs."""
    if classify(action_id) is ActionTier.FORBIDDEN:
        raise ForbiddenActionError(f"{action_id!r} is forbidden — no role or approval can ever authorize it")


def all_registered_actions() -> dict[str, ActionTier]:
    registry: dict[str, ActionTier] = {}
    for action_id in _SAFE_ACTIONS:
        registry[action_id] = ActionTier.SAFE
    for action_id in _CONSEQUENTIAL_ACTIONS:
        registry[action_id] = ActionTier.CONSEQUENTIAL
    for action_id in _FORBIDDEN_ACTIONS:
        registry[action_id] = ActionTier.FORBIDDEN
    return registry
