"""Import shipments, reconstructed from what Tally actually records.

WHY THIS PARSES NARRATION TEXT. Tally here is not configured for
multi-currency at all — the `currency` master holds exactly one record
and its name is `"?"`, the base currency. There is no currency field, no
exchange-rate field, no bill-of-entry field, no batch number, and one
single godown ("Main Location"). Measured, not assumed: see
private_docs/CONTRIBUTION_DATA_CHECK.md.

What the business DOES record, consistently, is a narration like:

    "Import of Omega & Magna from ITW SOuth Korea against Order No. O 1003
     for USD 31223.12 (Less Freight USD 480.82) @ 84.35"

and, on the matching freight/clearing journals:

    "Sea Freight, Cargo Handling, Delivery order ... of Omega & Magna,
     imported agaisnt Order No. O 1003"

So the **order number is the shipment key**, and it is the only thing in
this data that links a landed cost to the lot it belongs to. 20 distinct
order numbers appear on both sides.

WHAT THIS DELIBERATELY DOES NOT DO. It does not infer units received. No
import voucher carries a stock line (0 of 20), so quantity per item is
simply absent, and a per-unit landed cost cannot be computed from Tally
alone. That comes from the company-filled landed-cost sheet or not at
all. Two of the twenty narrations split the family ("O 28659.54 + M
4147.20") — useful, but two out of twenty is not a method, so it is
surfaced as a note rather than used as a number.

Every value returned is either read verbatim from a voucher field, read
verbatim from a narration, or a sum of voucher amounts. Nothing is
scaled, forecast or estimated here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# --- narration patterns, each written against the real strings ----------
# USD amount. Real data includes "USD  34,347.62" (two spaces, a comma)
# and "USD 31223.12" — so the comma is optional and whitespace is loose.
_USD = re.compile(r"\bUSD\s*([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)

# Exchange rate, always written after an '@'. Two or three digits before
# the decimal (84.35 ... 97.20). Anchored to '@' so a stray number in the
# narration can never be mistaken for a rate.
_RATE = re.compile(r"@\s*([0-9]{2,3}(?:\.[0-9]+)?)")

# Order number. Three real spellings, in priority order:
#   "against Order No. O 1003" / "against Order No O  2002"
#   "against order no. 2008"            <- no 'O' prefix
#   "O 3003 USD 40130.24 @ 97.05"       <- bare, at the start
_ORDER_PATTERNS = (
    re.compile(r"order\s*no\.?\s*O?\s*[-]?\s*([0-9]{3,5})\b", re.I),
    re.compile(r"\bO\s?[-]?\s?([0-9]{3,5})\b"),
)

# The one narration shape that splits Omega from Magna in USD.
_FAMILY_SPLIT = re.compile(
    r"\(\s*O\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*\+\s*M\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*\)", re.I
)

# Ledger-name patterns for the landed-cost components. Matched against
# the real ledger names listed in the data check, not invented.
_DUTY = re.compile(r"customs\s*duty", re.I)
_CLEARING = re.compile(r"customs\s*clear|carriage\s*inward|clearing\s*expense", re.I)
_FREIGHT = re.compile(r"\bfreight\b", re.I)
_FX = re.compile(r"exchange\s*fluctuation", re.I)
# Recoverable taxes are NOT a cost — input GST is credited back.
_RECOVERABLE_TAX = re.compile(r"\b(IGST|CGST|SGST|UTGST|TCS|TDS)\b", re.I)


def _num(text: str | None) -> float | None:
    if text is None:
        return None
    try:
        return float(text.replace(",", "").strip())
    except (AttributeError, ValueError):
        return None


def parse_usd(narration: str | None) -> float | None:
    """The shipment's USD invoice value, verbatim. None when not stated —
    never zero, which would read as a free shipment."""
    m = _USD.search(narration or "")
    return _num(m.group(1)) if m else None


def parse_exchange_rate(narration: str | None) -> float | None:
    """The rate the business itself wrote on the voucher. None when the
    narration does not state one (2 of 20 real imports do not).

    Never falls back to a market rate, an interpolation between
    neighbouring shipments, or today's rate. A missing rate is reported
    as missing, because inventing one would silently change the
    contribution on that shipment.
    """
    m = _RATE.search(narration or "")
    rate = _num(m.group(1)) if m else None
    # A rate outside this band is not a USD/INR rate — most likely a
    # percentage or a quantity that happened to follow an '@'. Refuse it
    # rather than carry a wrong rate into a currency calculation.
    if rate is not None and not (40.0 <= rate <= 200.0):
        return None
    return rate


def parse_order_no(narration: str | None) -> str | None:
    """The shipment key. Returned as the bare digits ('1003'), because
    the same shipment is written 'O 1003' on the purchase voucher and
    'Order No. O 1003' or 'order no. 2008' on its journals — only the
    digits are stable across both."""
    text = narration or ""
    for pattern in _ORDER_PATTERNS:
        m = pattern.search(text)
        if m:
            return m.group(1)
    return None


def parse_family_split_usd(narration: str | None) -> dict[str, float] | None:
    """{'OMEGA': usd, 'MAGNA': usd} when the narration splits them, else
    None. Informational only — see this module's docstring."""
    m = _FAMILY_SPLIT.search(narration or "")
    if not m:
        return None
    omega, magna = _num(m.group(1)), _num(m.group(2))
    if omega is None or magna is None:
        return None
    return {"OMEGA": omega, "MAGNA": magna}


def looks_like_import(record: dict[str, Any]) -> bool:
    """A purchase voucher is treated as an import when its narration says
    USD. Deliberately narrow: a foreign-sounding party name alone is not
    enough (TLV India Private Limited is domestic; TLV PTE LTD is not),
    and the narration is what actually evidences a foreign-currency
    purchase in this data."""
    return "USD" in (record.get("narration") or "").upper()


@dataclass
class Shipment:
    """One import shipment, as Tally evidences it."""

    order_no: str | None
    voucher_no: str
    date: str
    supplier: str
    invoice_inr: float
    usd_amount: float | None
    exchange_rate: float | None
    customs_duty: float
    freight: float
    clearing_from_journals: float
    fx_booked: float
    narration: str
    family_split_usd: dict[str, float] | None = None
    clearing_journal_vouchers: list[str] = field(default_factory=list)
    has_stock_lines: bool = False

    @property
    def landed_cost(self) -> float:
        """Invoice + duty + freight + clearing. Recoverable GST is
        excluded on purpose — input tax is credited back and is not a
        cost of the goods."""
        return self.invoice_inr + self.customs_duty + self.freight + self.clearing_from_journals

    @property
    def implied_rate(self) -> float | None:
        """Invoice INR / USD — a cross-check on the stated rate, not a
        replacement for it. They differ legitimately when the narration's
        USD figure is gross and the invoice is net of a rebate."""
        if not self.usd_amount:
            return None
        return round(self.invoice_inr / self.usd_amount, 4)

    def to_row(self) -> dict[str, Any]:
        return {
            "order_no": self.order_no,
            "voucher_no": self.voucher_no,
            "shipment_date": self.date,
            "supplier_name": self.supplier,
            "invoice_inr": round(self.invoice_inr, 2),
            "usd_amount": self.usd_amount,
            "exchange_rate": self.exchange_rate,
            "implied_rate": self.implied_rate,
            "customs_duty": round(self.customs_duty, 2),
            "freight": round(self.freight, 2),
            "clearing_and_carriage": round(self.clearing_from_journals, 2),
            "fx_booked_by_tally": round(self.fx_booked, 2),
            "landed_cost": round(self.landed_cost, 2),
            "clearing_journal_count": len(self.clearing_journal_vouchers),
            "has_stock_lines": self.has_stock_lines,
            "family_split_omega_usd": (self.family_split_usd or {}).get("OMEGA"),
            "family_split_magna_usd": (self.family_split_usd or {}).get("MAGNA"),
            "narration": self.narration,
        }


def _ledger_sum(record: dict[str, Any], pattern: re.Pattern[str], *, sign: int = 1) -> float:
    """Sum the non-party ledger entries whose name matches.

    `sign` picks which side to take: Tally stores a purchase/expense
    debit and the party credit with opposite signs, and which one is
    negative differs between a purchase voucher and a journal. Callers
    pass the sign they verified against the real records rather than
    this module guessing.
    """
    total = 0.0
    for entry in record.get("ledger_entries") or []:
        if entry.get("is_party_ledger") == "Yes":
            continue
        name = entry.get("ledger_name") or ""
        if not pattern.search(name):
            continue
        if _RECOVERABLE_TAX.search(name):
            continue
        amount = entry.get("amount")
        if not isinstance(amount, (int, float)):
            continue
        value = amount * sign
        if value > 0:
            total += value
    return total


def clearing_by_order(journal_details: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """{order_no: {'amount': float, 'vouchers': [...]}} from the freight /
    customs-clearing journals.

    Only journals whose narration states an order number are matched. A
    clearing journal with no order number is NOT spread across shipments
    by value — that would move real money onto shipments that may not
    have incurred it. It is left out and counted, so the gap is visible.
    """
    out: dict[str, dict[str, Any]] = {}
    for rec in journal_details:
        order = parse_order_no(rec.get("narration"))
        if not order:
            continue
        amount = _ledger_sum(rec, _CLEARING, sign=-1)
        if not amount:
            continue
        slot = out.setdefault(order, {"amount": 0.0, "vouchers": []})
        slot["amount"] += amount
        slot["vouchers"].append(rec.get("voucher_no"))
    return out


def unmatched_clearing_total(journal_details: list[dict[str, Any]]) -> dict[str, Any]:
    """Clearing/carriage booked in journals that name no order number.
    Reported alongside every shipment view so the figure is honest about
    what it leaves out."""
    total = 0.0
    count = 0
    for rec in journal_details:
        if parse_order_no(rec.get("narration")):
            continue
        amount = _ledger_sum(rec, _CLEARING, sign=-1)
        if amount:
            total += amount
            count += 1
    return {"amount": round(total, 2), "voucher_count": count}


def build_shipments(
    purchase_details: list[dict[str, Any]],
    journal_details: list[dict[str, Any]],
) -> list[Shipment]:
    """Every import shipment Tally evidences, newest last.

    Both arguments are plain lists of the `data` payloads from the Tally
    historical store, so this function touches no file and no global —
    which is what makes it testable against a fixture rather than the
    real store.
    """
    clearing = clearing_by_order(journal_details)
    shipments: list[Shipment] = []

    for rec in purchase_details:
        if not looks_like_import(rec):
            continue
        narration = rec.get("narration") or ""
        order = parse_order_no(narration)
        party_amount = 0.0
        for entry in rec.get("ledger_entries") or []:
            if entry.get("is_party_ledger") == "Yes" and isinstance(entry.get("amount"), (int, float)):
                party_amount += float(entry["amount"])

        matched = clearing.get(order or "", {"amount": 0.0, "vouchers": []})
        shipments.append(
            Shipment(
                order_no=order,
                voucher_no=str(rec.get("voucher_no") or ""),
                date=str(rec.get("date") or ""),
                supplier=str(rec.get("party") or ""),
                invoice_inr=abs(party_amount),
                usd_amount=parse_usd(narration),
                exchange_rate=parse_exchange_rate(narration),
                customs_duty=_ledger_sum(rec, _DUTY, sign=1),
                freight=_ledger_sum(rec, _FREIGHT, sign=1),
                clearing_from_journals=float(matched["amount"]),
                fx_booked=_ledger_sum(rec, _FX, sign=1),
                narration=narration,
                family_split_usd=parse_family_split_usd(narration),
                clearing_journal_vouchers=list(matched["vouchers"]),
                has_stock_lines=bool(rec.get("inventory_entries")),
            )
        )

    shipments.sort(key=lambda s: (s.date, s.voucher_no))
    return shipments


def rate_history(shipments: list[Shipment]) -> list[dict[str, Any]]:
    """The exchange rate per shipment, oldest first — the series behind
    'the rupee moved'. Shipments with no stated rate are excluded here
    (they would otherwise read as a rate of zero) and counted by the
    caller via `coverage()`."""
    return [
        {
            "shipment_date": s.date,
            "order_no": s.order_no,
            "supplier_name": s.supplier,
            "exchange_rate": s.exchange_rate,
            "usd_amount": s.usd_amount,
            "invoice_inr": round(s.invoice_inr, 2),
        }
        for s in shipments
        if s.exchange_rate is not None
    ]


def coverage(shipments: list[Shipment]) -> dict[str, Any]:
    """What fraction of the shipment data is actually usable, stated
    plainly so no view has to pretend it is complete."""
    total = len(shipments)
    return {
        "shipments": total,
        "with_exchange_rate": sum(1 for s in shipments if s.exchange_rate is not None),
        "with_usd_amount": sum(1 for s in shipments if s.usd_amount is not None),
        "with_order_no": sum(1 for s in shipments if s.order_no),
        "with_clearing_matched": sum(1 for s in shipments if s.clearing_from_journals > 0),
        "with_stock_lines": sum(1 for s in shipments if s.has_stock_lines),
    }
