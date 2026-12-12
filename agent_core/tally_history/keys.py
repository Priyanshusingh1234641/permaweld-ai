"""Deterministic stable-key generation for Tally historical records — Phase 27.

Tally's live XML feed (utils/tally_connector.py) does not expose a genuine
global unique ID for any entity this phase ingests — no voucher GUID, bill
GUID, or stock-item GUID is present in the fields _parse_vouchers/
_parse_stock/_parse_outstanding actually extract (verified by reading that
module directly before writing this file). Per this phase's explicit
instruction, no such ID is invented here. Instead each entity type gets a
deterministic composite key hashed ONLY from stable source fields already
present in the normalized record — never from ingestion time, never from a
random UUID — so the identical Tally record always produces the identical
key, on this run or any future run, on this machine or any other.

Field sets used, documented explicitly per this phase's requirement:

  sales / purchase voucher: date, voucher_no, party, vch_type, amount
    voucher_no alone is not guaranteed globally unique across parties/types
    in Tally's exposed fields, so amount and party are included to make the
    composite as specific as the available fields allow.

  outstanding bill: party, ref_no, due_date, pending
    `pending` is included deliberately: if the same bill's pending amount
    changes between syncs (e.g. a part-payment) there is no reliable
    update/version identifier from Tally telling us the OLD row should be
    superseded. Per this phase's instruction ("do not pretend update
    history can be reconstructed; use the safest additive behavior
    possible"), a changed pending amount therefore produces a NEW
    historical key rather than silently overwriting the old one — every
    distinct observed state of a bill becomes its own permanent record.

  stock item: product, as_on_date
    Stock Summary is inherently a point-in-time snapshot with no per-item
    unique ID at all. product + as_on_date is the only field combination
    available. Re-running ingestion for the SAME reporting date and SAME
    product always yields the SAME key (idempotent); a new reporting date
    naturally starts a new time-series entry for that product, which is the
    correct behavior for an accumulating stock history, not a limitation.
"""
from __future__ import annotations

import hashlib
from typing import Any

# `source_company` added 2026-12-12 — the same fix already applied to
# "outstanding"/"payable" below, for the same real bug, now confirmed to
# bite vouchers too.
#
# Without it, a voucher carried forward across a company split hashes to
# the IDENTICAL key under either company, so when a later full
# re-ingestion re-confirms it under the NEW current company,
# `append_records()` skips it as an already-seen duplicate and the record
# can never be re-tagged. Measured live on 2026-12-12: Tally returned
# 436 FY2026-27 sales vouchers while only 132 stored records carried the
# current company — the rest were frozen under
# "Permaweld Private Limited 2025-2026", which is why a full-FY pass
# added 87 records against 2,851 "duplicates".
#
# Two things followed from that, both of them real:
#   * `voucher_reconciliation.py` could only ever examine the
#     current-company subset (its guard 1 skips other companies by
#     design), so an altered or deleted voucher tagged to an older
#     company was never reconciled.
#   * `_KNOWN_CROSS_COMPANY_DUPLICATES`' entry for PMB/26-27/CM-012
#     deleted the only surviving copy of a real voucher — the ₹42,480
#     FY sales gap (see cross_company_dedup.py's own note).
#
# With it, the same voucher re-confirmed under a new current company gets
# its own fresh record, and `dedupe_cross_company_voucher_records()`
# collapses the resulting pair back to one at read time — exactly as it
# already does for bills, and exactly as Tier 1 was always written to.
#
# NOT applied to the `*_detail` entity types below, deliberately:
# `business_unit_classification` and `gst_detail` reference detail
# records by `source_stable_key` (2,569 such references live in the store
# on 2026-12-12), and rekeying detail records would orphan every one of
# them. Verified first that NO derived record references a summary
# voucher key, which is what makes the change safe here.
_VOUCHER_STABLE_FIELDS = ("date", "voucher_no", "party", "vch_type", "amount", "source_company")

# Complete TallyPrime Data Extraction phase — master-data entity types.
# Unlike vouchers/bills/stock-snapshots above, a Tally MASTER object's
# `name` IS its real identity within that object TYPE (Tally itself does
# not allow two Groups, two Ledgers, two StockItems, etc. to share a name
# at the same level) — so `name` alone is the correct, stable key for
# every one of these, not a workaround. A master can still be RENAMED in
# Tally; this connector's read-only XML feed has no way to detect that a
# renamed master is "the same" object as before (no GUID is exposed) — a
# rename therefore produces a new historical key alongside the old one,
# the same honestly-documented limitation as the voucher/bill keys above,
# not silently merged or silently lost.
_MASTER_NAME_ONLY = ("name",)

STABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": _VOUCHER_STABLE_FIELDS,
    "purchase": _VOUCHER_STABLE_FIELDS,
    # Phase B, Tally Full Accuracy (2026-12-05) — real bug found live: a
    # bill that's genuinely still open gets carried forward across a
    # company split and re-confirmed by a later live pull under the NEW
    # current company, but without source_company in this key, that later
    # observation hashes to the IDENTICAL stable key as the original
    # (still-open, unchanged `pending`) record already stored under the
    # OLD company — append_records() then silently skips it as an
    # already-seen duplicate, so the bill can never be re-tagged to the
    # current company at all. Confirmed live: 24 of 84 real open bills
    # for "Permaweld Private Limited 2026-27" were stuck tagged
    # "Permaweld Private Limited 2025-2026" this way, undercounting the
    # current-company outstanding total by ~29%. source_company added so
    # the SAME bill, re-confirmed under a new current company, gets its
    # own fresh record — dedupe_cross_company_bill_records() (which
    # already prefers the current company when a group has 2+ members)
    # then correctly collapses the resulting pair back to one, exactly
    # as it already does for every other duplicate shape it handles.
    "outstanding": ("party", "ref_no", "due_date", "pending", "source_company"),
    # Bills Payable (Phase B, Tally Full Accuracy, 2026-12-05) — same
    # shape and same real carried-forward-bill risk as "outstanding"
    # above, so source_company is included from the start here rather
    # than needing the same fix added later.
    "payable": ("party", "ref_no", "due_date", "pending", "source_company"),
    "stock": ("product", "as_on_date"),
    # Tally AI Agent phase — same normalize_voucher_rows() shape and same
    # stable-field reasoning as sales/purchase above (no genuine unique id
    # exposed by Tally's XML feed for any of these either).
    "receipt": _VOUCHER_STABLE_FIELDS,
    "payment": _VOUCHER_STABLE_FIELDS,
    "journal": _VOUCHER_STABLE_FIELDS,
    "contra": _VOUCHER_STABLE_FIELDS,
    "sales_return": _VOUCHER_STABLE_FIELDS,
    "purchase_return": _VOUCHER_STABLE_FIELDS,
    # Master data (Complete TallyPrime Data Extraction phase).
    "company": _MASTER_NAME_ONLY,
    "group": _MASTER_NAME_ONLY,
    "voucher_type": _MASTER_NAME_ONLY,
    "stock_group": _MASTER_NAME_ONLY,
    "stock_category": _MASTER_NAME_ONLY,
    "unit": _MASTER_NAME_ONLY,
    "godown": _MASTER_NAME_ONLY,
    "cost_centre": _MASTER_NAME_ONLY,
    "cost_category": _MASTER_NAME_ONLY,
    "currency": _MASTER_NAME_ONLY,
    "tax_unit": _MASTER_NAME_ONLY,
    "ledger_master": _MASTER_NAME_ONLY,
    "stock_item_master": _MASTER_NAME_ONLY,
    # Item-level CURRENT (as-of-today) stock snapshot — see
    # utils.tally_connector.fetch_stock_item_current_balances_live().
    # Keyed by name only, same as every other master-shaped type above;
    # re-running on a later day legitimately produces a new value for
    # the SAME key (point-in-time-today, not a true master) — accepted,
    # same limitation documented for "stock" above.
    "stock_item_current": _MASTER_NAME_ONLY,
    # Ledger-level outstanding (Sundry Debtors/Sundry Creditors closing
    # balance) — the real substitute for the non-functional "Bills
    # Receivable" report (see this phase's report: Task 4). Keyed by
    # (name, parent) rather than name alone since this is a FILTERED
    # subset of the full ledger_master collection, not the whole thing.
    "ledger_outstanding": ("name", "parent"),
    # Rich, line-level voucher detail (Complete TallyPrime Data
    # Extraction phase) — keyed by the voucher's own natural identity
    # (date + voucher_no + vch_type + party). Deliberately NOT keyed on
    # amount like the lossy summary types above: a detail record IS the
    # full voucher (ledger_entries/inventory_entries nested inside it),
    # so a genuine correction to an existing voucher's lines would
    # otherwise never be able to produce a NEW historical record at all
    # (nothing else varies) — an accepted, documented limitation
    # (Tally's XML feed exposes no ALTERID/GUID that would let this
    # module tell "same voucher, line changed" apart from "brand new
    # voucher" at this entity type's own key granularity).
    "sales_detail": ("date", "voucher_no", "vch_type", "party"),
    "purchase_detail": ("date", "voucher_no", "vch_type", "party"),
    "receipt_detail": ("date", "voucher_no", "vch_type", "party"),
    "payment_detail": ("date", "voucher_no", "vch_type", "party"),
    "journal_detail": ("date", "voucher_no", "vch_type", "party"),
    "contra_detail": ("date", "voucher_no", "vch_type", "party"),
    "sales_return_detail": ("date", "voucher_no", "vch_type", "party"),
    "purchase_return_detail": ("date", "voucher_no", "vch_type", "party"),
    # Stock-vs-Tally Reconciliation phase — Stock Journal (internal
    # transfer/consumption, no party ledger involved) is a real,
    # confirmed-live voucher type for this company (7 vouchers, current
    # FY). Same key shape as every other *_detail type above; PARTYLEDGERNAME
    # is typically empty for this voucher type, which is fine — date +
    # voucher_no + vch_type is already enough to distinguish real vouchers,
    # same accepted limitation documented for every voucher key in this file.
    "stock_journal_detail": ("date", "voucher_no", "vch_type", "party"),
    # Business-unit classification (Complete TallyPrime Data Extraction
    # phase, Task 8) — a SEPARATE, derived record referencing its source
    # detail record by stable key; never stored on/mutating the raw
    # record itself. Keyed on the source key alone: re-running
    # classification against the SAME already-extracted record always
    # produces the same key (idempotent), and a genuine re-classification
    # (e.g. after the stock_item_master index is updated) is handled by
    # the caller choosing whether to treat that as intentional.
    "business_unit_classification": ("source_stable_key",),
    # Structured GST extraction (Complete TallyPrime Data Extraction
    # phase, Phase 2 of the master prompt) — same pattern as
    # business_unit_classification above: a separate, derived record
    # referencing its source detail record by stable key, never stored
    # on/mutating the raw record itself.
    "gst_detail": ("source_stable_key",),
}


def _normalize_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value).strip().lower()


def compute_stable_key(entity_type: str, fields: dict[str, Any]) -> str:
    """Deterministic SHA-256 hex digest over entity_type plus the documented
    stable field set for that entity_type, in a fixed field order. Never
    reads ingestion time, a counter, or any random value — the same input
    dict always produces the same key, across processes and restarts."""
    stable_fields = STABLE_FIELDS.get(entity_type)
    if stable_fields is None:
        raise ValueError(f"Unknown entity_type for stable-key generation: {entity_type!r}")
    parts = [entity_type] + [_normalize_value(fields.get(f)) for f in stable_fields]
    digest_input = "|".join(parts).encode("utf-8")
    return hashlib.sha256(digest_input).hexdigest()
