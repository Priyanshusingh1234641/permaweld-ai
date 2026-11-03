"""Shared text-to-number parsers for the analytics store.

Tally's XML renders amounts and quantities as compound display text, not
clean numbers (e.g. "88,482.00", "(-)32 Survey", "4.00 KGS") — these
parsers extract the real numeric value without inventing precision the
source text doesn't have. A value that cannot be parsed returns None
(money) or (None, original_text) (quantity) rather than a fabricated 0,
so a caller can tell "known zero" apart from "could not parse".
"""
from __future__ import annotations

import re

_NUMBER_RE = re.compile(r"\d[\d,]*\.?\d*")


def parse_money(text: str | None) -> float | None:
    """"88,482.00" -> 88482.0. None/blank -> None (not 0 — a genuinely
    absent value must never look like a known-zero balance)."""
    if text is None:
        return None
    text = str(text).strip()
    if not text:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def parse_compound_quantity(text: str | None) -> tuple[float | None, str | None]:
    """"(-)32 Survey" -> (-32.0, "Survey"); "4.00 KGS" -> (4.0, "KGS");
    "0 No's" -> (0.0, "No's"). Sign comes from a leading "(-)" or "-"
    marker (Tally's own Dr/Cr convention for this field), matching the
    exact pattern already used inline in tally_mcp.get_stock_summary() for
    the same compound-text shape. Returns (None, None) when no numeric
    token is found at all (e.g. a blank balance) rather than a fabricated
    0 — the unit text, if any, is still returned so a caller can see what
    was actually there."""
    if text is None:
        return None, None
    text = str(text).strip()
    if not text:
        return None, None
    match = _NUMBER_RE.search(text)
    if not match:
        return None, None
    qty = float(match.group().replace(",", ""))
    if qty and ("(-)" in text or text.lstrip().startswith("-")):
        qty = -qty
    unit = text[match.end():].strip() or None
    return qty, unit
