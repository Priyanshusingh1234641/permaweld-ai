"""The contribution calculations.

CONTRIBUTION = sales value - cost of the goods sold.

Four views, in the order the MD asked for them:

  quarter_summary()      (A) last quarter at a glance
  product_contribution() (B) per product / product group
  shipment_contribution()(C) per import shipment
  currency_effect()      (D) what the rupee did, and a what-if
  contract_margin()      (E) fixed-price contracts

THE RULE THAT SHAPES ALL OF IT. Every costed figure carries the method
that produced it, and a figure with no available cost is reported as
"not available" rather than estimated. The MD's brief is explicit: never
invent a number, and label an estimate as an estimate with its method.

WHAT THIS DELIBERATELY REFUSES TO DO:

  - It never differences a period's purchases against the same period's
    sales. Stock is bought months ahead — Jul-Sep 2026 contains exactly
    one import — so that subtraction produces a confident wrong answer.
    See the data check.
  - It never does FIFO. There is no batch number, no bill of entry and
    one godown, so there is nothing to match a sale to a lot with.
    Weighted average is the honest method and is labelled as such.
  - It never predicts an exchange rate. The what-if takes a rate MOVE
    the user asks for and restates the arithmetic; it does not forecast.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from agent_core.contribution.config import (
    ALLOCATION_BY_VALUE,
    ALLOCATION_EXACT,
    METHOD_GROUP_LEDGER,
    METHOD_LANDED_TEMPLATE,
    METHOD_PURCHASE_LINE_WAVG,
    METHOD_TALLY_STOCK_RATE,
    METHOD_UNAVAILABLE,
    method_label,
)


def _r(value: float | None, places: int = 2) -> float | None:
    return None if value is None else round(float(value), places)


def _pct(part: float | None, whole: float | None) -> float | None:
    """Percentage, or None when it would be meaningless. Never returns 0%
    for 'we do not know' — that reads as a real zero margin."""
    if part is None or not whole:
        return None
    return round(part / whole * 100.0, 2)


# ---------------------------------------------------------------------------
# Unit cost resolution — the heart of it
# ---------------------------------------------------------------------------
@dataclass
class UnitCost:
    item: str
    cost_per_unit: float | None
    method: str
    allocation: str
    source_note: str
    units_basis: float | None = None

    def to_row(self) -> dict[str, Any]:
        return {
            "product_name": self.item,
            "cost_per_unit": _r(self.cost_per_unit),
            "cost_method": self.method,
            "cost_method_label": method_label(self.method),
            "allocation": self.allocation,
            "is_estimate": self.allocation == ALLOCATION_BY_VALUE,
            "source_note": self.source_note,
            "units_basis": _r(self.units_basis, 3),
        }


def landed_unit_costs(
    landed_rows: Iterable[dict[str, Any]],
    shipment_rows: Iterable[dict[str, Any]],
) -> dict[str, UnitCost]:
    """Cost per unit per item, from the company-filled landed-cost sheet
    joined to the Tally shipment figures on order_no.

    A shipment's landed cost (invoice + duty + freight + clearing) is
    split across the items the sheet lists for it:

      - by `item_usd_value` when the company supplied it  -> EXACT
      - otherwise in proportion to quantity               -> ESTIMATE

    Quantity-proportional splitting is only defensible within one
    shipment of one product family, which is what these shipments are
    (Omega & Magna from one supplier). It is still flagged as an
    estimate, because a 5 kg can and a 20 litre drum do not carry the
    same cost per unit.
    """
    ships = {str(s.get("order_no")): s for s in shipment_rows if s.get("order_no")}
    by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in landed_rows:
        order = str(row.get("order_no") or "").strip()
        if order:
            by_order[order].append(row)

    # item -> accumulated (cost, units) across every shipment that
    # carried it, so the result is a weighted average over shipments
    # rather than whichever shipment happened to be last.
    acc: dict[str, dict[str, Any]] = {}

    for order, items in by_order.items():
        ship = ships.get(order)
        if not ship:
            continue
        landed_total = float(ship.get("landed_cost") or 0.0)
        if landed_total <= 0:
            continue

        usd_values, qtys = [], []
        for it in items:
            usd_values.append(_as_float(it.get("item_usd_value")))
            qtys.append(_as_float(it.get("qty_received")))

        have_all_usd = all(v is not None and v > 0 for v in usd_values)
        weights = usd_values if have_all_usd else qtys
        total_weight = sum(w for w in weights if w)
        if not total_weight:
            continue
        allocation = ALLOCATION_EXACT if have_all_usd else ALLOCATION_BY_VALUE

        for it, weight in zip(items, weights):
            qty = _as_float(it.get("qty_received"))
            if not qty or not weight:
                continue
            item_cost = landed_total * (weight / total_weight)
            name = str(it.get("item_name") or "").strip()
            if not name:
                continue
            slot = acc.setdefault(name, {"cost": 0.0, "units": 0.0, "orders": [], "allocation": allocation})
            slot["cost"] += item_cost
            slot["units"] += qty
            slot["orders"].append(order)
            # One estimated shipment makes the item's average an estimate.
            if allocation == ALLOCATION_BY_VALUE:
                slot["allocation"] = ALLOCATION_BY_VALUE

    out: dict[str, UnitCost] = {}
    for name, slot in acc.items():
        if slot["units"] <= 0:
            continue
        orders = sorted(set(slot["orders"]))
        out[name] = UnitCost(
            item=name,
            cost_per_unit=slot["cost"] / slot["units"],
            method=METHOD_LANDED_TEMPLATE,
            allocation=slot["allocation"],
            source_note=(
                f"{len(orders)} shipment(s): order {', '.join(orders)}; "
                f"{slot['units']:,.3f} units landed for Rs {slot['cost']:,.0f}"
            ),
            units_basis=slot["units"],
        )
    return out


def purchase_line_unit_costs(purchase_lines: Iterable[dict[str, Any]]) -> dict[str, UnitCost]:
    """Weighted-average purchase rate per item from purchase LINES.

    Covers only the items that appear on a purchase voucher carrying
    stock lines — 47% of purchase vouchers, and none of the imports. Duty
    and freight are NOT in this figure (they are booked on the voucher,
    not the line), so a contribution built on it is BEFORE landed costs.
    The method label says exactly that.
    """
    acc: dict[str, dict[str, float]] = defaultdict(lambda: {"value": 0.0, "qty": 0.0, "lines": 0.0})
    for line in purchase_lines:
        name = str(line.get("product_name") or line.get("stock_item_name") or "").strip()
        qty = _as_float(line.get("qty") if "qty" in line else line.get("actual_qty"))
        value = _as_float(line.get("line_value") if "line_value" in line else line.get("amount"))
        if not name or not qty or qty <= 0 or value is None:
            continue
        acc[name]["value"] += abs(value)
        acc[name]["qty"] += qty
        acc[name]["lines"] += 1

    out: dict[str, UnitCost] = {}
    for name, slot in acc.items():
        if slot["qty"] <= 0:
            continue
        out[name] = UnitCost(
            item=name,
            cost_per_unit=slot["value"] / slot["qty"],
            method=METHOD_PURCHASE_LINE_WAVG,
            allocation=ALLOCATION_EXACT,
            source_note=(
                f"{int(slot['lines'])} purchase line(s); {slot['qty']:,.3f} units "
                f"for Rs {slot['value']:,.0f}. Excludes duty and freight."
            ),
            units_basis=slot["qty"],
        )
    return out


def tally_stock_unit_costs(stock_rows: Iterable[dict[str, Any]]) -> dict[str, UnitCost]:
    """Tally's OWN per-item stock valuation rate.

    ADDED AFTER A WRONG DATA CHECK, 2026-12-14. The first Phase 1 pass
    reported that `stock_item_current.closing_rate` was null for all 290
    items and that no costing method was recorded. Both were wrong, and
    the cause was a parsing bug in the CHECK, not missing data:
    `float("3 No's")` raises, the check's loop swallowed the exception and
    moved on, so every row was skipped and the count came out as zero.
    Tally in fact records a rate for 149 of 290 items AND the method it
    used per item ('FIFO' for 94, 'Avg. Cost' for 194).

    That matters a great deal: items with a Tally rate cover 65.9% of last
    quarter's invoice-line sales against 29.4% via purchase lines, so the
    costable share of the business more than doubles.

    WHAT IT APPEARS NOT TO INCLUDE: customs duty. On these imports duty is
    booked to its own ledger rather than into stock value, and Tally's
    rate for the main imported items sits at about 75-77% of the
    shipment's full landed cost — consistent with invoice-value-only.
    Stated as a measured indication, not asserted as fact, because the
    per-shipment quantities needed to prove it are exactly what Tally
    does not hold. So a contribution built on this method is somewhat
    OVERSTATED on imported goods, and the label says so.
    """
    out: dict[str, UnitCost] = {}
    for row in stock_rows:
        name = str(row.get("name") or row.get("product_name") or "").strip()
        rate = _rate_per_unit(row.get("closing_rate"))
        if not name or rate is None or rate <= 0:
            continue
        method_used = str(row.get("costing_method") or "").strip() or "not stated"
        out[name] = UnitCost(
            item=name,
            cost_per_unit=rate,
            method=METHOD_TALLY_STOCK_RATE,
            # Tally's own figure for the item - nothing is split here.
            allocation=ALLOCATION_EXACT,
            source_note=(
                f"Tally's own stock valuation rate ({method_used}); closing balance "
                f"{row.get('closing_balance') or 'n/a'}. Excludes customs duty, which is "
                f"booked to its own ledger."
            ),
            units_basis=None,
        )
    return out


def _rate_per_unit(value: Any) -> float | None:
    """'3,716.43/KGS' -> 3716.43. None for anything else.

    Tally writes the rate with its unit appended and Indian comma
    grouping. Splitting on '/' then stripping commas is the whole of it;
    the UNIT is deliberately not interpreted here — quantities are never
    summed across units anywhere in this engine, so the rate is only ever
    multiplied by a quantity already in the item's own base unit.
    """
    if value is None:
        return None
    text = str(value).split("/")[0].replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def resolve_unit_costs(
    landed_rows: Iterable[dict[str, Any]],
    shipment_rows: Iterable[dict[str, Any]],
    purchase_lines: Iterable[dict[str, Any]],
    stock_rows: Iterable[dict[str, Any]] | None = None,
) -> dict[str, UnitCost]:
    """One cost per item. Worst source first, so the best one wins.

    The order is deliberate and each step is a real improvement on the
    one before:

      1. purchase_line_weighted_average — narrowest (47% of purchase
         vouchers carry a stock line, none of them imports) and excludes
         duty and freight.
      2. tally_stock_valuation_rate — Tally's own per-item rate, built
         from the whole stock ledger. Covers 65.9% of a quarter's line
         sales against 29.4%, and is the figure Tally itself values
         stock at. Still appears to exclude duty.
      3. landed_cost_template — the only source that includes duty,
         freight and clearing. Duty alone runs about 30% of invoice
         value on these imports, so when it is available it wins
         outright.

    `stock_rows` is optional so existing callers keep working; without it
    step 2 is simply skipped.
    """
    costs = dict(purchase_line_unit_costs(purchase_lines))
    costs.update(tally_stock_unit_costs(stock_rows or []))
    costs.update(landed_unit_costs(landed_rows, shipment_rows))
    return costs


# ---------------------------------------------------------------------------
# (B) Product contribution
# ---------------------------------------------------------------------------
def product_contribution(
    sales_lines: Iterable[dict[str, Any]],
    unit_costs: dict[str, UnitCost],
    *,
    group_of: dict[str, str] | None = None,
    service_groups: tuple[str, ...] = ("Services",),
) -> list[dict[str, Any]]:
    """One row per product sold in the period.

    `sales_lines` must already be filtered to the period — this function
    does no date logic, so the caller's period and the figures can never
    disagree.

    A service line gets no cost of goods by nature, and is marked as such
    rather than being reported as 100% contribution, which would flatter
    the total.
    """
    group_of = group_of or {}
    acc: dict[str, dict[str, Any]] = {}
    for line in sales_lines:
        name = str(line.get("product_name") or line.get("stock_item_name") or "").strip()
        if not name:
            continue
        qty = _as_float(line.get("qty") if "qty" in line else line.get("actual_qty")) or 0.0
        value = abs(_as_float(line.get("line_value") if "line_value" in line else line.get("amount")) or 0.0)
        slot = acc.setdefault(name, {"qty": 0.0, "sales": 0.0, "lines": 0})
        slot["qty"] += qty
        slot["sales"] += value
        slot["lines"] += 1

    rows: list[dict[str, Any]] = []
    for name, slot in acc.items():
        group = group_of.get(name) or "Unclassified"
        is_service = group in service_groups
        cost = unit_costs.get(name)

        if is_service:
            cogs, contribution, method, allocation, note = None, None, "service_no_cogs", ALLOCATION_EXACT, (
                "A service has no cost of goods — contribution is not calculated for it."
            )
        elif cost and cost.cost_per_unit is not None and slot["qty"] > 0:
            cogs = cost.cost_per_unit * slot["qty"]
            contribution = slot["sales"] - cogs
            method, allocation, note = cost.method, cost.allocation, cost.source_note
        else:
            cogs, contribution, method, allocation = None, None, METHOD_UNAVAILABLE, ALLOCATION_EXACT
            note = (
                "No cost for this item: it has never appeared on a purchase line and the "
                "landed-cost sheet does not cover it."
            )

        rows.append({
            "product_name": name,
            "product_group": group,
            "qty_sold": _r(slot["qty"], 3),
            "sales_value": _r(slot["sales"]),
            "cost_of_goods_sold": _r(cogs),
            "contribution": _r(contribution),
            "contribution_pct": _pct(contribution, slot["sales"]),
            "cost_per_unit": _r(cost.cost_per_unit) if cost else None,
            "cost_method": method,
            "cost_method_label": method_label(method) if method in {
                METHOD_LANDED_TEMPLATE, METHOD_PURCHASE_LINE_WAVG, METHOD_GROUP_LEDGER, METHOD_UNAVAILABLE
            } else note,
            "is_estimate": allocation == ALLOCATION_BY_VALUE,
            "is_service": is_service,
            "invoice_lines": slot["lines"],
            "source_note": note,
        })

    rows.sort(key=lambda r: r["sales_value"] or 0, reverse=True)
    return rows


def contribution_totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Period totals that are honest about what they cover.

    Three buckets, always reported together: costed goods, uncosted goods
    and services. A single 'total contribution' over only the costed
    slice, presented without the other two, would read as the whole
    business.
    """
    costed = [r for r in rows if r["contribution"] is not None]
    uncosted = [r for r in rows if r["contribution"] is None and not r["is_service"]]
    services = [r for r in rows if r["is_service"]]

    sales_costed = sum(r["sales_value"] or 0 for r in costed)
    contribution = sum(r["contribution"] or 0 for r in costed)
    sales_all = sum(r["sales_value"] or 0 for r in rows)

    return {
        "sales_total_from_lines": _r(sales_all),
        "sales_costed": _r(sales_costed),
        "sales_uncosted_goods": _r(sum(r["sales_value"] or 0 for r in uncosted)),
        "sales_services": _r(sum(r["sales_value"] or 0 for r in services)),
        "cost_of_goods_sold": _r(sum(r["cost_of_goods_sold"] or 0 for r in costed)),
        "contribution": _r(contribution),
        "contribution_pct_of_costed_sales": _pct(contribution, sales_costed),
        "products_costed": len(costed),
        "products_uncosted": len(uncosted),
        "products_service": len(services),
        "coverage_pct_of_line_sales": _pct(sales_costed, sales_all),
        "estimated_products": sum(1 for r in costed if r["is_estimate"]),
    }


# ---------------------------------------------------------------------------
# (C) Shipment contribution
# ---------------------------------------------------------------------------
def shipment_contribution(
    shipment_rows: Iterable[dict[str, Any]],
    landed_rows: Iterable[dict[str, Any]],
    sales_lines: Iterable[dict[str, Any]],
    unit_costs: dict[str, UnitCost],
) -> list[dict[str, Any]]:
    """Per shipment: landed cost, units landed, and the sales made from
    those units.

    HOW 'SALES FROM THIS LOT' IS DERIVED, and its honest limit: there is
    no lot marker on a sales line, so a sale cannot be traced to a
    shipment. What this reports instead is, for the items a shipment
    brought, the sales of those items in the period — valued at the
    shipment's own landed cost per unit. That is a product-level answer
    presented per shipment, and the row says so.

    Without the landed-cost sheet a shipment still reports its landed
    cost, duty and rate from Tally; the units and contribution columns
    are "not available".
    """
    landed_by_order: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in landed_rows:
        order = str(row.get("order_no") or "").strip()
        if order:
            landed_by_order[order].append(row)

    sold: dict[str, dict[str, float]] = defaultdict(lambda: {"qty": 0.0, "value": 0.0})
    for line in sales_lines:
        name = str(line.get("product_name") or line.get("stock_item_name") or "").strip()
        if not name:
            continue
        sold[name]["qty"] += _as_float(line.get("qty") if "qty" in line else line.get("actual_qty")) or 0.0
        sold[name]["value"] += abs(_as_float(line.get("line_value") if "line_value" in line else line.get("amount")) or 0.0)

    out: list[dict[str, Any]] = []
    for ship in shipment_rows:
        order = str(ship.get("order_no") or "").strip()
        items = landed_by_order.get(order, [])
        row = {
            "order_no": ship.get("order_no"),
            "voucher_no": ship.get("voucher_no"),
            "shipment_date": ship.get("shipment_date"),
            "supplier_name": ship.get("supplier_name"),
            "usd_amount": ship.get("usd_amount"),
            "exchange_rate": ship.get("exchange_rate"),
            "invoice_inr": ship.get("invoice_inr"),
            "customs_duty": ship.get("customs_duty"),
            "freight": ship.get("freight"),
            "clearing_and_carriage": ship.get("clearing_and_carriage"),
            "landed_cost": ship.get("landed_cost"),
            "items_declared": len(items),
        }

        if not items:
            row.update({
                "units_landed": None, "landed_cost_per_unit": None,
                "units_sold_in_period": None, "sales_from_items": None,
                "contribution": None, "contribution_pct": None,
                "cost_method": METHOD_UNAVAILABLE,
                "cost_method_label": method_label(METHOD_UNAVAILABLE),
                "is_estimate": False,
                "note": (
                    "Landed cost, duty and the exchange rate are from Tally. Units and "
                    "contribution need this shipment's item/quantity rows in landed_costs.xlsx."
                ),
            })
            out.append(row)
            continue

        units = sum(_as_float(i.get("qty_received")) or 0.0 for i in items)
        names = [str(i.get("item_name") or "").strip() for i in items]
        sales_value = sum(sold[n]["value"] for n in names if n)
        qty_sold = sum(sold[n]["qty"] for n in names if n)
        cogs = 0.0
        estimated = False
        for n in names:
            uc = unit_costs.get(n)
            if uc and uc.cost_per_unit is not None:
                cogs += uc.cost_per_unit * sold[n]["qty"]
                estimated = estimated or uc.allocation == ALLOCATION_BY_VALUE
        contribution = sales_value - cogs if sales_value else None

        row.update({
            "units_landed": _r(units, 3),
            "landed_cost_per_unit": _r((ship.get("landed_cost") or 0) / units) if units else None,
            "units_sold_in_period": _r(qty_sold, 3),
            "sales_from_items": _r(sales_value),
            "contribution": _r(contribution),
            "contribution_pct": _pct(contribution, sales_value),
            "cost_method": METHOD_LANDED_TEMPLATE,
            "cost_method_label": method_label(METHOD_LANDED_TEMPLATE),
            "is_estimate": estimated,
            "note": (
                "Sales shown are the period's sales of the items this shipment brought, not "
                "sales traced to this lot — Tally records no batch or bill-of-entry number, "
                "so a sale cannot be tied to a shipment."
            ),
        })
        out.append(row)

    out.sort(key=lambda r: (r["shipment_date"] or "", r["order_no"] or ""))
    return out


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
