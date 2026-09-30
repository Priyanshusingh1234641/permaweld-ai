"""Stock Reconciliation — Smart Features Phase 4.

Compares Expected Stock (Opening − Verified Dispatched, from the Dispatch
Log) against Actual Current Stock (the entered Balance in the live Excel
source) PURELY AS A CHECK — this is exactly the formula
SMART_STOCK_DATA_AUDIT.md established is NOT reliable as a way to derive
current stock, so it is never used that way here. `current_stock` remains
authoritative regardless of this check's outcome; a mismatch is reported,
never used to overwrite or "correct" the entered Balance.

A discrepancy does not necessarily indicate an error: the entered Balance
may reflect real-world adjustments (returns, physical counts, corrections)
that the ~115-row Dispatch Log's ~3-month coverage window does not capture
(see InventoryAgent's own SLOW_MOVING caveat, reused verbatim). Both values
are always shown side by side so a human can judge.
"""
from __future__ import annotations

from typing import Any

MATCHED = "MATCHED"
DISCREPANCY_DETECTED = "DISCREPANCY DETECTED"
DATA_NOT_AVAILABLE = "DATA NOT AVAILABLE"

RECONCILIATION_EPSILON = 0.01


def build_stock_reconciliation(product_table: list[dict[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    matched_count = 0
    discrepancy_count = 0
    unavailable_count = 0

    for product in product_table:
        current_stock = product.get("current_stock")
        opening_stock = product.get("opening_stock")
        verified_dispatched = product.get("verified_dispatched_qty")

        if current_stock is None or opening_stock is None or verified_dispatched is None:
            unavailable_count += 1
            continue

        expected_stock = opening_stock - verified_dispatched
        difference = current_stock - expected_stock
        status = MATCHED if abs(difference) < RECONCILIATION_EPSILON else DISCREPANCY_DETECTED
        if status == MATCHED:
            matched_count += 1
        else:
            discrepancy_count += 1

        rows.append({
            "product": product["product"],
            "expected_stock": round(expected_stock, 2),
            "actual_current_stock": current_stock,
            "difference": round(difference, 2),
            "status": status,
            "source_used": "Opening (live Excel) minus Verified Dispatched (Dispatch Log) vs. entered Balance (live Excel)",
            "data_quality": "real",
        })

    discrepancies = [r for r in rows if r["status"] == DISCREPANCY_DETECTED]
    discrepancies.sort(key=lambda r: abs(r["difference"]), reverse=True)

    return {
        "data_quality": "real" if rows else "DATA_NOT_AVAILABLE",
        "note": (
            "This check compares the entered Balance against Opening minus Verified Dispatched. "
            "A discrepancy does NOT necessarily indicate an error — it may reflect real-world "
            "adjustments (returns, physical counts, corrections) the Dispatch Log's limited "
            "coverage window does not capture. The entered Balance (current_stock) remains "
            "authoritative regardless of this check's outcome; nothing is auto-corrected."
        ),
        "products_checked": len(rows),
        "matched_count": matched_count,
        "discrepancy_count": discrepancy_count,
        "unavailable_for_check_count": unavailable_count,
        "discrepancies": discrepancies[:50],
    }
