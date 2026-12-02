"""GST split and invoice totals.

Mani's 21 May email, Sales module:
  - "Apply GST" toggle, default ON
  - rate dropdown 0 / 5 / 12 / 18 / 28, default 18
  - Karnataka billing -> CGST (rate/2) + SGST (rate/2); any other state ->
    IGST (full rate); switches automatically when the state changes
  - Subtotal, CGST+SGST or IGST (rate and amount), GST Amount, Grand Total
  - 2 decimals

`modules_data.calculate_gst()` already did the Karnataka/IGST split, but
it took no "apply" flag, did no rounding, and compared the state with a
bare `state.lower() == "karnataka"` — so "KARNATAKA " or an alias missed
and silently became IGST. This is the one real implementation now;
modules_data delegates to it.
"""
from __future__ import annotations

from .money import amount_in_words, money2
from .states import is_home_state

GST_RATES: list[float] = [0, 5, 12, 18, 28]
DEFAULT_GST_RATE = 18.0


class InvalidGstRateError(ValueError):
    pass


def line_total(qty, rate) -> float:
    return money2(float(qty or 0) * float(rate or 0))


def compute_totals(items: list[dict], *, state: str, apply_gst: bool = True, gst_rate: float = DEFAULT_GST_RATE) -> dict:
    """One real calculation path for every caller.

    `items` are dicts with at least `qty` and `rate` (the Sales module's
    own per-line `total_price` is recomputed here, never trusted from the
    client — a client-sent total is how an invoice ends up not adding up).
    """
    rate = float(gst_rate if gst_rate is not None else DEFAULT_GST_RATE)
    if apply_gst and rate not in GST_RATES:
        raise InvalidGstRateError(f"GST rate must be one of {', '.join(str(int(r)) for r in GST_RATES)} percent")

    priced = [{**i, "total_price": line_total(i.get("qty"), i.get("rate"))} for i in items]
    subtotal = money2(sum(i["total_price"] for i in priced))

    if not apply_gst or rate == 0:
        return {
            "items": priced,
            "subtotal": subtotal,
            "apply_gst": bool(apply_gst),
            "gst_rate": 0.0 if not apply_gst else rate,
            "gst_type": "NONE",
            "cgst_rate": 0.0, "cgst_amount": 0.0,
            "sgst_rate": 0.0, "sgst_amount": 0.0,
            "igst_rate": 0.0, "igst_amount": 0.0,
            "gst_amount": 0.0,
            "grand_total": subtotal,
            "grand_total_in_words": amount_in_words(subtotal),
        }

    if is_home_state(state):
        half = money2(subtotal * (rate / 2) / 100)
        # Derive the total from the two halves so CGST + SGST always
        # equals GST Amount exactly, even when rate/2 rounds.
        gst_amount = money2(half * 2)
        split = {
            "gst_type": "CGST+SGST",
            "cgst_rate": rate / 2, "cgst_amount": half,
            "sgst_rate": rate / 2, "sgst_amount": half,
            "igst_rate": 0.0, "igst_amount": 0.0,
        }
    else:
        gst_amount = money2(subtotal * rate / 100)
        split = {
            "gst_type": "IGST",
            "cgst_rate": 0.0, "cgst_amount": 0.0,
            "sgst_rate": 0.0, "sgst_amount": 0.0,
            "igst_rate": rate, "igst_amount": gst_amount,
        }

    grand_total = money2(subtotal + gst_amount)
    return {
        "items": priced,
        "subtotal": subtotal,
        "apply_gst": True,
        "gst_rate": rate,
        **split,
        "gst_amount": gst_amount,
        "grand_total": grand_total,
        "grand_total_in_words": amount_in_words(grand_total),
    }
