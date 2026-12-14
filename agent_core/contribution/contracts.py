"""(E) Fixed-price contracts, and what the rupee has done to them.

The MD's point, in his words: "Old customers sign 2-3 year contracts and
price increases cannot be passed on for 2 years." So the question is not
"what is the margin" but "what is the margin NOW, against what it was
when we signed, and how many months are we still stuck with it".

NOTHING HERE COMES FROM TALLY. There is no contract rate, start date,
end date or revision clause anywhere — not in Tally, not in the quotation
log, not in awarded.json (checked: it carries `po_validity: 12` months
and no rate). Every figure below needs contracts.xlsx. Where it is not
filled, this returns unavailable with that reason, and never guesses a
rate from, say, the average selling price — which would produce a margin
that looks real and is not.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Iterable

from agent_core.contribution.config import METHOD_UNAVAILABLE, method_label


def _r(v: float | None, p: int = 2) -> float | None:
    return None if v is None else round(float(v), p)


def _parse_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _months_between(start: date, end: date) -> int:
    """Whole months remaining, floor. Never negative."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(months, 0)


def _truthy_yes(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"yes", "y", "true", "1"}:
        return True
    if text in {"no", "n", "false", "0"}:
        return False
    return None


def contract_margin(
    contract_rows: Iterable[dict[str, Any]],
    unit_costs: dict[str, Any],
    *,
    sales_by_customer_product: dict[tuple[str, str], dict[str, float]] | None = None,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Per contract: the agreed rate against today's landed cost.

    `unit_costs` maps product -> UnitCost (from engine.resolve_unit_costs).
    `sales_by_customer_product` supplies the quantity actually sold under
    each contract in the period, so the margin can be shown in rupees and
    not only per unit; without it, per-unit figures are still reported.
    """
    rows = list(contract_rows)
    as_of = as_of or date.today()

    if not rows:
        return {
            "available": False,
            "reason": (
                "contracts.xlsx has not been filled in. No contract rate exists in Tally, "
                "in the quotation log or in the awarded-tender records — it was checked."
            ),
            "contracts": [],
            "summary": {},
        }

    sales = sales_by_customer_product or {}
    out: list[dict[str, Any]] = []

    for row in rows:
        customer = str(row.get("customer_name") or "").strip()
        product = str(row.get("product_name") or "").strip()
        rate = _as_float(row.get("contract_rate"))
        start = _parse_date(row.get("start_date"))
        end = _parse_date(row.get("end_date"))
        revision = _truthy_yes(row.get("price_revision_allowed"))

        cost = unit_costs.get(product)
        cost_now = getattr(cost, "cost_per_unit", None) if cost else None
        method = getattr(cost, "method", METHOD_UNAVAILABLE) if cost else METHOD_UNAVAILABLE
        is_estimate = bool(getattr(cost, "allocation", "") == "allocated_by_value") if cost else False

        margin_per_unit = (rate - cost_now) if (rate is not None and cost_now is not None) else None
        margin_pct = (
            round(margin_per_unit / rate * 100.0, 2)
            if margin_per_unit is not None and rate else None
        )

        sold = sales.get((customer, product), {})
        qty_sold = sold.get("qty")
        contribution_total = (
            _r(margin_per_unit * qty_sold) if margin_per_unit is not None and qty_sold else None
        )

        months_left = _months_between(as_of, end) if end and end >= as_of else (0 if end else None)
        expired = bool(end and end < as_of)

        out.append({
            "customer_name": customer,
            "product_name": product,
            "contract_rate": _r(rate),
            "start_date": start.isoformat() if start else None,
            "end_date": end.isoformat() if end else None,
            "price_revision_allowed": revision,
            "months_remaining": months_left,
            "is_expired": expired,
            "cost_per_unit_now": _r(cost_now),
            "cost_method": method,
            "cost_method_label": method_label(method),
            "is_estimate": is_estimate,
            "margin_per_unit": _r(margin_per_unit),
            "margin_pct": margin_pct,
            "qty_sold_in_period": _r(qty_sold, 3) if qty_sold else None,
            "sales_value_in_period": _r(sold.get("value")) if sold.get("value") else None,
            "contribution_total": contribution_total,
            "is_loss_making": bool(margin_per_unit is not None and margin_per_unit < 0),
            "is_low_margin": bool(margin_pct is not None and 0 <= margin_pct < 10),
            "note": (
                "Cost is today's landed cost; the rate is fixed for the term. "
                "A negative margin means we are selling below what the goods now cost us."
                if margin_per_unit is not None
                else "No landed cost for this product yet, so the margin cannot be shown."
            ),
        })

    out.sort(key=lambda r: (r["margin_pct"] is None, r["margin_pct"] if r["margin_pct"] is not None else 0))

    priced = [r for r in out if r["margin_per_unit"] is not None]
    return {
        "available": True,
        "reason": "",
        "as_of": as_of.isoformat(),
        "contracts": out,
        "summary": {
            "contracts_total": len(out),
            "contracts_costed": len(priced),
            "contracts_without_cost": len(out) - len(priced),
            "loss_making": sum(1 for r in out if r["is_loss_making"]),
            "low_margin_under_10pct": sum(1 for r in out if r["is_low_margin"]),
            "expired": sum(1 for r in out if r["is_expired"]),
            "locked_no_revision": sum(1 for r in out if r["price_revision_allowed"] is False),
            "contribution_in_period": _r(sum(r["contribution_total"] or 0 for r in out)) or None,
            "soonest_expiry_months": min(
                (r["months_remaining"] for r in out if r["months_remaining"] is not None),
                default=None,
            ),
        },
    }


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
