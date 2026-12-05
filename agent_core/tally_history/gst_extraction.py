"""Structured GST extraction — Complete TallyPrime Data Extraction phase
(master execution prompt, Phase 2).

Problem: CGST/SGST/IGST/cess amounts were already PRESENT inside the
line-level voucher detail this phase extracted earlier (sales_detail/
purchase_detail/etc's `ledger_entries` — see voucher_detail_ingestion.py)
but never isolated into a dedicated structured representation.

Evidence-based, not a keyword guess: the real Tally chart of accounts
here has a dedicated "GST" group (parent "Duties & Taxes", itself under
"Current Liabilities") — confirmed live this phase — holding ledgers
like "CGST PAYABLE", "IGST Payable 5%". A party name that happens to
contain a tax-sounding substring (confirmed real false positive this
phase: "MYTEC PROCESS PVT. LTD." contains "CESS") is never matched,
because classification is by the ledger's REAL group, never the ledger
NAME string.

Deliberately OUT of scope here, disclosed rather than silently merged
in: legacy pre-GST tax ledgers (CST/VAT/TNGST/Service Tax — real ledgers
confirmed to exist in this chart of accounts under "Duties & Taxes"
directly, not the "GST" sub-group) and ITC-reversal ledgers. These are
real, but a different tax regime/purpose than current GST — see
OTHER_DUTY_LEDGER_GROUPS below, listed for visibility, never silently
folded into the GST totals.

No double-counting risk by construction: this reads ONLY the voucher's
ledger_entries (already-extracted, line-level) — it never also reads a
separate item-level tax field (inventory_entries here has no GST
sub-fields extracted at all), so there is no second source to double-
count against.
"""
from __future__ import annotations

from typing import Any

GST_LEDGER_GROUP = "GST"  # real Tally group name, confirmed live this phase

# Real groups confirmed to exist under "Duties & Taxes" alongside "GST" —
# genuinely different tax matters (legacy VAT/CST/Service Tax regime,
# professional tax, rates/taxes expense) — never included in the GST
# totals below, listed here only so a caller can see what was
# deliberately excluded rather than silently missing.
OTHER_DUTY_LEDGER_GROUPS: frozenset[str] = frozenset({
    "Service Tax", "Rates & Taxes", "Tax Expenses", "Deferred Tax Liablity",
})


def build_gst_ledger_names(ledger_master_data_rows: list[dict[str, Any]]) -> set[str]:
    """`ledger_master_data_rows`: the `data` dicts from TallyHistoricalStore.
    list_all("ledger_master")."""
    return {row["name"] for row in ledger_master_data_rows if row.get("parent") == GST_LEDGER_GROUP and row.get("name")}


def load_gst_ledger_names_from_store() -> set[str]:
    """Read-only convenience wrapper over the real, already-extracted
    ledger_master data. Returns an empty set (never raises) if the store
    or that entity type is unavailable."""
    try:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
        rows = [r["data"] for r in store.list_all("ledger_master")]
        return build_gst_ledger_names(rows)
    except Exception:
        return set()


def extract_gst_from_voucher_detail(record_data: dict[str, Any], gst_ledger_names: set[str]) -> dict[str, Any]:
    """Pure function — never mutates `record_data`. Returns structured
    GST fields for one sales_detail/purchase_detail/sales_return_detail/
    purchase_return_detail record (see voucher_detail_ingestion.py for
    that shape). Every bucket (cgst/sgst/igst/cess) is None — never a
    fabricated 0 — when no matching ledger line exists on this voucher;
    it is a real 0.0 only when a matching line exists with that amount.
    """
    gst_lines: list[dict[str, Any]] = []
    cgst = sgst = igst = cess = 0.0
    found = {"cgst": False, "sgst": False, "igst": False, "cess": False}

    for line in record_data.get("ledger_entries") or []:
        name = line.get("ledger_name")
        if name not in gst_ledger_names:
            continue
        amt = abs(line.get("amount") or 0.0)
        gst_lines.append({"ledger_name": name, "amount": amt})
        upper = str(name).upper()
        if upper.startswith("CGST"):
            cgst += amt
            found["cgst"] = True
        elif upper.startswith("SGST"):
            sgst += amt
            found["sgst"] = True
        elif upper.startswith("IGST"):
            igst += amt
            found["igst"] = True
        elif "CESS" in upper:
            cess += amt
            found["cess"] = True
        # A GST-group ledger matching none of the above (name pattern
        # not recognized) still appears in gst_lines/total_gst, just not
        # in a specific bucket — never silently dropped.

    total_gst = cgst + sgst + igst + cess
    unbucketed_gst = sum(l["amount"] for l in gst_lines) - total_gst

    inventory_entries = record_data.get("inventory_entries") or []
    taxable_value = sum(abs(l.get("amount") or 0.0) for l in inventory_entries) if inventory_entries else None

    party_line = next((l for l in record_data.get("ledger_entries") or [] if l.get("is_party_ledger") == "Yes"), None)
    invoice_total = abs(party_line["amount"]) if party_line and party_line.get("amount") is not None else None

    return {
        "date": record_data.get("date"),
        "voucher_no": record_data.get("voucher_no"),
        "vch_type": record_data.get("vch_type"),
        "party": record_data.get("party"),
        "party_gstin": record_data.get("party_gstin"),
        "taxable_value": taxable_value,
        "cgst": cgst if found["cgst"] else None,
        "sgst": sgst if found["sgst"] else None,
        "igst": igst if found["igst"] else None,
        "cess": cess if found["cess"] else None,
        "unbucketed_gst": unbucketed_gst if unbucketed_gst else None,
        "total_gst": total_gst + unbucketed_gst if gst_lines else None,
        "invoice_total": invoice_total,
        "has_gst": bool(gst_lines),
        "gst_ledger_lines": gst_lines,  # raw, traceable back to the source ledger lines
    }


def run_gst_extraction_for_detail_entities(entity_types: tuple[str, ...] = (
    "sales_detail", "purchase_detail", "sales_return_detail", "purchase_return_detail",
)) -> dict[str, Any]:
    """Runs structured GST extraction against every already-extracted
    record in the given detail entity types and persists each result as
    its OWN record, entity_type "gst_detail", keyed by the source
    record's stable key — the raw detail record is never touched.
    Append-only + idempotent via the SAME TallyHistoricalStore every
    other entity type uses. Purely offline — reads only the already-
    extracted store, makes no live Tally call."""
    from agent_core.tally_history.keys import compute_stable_key
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    gst_ledger_names = load_gst_ledger_names_from_store()

    normalized_records = []
    for entity_type in entity_types:
        for r in store.list_all(entity_type):
            gst = extract_gst_from_voucher_detail(r["data"], gst_ledger_names)
            gst["source_entity_type"] = entity_type
            gst["source_stable_key"] = r["stable_record_key"]
            normalized_records.append(gst)

    stable_keys = [compute_stable_key("gst_detail", r) for r in normalized_records]
    result = store.append_records("gst_detail", normalized_records, stable_keys, source="gst_extraction")
    return result.to_dict()


# Phase B, Tally Full Accuracy (2026-12-05) — Output vs. Input tax per
# month. Sales/Credit Note are output tax (tax WE owe on what we sold);
# Purchase/Debit Note are input tax (tax credit on what we bought) — the
# standard GST accounting split, not invented here. Reads only the
# already-extracted gst_detail entity (built above, by source_entity_
# type) — no new live Tally call. Scope, same as extract_gst_from_
# voucher_detail()'s own documented scope: only ledgers under the "GST"
# group; legacy VAT/CST/Service Tax and ITC-reversal ledgers (confirmed
# real, under "Duties & Taxes" directly, not "GST") are OUT of scope —
# a real, disclosed limitation, never silently folded in. A voucher this
# session's cross-company dedup already removed as a duplicate never
# reaches gst_detail in the first place, since it reads only the
# detail entities dedup already ran against at ingestion-adjacent time
# — no separate dedup needed here.
_OUTPUT_SOURCE_TYPES = ("sales_detail", "sales_return_detail")
_INPUT_SOURCE_TYPES = ("purchase_detail", "purchase_return_detail")


def build_gst_monthly_summary(store: Any = None) -> list[dict[str, Any]]:
    """Returns one row per calendar month present in the data:
    {month: "YYYY-MM", output_tax, input_tax, net_tax, output_voucher_count,
    input_voucher_count}. output_tax/input_tax are each the sum of
    total_gst across every gst_detail record for that month whose
    source_entity_type is an output/input type respectively (has_gst
    records only — a voucher with no GST line contributes 0, not
    skipped, so a month with real sales but no GST-bearing vouchers
    still appears with output_tax 0.0, never silently absent).
    net_tax = output_tax - input_tax (what would be payable before any
    other adjustment — a simple, honest subtraction, not a real GSTR-3B
    computation)."""
    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()

    months: dict[str, dict[str, Any]] = {}
    for r in store.list_all("gst_detail"):
        data = r.get("data") or {}
        date = data.get("date")
        if not date:
            continue
        month = str(date)[:7]
        bucket = months.setdefault(month, {
            "month": month, "output_tax": 0.0, "input_tax": 0.0,
            "output_voucher_count": 0, "input_voucher_count": 0,
        })
        total_gst = data.get("total_gst") or 0.0
        source_type = data.get("source_entity_type")
        if source_type in _OUTPUT_SOURCE_TYPES:
            bucket["output_tax"] += total_gst
            bucket["output_voucher_count"] += 1
        elif source_type in _INPUT_SOURCE_TYPES:
            bucket["input_tax"] += total_gst
            bucket["input_voucher_count"] += 1

    rows = []
    for month in sorted(months):
        b = months[month]
        rows.append({
            "month": month,
            "output_tax": round(b["output_tax"], 2),
            "input_tax": round(b["input_tax"], 2),
            "net_tax": round(b["output_tax"] - b["input_tax"], 2),
            "output_voucher_count": b["output_voucher_count"],
            "input_voucher_count": b["input_voucher_count"],
        })
    return rows
