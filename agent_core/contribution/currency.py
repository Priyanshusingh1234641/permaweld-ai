"""(D) What the rupee did to import cost, and what a move would do.

THE ONLY RATES USED ARE THE ONES THE BUSINESS ITSELF WROTE ON ITS
VOUCHERS. There is no market feed here, no interpolation between
shipments, and no forecast. The MD's brief says "never predict a future
rate" and this module has no code path that could.

Two things it answers:

  rate_movement()  - what the rate actually was, shipment by shipment,
                     and what the same dollars would have cost at the
                     earliest and latest recorded rate.
  what_if()        - "if USD/INR moves +X%, what happens to the cost of
                     current stock and to fixed-price contracts". The
                     user supplies X; this restates the arithmetic.

A what-if is arithmetic on a hypothetical the user chose, not a
prediction, and every result says so in `basis`.
"""
from __future__ import annotations

from typing import Any, Iterable

from agent_core.contribution.config import ALLOCATION_BY_VALUE


def _r(v: float | None, p: int = 2) -> float | None:
    return None if v is None else round(float(v), p)


def rate_movement(shipment_rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """The recorded rate series and what it cost us.

    `extra_inr_at_latest_rate` is the honest headline: the same USD
    invoices, repriced at the most recent recorded rate, minus what they
    actually cost. It is a restatement of history — not a claim about
    what the next shipment will cost.
    """
    priced = [
        r for r in shipment_rows
        if r.get("exchange_rate") and r.get("usd_amount")
    ]
    priced.sort(key=lambda r: (r.get("shipment_date") or "", r.get("order_no") or ""))
    if not priced:
        return {
            "available": False,
            "reason": "No import voucher states an exchange rate.",
            "shipments": [],
        }

    first, last = priced[0], priced[-1]
    first_rate = float(first["exchange_rate"])
    last_rate = float(last["exchange_rate"])
    total_usd = sum(float(r["usd_amount"]) for r in priced)
    # RECONSTRUCTED, not booked. The narration's USD figure is routinely
    # GROSS of a freight rebate or a distributor incentive that was never
    # paid - order 1007 states "USD 46,141.28 ... less freight Rebate USD
    # 760.45 & Incentive 10925.24" - so USD x rate overstates what Tally
    # actually booked by Rs 31.9 lakh across the 18 priced shipments.
    # Both figures are reported, because quoting the reconstruction as
    # "what we paid" would be wrong by that much.
    reconstructed_inr = sum(float(r["usd_amount"]) * float(r["exchange_rate"]) for r in priced)
    booked_inr = sum(float(r.get("invoice_inr") or 0.0) for r in priced)

    return {
        "available": True,
        "reason": "",
        "shipment_count": len(priced),
        "first_shipment_date": first.get("shipment_date"),
        "last_shipment_date": last.get("shipment_date"),
        "first_rate": _r(first_rate, 4),
        "last_rate": _r(last_rate, 4),
        "rate_change": _r(last_rate - first_rate, 4),
        "rate_change_pct": _r((last_rate - first_rate) / first_rate * 100.0),
        "total_usd": _r(total_usd),
        "cost_at_actual_rates": _r(reconstructed_inr),
        "invoice_inr_actually_booked": _r(booked_inr),
        "reconstruction_gap": _r(reconstructed_inr - booked_inr),
        "cost_if_all_at_first_rate": _r(total_usd * first_rate),
        "cost_if_all_at_last_rate": _r(total_usd * last_rate),
        "extra_inr_at_latest_rate": _r(total_usd * last_rate - reconstructed_inr),
        "basis": (
            "Rates are read verbatim from the import voucher narrations. The 'if all at' "
            "figures reprice the SAME dollars at one rate — a restatement of what happened, "
            "not a forecast. IMPORTANT: cost_at_actual_rates is USD x rate, a RECONSTRUCTION; "
            "invoice_inr_actually_booked is what Tally really booked, and it is lower because "
            "the narration's USD is often gross of a rebate or incentive that was never paid. "
            "Quote the booked figure for 'what we paid' and the reconstruction only as the "
            "like-for-like base of the repricing."
        ),
        "shipments": [
            {
                "shipment_date": r.get("shipment_date"),
                "order_no": r.get("order_no"),
                "supplier_name": r.get("supplier_name"),
                "usd_amount": r.get("usd_amount"),
                "exchange_rate": r.get("exchange_rate"),
                "invoice_inr": r.get("invoice_inr"),
                "landed_cost": r.get("landed_cost"),
            }
            for r in priced
        ],
    }


def what_if(
    move_pct: float | None = None,
    *,
    target_rate: float | None = None,
    stock_rows: Iterable[dict[str, Any]] | None = None,
    contract_rows: Iterable[dict[str, Any]] | None = None,
    reference_rate: float | None = None,
) -> dict[str, Any]:
    """'If USD/INR moves by X%, contribution changes by Y.'

    `reference_rate` is the latest rate the company itself recorded —
    passed in, never looked up. Without one this returns unavailable
    rather than assuming a rate.

    The import-content assumption is stated, not hidden: a rupee move
    changes the IMPORTED part of a product's cost. Where the landed-cost
    sheet tells us a product's cost, the whole of it is treated as
    import content for these shipments (they are 100% imported goods
    from one foreign supplier), and that is said in `basis`.

    TWO WAYS TO ASK THE SAME QUESTION. "If the dollar goes up 5%" is a
    `move_pct`; "if the dollar goes to 90" is a `target_rate` — an
    absolute USD/INR level. The owner asks it the second way as often as
    the first, and deriving the percentage by hand is where the answer
    went wrong: 97.20 to 90 is -7.41%, not -7.00% or "about 7%", and the
    rupee figure moves with it. So the absolute form is computed here,
    exactly, from the same reference rate, rather than being turned into
    a rounded percentage somewhere upstream. Exactly one of the two must
    be given; both, or neither, is an error rather than a guess.
    """
    if (move_pct is None) == (target_rate is None):
        return {
            "available": False,
            "reason": (
                "Give EITHER a percentage move (e.g. +5%) OR a target rate (e.g. 90), "
                "not both and not neither."
            ),
        }
    if reference_rate is None or reference_rate <= 0:
        return {
            "available": False,
            "reason": (
                "No recorded exchange rate to work from — the import vouchers in range "
                "state none."
            ),
        }

    if target_rate is not None:
        if target_rate <= 0:
            return {
                "available": False,
                "reason": "A target rate must be a positive number of rupees per dollar.",
            }
        # Derived from the two rates themselves, so the percentage shown
        # and the rupee figure can never be computed off different moves.
        new_rate = float(target_rate)
        factor = (new_rate - reference_rate) / reference_rate
        move_pct = factor * 100.0
        asked_as = "target_rate"
    else:
        factor = float(move_pct) / 100.0
        new_rate = reference_rate * (1.0 + factor)
        asked_as = "move_pct"

    stock_impact = None
    stock_detail: list[dict[str, Any]] = []
    rows = list(stock_rows or [])
    if rows:
        total = 0.0
        for row in rows:
            qty = float(row.get("closing_qty") or 0.0)
            cpu = row.get("cost_per_unit")
            if not qty or cpu is None:
                continue
            delta = float(cpu) * qty * factor
            total += delta
            stock_detail.append({
                "product_name": row.get("product_name"),
                "closing_qty": _r(qty, 3),
                "cost_per_unit": _r(float(cpu)),
                "current_cost_value": _r(float(cpu) * qty),
                "cost_change": _r(delta),
                "is_estimate": bool(row.get("is_estimate")),
            })
        stock_impact = _r(total)

    contract_impact = None
    contract_detail: list[dict[str, Any]] = []
    crows = list(contract_rows or [])
    if crows:
        total = 0.0
        for row in crows:
            qty = float(row.get("qty_committed") or row.get("qty_sold") or 0.0)
            cpu = row.get("cost_per_unit")
            if not qty or cpu is None:
                continue
            delta = float(cpu) * qty * factor
            total += delta
            contract_detail.append({
                "customer_name": row.get("customer_name"),
                "product_name": row.get("product_name"),
                "qty_basis": _r(qty, 3),
                "contract_rate": row.get("contract_rate"),
                "cost_per_unit": _r(float(cpu)),
                "contribution_now": row.get("contribution_total"),
                "contribution_change": _r(-delta),
                "price_revision_allowed": row.get("price_revision_allowed"),
            })
        contract_impact = _r(total)

    return {
        "available": True,
        "reason": "",
        "move_pct": _r(move_pct, 4),
        "asked_as": asked_as,
        "target_rate": _r(float(target_rate), 4) if target_rate is not None else None,
        "reference_rate": _r(reference_rate, 4),
        "hypothetical_rate": _r(new_rate, 4),
        "stock_cost_change": stock_impact,
        "contract_contribution_change": _r(-contract_impact) if contract_impact is not None else None,
        "stock_detail": stock_detail,
        "contract_detail": contract_detail,
        "basis": (
            f"HYPOTHETICAL, not a forecast. "
            + (
                f"Takes the rate to {_r(new_rate, 4)} from {_r(reference_rate, 4)}, the latest "
                f"rate written on our own import vouchers - a {move_pct:+.2f}% move, computed "
                f"from those two rates rather than rounded. "
                if asked_as == "target_rate"
                else f"Applies a {move_pct:+.1f}% move to "
                f"{_r(reference_rate, 4)}, the latest rate written on our own import vouchers. "
            ) + (
            "A rupee move changes the imported part of cost; these products are imported "
            "in full from one foreign supplier, so the whole unit cost is moved. "
            "Contract contribution falls by the cost increase because a fixed-price "
            "contract cannot pass it on."
            )
        ),
    }


def rate_for_reference(shipment_rows: Iterable[dict[str, Any]]) -> float | None:
    """The most recent rate the company recorded. None when none exists —
    callers must handle that rather than defaulting to anything."""
    priced = [r for r in shipment_rows if r.get("exchange_rate")]
    if not priced:
        return None
    priced.sort(key=lambda r: (r.get("shipment_date") or "", r.get("order_no") or ""))
    return float(priced[-1]["exchange_rate"])
