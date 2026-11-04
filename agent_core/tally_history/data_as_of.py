"""Tally "data as of" date — MASTER TASK v3.

Owner decision (2026-11-04): this app's Tally source is a scheduled
backup copy (TallyPrime EDU, "Permaweld Private Limited (from
1-Apr-24)") whose real last voucher is 2025-07-23 — the live office
Tally comes later. Every place that shows Tally-sourced figures must
say how current the data actually is, and that date must be DERIVED
from the real data every time, never hardcoded — if the source is ever
pointed at a fresher company (only TALLY_COMPANY changes), this value
updates on its own with no code change anywhere that displays it.

get_tally_data_as_of_date() is the one function every consumer (the
Data Accuracy page, the dashboard, JARVIS, reports, SPOT_CHECK_SHEET)
should call — never recomputed ad hoc, so there is exactly one
definition of "how current is our data" in this app.
"""
from __future__ import annotations

from agent_core.tally_history.store import get_tally_historical_store

# Every voucher-shaped entity type — the full set a real business
# transaction can appear under. Master data (ledger_master, stock_item_
# master, company, ...) and point-in-time snapshots (stock, stock_item_
# current, ledger_outstanding, outstanding) are deliberately excluded:
# a snapshot's own "as of" date reflects when it was READ, not a real
# business event date, so including it would make this answer "when did
# we last ask Tally a question" rather than "what is the latest real
# transaction Tally actually has."
_VOUCHER_ENTITY_TYPES = (
    "sales", "purchase", "receipt", "payment", "journal", "contra",
    "sales_return", "purchase_return",
)


def get_tally_data_as_of_date() -> str | None:
    """The latest voucher date (ISO "YYYY-MM-DD") across every voucher-
    shaped entity type in the historical store. Returns None if the
    store has no voucher records at all (a genuinely empty store, or
    Tally never successfully synced) — callers must treat None as "no
    data date to show," never substitute today's date or an empty
    string, since either would silently claim freshness that doesn't
    exist."""
    store = get_tally_historical_store()
    latest: str | None = None
    for entity_type in _VOUCHER_ENTITY_TYPES:
        for record in store.list_all(entity_type):
            date = record["data"].get("date")
            if date and (latest is None or date > latest):
                latest = date
    return latest
