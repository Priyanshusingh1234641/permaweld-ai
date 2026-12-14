"""Assembles a period's contribution from the sources, in one place.

This is the only module that knows WHERE the inputs come from. The
calculation modules (engine, currency, contracts) take plain lists and
dicts so they can be tested against fixtures with no store, no file and
no DuckDB — which is what makes the test suite hermetic.

Quarters are the Indian calendar quarters the MD thinks in (Apr-Jun,
Jul-Sep, Oct-Dec, Jan-Mar), not fiscal halves.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from agent_core.contribution import contracts as contracts_mod
from agent_core.contribution import currency as currency_mod
from agent_core.contribution import engine as engine_mod
from agent_core.contribution import templates as templates_mod
from agent_core.contribution.shipments import build_shipments, coverage, unmatched_clearing_total

#: Quarter label -> (start, end) month numbers.
_QUARTERS = {"Q1": (4, 6), "Q2": (7, 9), "Q3": (10, 12), "Q4": (1, 3)}


def quarter_bounds(year: int, quarter: str) -> tuple[str, str]:
    """ISO start/end dates for a calendar quarter. Q4 (Jan-Mar) belongs to
    the NEXT calendar year of the fiscal year that started in `year`."""
    if quarter not in _QUARTERS:
        raise ValueError(f"Unknown quarter {quarter!r}; expected one of {sorted(_QUARTERS)}")
    start_m, end_m = _QUARTERS[quarter]
    y_start = year + 1 if quarter == "Q4" else year
    y_end = y_start
    last_day = {3: 31, 6: 30, 9: 30, 12: 31}[end_m]
    return (f"{y_start:04d}-{start_m:02d}-01", f"{y_end:04d}-{end_m:02d}-{last_day:02d}")


def last_full_quarter(today: date | None = None) -> tuple[str, str, str]:
    """(label, start, end) for the most recent COMPLETED calendar quarter.

    The default period on the MD's page. A part-quarter compared against
    a whole one makes any business look like it fell, which is the exact
    trap the sales analysis already documents.
    """
    today = today or date.today()
    q_index = (today.month - 1) // 3  # 0..3 over Jan-Mar, Apr-Jun, Jul-Sep, Oct-Dec
    start_month = q_index * 3 + 1
    # Step back one quarter from the start of the current one.
    end_year, end_month = (today.year, start_month - 1) if start_month > 1 else (today.year - 1, 12)
    start_of_prev = end_month - 2
    last_day = {3: 31, 6: 30, 9: 30, 12: 31}[end_month]
    label = f"{_MONTH_ABBR[start_of_prev]}-{_MONTH_ABBR[end_month]} {end_year}"
    return label, f"{end_year:04d}-{start_of_prev:02d}-01", f"{end_year:04d}-{end_month:02d}-{last_day:02d}"


_MONTH_ABBR = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}


def _in_period(value: Any, start: str, end: str) -> bool:
    text = str(value or "")[:10]
    return bool(text) and start <= text <= end


def load_tally_rows(store_path: Path | str | None = None) -> dict[str, list[dict[str, Any]]]:
    """Read the entity lists this engine needs from the Tally store.

    READ-ONLY. `store_path` exists so a test points at a fixture file
    instead of the real 30 MB store — the engine never opens the real
    store in a test.
    """
    if store_path is None:
        from agent_core.contribution.config import REPO_ROOT

        store_path = REPO_ROOT / "data" / "tally_history" / "tally_historical_store.json"
    with open(store_path, encoding="utf-8") as fh:
        payload = json.load(fh)
    wanted = {"purchase_detail", "journal_detail", "sales_detail", "stock_item_master", "stock_item_current"}
    out: dict[str, list[dict[str, Any]]] = {k: [] for k in wanted}
    for rec in payload.get("records", {}).values():
        kind = rec.get("entity_type") or rec.get("type")
        if kind in wanted:
            out[kind].append(rec.get("data") or {})
    return out


def _sales_lines(sales_details: list[dict[str, Any]], start: str, end: str) -> list[dict[str, Any]]:
    """Flatten sales-invoice stock lines for the period, with customer."""
    lines: list[dict[str, Any]] = []
    for rec in sales_details:
        if not _in_period(rec.get("date"), start, end):
            continue
        if str(rec.get("is_cancelled") or "").strip().lower() == "yes":
            continue
        for entry in rec.get("inventory_entries") or []:
            lines.append({
                "sale_date": rec.get("date"),
                "voucher_no": rec.get("voucher_no"),
                "customer_name": rec.get("party"),
                "product_name": entry.get("stock_item_name"),
                "qty": entry.get("actual_qty"),
                "line_value": abs(entry.get("amount") or 0.0),
            })
    return lines


def _purchase_lines(purchase_details: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """ALL purchase lines, all time — a weighted-average cost wants the
    widest base available, not just the period's. Stated in the method
    label."""
    lines: list[dict[str, Any]] = []
    for rec in purchase_details:
        for entry in rec.get("inventory_entries") or []:
            lines.append({
                "purchase_date": rec.get("date"),
                "voucher_no": rec.get("voucher_no"),
                "product_name": entry.get("stock_item_name"),
                "qty": entry.get("actual_qty"),
                "line_value": abs(entry.get("amount") or 0.0),
            })
    return lines


def build_period(
    start: str,
    end: str,
    *,
    tally: dict[str, list[dict[str, Any]]] | None = None,
    landed: templates_mod.SheetRead | None = None,
    contract_sheet: templates_mod.SheetRead | None = None,
    label: str | None = None,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Everything the Contribution page and PermaBot need for one period.

    Every argument can be injected, which is how the tests run with no
    file access at all.
    """
    tally = tally if tally is not None else load_tally_rows()
    landed = landed if landed is not None else templates_mod.read_landed_costs()
    contract_sheet = contract_sheet if contract_sheet is not None else templates_mod.read_contracts()

    purchase_details = tally.get("purchase_detail", [])
    journal_details = tally.get("journal_detail", [])
    sales_details = tally.get("sales_detail", [])

    shipments = build_shipments(purchase_details, journal_details)
    shipment_rows = [s.to_row() for s in shipments]

    group_of = {
        str(r.get("name")): str(r.get("parent") or "Unclassified")
        for r in tally.get("stock_item_master", [])
        if r.get("name")
    }

    sales_lines = _sales_lines(sales_details, start, end)
    purchase_lines = _purchase_lines(purchase_details)
    unit_costs = engine_mod.resolve_unit_costs(
        landed.rows, shipment_rows, purchase_lines,
        stock_rows=tally.get("stock_item_current", []),
    )

    products = engine_mod.product_contribution(sales_lines, unit_costs, group_of=group_of)
    totals = engine_mod.contribution_totals(products)
    ships = engine_mod.shipment_contribution(shipment_rows, landed.rows, sales_lines, unit_costs)

    # Contracts need qty sold per (customer, product) in the period.
    by_cp: dict[tuple[str, str], dict[str, float]] = {}
    for line in sales_lines:
        key = (str(line.get("customer_name") or "").strip(), str(line.get("product_name") or "").strip())
        slot = by_cp.setdefault(key, {"qty": 0.0, "value": 0.0})
        slot["qty"] += float(line.get("qty") or 0.0)
        slot["value"] += float(line.get("line_value") or 0.0)

    contract_view = contracts_mod.contract_margin(
        contract_sheet.rows, unit_costs, sales_by_customer_product=by_cp, as_of=as_of
    )
    movement = currency_mod.rate_movement(shipment_rows)
    reference_rate = currency_mod.rate_for_reference(shipment_rows)

    return {
        "period": {"label": label or f"{start} to {end}", "start": start, "end": end},
        "products": products,
        "totals": totals,
        "shipments": ships,
        "shipment_coverage": coverage(shipments),
        "unmatched_clearing": unmatched_clearing_total(journal_details),
        "currency": movement,
        "reference_rate": reference_rate,
        "contracts": contract_view,
        "inputs": {
            "landed_costs": {
                "available": landed.available, "reason": landed.reason,
                "rows": landed.row_count, "path": landed.path,
            },
            "contracts": {
                "available": contract_sheet.available, "reason": contract_sheet.reason,
                "rows": contract_sheet.row_count, "path": contract_sheet.path,
            },
        },
        "sales_line_count": len(sales_lines),
    }
