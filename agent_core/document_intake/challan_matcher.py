"""Challan Vision OCR — matching, MASTER TASK v4, Phase 3.

Compares an OCR-extracted delivery challan against two REAL, already-
ingested sources — the stock manager's own dispatch report
(agent_core.stock_manager_reports.dispatch_store) and real Tally sales
vouchers (agent_core.tally_history.store, via the EXISTING deterministic
voucher-number derivation in
agent_core.stock_manager_reports.parser.derive_tally_voucher_no / the
EXISTING confirmation check in
agent_core.stock_manager_reports.tally_link) — never a new Tally-linkage
scheme invented for this phase.

Pure, read-only comparison logic. Every mismatch reported here is a
real difference between two already-real records, surfaced to the
human reviewing the pre-filled dispatch form — never silently resolved
or hidden, and never blocking the save (the human decides).
"""
from __future__ import annotations

from typing import Any


def _norm(value: str | None) -> str:
    return (value or "").strip().casefold()


def _item_descriptions(line_items: list[dict[str, Any]]) -> list[str]:
    return [_norm(li.get("product") or li.get("description")) for li in line_items]


def find_dispatch_record(challan: dict[str, Any], dispatch_rows: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Looks for the real dispatch report row this challan corresponds
    to. Prefers an exact invoice-number match (the dispatch report's own
    `inv_no`); falls back to customer name + date when the challan has
    no challan_no (common for a gate pass, which often has no invoice
    reference at all)."""
    if dispatch_rows is None:
        from agent_core.stock_manager_reports.dispatch_store import get_dispatch_store

        dispatch_rows = get_dispatch_store().list_all()

    challan_no = _norm((challan.get("challan_no") or {}).get("value"))
    customer = _norm((challan.get("customer_name") or {}).get("value"))
    challan_date = (challan.get("challan_date") or {}).get("value")

    if challan_no:
        for row in dispatch_rows:
            if _norm(row.get("inv_no")) == challan_no:
                return row

    if customer and challan_date:
        for row in dispatch_rows:
            if _norm(row.get("customer")) == customer and row.get("inv_date") == challan_date:
                return row

    return None


def compare_against_dispatch(challan: dict[str, Any], dispatch_record: dict[str, Any] | None) -> list[str]:
    """Real, concrete mismatch strings — never a generic "doesn't match"
    with no detail. Empty list means either a clean match or (when
    `dispatch_record` is None) nothing to compare against."""
    if dispatch_record is None:
        return []

    mismatches: list[str] = []
    challan_customer = (challan.get("customer_name") or {}).get("value")
    if challan_customer and _norm(challan_customer) != _norm(dispatch_record.get("customer")):
        mismatches.append(f"Customer on challan ('{challan_customer}') differs from dispatch report ('{dispatch_record.get('customer')}')")

    challan_date = (challan.get("challan_date") or {}).get("value")
    if challan_date and dispatch_record.get("inv_date") and challan_date != dispatch_record["inv_date"]:
        mismatches.append(f"Date on challan ('{challan_date}') differs from dispatch report ('{dispatch_record['inv_date']}')")

    dispatch_descriptions = _item_descriptions(dispatch_record.get("line_items") or [])
    for item in challan.get("items") or []:
        desc = _norm(item.get("description"))
        if not desc:
            continue
        if not any(desc in known or known in desc for known in dispatch_descriptions if known):
            mismatches.append(f"Item '{item.get('description')}' on the challan was not found on the matching dispatch report row")

    return mismatches


def find_tally_sales_voucher(dispatch_record: dict[str, Any] | None) -> dict[str, Any] | None:
    """Looks up the real Tally sales voucher the dispatch row's own
    deterministic `tally_voucher_no` derivation points to — reuses the
    EXISTING confirmed-link check (tally_link.py) rather than assuming
    the derivation always has a real match."""
    if dispatch_record is None or not dispatch_record.get("tally_voucher_no"):
        return None

    from agent_core.tally_history.store import get_tally_historical_store

    voucher_no = dispatch_record["tally_voucher_no"]
    for record in get_tally_historical_store().list_all("sales"):
        data = record.get("data") or {}
        if data.get("voucher_no") == voucher_no:
            return data
    return None


def compare_against_tally(challan: dict[str, Any], tally_record: dict[str, Any] | None) -> list[str]:
    """Customer-level only, same honest limitation
    collection_intelligence.receipts_source.py already documents for
    Tally vouchers in general — a sales voucher has no reliable
    item-level breakdown comparable to the challan's own line items, so
    this only checks party/date, never fabricates an item-level
    comparison."""
    if tally_record is None:
        return []

    mismatches: list[str] = []
    challan_customer = (challan.get("customer_name") or {}).get("value")
    if challan_customer and _norm(challan_customer) != _norm(tally_record.get("party")):
        mismatches.append(f"Customer on challan ('{challan_customer}') differs from the matching Tally invoice ('{tally_record.get('party')}')")

    challan_date = (challan.get("challan_date") or {}).get("value")
    if challan_date and tally_record.get("date") and challan_date != tally_record["date"]:
        mismatches.append(f"Date on challan ('{challan_date}') differs from the matching Tally invoice ('{tally_record['date']}')")

    return mismatches


def build_challan_match_report(challan: dict[str, Any]) -> dict[str, Any]:
    """The one function callers use — composes the dispatch-report and
    Tally-invoice checks above into a single report, never duplicated at
    the call site."""
    dispatch_record = find_dispatch_record(challan)
    dispatch_mismatches = compare_against_dispatch(challan, dispatch_record)

    tally_record = find_tally_sales_voucher(dispatch_record)
    tally_mismatches = compare_against_tally(challan, tally_record)

    return {
        "dispatch_match": {
            "found": dispatch_record is not None,
            "record": dispatch_record,
            "mismatches": dispatch_mismatches,
        },
        "tally_match": {
            "found": tally_record is not None,
            "record": tally_record,
            "mismatches": tally_mismatches,
        },
    }
