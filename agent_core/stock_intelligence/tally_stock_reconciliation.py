"""Stock-vs-Tally Reconciliation — Phase 1 (backend engine only, current
FY/period; see reference plan radiant-bouncing-lighthouse.md).

Answers one question, exactly: for the real, currently-open Tally
company, does opening + inward − outward = closing, item by item,
using Tally's OWN computed numbers throughout? This is a genuinely
different question from the pre-existing, unrelated
agent_core/stock_intelligence/stock_reconciliation.py, which checks the
app's own internal consistency (Opening − Dispatched vs. the entered
Excel Balance) and never touches Tally at all — different name on
purpose, no shared code, no risk of confusing the two.

ARCHITECTURE NOTE — read before changing anything here. Two earlier
designs were tried and DISPROVEN against real data this same session
before landing on the one below:
  1. Reading opening/closing off the StockItem OBJECT's own
     $ClosingBalance (utils.tally_connector.fetch_stock_item_balances_as_of /
     fetch_stock_item_current_balances_live) — disproven: it returned
     "5.00 KGS" for "OMEGA 65 5KG" while Tally's own Stock Summary
     screen, checked directly by the owner at the same moment, showed
     "185.00 KGS" / Rs 5,52,490.60 — not a one-off blip, the wrong
     reading was itself stable across repeated calls. Likely cause: an
     internally cached "quick" aggregate on the object that can go
     stale, as opposed to a live report recomputation.
  2. Deriving opening by subtracting voucher movement from that same
     (disproven) "current" figure — inherited the same unreliability.

What's actually used now: utils.tally_connector.fetch_stock_summary_item_level_live()
— the real "Stock Summary" REPORT (the same one the UI shows), with
<EXPLODEFLAG>Yes</EXPLODEFLAG> so it returns item-level rows instead of
just stock-group totals. Independently proven correct: 4 real items
("OMEGA 65 5KG", "OMEGA 64 5KG", "OMEGA 38 5KG", "OMEGA 612-30 (2O
LTR)") read directly off Tally's own Stock Summary screen by the owner
matched this report exactly, including at a historical SVTODATE. Both
opening (report run with SVTODATE = day before the period starts) and
closing (report run with SVTODATE = period end) now come from this one
proven-correct source — so "opening + inward − outward == closing" is
once again a REAL, meaningful check (not trivially true by
construction), and a mismatch is a genuine finding, not an artifact of
how this module computes its own numbers.

The StockItem object fetch is still used, but ONLY for its master
attributes (stock group/category/costing method/base unit) — those
master fields are not period-dependent at all and were never
implicated by the balance-field finding above.

Other empirically confirmed facts (live, this same session):
  - CORRECTION to an earlier finding in this same investigation: batches
    ARE genuinely used by this company (real batch names like "3005
    OCT/2026" found on real voucher inventory lines for "OMEGA 65 5KG",
    "OMEGA 85 5KG", "MAGNA 940 TUBE", "OMEGA 917 5LT") — the item
    master's own $HasBatchGodown field reading None/empty was a sampling
    error (only tested against non-tracked items at first), not evidence
    batches are unused. Godowns: every real voucher names exactly one
    godown, "Main Location" — Tally's own implicit default, never
    user-created as a named Godown master object (which is why
    fetch_godowns_live() returns 0 rows) — so godown-wise is still
    effectively a single-row breakdown in practice, but NOT_APPLICABLE
    is no longer the honest label; see batch_wise handling below.
  - A 4th, separate reliability finding, specific to date precision:
    fetch_stock_summary_item_level_live()'s SVTODATE is reliable for a
    date either (a) far enough in the real past that Tally has settled
    (empirically, roughly a month or more before "now"), or (b) exactly
    "now" — but for a date in the recent past close to "now" (confirmed:
    within the same ~1 week), it can return the SAME ALREADY-SETTLED
    "now" value regardless of which exact recent date is requested,
    rather than the true historical value at that date. Confirmed
    conclusively: "OMEGA 85 5KG" read as a flat 65.00 KGS for every date
    from 2026-11-24 through 2026-12-02 (even though real Sales vouchers
    exist in that window), while the SAME function correctly showed
    300.00 KGS on 2026-10-31 vs. 65.00 KGS on 2026-11-30 — a real,
    accurately-captured 235kg change across that wider, settled gap.
    This is NOT a data error and NOT the earlier StockItem-object
    finding — it is a precision limit of this remote query for very
    recent dates. Mitigation: build_monthly_reconciliation() below
    scopes every comparison to calendar-month boundaries (matching the
    owner's own "month-by-month" request), which are always far enough
    in the past to be reliable for every completed month; only the
    current, still-in-progress month's own tail end carries this
    caveat, and build_monthly_reconciliation() labels that month
    "provisional" rather than silently presenting it as settled.
  - 0/283 items have a reorder level set in Tally — reported as
    DATA_NOT_AVAILABLE, never an invented threshold.
  - Stock Categories are entirely unconfigured (" Not Applicable" on
    every item) — only Stock Group totals are real.
  - Valuation method varies per item (188 "Avg. Cost", 94 "FIFO", 1
    "Default") — read directly from Tally per item, never assumed global.
  - Stock Journal is a real, used voucher type (assembly/consumption)
    with its own <INVENTORYENTRIESIN.LIST>/<INVENTORYENTRIESOUT.LIST>
    tags, distinct from the standard <ALLINVENTORYENTRIES.LIST> every
    other voucher type uses — utils.tally_connector._parse_voucher_details()
    was extended to parse both, tagging each line's `direction`.

Every live Tally call in this module is made sequentially with a real
delay before the next one (see `delay_s` on each function) — confirmed
live this session that firing several requests back-to-back (no gap)
is how a wrong stock-balance read first got triggered elsewhere in this
investigation; never remove the delays to "speed this up".

Inward/outward is fetched FRESH, live, per call (never read from
agent_core.tally_history's synced historical store) — deliberately: the
stale-company-config bug found and fixed this same session means that
store's current freshness/correctness for the now-corrected company is
unverified, and "exact match with Tally" cannot be built on an unverified
dependency. Phase 2+ may revisit this once the store is confirmed current.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

import utils.tally_connector as tally_connector
from agent_core.tally_history.business_unit_classification import classify_stock_item
from agent_core.tally_history.stock_summary import _parse_qty, _to_float
from utils.tally_company import CompanyMismatchError, get_target_companies, verify_target_company
from agent_core.tally_history.voucher_detail_ingestion import _month_windows

MISMATCH_TOLERANCE = 0.01

# Credit Note = a sales return — the item physically comes back in.
# Debit Note = a purchase return — the item physically goes back out.
# Both read from the SAME fetch_voucher_register_detail_live() every
# other voucher type here uses; no new connector code for these two.
_INWARD_VOUCHER_TYPES = ("Purchase", "Credit Note")
_OUTWARD_VOUCHER_TYPES = ("Sales", "Debit Note")
_STOCK_JOURNAL_TYPE = "Stock Journal"


def current_fy_start() -> str:
    """YYYYMMDD. The real, configured start date of the currently-targeted
    Tally company (utils.tally_company's own ordered list, last entry —
    the same "default/current company" every other live call in this
    app already targets) — never hardcoded, so this keeps working once
    the company rolls over to a new FY without a code change."""
    companies = get_target_companies()
    iso = companies[-1]["from"] if companies and companies[-1].get("from") else datetime.now().strftime("%Y-%m-01")
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%Y%m%d")


def _day_before(date_str: str) -> str:
    """date_str: YYYYMMDD. Opening stock = closing stock of the day
    before the selected start date, exactly like Tally's own period
    boundary convention."""
    d = datetime.strptime(date_str, "%Y%m%d")
    return (d - timedelta(days=1)).strftime("%Y%m%d")


def fetch_item_closing_map(to_date: str, delay_s: float = 1.5) -> dict[str, dict[str, Any]]:
    """{item_name: {closing_qty, closing_value, closing_rate}} — the
    real Stock Summary report (see module docstring), run from the
    company's own FY start through `to_date`, item-level rows only
    (group/category header rows, which share a name with a REAL stock
    group, are excluded via fetch_stock_groups_live()'s own real
    names — never guessed from blank-quantity text alone, since at
    least one real row, "Commission on Sale", has a blank quantity too
    without being a group header)."""
    group_names = {g["name"] for g in tally_connector.fetch_stock_groups_live() if g.get("name")}
    time.sleep(delay_s)
    rows = tally_connector.fetch_stock_summary_item_level_live(current_fy_start(), to_date)
    return {
        r["name"]: {"closing_qty": r["closing_qty"], "closing_value": r["closing_value"], "closing_rate": r["closing_rate"]}
        for r in rows if r.get("name") and r["name"] not in group_names
    }


def fetch_master_opening_map() -> dict[str, dict[str, Any]]:
    """{item_name: {closing_qty, closing_value, closing_rate}} — same
    shape as fetch_item_closing_map()'s own return, but sourced from
    the StockItem master's own $OpeningBalance/$OpeningValue (the
    books-beginning figure Tally itself carried over when this company
    was split off) rather than a Stock Summary report query for "the
    day before the FY starts".

    FIX — real bug found this phase: querying the Stock Summary report
    for a date right at/before this company's own books-beginning hits
    the SAME edge-of-range unreliability as querying a date too close
    to "now" (see module docstring's 4th finding) — confirmed live:
    "MAGNA 303 10G" read as 10.00 KGS "as of 2026-03-31" via the report,
    but the item master's own $OpeningBalance says 21.00 KGS, and 49 of
    50 items mismatched in April carried the EXACT SAME mismatch
    unchanged into May (proving the error is fixed at the opening, not
    an ongoing monthly gap). Only used for the FY's first month — every
    later month's opening is the PRIOR month's real closing, safely
    interior to the data range, which fetch_item_closing_map() already
    handles correctly."""
    rows = tally_connector.fetch_stock_item_masters_live()
    return {
        r["name"]: {
            "closing_qty": _parse_qty(r.get("opening_balance")),
            "closing_value": _to_float(r.get("opening_value")),
            "closing_rate": None,
        }
        for r in rows if r.get("name")
    }


def _bump(totals: dict[str, dict[str, float]], name: str | None, direction: str, qty: float, value: float) -> None:
    if not name:
        return
    row = totals.setdefault(name, {"inward_qty": 0.0, "inward_value": 0.0, "outward_qty": 0.0, "outward_value": 0.0})
    row[f"{direction}_qty"] += abs(qty or 0.0)
    row[f"{direction}_value"] += abs(value or 0.0)


def fetch_item_movement(from_date: str, to_date: str, delay_s: float = 1.5) -> dict[str, dict[str, float]]:
    """{item_name: {inward_qty, inward_value, outward_qty, outward_value}}
    for every physical-stock-moving voucher in [from_date, to_date] —
    Purchase/Credit Note (inward), Sales/Debit Note (outward), and Stock
    Journal (direction read per-line from its own real IN/OUT lists).
    Month-chunked via the SAME _month_windows() voucher_detail_ingestion.py
    already uses to avoid the documented live-fetch timeout on a wide
    date range with many vouchers. `delay_s` paces each of this
    function's own several live calls — see module docstring."""
    totals: dict[str, dict[str, float]] = {}
    windows = _month_windows(from_date, to_date)

    first_call = True
    for vtype in (*_INWARD_VOUCHER_TYPES, *_OUTWARD_VOUCHER_TYPES, _STOCK_JOURNAL_TYPE):
        direction = "inward" if vtype in _INWARD_VOUCHER_TYPES else ("outward" if vtype in _OUTWARD_VOUCHER_TYPES else None)
        for chunk_from, chunk_to in windows:
            if not first_call:
                time.sleep(delay_s)
            first_call = False
            vouchers = tally_connector.fetch_voucher_register_detail_live(vtype, chunk_from, chunk_to)
            for voucher in vouchers:
                for line in voucher.get("inventory_entries", []):
                    name = line.get("stock_item_name")
                    qty = line.get("actual_qty") or 0.0
                    value = line.get("amount") or 0.0
                    line_direction = direction or (
                        "inward" if line.get("direction") == "in" else
                        "outward" if line.get("direction") == "out" else None
                    )
                    if line_direction:
                        _bump(totals, name, line_direction, qty, value)
    return totals


def _root_cause(diff: float, item_name: str, movement: dict[str, float] | None) -> str:
    """A short, specific guess at WHY opening+inward-outward != closing
    for this item — never a generic "unknown". Confirmed limitations of
    this engine (not guesses) are named directly so a human knows what
    to check next, per the owner's explicit "root cause" requirement."""
    if movement is None or (movement["inward_qty"] == 0 and movement["outward_qty"] == 0):
        return (
            f"No Purchase/Sales/Credit Note/Debit Note/Stock Journal movement was found for "
            f"'{item_name}' in this period, but opening and closing (both read from Tally's own "
            f"Stock Summary report) still differ by {diff} — check for a voucher type this engine "
            f"does not read yet (confirmed live as unused this FY: Physical Stock, Manufacturing "
            f"Journal, Rejection In/Out, Delivery Note, Receipt Note — re-verify if that has since "
            f"changed) or a correction entered directly against the item's opening balance."
        )
    return (
        f"'{item_name}' has real movement this period but it doesn't close the {diff} gap — "
        f"review this item's own voucher lines directly in Tally for the period; a likely cause "
        f"is a voucher type or a return/adjustment not yet covered by this engine's "
        f"inward/outward list."
    )


def build_item_reconciliation(from_date: str, to_date: str) -> dict[str, Any]:
    """Main entry point. from_date/to_date: YYYYMMDD. Returns {status,
    source_company, from_date, to_date, items, group_totals,
    category_totals, grand_total, mismatches} on success; a honest
    {status: "TALLY_UNAVAILABLE"|"COMPANY_MISMATCH", ...} with empty
    items/mismatches otherwise — never fabricated data for either
    failure mode."""
    if not tally_connector.is_tally_running():
        return {"status": "TALLY_UNAVAILABLE", "from_date": from_date, "to_date": to_date, "items": [], "mismatches": []}
    try:
        source_company = verify_target_company(tally_connector.get_company_name)
    except CompanyMismatchError as e:
        return {
            "status": "COMPANY_MISMATCH", "from_date": from_date, "to_date": to_date,
            "configured_company": e.configured, "actual_company": e.actual,
            "items": [], "mismatches": [],
        }

    # Master attributes only (group/category/costing method/unit) — the
    # object fetch's own balance fields are never read here; see module
    # docstring for why.
    master_rows = tally_connector.fetch_stock_item_current_balances_live()
    time.sleep(1.5)
    # The FY's first month's opening comes from the item master's own
    # $OpeningBalance (reliable — see fetch_master_opening_map()'s own
    # docstring for the real bug this avoids), never a Stock Summary
    # query for "the day before FY start", which sits right at the
    # same unreliable edge of the queryable date range as "too close
    # to now".
    if from_date == current_fy_start():
        opening_map = fetch_master_opening_map()
    else:
        opening_map = fetch_item_closing_map(_day_before(from_date))
    time.sleep(1.5)
    closing_map = fetch_item_closing_map(to_date)
    time.sleep(1.5)
    movement = fetch_item_movement(from_date, to_date)

    group_index = {r["name"]: r.get("parent") for r in master_rows if r.get("name")}

    items: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    for row in master_rows:
        name = row.get("name")
        if not name:
            continue
        classification = classify_stock_item(name, group_index)
        if classification["business_unit"] == "SERVICES":
            continue  # physical stock reconciliation only — services carry no real inventory

        opening = opening_map.get(name, {"closing_qty": 0.0, "closing_value": 0.0, "closing_rate": None})
        closing = closing_map.get(name, {"closing_qty": 0.0, "closing_value": 0.0, "closing_rate": None})
        mv = movement.get(name, {"inward_qty": 0.0, "inward_value": 0.0, "outward_qty": 0.0, "outward_value": 0.0})

        opening_qty, opening_value = opening["closing_qty"], opening["closing_value"]
        closing_qty, closing_value = closing["closing_qty"], closing["closing_value"]

        expected_closing_qty = round(opening_qty + mv["inward_qty"] - mv["outward_qty"], 2)
        diff = round(expected_closing_qty - closing_qty, 2)
        is_mismatch = abs(diff) > MISMATCH_TOLERANCE

        items.append({
            "item": name,
            "stock_group": row.get("parent"),
            "stock_category": (row.get("category") or "").strip() or None,
            "uom": row.get("base_units"),
            "valuation_method": row.get("costing_method"),
            "opening_qty": opening_qty, "opening_value": opening_value,
            "inward_qty": mv["inward_qty"], "inward_value": mv["inward_value"],
            "outward_qty": mv["outward_qty"], "outward_value": mv["outward_value"],
            "closing_qty": closing_qty, "closing_value": closing_value,
            "closing_rate": closing["closing_rate"],
            "is_negative": closing_qty < 0,
            "is_zero": closing_qty == 0,
            "reorder_level": "DATA_NOT_AVAILABLE",
            # Corrected finding (see module docstring): every real voucher
            # names exactly one godown ("Main Location", Tally's own
            # implicit default — never a user-created Godown master
            # object), so a godown-wise breakdown would be one trivial
            # row; batches ARE genuinely used by some items (real batch
            # numbers found on real vouchers) but a per-batch breakdown
            # isn't built yet — DATA_NOT_AVAILABLE here means "a real
            # gap in this engine," never "batches aren't used."
            "godown_wise": "Main Location (single implicit godown)",
            "batch_wise": "DATA_NOT_AVAILABLE",
            "mismatch": is_mismatch,
        })
        if is_mismatch:
            mismatches.append({
                "item": name,
                "app_value": expected_closing_qty,
                "tally_value": closing_qty,
                "difference": diff,
                "root_cause": _root_cause(diff, name, mv if name in movement else None),
            })

    return {
        "status": "OK",
        "source_company": source_company,
        "from_date": from_date,
        "to_date": to_date,
        "items": items,
        "group_totals": build_totals(items, "stock_group"),
        "category_totals": build_totals(items, "stock_category"),
        "grand_total": {
            "opening_value": round(sum(i["opening_value"] for i in items), 2),
            "closing_value": round(sum(i["closing_value"] for i in items), 2),
        },
        "mismatches": mismatches,
    }


def build_totals(items: list[dict[str, Any]], group_field: str) -> list[dict[str, Any]]:
    """Sums opening/closing qty+value by the given field ("stock_group"
    or "stock_category") over already-computed item rows — pure
    aggregation, no new Tally calls. An item with no real value for
    `group_field` (e.g. every item's stock_category, confirmed
    unconfigured for this company) is grouped under "NOT_APPLICABLE"
    rather than silently dropped or merged into a misleading "None"."""
    buckets: dict[str, dict[str, float]] = {}
    for item in items:
        key = item.get(group_field) or "NOT_APPLICABLE"
        b = buckets.setdefault(key, {"opening_value": 0.0, "closing_value": 0.0, "item_count": 0})
        b["opening_value"] += item["opening_value"]
        b["closing_value"] += item["closing_value"]
        b["item_count"] += 1
    return [
        {group_field: key, "opening_value": round(v["opening_value"], 2), "closing_value": round(v["closing_value"], 2), "item_count": v["item_count"]}
        for key, v in sorted(buckets.items())
    ]


def _today_str() -> str:
    return datetime.now().strftime("%Y%m%d")


def build_monthly_reconciliation(from_date: str, to_date: str, delay_s: float = 2.0) -> dict[str, Any]:
    """Runs build_item_reconciliation() once per calendar month in
    [from_date, to_date] (via _month_windows(), the same month-chunking
    voucher_detail_ingestion.py already uses) and returns
    {status, months: [{from_date, to_date, provisional, ...same shape
    as build_item_reconciliation()'s own result}], total_mismatches}.

    This is the reliable way to reconcile a wide date range — see the
    module docstring's 4th finding: a single [from_date, to_date] call
    spanning many months would ask for an opening balance "as of" a
    date deep in the middle of the range, which is exactly the
    unreliable-for-recent-dates case if that date happens to be close
    to "now". Scoping every single comparison to calendar-month
    boundaries keeps every completed month's own dates safely far from
    "now". The LAST month in the range is marked `provisional: True`
    when `to_date` is today (or later) — its own closing is real and
    reliable (closing is always read as-of exactly `to_date`, which for
    the current month-in-progress IS "now", the other reliable case),
    but its NEXT month hasn't happened yet, so it's still "in
    progress," not a settled, closed period the way every prior month
    in the list is."""
    if not tally_connector.is_tally_running():
        return {"status": "TALLY_UNAVAILABLE", "from_date": from_date, "to_date": to_date, "months": []}

    windows = _month_windows(from_date, to_date)
    today = _today_str()
    months: list[dict[str, Any]] = []
    first = True
    for i, (month_from, month_to) in enumerate(windows):
        if not first:
            time.sleep(delay_s)
        first = False
        result = build_item_reconciliation(month_from, month_to)
        if result["status"] != "OK":
            return result  # TALLY_UNAVAILABLE/COMPANY_MISMATCH — surface immediately, never partial-fabricate the rest
        result["provisional"] = (i == len(windows) - 1) and month_to >= today
        months.append(result)

    return {
        "status": "OK",
        "source_company": months[0]["source_company"] if months else None,
        "from_date": from_date,
        "to_date": to_date,
        "months": months,
        "total_mismatches": sum(len(m["mismatches"]) for m in months),
    }
