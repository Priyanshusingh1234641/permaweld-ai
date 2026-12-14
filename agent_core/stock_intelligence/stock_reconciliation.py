"""Stock Reconciliation — Smart Features Phase 4.

Compares Expected Stock (Opening − Verified Dispatched) against Actual
Current Stock (the entered Balance) PURELY AS A CHECK — this is exactly
the formula SMART_STOCK_DATA_AUDIT.md established is NOT reliable as a way
to derive current stock, so it is never used that way here. `current_stock`
remains authoritative regardless of this check's outcome; a mismatch is
reported, never used to overwrite or "correct" the entered Balance.

Verified Dispatched normally comes from the Dispatch Log (a multi-month
window — see InventoryAgent's own SLOW_MOVING caveat, reused verbatim:
the entered Balance may reflect real-world adjustments that window
doesn't capture). Found live, 2026-12-01: that log is currently fully
empty (the bootstrap workbook it reads has no real dispatch rows), so
product_intelligence.py falls back to the stock manager's daily report's
own same-day Dispatch column instead — see `source_used` on each row
below for which one actually applied to that product. Both Opening and
Current Stock are always shown side by side with Expected so a human can
judge either way.
"""
from __future__ import annotations

from typing import Any

MATCHED = "MATCHED"
DISCREPANCY_DETECTED = "DISCREPANCY DETECTED"
DATA_NOT_AVAILABLE = "DATA NOT AVAILABLE"

RECONCILIATION_EPSILON = 0.01


def _reconciliation_note(log_rows: int, same_day_rows: int) -> str:
    """The "why a discrepancy is not necessarily an error" caveat, worded
    for the source that ACTUALLY produced the figures in this run.

    This used to be one fixed sentence blaming "the Dispatch Log's limited
    coverage window". That went stale the moment the same-day fallback was
    added (see product_intelligence._latest_report_dispatched_by_product):
    on this machine the Dispatch Log contributes nothing at all, so the
    note was describing a source no row had used, and omitting the real
    and much sharper caveat — that a single day's dispatch cannot explain
    a balance built up over months.
    """
    common = (
        "This check compares the entered Balance against Opening minus Verified Dispatched. "
        "A discrepancy does NOT necessarily indicate an error. The entered Balance "
        "(current_stock) remains authoritative regardless of this check's outcome; nothing "
        "is auto-corrected."
    )
    if same_day_rows and not log_rows:
        return (
            "This check compares the entered Balance against Opening minus Verified Dispatched. "
            "Verified Dispatched here is the stock manager's latest daily report's own Dispatch "
            "column — a SINGLE DAY's movement, because the Dispatch Log currently has no rows "
            "at all. A discrepancy does NOT necessarily indicate an error, and is expected "
            "wherever Opening reflects months of movement that one day's Dispatch figure cannot "
            "account for, or where real-world adjustments (returns, physical counts, "
            "corrections) have been made. The entered Balance (current_stock) remains "
            "authoritative regardless of this check's outcome; nothing is auto-corrected."
        )
    if same_day_rows and log_rows:
        return (
            f"{common} Sources are MIXED across rows: {log_rows} checked against the Dispatch "
            f"Log (a multi-month window) and {same_day_rows} against the stock manager's daily "
            "report's own same-day Dispatch column. See each row's own source_used. A "
            "discrepancy may reflect real-world adjustments neither source captures, or — for "
            "a same-day row — Opening reflecting months of movement one day cannot explain."
        )
    return (
        "This check compares the entered Balance against Opening minus Verified Dispatched "
        "(the Dispatch Log, a multi-month window). A discrepancy does NOT necessarily indicate "
        "an error — it may reflect real-world adjustments (returns, physical counts, "
        "corrections) that window does not capture. The entered Balance (current_stock) "
        "remains authoritative regardless of this check's outcome; nothing is auto-corrected."
    )


def build_stock_reconciliation(product_table: list[dict[str, Any]]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    matched_count = 0
    discrepancy_count = 0
    unavailable_count = 0
    # Which dispatched-quantity source each checked row actually used, so
    # the summary note below can describe the real caveat rather than a
    # fixed sentence about a source that may not have applied to anything.
    log_rows = 0
    same_day_rows = 0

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

        dispatched_source = ((product.get("data_source") or {}).get("dispatched_qty")) or "Dispatch Log"
        if "daily report" in dispatched_source:
            same_day_rows += 1
        else:
            log_rows += 1
        rows.append({
            "product": product["product"],
            "expected_stock": round(expected_stock, 2),
            "actual_current_stock": current_stock,
            "difference": round(difference, 2),
            "status": status,
            "source_used": f"Opening minus Verified Dispatched ({dispatched_source}) vs. entered Balance",
            "data_quality": "real",
        })

    discrepancies = [r for r in rows if r["status"] == DISCREPANCY_DETECTED]
    discrepancies.sort(key=lambda r: abs(r["difference"]), reverse=True)

    return {
        "data_quality": "real" if rows else "DATA_NOT_AVAILABLE",
        "note": _reconciliation_note(log_rows, same_day_rows),
        "products_checked": len(rows),
        "matched_count": matched_count,
        "discrepancy_count": discrepancy_count,
        "unavailable_for_check_count": unavailable_count,
        "discrepancies": discrepancies[:50],
    }
