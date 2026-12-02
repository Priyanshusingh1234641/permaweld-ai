"""Cross-company voucher duplicate collapsing — MD-priority sales
reconciliation pass, 2026-12-02.

Real bug found live while reconciling sales against Tally's own Sales
Register: a force_full resync after the company-split .env fix
surfaced the SAME real voucher recorded TWICE in the historical store
— once under the old company ("Permaweld Private Limited 2025-2026")
from before the split, once under the new one ("Permaweld Private
Limited 2026-27") from the resync — because the party LEDGER's own
display name changed slightly across the split (confirmed live:
"VALV TECHNOLOGIES PRIVATE LIMITED" -> "VALV TECHNOLOGIES PRIVATE
LIMITED Dr"; "SEG Automotive India Pvt Ltd" -> "SEG Automotive India
Pvt Ltd- Krishnagiri" — never a fixed/predictable suffix, so the party
name itself cannot be normalized away at ingestion time).

Every voucher-shaped entity's stable key (agent_core.tally_history.
keys.STABLE_FIELDS) includes `party` BY DESIGN — documented there as
the correct behavior for a genuine Tally rename (no GUID is exposed by
the XML feed, so "same voucher, renamed party" is indistinguishable
from "a brand new voucher" at ingestion time). That design is correct
for an ordinary rename; it is simply the wrong default for this
specific, narrower case — the SAME real-world transaction appearing
under two different company labels because of how a Split Company
carries data forward — so the collapsing happens HERE, at read time,
in every real consumer, rather than by weakening the stable key (which
would risk merging two genuinely different vouchers that happen to
share a date/voucher_no/type under unrelated real companies).

date+voucher_no+vch_type (NOT party/amount) IS stable across the split
— Tally does not renumber a voucher when a company is split.
"""
from __future__ import annotations

from typing import Any


def dedupe_cross_company_voucher_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`records` is exactly TallyHistoricalStore.list_all(entity_type)'s
    own shape (top-level stable_record_key/source/entity_type/
    schema_version/ingested_at/data). Groups by (date, voucher_no,
    vch_type) read from each record's own `data`, and keeps ONE record
    per group: the one tagged with the CURRENTLY-TARGETED company
    (utils.tally_company.get_target_companies()'s own last entry) when
    present, else the most recently ingested record (a safe, honest
    fallback for a group that doesn't involve the current company at
    all — e.g. two genuinely older companies' data overlapping
    instead). A group with only one record is returned unchanged — this
    never merges anything that wasn't already a real, confirmed
    duplicate group. Pure function, no I/O of its own."""
    if not records:
        return records

    from utils.tally_company import get_target_companies

    companies = get_target_companies()
    current_company_name = companies[-1]["name"] if companies else None

    groups: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = {}
    for record in records:
        data = record.get("data") or {}
        key = (data.get("date"), data.get("voucher_no"), data.get("vch_type"))
        groups.setdefault(key, []).append(record)

    deduped: list[dict[str, Any]] = []
    for group_records in groups.values():
        if len(group_records) == 1:
            deduped.append(group_records[0])
            continue
        preferred = next(
            (r for r in group_records if (r.get("data") or {}).get("source_company") == current_company_name),
            None,
        )
        if preferred is None:
            preferred = max(group_records, key=lambda r: r.get("ingested_at") or "")
        deduped.append(preferred)
    return deduped


def dedupe_cross_company_ledger_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same real bug, applied to a MASTER-style, name-keyed snapshot
    entity ("ledger_outstanding", "stock_item_current", ...) instead of
    a voucher or bill. Unlike a voucher, a ledger/stock-item's own
    `name` usually does NOT change across the split (confirmed live —
    unlike the party-name-on-a-voucher case this module was first
    written for) — the duplicate here is simpler: the exact same
    ledger/item name is synced once per company it was ever open under,
    and a consumer that sums every record's own balance (rather than
    grouping by name first) would add the OLD company's now-superseded
    balance on top of the current one (confirmed live, 2026-12-02: 102
    real ledgers carry a real nonzero balance under the old company and
    0/None under the new one — the debt was genuinely settled, the old
    figure is simply stale, not a second real debt).

    Groups by `name` alone and keeps the record for the CURRENTLY-
    TARGETED company when present, else the most recently ingested
    one — same precedence as the voucher/bill functions above."""
    if not records:
        return records

    from utils.tally_company import get_target_companies

    companies = get_target_companies()
    current_company_name = companies[-1]["name"] if companies else None

    groups: dict[Any, list[dict[str, Any]]] = {}
    for record in records:
        data = record.get("data") or {}
        groups.setdefault(data.get("name"), []).append(record)

    deduped: list[dict[str, Any]] = []
    for group_records in groups.values():
        if len(group_records) == 1:
            deduped.append(group_records[0])
            continue
        preferred = next(
            (r for r in group_records if (r.get("data") or {}).get("source_company") == current_company_name),
            None,
        )
        if preferred is None:
            preferred = max(group_records, key=lambda r: r.get("ingested_at") or "")
        deduped.append(preferred)
    return deduped


def dedupe_cross_company_bill_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Same real bug, applied to the "outstanding" (Bills Receivable)
    entity type instead of a voucher type — its own stable key is
    (party, ref_no, due_date, pending), see keys.py, so the same
    company-split party-rename issue produces the same kind of
    duplicate (confirmed live: 2 real bills duplicated this way,
    2026-12-02).

    Deliberately groups on (ref_no, due_date, pending) — INCLUDING
    pending, unlike the voucher-level function above — because a bill's
    pending amount can legitimately change over time under the SAME
    company (e.g. a part-payment), and that is real, intentional
    append-only history this must never collapse. Two records only
    collapse here when they represent the EXACT SAME bill state
    (identical ref_no/due_date/pending) under two different company
    labels — the narrow, confirmed company-split artifact, not a
    real change worth keeping as separate history."""
    if not records:
        return records

    from utils.tally_company import get_target_companies

    companies = get_target_companies()
    current_company_name = companies[-1]["name"] if companies else None

    groups: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = {}
    for record in records:
        data = record.get("data") or {}
        key = (data.get("ref_no"), data.get("due_date"), data.get("pending"))
        groups.setdefault(key, []).append(record)

    deduped: list[dict[str, Any]] = []
    for group_records in groups.values():
        if len(group_records) == 1:
            deduped.append(group_records[0])
            continue
        preferred = next(
            (r for r in group_records if (r.get("data") or {}).get("source_company") == current_company_name),
            None,
        )
        if preferred is None:
            preferred = max(group_records, key=lambda r: r.get("ingested_at") or "")
        deduped.append(preferred)
    return deduped
