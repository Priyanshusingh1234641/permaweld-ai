"""Outstanding Rollup — Phase 74A.

Pure, deterministic aggregation: turns the per-BILL "outstanding" records
TallyHistoricalStore already holds (one row per bill, from Tally's own
"Bills Receivable" report — see utils/tally_connector.py::fetch_outstanding_live
and agent_core/tally_history/normalize.py::normalize_outstanding_rows) into
the same per-CLIENT, 6-ageing-bucket shape utils/outstanding_loader.py's
Sheet 1 already produces from the manually-exported outstanding_data.xlsx.

This module does NOT:
- read or write outstanding_data.xlsx (that loader is untouched)
- read or write TallyHistoricalStore (callers pass in the records; see
  build_outstanding_rollup_from_store() below for the one read-only
  convenience wrapper that does call store.list_all())
- call any Tally connector, network, or customer-identity resolution — the
  canonical_customer_id on each record is already attached at ingestion
  time (agent_core/tally_history/ingestion.py::_attach_canonical_identity())
  and is only ever read here, never recomputed
- switch tool_get_outstanding_intelligence's data source (deliberately
  deferred to a later phase per this phase's own scope)

Bucket boundaries — one explicit, stated assumption this module makes,
because outstanding_data.xlsx's own loader never computes buckets from a
raw day-count; it only reads six ALREADY-split Excel columns whose names
(days_0_30, days_30_60, days_60_90, days_90_180, days_180_360,
days_360_plus — utils/outstanding_loader.py:38-43) imply, but never
encode in code, the half-open day ranges [0,30), [30,60), [60,90),
[90,180), [180,360), [360,inf) this module uses. A bill not yet due
(overdue_days < 0) is clamped to 0 and falls into days_0_30, the same
"not yet overdue, but pending" bucket a brand-new bill would occupy —
no bill is ever silently dropped for being too early.

aging_category's cascade is copied verbatim from
utils/outstanding_loader.py:67-74 (highest non-zero bucket wins, "Normal"
otherwise) — not re-derived, so the label means exactly what it already
means to every existing consumer of that field.
"""
from __future__ import annotations

from typing import Any

_AGEING_BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("days_0_30", 0, 30),
    ("days_30_60", 30, 60),
    ("days_60_90", 60, 90),
    ("days_90_180", 90, 180),
    ("days_180_360", 180, 360),
    ("days_360_plus", 360, None),
)
_BUCKET_FIELD_NAMES: tuple[str, ...] = tuple(name for name, _, _ in _AGEING_BUCKETS)


def _bucket_for(overdue_days: int) -> str:
    """Maps one bill's overdue_days to exactly one of the six bucket field
    names above. A negative value (not yet due) is clamped to 0 — see
    module docstring."""
    days = max(0, overdue_days)
    for name, low, high in _AGEING_BUCKETS:
        if high is None or days < high:
            return name
    return _AGEING_BUCKETS[-1][0]  # unreachable given the None-terminated ladder above, kept for safety


def _aging_category(buckets: dict[str, float]) -> str:
    """Verbatim copy of outstanding_loader.py:67-74's cascade."""
    if buckets.get("days_360_plus", 0) > 0:
        return "Critical (>360 days)"
    if buckets.get("days_180_360", 0) > 0:
        return "High (180-360 days)"
    if buckets.get("days_90_180", 0) > 0:
        return "Medium (90-180 days)"
    if buckets.get("days_60_90", 0) > 0:
        return "Low (60-90 days)"
    return "Normal (<60 days)"


def _group_key(data: dict[str, Any]) -> str:
    """Prefer the already-resolved canonical_customer_id (so two
    differently-spelled party strings for the SAME real customer still
    roll up together); fall back to a normalized party string only when
    identity resolution left it None (MATCH_REVIEW_REQUIRED/UNMATCHED at
    ingestion time) — two distinct unresolved names must never merge."""
    canonical_customer_id = data.get("canonical_customer_id")
    if canonical_customer_id:
        return f"cid:{canonical_customer_id}"
    party = str(data.get("party") or "").strip().lower()
    return f"party:{party}"


def rollup_outstanding_by_customer(outstanding_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pure function — no I/O, no side effects, never mutates its input.

    `outstanding_records` is exactly what
    TallyHistoricalStore.list_all("outstanding") returns: a list of
    {"data": {"party", "ref_no", "pending", "due_date", "overdue_days",
    "canonical_customer_id"}, ...} dicts (normalize_outstanding_rows()'s
    own output shape, tagged with identity by ingestion.py).

    Returns one dict per distinct customer (grouped per _group_key above):
    canonical_customer_id, client_name (first party string seen in that
    group), identity_resolved (bool), total_outstanding, the six bucket
    fields, aging_category, and bill_count — the same field names
    outstanding_loader.py's Sheet 1 already uses for total_outstanding/
    the six buckets/aging_category, so existing consumers of that shape
    need no renaming to read this instead.
    """
    groups: dict[str, dict[str, Any]] = {}

    for record in outstanding_records:
        data = record.get("data") or {}
        key = _group_key(data)
        group = groups.get(key)
        if group is None:
            group = {
                "canonical_customer_id": data.get("canonical_customer_id"),
                "client_name": str(data.get("party") or "").strip(),
                "identity_resolved": bool(data.get("canonical_customer_id")),
                "total_outstanding": 0.0,
                "bill_count": 0,
                **{name: 0.0 for name in _BUCKET_FIELD_NAMES},
            }
            groups[key] = group

        pending = float(data.get("pending") or 0)
        bucket_name = _bucket_for(int(data.get("overdue_days") or 0))

        group["total_outstanding"] += pending
        group[bucket_name] += pending
        group["bill_count"] += 1

    rows = list(groups.values())
    for row in rows:
        row["aging_category"] = _aging_category(row)
    return rows


def build_outstanding_rollup_from_store(store: Any = None) -> list[dict[str, Any]]:
    """The one read-only convenience wrapper that actually touches
    TallyHistoricalStore — calls list_all("outstanding") and hands the
    result to the pure function above. Never writes, never mutates the
    store. `store` is injectable for tests; defaults to the real
    singleton (agent_core.tally_history.store.get_tally_historical_store()).

    dedupe_cross_company_bill_records() — real bug found live,
    2026-12-02 (MD-priority sales reconciliation pass): a company-split
    resync can leave the SAME real bill recorded twice under two
    different company labels (see that function's own docstring)."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_bill_records

    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
    return rollup_outstanding_by_customer(dedupe_cross_company_bill_records(store.list_all("outstanding")))


def _to_float(v: Any) -> float:
    """Tally's own closing_balance comes back as comma-formatted text
    (e.g. "6,906.44") — same parsing utils/sales_loader.py and utils/
    stock_loader.py already use for the same reason."""
    try:
        return float(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return 0.0


def resolve_debtor_creditor_bucket(ledger_parent: str | None, group_index: dict[str, str]) -> str | None:
    """Owner decision (2026-11-05) — real bug found in STEP 2 verification:
    company 2's chart of accounts classifies Sundry Debtors into ~17
    named INDUSTRY sub-groups (Auto, Chemicals, Manufacturing, Metal,
    Mining, Refinery, Thermal Power, ... — confirmed live via
    fetch_groups_live()) and Sundry Creditors into 2 (Fynsea, TRADE
    CREDITORS) — a real, Tally-side, multi-level group hierarchy a
    flat `parent == "Sundry Debtors"` string match completely misses.
    Confirmed live: "Demo Customer 42" (parent="Manufacturing") was
    silently excluded from the app's own ledger-level outstanding
    total — understating real total receivables.

    Walks UP the group hierarchy from a ledger's immediate parent
    group name, using `group_index` (name -> that group's own parent
    name, from TallyHistoricalStore.list_all("group") or
    fetch_groups_live()), until it resolves to "Sundry Debtors",
    "Sundry Creditors", or neither (a ledger under some unrelated
    group, e.g. "Bank Accounts" — returns None, never guessed).
    Bounded to 10 hops so a malformed/circular group graph can never
    infinite-loop; a ledger directly under "Sundry Debtors"/"Sundry
    Creditors" itself (the pre-existing, already-correct case) resolves
    in zero hops."""
    current = ledger_parent
    for _ in range(10):
        if current in ("Sundry Debtors", "Sundry Creditors"):
            return current
        if not current:
            return None
        next_parent = group_index.get(current)
        if not next_parent or next_parent == current:
            return None
        current = next_parent
    return None


def build_ledger_level_outstanding(
    ledger_outstanding_records: list[dict[str, Any]],
    parent: str = "Sundry Debtors",
    group_index: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """MASTER TASK v3 — owner decision: ledger-level is the PRIMARY
    outstanding figure (bill-wise, via rollup_outstanding_by_customer()
    above, is for ageing only — and is currently NOT_AVAILABLE in this
    environment: Tally's "Bills Receivable" report returns a bare empty
    envelope here, confirmed repeatedly this session).

    Pure function — no I/O. `ledger_outstanding_records` is exactly
    TallyHistoricalStore.list_all("ledger_outstanding")'s own shape (one
    record per ledger, data = {name, parent, opening_balance,
    closing_balance, gstin, state, ...} — see utils.tally_connector.
    fetch_ledger_masters_live()'s field list and master_sync.py's own
    Sundry-Debtors/Creditors filter, both now group-hierarchy-aware —
    see resolve_debtor_creditor_bucket() above). Returns one row per
    ledger whose parent RESOLVES to `parent` (default "Sundry Debtors"
    — real customers; pass "Sundry Creditors" for payables instead),
    walking the group hierarchy via `group_index` when the ledger's own
    immediate parent isn't already the bucket name directly (the common
    case for most companies, still handled with zero hops). closing_
    balance is parsed to a real float and zero-balance ledgers are
    excluded (a ledger with nothing outstanding is not a row worth
    showing). `group_index` defaults to {} (pre-existing, flat-match-only
    behavior) when not provided — callers reading from the store should
    always pass the real one; see the _from_store() wrapper below."""
    group_index = group_index or {}
    rows = []
    for record in ledger_outstanding_records:
        data = record.get("data") or {}
        if resolve_debtor_creditor_bucket(data.get("parent"), group_index) != parent:
            continue
        balance = _to_float(data.get("closing_balance"))
        if abs(balance) < 0.01:
            continue
        rows.append({
            "ledger_name": data.get("name"),
            "closing_balance": balance,
            "gstin": data.get("gstin"),
            "state": data.get("state"),
        })
    return rows


def build_ledger_level_outstanding_from_store(store: Any = None, parent: str = "Sundry Debtors") -> list[dict[str, Any]]:
    """Read-only convenience wrapper — calls list_all("ledger_outstanding")
    and list_all("group") (for the group-hierarchy resolver above) and
    hands both to build_ledger_level_outstanding(). `store` is
    injectable for tests; defaults to the real singleton.

    dedupe_cross_company_ledger_records() — real bug found live,
    2026-12-02 (MD-priority payables/receivables reconciliation pass):
    a ledger synced under more than one company (the normal case for
    this company's own history) can carry a real but now-superseded
    nonzero balance under an old company alongside 0/None under the
    current one — summing every record (the old behavior) silently
    added a stale, already-settled balance back in."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records

    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
    group_index = {r["data"]["name"]: r["data"].get("parent") for r in store.list_all("group") if r.get("data", {}).get("name")}
    ledger_records = dedupe_cross_company_ledger_records(store.list_all("ledger_outstanding"))
    return build_ledger_level_outstanding(ledger_records, parent=parent, group_index=group_index)
