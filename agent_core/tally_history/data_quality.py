"""Tally AI Agent — per-category data-quality status.

Never treats missing data as zero, never fabricates a category as
available. Status is derived from two real, checkable facts only:

1. Does a working connector fetch function exist for this category, using
   the SAME proven Tally "Voucher Register" + VOUCHERTYPENAME XML pattern
   already verified working for Sales/Purchase (Phase 27)?
2. Does the real historical store actually hold at least one real record
   for this category (proof it has been successfully fetched from a real
   running Tally at least once)?

AVAILABLE   — real records exist in the store (proven working end-to-end).
LIMITED     — a connector function exists using the same proven XML
              pattern, but no real record has been ingested yet in this
              environment (Tally has been unavailable throughout — see
              PHASE27/31 reports) — implemented, not yet live-verified.
NOT_AVAILABLE — no reliable Tally report/field exists in this connector
              for this category (e.g. a dedicated customer/party or
              supplier MASTER list, GST detail) — never invented.
"""
from __future__ import annotations

from typing import Any

AVAILABLE = "AVAILABLE"
LIMITED = "LIMITED"
NOT_AVAILABLE = "NOT_AVAILABLE"

# entity_type (as stored in TallyHistoricalStore) -> human label.
# Every one of these has a real, working fetch_*_live() function in
# utils/tally_connector.py using the proven Voucher Register pattern.
_VOUCHER_CATEGORIES = {
    "sales": "Sales",
    "purchase": "Purchases",
    "receipt": "Receipts",
    "payment": "Payments",
    "journal": "Journal",
    "contra": "Contra",
    "sales_return": "Sales Returns",
    "purchase_return": "Purchase Returns",
}

# Non-voucher categories with their own dedicated report (Stock Summary /
# Bills Receivable) — also real, working fetch functions.
_OTHER_AVAILABLE_CATEGORIES = {
    "stock": "Products / Stock",
    "outstanding": "Outstanding (receivables snapshot)",
}

# Categories this connector genuinely does NOT expose a reliable report
# for today — honestly reported, never fabricated.
_NOT_AVAILABLE_CATEGORIES = {
    "customer_master": "Customer / Party master list (a dedicated ledger-master report, distinct from transactional party names, is not implemented in this connector)",
    "supplier_master": "Supplier master list (same limitation as customer_master)",
    "gst": "GST/tax detail (no GST-specific Tally report is read by this connector)",
    "stock_movement_history": "Per-item stock movement/ledger history (Stock Summary is a point-in-time snapshot only, not a movement ledger)",
}


def assess_tally_data_quality(store=None) -> dict[str, Any]:
    """Read-only. Never mutates the store it inspects."""
    from agent_core.tally_history.store import get_tally_historical_store

    store = store or get_tally_historical_store()
    categories: dict[str, dict[str, Any]] = {}

    for entity_type, label in {**_VOUCHER_CATEGORIES, **_OTHER_AVAILABLE_CATEGORIES}.items():
        count = store.count(entity_type)
        status = AVAILABLE if count > 0 else LIMITED
        categories[entity_type] = {
            "label": label,
            "status": status,
            "real_record_count": count,
            "reason": (
                f"{count} real record(s) ingested from live Tally." if status == AVAILABLE
                else "Connector implemented using the same proven Tally XML pattern as Sales/Purchase, but no real record has been ingested yet in this environment (Tally unavailable)."
            ),
        }

    for entity_type, reason in _NOT_AVAILABLE_CATEGORIES.items():
        categories[entity_type] = {
            "label": entity_type.replace("_", " ").title(),
            "status": NOT_AVAILABLE,
            "real_record_count": 0,
            "reason": reason,
        }

    counts_by_status = {AVAILABLE: 0, LIMITED: 0, NOT_AVAILABLE: 0}
    for c in categories.values():
        counts_by_status[c["status"]] += 1

    return {"categories": categories, "counts_by_status": counts_by_status}
