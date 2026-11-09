"""Collections Agent — follow-up message drafts, MASTER TASK v3, Part 8.

Pure functions only — no I/O, no send. Reuses the exact same customer/
risk/amount fields `OutstandingAgent`'s own `collection_priority` already
computes (via `get_current_outstanding_intelligence()`, composed by
`fastapi_service/services/collection_intelligence_service.py`) — never a
new risk calculation. This module only turns an already-identified
priority customer into a plain-language draft message; whether to queue
it anywhere is a separate, explicit decision made by the caller.

DRAFT MODE ONLY, per the task's own explicit instruction: nothing here
sends anything. The "to" field in the draft result is the customer's
real name, NOT a real email/phone number — this app tracks no customer
contact info anywhere (confirmed in DATA_ENTRY_AUDIT.md / the hard "no
customer contact" rule), so there would be nothing real to send to even
if sending were ever wired up. Queuing a draft (see
followup_draft_service.py) only ever writes to the local TEST MODE
outbox (agent_core/notifications/test_mode_outbox.py).
"""
from __future__ import annotations

from typing import Any

# Same risk-rank convention collection_intelligence_service.py's own
# sweep_now() already uses for its auto-task-creation threshold — reused
# here as the default "worth drafting a follow-up for" bar, not a new
# threshold invented for this module.
_RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
DEFAULT_MIN_RISK = "HIGH"


def build_collection_followup_draft(client_name: str, risk: str, total_outstanding: float, overdue_days: int | None = None) -> dict[str, str]:
    """One plain-language payment-reminder draft. Every figure here is
    already-real, already-validated (passed in by the caller from
    collection_priority) — this function only renders text, never
    computes a number. Indian digit grouping (₹X,XX,XXX.XX) reuses
    agent_core.llm.system_prompt.apply_indian_number_grouping() — the
    same helper this session's own SPOT_CHECK_SHEET.md reformat used —
    never a second grouping implementation."""
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    subject = f"Payment Reminder — {client_name}"
    overdue_clause = f", overdue by {overdue_days} day(s)" if overdue_days else ""
    body = (
        f"Dear {client_name},\n\n"
        f"This is a reminder that a payment of Rs {total_outstanding:,.2f} is currently outstanding "
        f"with us{overdue_clause}.\n\n"
        "Kindly arrange payment at the earliest convenience. Please reach out if you have any questions "
        "or would like a statement of account.\n\n"
        "Thank you,\nPermaweld"
    )
    return {"subject": subject, "body": apply_indian_number_grouping(body)}


def build_collection_followup_drafts(
    customers: list[dict[str, Any]], min_risk: str = DEFAULT_MIN_RISK
) -> list[dict[str, Any]]:
    """`customers` is `get_current_outstanding_intelligence()["customers"]`
    verbatim — the same list collection_intelligence_service.py's own
    sweep_now() iterates. Returns one draft per customer at or above
    `min_risk`, each carrying the real client/risk/amount alongside the
    rendered subject/body so a caller never has to re-derive them."""
    min_rank = _RISK_RANK.get(min_risk, _RISK_RANK[DEFAULT_MIN_RISK])
    drafts: list[dict[str, Any]] = []
    for c in customers:
        risk = c.get("risk")
        if _RISK_RANK.get(risk, -1) < min_rank:
            continue
        client_name = c.get("client")
        total_outstanding = c.get("total_outstanding")
        if not client_name or not isinstance(total_outstanding, (int, float)):
            continue
        draft = build_collection_followup_draft(client_name, risk, total_outstanding, c.get("overdue_days"))
        drafts.append({"client_name": client_name, "risk": risk, "total_outstanding": total_outstanding, **draft})
    return drafts
