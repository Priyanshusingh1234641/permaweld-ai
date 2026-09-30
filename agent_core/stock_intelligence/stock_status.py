"""Per-product Stock Status — Smart Features Phase 4.

Audit finding (re-verified this phase, live, against `utils/stock_loader.py`
and `SMART_STOCK_DATA_AUDIT.md` §6): the existing per-product "low stock"
rule is a flat, uniform cutoff — `0 < current_stock < 5` — applied
identically to every product regardless of category or velocity
(`utils/stock_loader.py::get_stock_summary()`). It is not a tuned business
rule; nothing in this codebase ties it to a specific product's real reorder
point, lead time, or MOQ. It is therefore reused here, unchanged, but
explicitly labeled HEURISTIC rather than presented as an authoritative
business threshold — matching the identical instruction already followed
in `SMART_STOCK_DATA_AUDIT.md` and Phase 1's dashboard.

CRITICAL STOCK here means "at or below zero" (`current_stock <= 0`) — the
exact same condition `get_stock_summary()` already calls `out_of_stock`.
No new numeric threshold was invented; this module only relabels the two
existing buckets (`out_of_stock`, `low_stock`) into the 4-tier vocabulary
Phase 4 asks for, plus an honest DATA UNAVAILABLE case for a missing value.
"""
from __future__ import annotations

HEALTHY = "HEALTHY"
LOW_STOCK = "LOW STOCK"
CRITICAL_STOCK = "CRITICAL STOCK"
DATA_UNAVAILABLE = "DATA UNAVAILABLE"

LOW_STOCK_HEURISTIC_NOTE = (
    "Reuses utils/stock_loader.py's existing flat cutoff (current_stock < 5) — a uniform "
    "HEURISTIC applied identically to every product, not a per-product business rule. "
    "No new threshold was defined for Phase 4."
)


def classify_stock_status(current_stock: float | int | None) -> str:
    if current_stock is None:
        return DATA_UNAVAILABLE
    if current_stock <= 0:
        return CRITICAL_STOCK
    if current_stock < 5:
        return LOW_STOCK
    return HEALTHY
