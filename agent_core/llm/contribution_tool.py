"""PermaBot's window onto the contribution engine. md-only.

ONE tool, five views, rather than five tools. The MD's brief says "staff
are not very experienced, keep it simple", and a single
`get_contribution(view=...)` is both simpler to explain and cheaper for
the model to choose correctly than five near-identical tool names.

EVERY PAYLOAD CARRIES ITS METHOD AND ITS COVERAGE. A contribution figure
without the method that produced it is a figure nobody can check, and
roughly half of last quarter's sales value has no cost in Tally at all
(see private_docs/CONTRIBUTION_DATA_CHECK.md). So each view reports:

  - `coverage`     — how much of the period's sales the figure covers
  - `cost_methods` — which methods produced the rows
  - `not_available`— what is missing and why

The model is told, in the tool description, to state coverage whenever it
quotes a contribution total. The payload makes it impossible to answer
honestly without it, because the uncosted slice is a named field rather
than an omission.

Row caps exist so a 56-product quarter cannot blow the context window;
the cap is reported, never silently applied.
"""
from __future__ import annotations

from datetime import date
from typing import Any

MAX_PRODUCT_ROWS = 25
MAX_SHIPMENT_ROWS = 25
MAX_CONTRACT_ROWS = 30

VIEWS = ("summary", "products", "shipments", "currency", "contracts")


def _cap(rows: list[dict[str, Any]], limit: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if len(rows) <= limit:
        return rows, {"returned": len(rows), "total": len(rows), "capped": False}
    return rows[:limit], {"returned": limit, "total": len(rows), "capped": True}


def _method_mix(rows: list[dict[str, Any]]) -> dict[str, int]:
    mix: dict[str, int] = {}
    for row in rows:
        method = row.get("cost_method") or "unknown"
        mix[method] = mix.get(method, 0) + 1
    return mix


def _coverage_block(period: dict[str, Any], totals: dict[str, Any]) -> dict[str, Any]:
    """The honesty block every view repeats."""
    from agent_core.contribution.config import tally_cost_as_of, tally_cost_as_of_note

    cost_as_of = tally_cost_as_of()
    cost_note = tally_cost_as_of_note(cost_as_of)
    return {
        "period": period,
        "sales_total_from_invoice_lines": totals.get("sales_total_from_lines"),
        "sales_we_could_cost": totals.get("sales_costed"),
        "sales_we_could_not_cost": totals.get("sales_uncosted_goods"),
        "sales_that_are_services": totals.get("sales_services"),
        "coverage_pct_of_line_sales": totals.get("coverage_pct_of_line_sales"),
        "products_costed": totals.get("products_costed"),
        "products_without_a_cost": totals.get("products_uncosted"),
        # MD demo brief, 2026-12-14 — every costed product in the store
        # today rests on Tally's average cost, so an answer that quotes a
        # margin without this is quoting an unlabelled estimate. Same
        # wording the screen shows (one source: config.py), so the two
        # cannot drift.
        "cost_as_of": cost_as_of,
        "cost_basis_label": cost_note,
        "must_say": (
            "Any contribution total covers only the sales we could cost "
            f"({totals.get('coverage_pct_of_line_sales')}% of invoice-line sales). "
            "Say that figure whenever you quote a contribution total, and say that "
            "services carry no cost of goods. "
            f"Every figure costed from Tally's average cost is an ESTIMATE — say \"{cost_note}\" "
            "when you quote one, and never present it as an exact cost."
        ),
    }


def build_contribution_payload(
    view: str,
    *,
    period_start: str | None = None,
    period_end: str | None = None,
    what_if_pct: float | None = None,
    what_if_rate: float | None = None,
    product: str | None = None,
    as_of: date | None = None,
    period_builder: Any = None,
) -> dict[str, Any]:
    """The tool's whole result. `period_builder` is injectable so the
    tests never touch the real Tally store."""
    from agent_core.contribution import currency as currency_mod
    from agent_core.contribution.service import build_period, last_full_quarter

    view = (view or "summary").strip().lower()
    if view not in VIEWS:
        return {
            "status": "INVALID_VIEW",
            "reason": f"Unknown view {view!r}. Use one of: {', '.join(VIEWS)}.",
        }

    if period_start and period_end:
        label = f"{period_start} to {period_end}"
        start, end = period_start, period_end
    else:
        label, start, end = last_full_quarter(as_of)

    builder = period_builder or build_period
    data = builder(start, end, label=label, as_of=as_of)

    period = data["period"]
    totals = data["totals"]
    coverage = _coverage_block(period, totals)
    inputs = data["inputs"]

    base: dict[str, Any] = {
        "status": "success",
        "view": view,
        "coverage": coverage,
        "inputs": inputs,
        "data_source": "Tally (synced) + the company-filled landed-cost / contracts sheets",
    }

    if view == "summary":
        base.update({
            "totals": totals,
            # By CONTRIBUTION, not by sales. data["products"] arrives
            # sorted by sales_value (right for "what do we sell most of"),
            # and taking its first five here would have labelled a
            # high-turnover, near-zero-margin product a "top
            # contributor" — the exact mistake this whole page exists to
            # stop the MD making.
            "top_contributors": [
                {k: r[k] for k in ("product_name", "product_group", "sales_value", "contribution", "contribution_pct", "cost_method")}
                for r in sorted(
                    (r for r in data["products"] if r["contribution"] is not None),
                    key=lambda r: r["contribution"], reverse=True,
                )
            ][:5],
            "lowest_contributors": [
                {k: r[k] for k in ("product_name", "product_group", "sales_value", "contribution", "contribution_pct", "cost_method")}
                for r in sorted(
                    (r for r in data["products"] if r["contribution_pct"] is not None),
                    key=lambda r: r["contribution_pct"],
                )
            ][:5],
            "currency_headline": {
                "first_rate": data["currency"].get("first_rate"),
                "last_rate": data["currency"].get("last_rate"),
                "rate_change_pct": data["currency"].get("rate_change_pct"),
                "extra_inr_at_latest_rate": data["currency"].get("extra_inr_at_latest_rate"),
            } if data["currency"].get("available") else {"available": False, "reason": data["currency"].get("reason")},
            "contracts_headline": data["contracts"].get("summary") if data["contracts"].get("available") else {
                "available": False, "reason": data["contracts"].get("reason"),
            },
        })
        return base

    if view == "products":
        rows = data["products"]
        if product:
            needle = product.strip().lower()
            rows = [r for r in rows if needle in (r["product_name"] or "").lower()
                    or needle in (r["product_group"] or "").lower()]
        capped, meta = _cap(rows, MAX_PRODUCT_ROWS)
        base.update({
            "products": capped,
            "row_info": meta,
            "cost_methods": _method_mix(rows),
            "not_available": [
                {"product_name": r["product_name"], "sales_value": r["sales_value"], "why": r["source_note"]}
                for r in rows if r["contribution"] is None and not r["is_service"]
            ][:10],
        })
        return base

    if view == "shipments":
        capped, meta = _cap(data["shipments"], MAX_SHIPMENT_ROWS)
        base.update({
            "shipments": capped,
            "row_info": meta,
            "shipment_coverage": data["shipment_coverage"],
            "clearing_not_linked_to_any_shipment": data["unmatched_clearing"],
            "must_say": (
                "Tally records no batch number and no bill of entry, so a sale cannot be "
                "traced to a shipment. Sales shown against a shipment are the period's "
                "sales of the items that shipment brought."
            ),
        })
        return base

    if view == "currency":
        movement = data["currency"]
        base.update({"rate_movement": movement})
        if what_if_pct is not None or what_if_rate is not None:
            # The +/-50% sensitivity bound, for the absolute form. Checked
            # here because it has to be measured against the real latest
            # recorded rate, which only exists once the period is built -
            # a hardcoded rupee band would drift away from the figure it
            # is meant to protect. A missing reference rate is not treated
            # as "in range": what_if() itself returns unavailable for it.
            reference = data.get("reference_rate")
            if (
                what_if_rate is not None
                and reference
                and abs((float(what_if_rate) - float(reference)) / float(reference)) > 0.50
            ):
                base["what_if"] = {
                    "available": False,
                    "reason": (
                        f"A rate of {float(what_if_rate):g} is more than 50% away from "
                        f"{float(reference):g}, the latest rate written on our own import "
                        "vouchers. That is a different business, not a sensitivity - ask for a "
                        "rate closer to the current one."
                    ),
                }
                return base
            stock_rows = [
                {
                    "product_name": r["product_name"],
                    "closing_qty": r["qty_sold"],
                    "cost_per_unit": r["cost_per_unit"],
                    "is_estimate": r["is_estimate"],
                }
                for r in data["products"]
                if r["cost_per_unit"] is not None and r["qty_sold"]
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
            # "goes up 5%" and "goes to 90" are the same question asked
            # two ways; the second is passed through as an absolute rate
            # so the percentage is derived from the real reference rate
            # instead of being rounded by hand on the way in.
            base["what_if"] = currency_mod.what_if(
                None if what_if_rate is not None else float(what_if_pct),
                target_rate=float(what_if_rate) if what_if_rate is not None else None,
                stock_rows=stock_rows,
                contract_rows=contract_rows,
                reference_rate=data["reference_rate"],
            )
            base["what_if_basis_note"] = (
                "The stock figure applies the move to the quantity SOLD in the period at "
                "its landed cost — a sensitivity on one period's volume, not a valuation "
                "of stock on hand, which Tally does not give a usable per-unit cost for."
            )
        return base

    # contracts
    contracts = data["contracts"]
    if not contracts.get("available"):
        base.update({
            "contracts_available": False,
            "reason": contracts.get("reason"),
            "what_is_needed": (
                "contracts.xlsx: customer, product, contract rate, start date, end date, "
                "and whether a price increase may be passed on. Nothing in Tally, the "
                "quotation log or the awarded-tender records holds a contract rate."
            ),
        })
        return base
    capped, meta = _cap(contracts["contracts"], MAX_CONTRACT_ROWS)
    base.update({
        "contracts_available": True,
        "contracts": capped,
        "row_info": meta,
        "summary": contracts["summary"],
        "as_of": contracts["as_of"],
        "must_say": (
            "A contract rate is fixed for its term; the cost shown is TODAY's landed cost. "
            "A negative margin means we are selling below what the goods now cost us, and "
            "a contract whose price_revision_allowed is false cannot be repriced until it ends."
        ),
    })
    return base
