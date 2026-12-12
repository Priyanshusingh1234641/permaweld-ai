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

from datetime import date as _date
from typing import Any

# Phase B, Tally Full Accuracy — Purchases/Receipts exact-match pass,
# 2026-12-05. Tier 1 below (date+voucher_no+vch_type) still only catches
# a cross-company duplicate recorded under the IDENTICAL date in both
# companies. Live-diffed against Tally's own Purchase/Receipt Registers
# for FY2026-27 and found 5 more real duplicates that Tier 1 missed,
# every one of them the SAME voucher_no + vch_type + amount recorded a
# few days apart in each company's own books (manual entry lag across
# the split, not a second real transaction):
#   Purchase "TLV/2026-27/043" — 2026-07-27 (2026-27) vs 2026-08-31 (2025-2026), 35 days apart
#   Receipt  "261"  (Toyota Kirloskar)      — 2026-09-02 vs 2026-09-03, 1 day apart
#   Receipt  "304"  (Synthesis Winding)     — 2026-09-10 vs 2026-09-11, 1 day apart
#   Receipt  "345"  (Devi Innoventures LLP) — 2026-10-09 vs 2026-10-12, 3 days apart
#   Receipt  "70"   (L R Engineering)       — 2025-05-05 vs 2025-05-07, 2 days apart
# A 60-day window was chosen because it cleanly separates these 5 real
# duplicates from 3 confirmed FALSE matches also found in the same data
# (same voucher_no+vch_type+amount but ~1-2 YEARS apart, or a different
# party entirely) — Receipt "235"/"367" (coincidental repeat amounts
# ~11-12 months apart) and Receipt "59" (different party names:
# "SBM SERVO DYNAMICS PVT LTD" vs "UNIVERSAL MOTOR INDUSTRIES", 2 years
# apart) — none of which this window merges.
_CROSS_COMPANY_DATE_WINDOW_DAYS = 60

# Two further real duplicates found the same way that Tier 2 cannot
# catch — one differs in voucher_no entirely (the two companies used
# different numbering schemes for the same real invoice), the other
# matches on voucher_no but NOT amount (a small, unexplained rounding/
# reference difference between how each company recorded it). Both
# manually confirmed against Tally's live Purchase Register (same date,
# same party, no un-duplicated counterpart at that date/party in the
# live register) — explicit and auditable rather than guessed at via a
# fuzzier automatic rule that risks merging genuinely different
# vouchers elsewhere in the data. Each entry removes one specific
# (source_company, date, voucher_no) record in favor of the OTHER
# company's version of the same real transaction.
#
# STRUCTURE CHANGED 2026-12-12 — from a bare set of "delete this" keys to
# a mapping that names, for each one, the counterpart it is deduplicating
# AGAINST: (source_company, date, voucher_no) -> (counterpart_company,
# counterpart_voucher_no). Each entry's comment below already stated its
# counterpart in prose; this makes it data the code can check.
#
# Why it had to become checkable: a bare "delete this record" rule is
# only correct while the counterpart exists. The 9-Dec Tally restore
# removed PMB/26-27/CM-012's 2026-27 copy, and this pass then deleted the
# LAST SURVIVING RECORD of a real voucher — the Rs 42,480 FY2026-27 sales
# gap, misattributed on 8-Dec to "after the sync cutoff" (impossible for
# a 5-May voucher).
#
# A structural counterpart test was tried first and does not work: these
# four entries exist precisely BECAUSE their two copies disagree, and
# they disagree on different dimensions each time — "172" vs
# "PSI013017144" is a different voucher_no entirely, "117571" differs in
# party and amount, "2026-27/JV/142" in date and amount. Nothing general
# covers all four, so each one names its own counterpart explicitly.
_KNOWN_CROSS_COMPANY_DUPLICATES: dict[tuple[str, str, str], tuple[str, str]] = {
    # "172" (2025-2026, Rs 36,37,410.73) duplicates "PSI013017144"
    # (2026-27, Rs 36,29,273.27) — same party (ITW PP AND F KOREA LTD.),
    # same date, Tally's own company-internal voucher number vs. the
    # supplier's invoice number used once each company recorded it.
    ("Permaweld Private Limited 2025-2026", "2026-06-03", "172"):
        ("Permaweld Private Limited 2026-27", "PSI013017144"),
    # "117571" recorded twice: 2025-2026 @ 2026-07-31 (Rs 8,50,548.00,
    # "VALV TECHNOLOGIES PRIVATE LIMITED") duplicates 2026-27 @
    # 2026-07-28 (Rs 8,32,299.30, "Valvtechnologies Inc.") — same
    # voucher_no, 3 days apart, small amount difference between the two
    # companies' own entry of the same invoice.
    ("Permaweld Private Limited 2025-2026", "2026-07-31", "117571"):
        ("Permaweld Private Limited 2026-27", "117571"),
    # Found during the Credit Note/Journal sync pass (2026-12-05):
    # "PMB/26-27/CM-012" (Credit Note, MEDREICH LTD., Rs 42,480.00) —
    # same voucher_no AND same amount as 2026-27's own copy, but 87 days
    # apart (2025-2026 @ 2026-05-05 vs 2026-27 @ 2026-07-31) — outside
    # Tier 2's 60-day window by design (that window was set exactly to
    # exclude ~1-2-year-apart coincidental repeats found in the same
    # data); added here explicitly rather than widening the general
    # window on the strength of one case.
    ("Permaweld Private Limited 2025-2026", "2026-05-05", "PMB/26-27/CM-012"):
        ("Permaweld Private Limited 2026-27", "PMB/26-27/CM-012"),
    # "2026-27/JV/142" (Journal, CHANDRA CFS AND TERMINAL OPERATORS PVT
    # LTD) recorded twice: 2025-2026 @ 2026-06-02 (Rs 37,816.00)
    # duplicates 2026-27 @ 2026-09-30 (Rs 33,292.00) — same voucher_no,
    # 120 days apart AND a real amount difference, so neither Tier 2
    # dimension (date window or exact amount) could safely catch this
    # one either.
    ("Permaweld Private Limited 2025-2026", "2026-06-02", "2026-27/JV/142"):
        ("Permaweld Private Limited 2026-27", "2026-27/JV/142"),
}


def _parse_date(value: Any) -> _date | None:
    if not value:
        return None
    try:
        return _date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _resolve_group(group_records: list[dict[str, Any]], current_company_name: str | None) -> dict[str, Any]:
    if len(group_records) == 1:
        return group_records[0]
    preferred = next(
        (r for r in group_records if (r.get("data") or {}).get("source_company") == current_company_name),
        None,
    )
    if preferred is None:
        preferred = max(group_records, key=lambda r: r.get("ingested_at") or "")
    return preferred


def _dedupe_exact_date(records: list[dict[str, Any]], current_company_name: str | None) -> list[dict[str, Any]]:
    """Tier 1 (original, unchanged): groups by (date, voucher_no,
    vch_type) — the IDENTICAL date in both companies."""
    groups: dict[tuple[Any, Any, Any], list[dict[str, Any]]] = {}
    for record in records:
        data = record.get("data") or {}
        key = (data.get("date"), data.get("voucher_no"), data.get("vch_type"))
        groups.setdefault(key, []).append(record)
    return [_resolve_group(g, current_company_name) for g in groups.values()]


def _dedupe_near_date(records: list[dict[str, Any]], current_company_name: str | None) -> list[dict[str, Any]]:
    """Tier 2: groups by (voucher_no, vch_type, amount rounded to 2dp)
    across ALL remaining records (every entry here already survived
    Tier 1, so it is NOT an identical-date match) — merged only when
    EVERY record in the group falls within
    _CROSS_COMPANY_DATE_WINDOW_DAYS of every other (checked via the
    group's own min/max date span, not just the first pair), and only
    when 2+ DISTINCT companies are present (a group entirely within one
    company, e.g. two genuinely separate same-amount transactions a
    company recorded itself, is never touched here)."""
    groups: dict[tuple[Any, Any, float], list[dict[str, Any]]] = {}
    for record in records:
        data = record.get("data") or {}
        amount = data.get("amount")
        try:
            amount_key = round(float(amount), 2)
        except (TypeError, ValueError):
            amount_key = None
        key = (data.get("voucher_no"), data.get("vch_type"), amount_key)
        groups.setdefault(key, []).append(record)

    resolved: list[dict[str, Any]] = []
    for group_records in groups.values():
        if len(group_records) == 1:
            resolved.append(group_records[0])
            continue
        companies_in_group = {(r.get("data") or {}).get("source_company") for r in group_records}
        dates = [_parse_date((r.get("data") or {}).get("date")) for r in group_records]
        if len(companies_in_group) < 2 or any(d is None for d in dates):
            resolved.extend(group_records)
            continue
        span_days = (max(dates) - min(dates)).days
        if span_days > _CROSS_COMPANY_DATE_WINDOW_DAYS:
            resolved.extend(group_records)
            continue
        resolved.append(_resolve_group(group_records, current_company_name))
    return resolved


def _remove_known_cross_company_duplicates(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tier 3: drops the exact, individually-documented records in
    _KNOWN_CROSS_COMPANY_DUPLICATES above — a confirmed duplicate that
    neither Tier 1 nor Tier 2 can safely generalize to.

    **A listed record is only dropped when the counterpart its own entry
    names actually survives in `records`.** Every entry exists because
    the voucher was seen twice; the entry means "prefer that other copy",
    never "this voucher does not exist".

    Real bug this fixes, 2026-12-12 — the ₹42,480 FY2026-27 sales gap.
    `PMB/26-27/CM-012` (MEDREICH LTD., 2026-05-05) was listed on
    2026-12-05, when the store genuinely held two copies: 2025-2026 @
    2026-05-05 and 2026-27 @ 2026-07-31. The 9-Dec Tally restore no
    longer contains the 2026-27 @ 2026-07-31 copy, so this pass was
    deleting the **last surviving record of a real voucher** and the FY
    sales total silently lost ₹42,480 — attributed on 8-Dec to "after
    the sync cutoff", which was never possible for a 5-May voucher.

    The counterpart is matched on (source_company, voucher_no) — NOT on
    date or amount, because these four entries exist precisely because
    their two copies disagree on those (see the list's own note), so
    requiring them to match would make the test never fire and the list
    a permanent no-op."""
    if not _KNOWN_CROSS_COMPANY_DUPLICATES:
        return records

    kept = []
    for record in records:
        data = record.get("data") or {}
        key = (data.get("source_company"), str(data.get("date"))[:10], data.get("voucher_no"))
        counterpart = _KNOWN_CROSS_COMPANY_DUPLICATES.get(key)
        if counterpart is not None and _counterpart_survives(counterpart, records, record):
            continue
        kept.append(record)
    return kept


def _counterpart_survives(
    counterpart: tuple[str, str],
    records: list[dict[str, Any]],
    listed_record: dict[str, Any],
) -> bool:
    """Is the specific (company, voucher_no) copy this entry defers to
    still present? See _remove_known_cross_company_duplicates()."""
    company, voucher_no = counterpart
    for other in records:
        if other is listed_record:
            continue
        data = other.get("data") or {}
        if data.get("source_company") == company and data.get("voucher_no") == voucher_no:
            return True
    return False


def dedupe_cross_company_voucher_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`records` is exactly TallyHistoricalStore.list_all(entity_type)'s
    own shape (top-level stable_record_key/source/entity_type/
    schema_version/ingested_at/data). Three passes, in order — see each
    helper's own docstring:

    1. `_dedupe_exact_date` (original) — same date, voucher_no, vch_type.
    2. `_dedupe_near_date` (new) — same voucher_no, vch_type, amount,
       recorded within `_CROSS_COMPANY_DATE_WINDOW_DAYS` of each other.
    3. `_remove_known_cross_company_duplicates` (new) — a short, explicit,
       individually-documented list for the rare case neither automatic
       pass can safely generalize to.

    Every pass keeps the record tagged with the CURRENTLY-TARGETED
    company (utils.tally_company.get_target_companies()'s own last
    entry) when present among a duplicate group, else the most recently
    ingested record — unchanged from the original single-pass behavior.
    A record involved in no duplicate at any stage is returned
    unchanged. Pure function, no I/O of its own."""
    if not records:
        return records

    from utils.tally_company import get_target_companies

    companies = get_target_companies()
    current_company_name = companies[-1]["name"] if companies else None

    stage1 = _dedupe_exact_date(records, current_company_name)
    stage2 = _dedupe_near_date(stage1, current_company_name)
    stage3 = _remove_known_cross_company_duplicates(stage2)
    return stage3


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
