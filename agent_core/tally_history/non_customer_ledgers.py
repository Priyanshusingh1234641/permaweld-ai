"""Non-customer ledger exclusion — Complete TallyPrime Data Extraction
phase, Task 3 (canonical customer identity hygiene).

Problem found this phase: agent_core.tally_history.ingestion._attach_
canonical_identity() calls resolve_or_create_canonical_customer() for
EVERY non-blank `party` field on a Receipt/Payment/Journal/Contra record
— including bank and cash ledgers (e.g. "Demo Customer 52", "Demo Customer 44"),
which are the "party" on a bank-to-bank transfer or a cash payment, not a
real customer. 7 of 299 real distinct parties across those four voucher
types were confirmed, by direct inspection, to be bank/cash ledgers —
each one silently became its own fabricated "canonical customer" record
in the real, shared customer_identity_store.json.

Fix (additive, forward-only, never touches existing data): before
calling resolve_or_create_canonical_customer(), check whether the party
name is a REAL ledger whose own Tally group ($Parent, from the already-
extracted ledger_master entity type) is a known non-customer group —
never a keyword guess on the party STRING itself (a real customer could
coincidentally have "bank" in its name; a guess on text would risk
excluding a real customer). All 7 real bank/cash parties found this
phase were confirmed, by direct inspection, to roll up to exactly one of
the four groups below — Tally's own standard chart-of-accounts groups,
not invented here.

Existing records are NEVER deleted, merged, or rewritten here — see
this phase's report for the separate, read-only identification of
already-created non-customer canonical records, left for the user to
decide on.
"""
from __future__ import annotations

from typing import Any

# Real Tally group names (from the live "group" master collection,
# utils.tally_connector.fetch_groups_live()) confirmed to hold the 7 real
# bank/cash ledgers found this phase. Deliberately NOT "Loans (Liability)"
# or any other group — scoped exactly to bank/cash, per the explicit task.
NON_CUSTOMER_LEDGER_GROUPS: frozenset[str] = frozenset({
    "Bank Accounts",
    "Bank OD A/c",
    "Cash-in-hand",
    "FD Axis Bank",
    # Added 2026-12-04 — "Permaweld Mumbai A/c" (our own branch bank
    # ledger) was found misclassified as a customer; confirmed via a
    # live ledger_master refresh to roll up to this real Tally group,
    # not a guess. Branch/divisional ledgers are internal, never customers.
    "Branch / Divisions",
})


def build_non_customer_ledger_names(ledger_master_data_rows: list[dict[str, Any]]) -> set[str]:
    """`ledger_master_data_rows`: the `data` dicts from TallyHistoricalStore.
    list_all("ledger_master") (or any list of {"name", "parent", ...}
    dicts with the same shape) — never the raw store-record wrapper."""
    names: set[str] = set()
    for row in ledger_master_data_rows:
        if row.get("parent") in NON_CUSTOMER_LEDGER_GROUPS:
            name = row.get("name")
            if name:
                names.add(name)
    return names


def load_non_customer_ledger_names_from_store() -> set[str]:
    """Read-only convenience wrapper — the real, live ledger_master
    extraction this phase already captured. Returns an empty set (never
    raises) if the store or that entity type isn't available yet, so a
    ledger_master extraction gap degrades to "nothing excluded" rather
    than blocking ingestion."""
    try:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
        rows = [r["data"] for r in store.list_all("ledger_master")]
        return build_non_customer_ledger_names(rows)
    except Exception:
        return set()
