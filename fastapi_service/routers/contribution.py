"""Contribution API — the MD's brief, 2026-12-14. md-only.

READ-ONLY. Every endpoint is a projection over the synced Tally store and
the two company-filled sheets; nothing here writes a record, and there is
no write endpoint to add later by accident.

ROLE IS CHECKED HERE TOO, not only in Express. The Express route carries
`requireRole("md")` and this layer repeats the check, because the data is
landed COST and therefore margin — the single most commercially sensitive
view in the app. Two independent gates on the same rule is the pattern
`tender.py` already uses for awarded writes.

COVERAGE TRAVELS WITH EVERY RESPONSE. Roughly a third of a quarter's
invoice-line sales still cannot be costed, and a contribution total that
arrives without that number can be read as the whole business. The
`coverage` block is part of the payload shape, not an optional extra, so
the page cannot render a figure without having been handed its coverage.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

#: Mirrors agent_core/llm/tools.py's TOOL_ROLE_REQUIREMENTS for
#: get_contribution and server/src/routes/contribution.routes.ts's own
#: requireRole("md"). A contract test fails if the three drift.
ALLOWED_ROLES = ("md",)


def _require_md(role: str) -> None:
    """Refuse anything that is not md — INCLUDING an absent role.

    Every `role` parameter below defaults to "" rather than to "md". The
    house style elsewhere in this service is a permissive default (e.g.
    tender.py's `role: str = "desk2"`), which is fine for data a desk may
    see anyway; it is the wrong default here. This endpoint returns what
    goods COST us, so a caller that forgets to pass a role must be
    refused, not handed the most sensitive view in the app.
    """
    if role not in ALLOWED_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Contribution data is restricted to the MD — it shows what goods cost us.",
        )


def _period(period_start: str | None, period_end: str | None) -> tuple[str, str, str]:
    from agent_core.contribution.service import last_full_quarter

    if period_start and period_end:
        if period_start > period_end:
            raise HTTPException(status_code=400, detail="period_start must not be after period_end.")
        return f"{period_start} to {period_end}", period_start, period_end
    return last_full_quarter()


def _build(period_start: str | None, period_end: str | None) -> dict[str, Any]:
    from agent_core.contribution.service import build_period

    label, start, end = _period(period_start, period_end)
    return build_period(start, end, label=label)


def _tally_cost_as_of() -> str | None:
    """Delegates to agent_core.contribution.config, which owns this date
    so the screen and PermaBot's English answer cannot word it or date it
    differently."""
    from agent_core.contribution.config import tally_cost_as_of

    return tally_cost_as_of()


def _coverage(data: dict[str, Any]) -> dict[str, Any]:
    """The honesty block. Same shape the PermaBot tool returns, so the
    page and an English answer can never disagree about coverage."""
    totals = data["totals"]
    cost_as_of = _tally_cost_as_of()
    return {
        "period": data["period"],
        "sales_total_from_lines": totals["sales_total_from_lines"],
        "sales_costed": totals["sales_costed"],
        "sales_uncosted_goods": totals["sales_uncosted_goods"],
        "sales_services": totals["sales_services"],
        "coverage_pct": totals["coverage_pct_of_line_sales"],
        "products_costed": totals["products_costed"],
        "products_uncosted": totals["products_uncosted"],
        "products_service": totals["products_service"],
        "headline": _coverage_sentence(totals),
        # Requirement from the MD demo brief, 2026-12-14: anything costed
        # from Tally's average cost must be labelled an estimate AND carry
        # the date that cost was read. Sent with every response for the
        # same reason coverage is — the page must never be able to render
        # such a figure without the date to label it with.
        "cost_as_of": cost_as_of,
        "cost_as_of_note": _cost_as_of_note(cost_as_of),
    }


def _cost_as_of_note(as_of: str | None) -> str:
    """Same wording PermaBot uses — see config.tally_cost_as_of_note."""
    from agent_core.contribution.config import tally_cost_as_of_note

    return tally_cost_as_of_note(as_of)


def _coverage_sentence(totals: dict[str, Any]) -> str:
    """One plain-English line the page shows on every tab. Written here,
    once, rather than in the frontend — so the wording cannot drift
    between the screen and what PermaBot says."""
    pct = totals.get("coverage_pct_of_line_sales")
    if pct is None:
        return "No sales with stock lines in this period, so there is nothing to cost."
    uncosted = totals.get("products_uncosted") or 0
    tail = (
        f" {uncosted} product(s) have no cost at all — they are listed, not left out."
        if uncosted else ""
    )
    return (
        f"Covers {pct:.0f}% of this period's invoice-line sales. Services carry no cost "
        f"of goods and are counted separately.{tail}"
    )


@router.get("/summary")
def contribution_summary(
    role: str = "",
    period_start: str | None = Query(None),
    period_end: str | None = Query(None),
) -> dict[str, Any]:
    """Quarter Summary tab: the headline cards, best/worst products, and
    the currency and contract headlines."""
    _require_md(role)
    data = _build(period_start, period_end)
    products = data["products"]
    costed = [p for p in products if p["contribution"] is not None]

    return {
        "status": "success",
        "coverage": _coverage(data),
        "totals": data["totals"],
        "inputs": data["inputs"],
        "top_contributors": sorted(costed, key=lambda r: r["contribution"], reverse=True)[:5],
        "lowest_contributors": sorted(
            (p for p in costed if p["contribution_pct"] is not None),
            key=lambda r: r["contribution_pct"],
        )[:5],
        "by_group": _by_group(products),
        "currency": {
            k: data["currency"].get(k)
            for k in (
                "available", "reason", "first_rate", "last_rate", "rate_change_pct",
                "extra_inr_at_latest_rate", "invoice_inr_actually_booked", "shipment_count",
            )
        },
        "contracts_summary": (
            data["contracts"].get("summary")
            if data["contracts"].get("available")
            else {"available": False, "reason": data["contracts"].get("reason")}
        ),
    }


def _by_group(products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sales and contribution per product group — the chart on the
    summary tab. A group's contribution is the sum of only its COSTED
    products, and `costed_sales` is reported alongside so the bar is
    never read as covering the whole group."""
    acc: dict[str, dict[str, Any]] = {}
    for row in products:
        slot = acc.setdefault(row["product_group"] or "Unclassified", {
            "product_group": row["product_group"] or "Unclassified",
            "sales_value": 0.0, "costed_sales": 0.0, "contribution": 0.0,
            "products": 0, "products_costed": 0,
        })
        slot["sales_value"] += row["sales_value"] or 0
        slot["products"] += 1
        if row["contribution"] is not None:
            slot["costed_sales"] += row["sales_value"] or 0
            slot["contribution"] += row["contribution"]
            slot["products_costed"] += 1
    rows = list(acc.values())
    for row in rows:
        row["sales_value"] = round(row["sales_value"], 2)
        row["costed_sales"] = round(row["costed_sales"], 2)
        row["contribution"] = round(row["contribution"], 2)
        row["contribution_pct"] = (
            round(row["contribution"] / row["costed_sales"] * 100, 2) if row["costed_sales"] else None
        )
    rows.sort(key=lambda r: r["sales_value"], reverse=True)
    return rows


@router.get("/products")
def contribution_products(
    role: str = "",
    period_start: str | None = Query(None),
    period_end: str | None = Query(None),
) -> dict[str, Any]:
    """Products tab. Every product in the period, costed or not — the
    uncosted ones are returned too, flagged, never filtered out."""
    _require_md(role)
    data = _build(period_start, period_end)
    return {
        "status": "success",
        "coverage": _coverage(data),
        "products": data["products"],
        "method_counts": _method_counts(data["products"]),
    }


def _method_counts(products: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in products:
        key = row.get("cost_method") or "unknown"
        counts[key] = counts.get(key, 0) + 1
    return counts


@router.get("/shipments")
def contribution_shipments(
    role: str = "",
    period_start: str | None = Query(None),
    period_end: str | None = Query(None),
) -> dict[str, Any]:
    """Shipments tab. Every import shipment on record — not only the
    period's, because a shipment bought months ago is what the period's
    sales came out of."""
    _require_md(role)
    data = _build(period_start, period_end)
    return {
        "status": "success",
        "coverage": _coverage(data),
        "shipments": data["shipments"],
        "shipment_coverage": data["shipment_coverage"],
        "unmatched_clearing": data["unmatched_clearing"],
        "caveat": (
            "Tally records no batch number and no bill of entry, so a sale cannot be "
            "traced to the shipment it came from. Sales shown against a shipment are "
            "this period's sales of the items that shipment brought."
        ),
    }


@router.get("/currency")
def contribution_currency(
    role: str = "",
    period_start: str | None = Query(None),
    period_end: str | None = Query(None),
    what_if_pct: float | None = Query(None, ge=-50, le=50),
) -> dict[str, Any]:
    """Currency Effect tab. `what_if_pct` is bounded at +/-50 by the
    query validator: beyond that it is not a sensitivity, and returning a
    vast number that reads as a projection is worse than refusing."""
    _require_md(role)
    from agent_core.contribution import currency as currency_mod

    data = _build(period_start, period_end)
    payload: dict[str, Any] = {
        "status": "success",
        "coverage": _coverage(data),
        "rate_movement": data["currency"],
        "reference_rate": data["reference_rate"],
    }
    if what_if_pct is not None:
        stock_rows = [
            {
                "product_name": r["product_name"], "closing_qty": r["qty_sold"],
                "cost_per_unit": r["cost_per_unit"], "is_estimate": r["is_estimate"],
            }
            for r in data["products"] if r["cost_per_unit"] is not None and r["qty_sold"]
        ]
        contract_rows = [
            {
                "customer_name": c["customer_name"], "product_name": c["product_name"],
                "qty_sold": c["qty_sold_in_period"], "cost_per_unit": c["cost_per_unit_now"],
                "contract_rate": c["contract_rate"], "contribution_total": c["contribution_total"],
                "price_revision_allowed": c["price_revision_allowed"],
            }
            for c in (data["contracts"].get("contracts") or [])
            if c.get("cost_per_unit_now") is not None
        ]
        payload["what_if"] = currency_mod.what_if(
            float(what_if_pct), stock_rows=stock_rows,
            contract_rows=contract_rows, reference_rate=data["reference_rate"],
        )
    return payload


@router.get("/contracts")
def contribution_contracts(
    role: str = "",
    period_start: str | None = Query(None),
    period_end: str | None = Query(None),
) -> dict[str, Any]:
    """Contracts tab. Returns `available: false` with the reason and what
    is needed, rather than an empty table that reads as 'no contracts'."""
    _require_md(role)
    data = _build(period_start, period_end)
    contracts = data["contracts"]
    if not contracts.get("available"):
        return {
            "status": "success",
            "coverage": _coverage(data),
            "available": False,
            "reason": contracts.get("reason"),
            "what_is_needed": (
                "contracts.xlsx — customer, product, contract rate, start and end date, and "
                "whether a price increase may be passed on. No contract rate exists in Tally, "
                "in the quotation log or in the awarded-tender records."
            ),
            "contracts": [],
            "summary": {},
        }
    return {
        "status": "success",
        "coverage": _coverage(data),
        "available": True,
        "reason": "",
        "contracts": contracts["contracts"],
        "summary": contracts["summary"],
        "as_of": contracts["as_of"],
    }


@router.get("/periods")
def contribution_periods(role: str = "") -> dict[str, Any]:
    """The period selector's options: the last eight completed calendar
    quarters, newest first, plus the default.

    Only COMPLETED quarters are offered. A part-quarter against a whole
    one is the comparison that makes any business look like it fell, and
    the brief asks for last quarter as the default for that reason.
    """
    _require_md(role)
    from agent_core.contribution.service import _MONTH_ABBR, last_full_quarter

    label, start, end = last_full_quarter()
    options: list[dict[str, str]] = []
    year, month = int(end[:4]), int(end[5:7])
    for _ in range(8):
        first_month = month - 2
        last_day = {3: 31, 6: 30, 9: 30, 12: 31}[month]
        options.append({
            "label": f"{_MONTH_ABBR[first_month]}-{_MONTH_ABBR[month]} {year}",
            "start": f"{year:04d}-{first_month:02d}-01",
            "end": f"{year:04d}-{month:02d}-{last_day:02d}",
        })
        month -= 3
        if month < 1:
            month += 12
            year -= 1
    return {"status": "success", "default": {"label": label, "start": start, "end": end}, "options": options}
