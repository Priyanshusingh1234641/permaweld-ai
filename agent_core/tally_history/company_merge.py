"""Cross-company voucher overlap resolution — MASTER TASK v3, multi-
company fix, step 3.

The real problem this fixes: unlike master data (name-keyed — see
master_sync.py's override_existing for that different fix), a voucher's
stable key includes amount/party (keys.py's STABLE_FIELDS), so the SAME
real-world transaction recorded in two different company exports for an
overlapping period (confirmed: company 1 "Permaweld Private Limited
(from 1-Apr-24)", data through 2025-07-23; company 2 "Permaweld Private
Limited 2025-2026", data from 2025-04-01) does NOT automatically
collide at storage time — both get appended side by side, silently
double-counting that period's real sales/purchase/etc.

Owner decision: dedupe by the LOOSER natural voucher identity (date +
voucher_no + vch_type, deliberately NOT the full stable key — two
exports of the same real voucher can have cosmetic amount/party-string
differences), prefer company 2 (the newer company) wherever both
exist, and report exactly what overlapped rather than silently
discarding it.
"""
from __future__ import annotations

from typing import Any


def _natural_key(data: dict[str, Any]) -> tuple:
    return (data.get("date"), data.get("voucher_no"), data.get("vch_type"))


def find_voucher_overlap(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pure function — no I/O. `records` is exactly TallyHistoricalStore.
    list_all(entity_type)'s own shape. Groups by (date, voucher_no,
    vch_type); returns one entry per group where 2+ DISTINCT
    source_company values are present — each entry: {"date",
    "voucher_no", "vch_type", "companies": [...], "stable_keys": [...]}.
    A group with only one company (even with multiple records in it,
    e.g. two genuinely different line items under append-only growth)
    is not an overlap and is excluded."""
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for record in records:
        key = _natural_key(record.get("data") or {})
        groups.setdefault(key, []).append(record)

    overlaps = []
    for (date, voucher_no, vch_type), group in groups.items():
        companies = {r["data"].get("source_company") for r in group}
        if len(companies) > 1:
            overlaps.append({
                "date": date,
                "voucher_no": voucher_no,
                "vch_type": vch_type,
                "companies": sorted(c for c in companies if c),
                "stable_keys": [r["stable_record_key"] for r in group],
            })
    return overlaps


def resolve_voucher_overlap(entity_type: str, preferred_company: str, store: Any = None) -> dict[str, Any]:
    """Finds every cross-company overlap in `entity_type` (via
    find_voucher_overlap()) and removes every record in each overlapping
    group whose source_company is NOT `preferred_company` — the newer
    company's version always wins; the older company's version is
    removed from the main store (not quarantined — it is not
    unverified data, it is a confirmed duplicate of a real, still-kept
    voucher). A group where `preferred_company` itself is absent is
    left untouched (nothing to prefer — should not happen when this
    runs right after preferred_company's own full ingestion, but never
    guessed at). Returns a report: {"entity_type", "overlap_count",
    "records_removed", "overlaps": [...]} — "overlaps" lists exactly
    what overlapped, per the owner's explicit "report exactly what
    overlapped" instruction."""
    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()

    records = store.list_all(entity_type)
    overlaps = find_voucher_overlap(records)

    records_by_key = {r["stable_record_key"]: r for r in records}
    keys_to_remove: list[str] = []
    resolved_overlaps = []
    for overlap in overlaps:
        if preferred_company not in overlap["companies"]:
            continue  # nothing to prefer — leave this group untouched
        group_keys_to_remove = [
            key for key in overlap["stable_keys"]
            if records_by_key[key]["data"].get("source_company") != preferred_company
        ]
        keys_to_remove.extend(group_keys_to_remove)
        resolved_overlaps.append({**overlap, "kept_company": preferred_company, "removed_count": len(group_keys_to_remove)})

    removed = store.remove_records(keys_to_remove) if keys_to_remove else 0
    return {
        "entity_type": entity_type,
        "overlap_count": len(resolved_overlaps),
        "records_removed": removed,
        "overlaps": resolved_overlaps,
    }
