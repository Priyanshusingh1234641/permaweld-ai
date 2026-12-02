"""Money: 2-decimal rounding and Indian-format amount in words.

Mani's 21 May email, Sales module: "Round to 2 decimals; Grand Total also
shown in words (Indian format, e.g. 'Rupees One Lakh … Only')".

Nothing in the repo did either. The quotation path used `round()` to a
whole rupee (`grand_total: int(grand)`), which is fine for a quotation but
wrong for a tax invoice, where the printed figure must match the paise.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

_ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def money2(value) -> float:
    """Round to 2 decimals the way an invoice does — half UP, not Python's
    banker's rounding. `round(2.675, 2)` is 2.67 in binary float; an
    invoice must show 2.68, and the sum of the lines must match the total.
    """
    return float(Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _under_thousand(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return (_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")).strip()
    rest = n % 100
    return (_ONES[n // 100] + " Hundred" + (" " + _under_thousand(rest) if rest else "")).strip()


def number_to_indian_words(n: int) -> str:
    """Indian numbering: thousand, lakh, crore (not million/billion)."""
    if n == 0:
        return "Zero"
    parts: list[str] = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1_000)
    if crore:
        # Above 99 crore, Indian usage keeps counting in crore
        # ("One Thousand Crore"), so recurse rather than cap.
        parts.append((number_to_indian_words(crore) if crore > 999 else _under_thousand(crore)) + " Crore")
    if lakh:
        parts.append(_under_thousand(lakh) + " Lakh")
    if thousand:
        parts.append(_under_thousand(thousand) + " Thousand")
    if n:
        parts.append(_under_thousand(n))
    return " ".join(parts)


def amount_in_words(amount) -> str:
    """"Rupees One Lakh Twenty Three Thousand … and Fifty Paise Only".

    Paise are included only when there actually are any, which is how a
    real invoice reads — "Rupees One Hundred Only", not "… and Zero Paise
    Only".
    """
    value = Decimal(str(money2(amount)))
    negative = value < 0
    value = abs(value)
    rupees = int(value)
    paise = int((value - rupees) * 100)

    words = f"Rupees {number_to_indian_words(rupees)}"
    if paise:
        words += f" and {number_to_indian_words(paise)} Paise"
    words += " Only"
    return ("Minus " + words) if negative else words
