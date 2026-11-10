"""Payment Chaser — eligibility gate, MASTER TASK v4, Phase 2.

Decides whether a given, already risk-identified customer should be
offered a fresh payment-chaser draft at all. Never contacts (drafts for)
a party that:
  1. is currently flagged as disputing a bill (dispute_flag_store), or
  2. has a recent recorded receipt (manual desk3 entry or a real Tally
     Receipt/Payment voucher, via the EXISTING
     collection_intelligence.receipts_source.get_recorded_receipts — no
     new receipt-detection logic), or
  3. is still inside its own per-party cooldown window
     (chaser_cooldown_store) from the last approved reminder.

Pure decision logic only — no I/O beyond the read-only store/receipt
lookups it reuses; never sends or writes anything itself.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

# How far back a recorded receipt counts as "recent" for this purpose —
# a separate, smaller window than the cooldown itself: a customer who
# just paid shouldn't get a reminder even if they were never sent one
# before (cooldown wouldn't catch that case at all).
RECENT_RECEIPT_WINDOW_DAYS = 14


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in (None, "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            dt = datetime.fromisoformat(value) if fmt is None else datetime.strptime(value, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def has_recent_receipt(client_name: str, now: datetime | None = None, window_days: int = RECENT_RECEIPT_WINDOW_DAYS) -> bool:
    """True if any manual or Tally-sourced receipt for this client falls
    within the last `window_days` — reuses the existing, already-real
    receipts_source composition verbatim, never a new lookup."""
    from agent_core.collection_intelligence.receipts_source import get_recorded_receipts

    receipts = get_recorded_receipts(client_name)
    reference = now or datetime.now(timezone.utc)
    cutoff = reference - timedelta(days=window_days)

    for entry in receipts.get("manual_entries", []):
        dt = _parse_date(entry.get("date") or entry.get("saved_at"))
        if dt and dt >= cutoff:
            return True
    for entry in receipts.get("tally_vouchers", []):
        dt = _parse_date(entry.get("date"))
        if dt and dt >= cutoff:
            return True
    return False


def check_chaser_eligibility(
    client_name: str, customer_key: str | None, cooldown_days: int, now: datetime | None = None
) -> dict[str, Any]:
    """Returns {"eligible": bool, "reason": str | None} — `reason` is
    always set when `eligible` is False, so a caller/UI can show WHY a
    customer was skipped rather than silently omitting them."""
    from agent_core.collection_intelligence.chaser_cooldown_store import get_chaser_cooldown_store
    from agent_core.collection_intelligence.dispute_flag_store import get_dispute_flag_store

    if get_dispute_flag_store().is_flagged(customer_key):
        return {"eligible": False, "reason": "dispute_flagged"}
    if has_recent_receipt(client_name, now=now):
        return {"eligible": False, "reason": "recent_receipt"}
    if get_chaser_cooldown_store().is_in_cooldown(customer_key, cooldown_days=cooldown_days, now=now):
        return {"eligible": False, "reason": "in_cooldown"}
    return {"eligible": True, "reason": None}
