"""Historical Stock Comparison — Smart Features Phase 4.

Audit performed before writing this module (see
SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md for the full write-up):

1. Is current stock authoritative? Yes — the live Excel source, unchanged
   since Phase 1.
2. Can stock snapshots be captured safely? Yes — read-only, the same
   InventoryAgent/`_shared_inventory_data` accessors every other phase
   already uses.
3. Will comparisons be meaningful? For the AGGREGATE low_stock/out_of_stock
   counts: yes, and this was already built and tested in Phase 2/3 — this
   module reuses it unmodified via `build_daily_comparison()`. For
   PER-PRODUCT current_stock: yes, provided both snapshots being compared
   were captured after the Phase 4 `per_product_stock` field was added to
   `agent_core/snapshots/snapshot_capture.py` — older snapshots simply
   don't have it, and this is handled as an honest DATA_NOT_AVAILABLE
   case, never assumed to be zero or backfilled.
4. Will source changes create misleading trends? A real risk exists if the
   stock workbook itself is only updated infrequently (matching the sales
   register's own documented gap) — two snapshots captured on different
   calendar days could show "no change" simply because the underlying file
   was not re-exported in between, which is a genuine "nothing changed" or
   a "we don't actually know if anything changed" situation depending on
   interpretation. This module does not attempt to distinguish the two; it
   reports the real numbers as captured, honestly.

Aggregate comparison is reused, unmodified, from Phase 2's
`agent_core.snapshots.snapshot_comparison.build_daily_comparison()` — this
module does not alter that function or its storage in any way.
"""
from __future__ import annotations

from typing import Any

MAJOR_CHANGES_LIMIT = 10


def get_stock_comparison(store=None) -> dict[str, Any]:
    from agent_core.snapshots.daily_snapshot_store import get_snapshot_store
    from agent_core.snapshots.snapshot_comparison import build_daily_comparison

    aggregate_result = build_daily_comparison(store=store)
    comparisons = aggregate_result.get("comparisons") or {}
    aggregate = {
        "low_stock": comparisons.get("low_stock", {"status": "DATA_NOT_AVAILABLE"}),
        "out_of_stock": comparisons.get("out_of_stock", {"status": "DATA_NOT_AVAILABLE"}),
    }

    store = store or get_snapshot_store()
    latest, previous = store.get_latest_two()

    per_product: dict[str, Any] = {
        "status": "DATA_NOT_AVAILABLE",
        "reason": None,
        "products_increased_count": 0,
        "products_decreased_count": 0,
        "major_changes": [],
    }

    if latest is None or previous is None:
        per_product["reason"] = "Fewer than two snapshots exist — a historical comparison requires at least two."
    else:
        latest_map = (latest.get("inventory") or {}).get("per_product_stock")
        previous_map = (previous.get("inventory") or {}).get("per_product_stock")
        if not latest_map or not previous_map:
            per_product["reason"] = (
                "Per-product stock history requires both snapshots being compared to have been "
                "captured after this feature shipped — at least one of the two most recent "
                "snapshots predates it. This will resolve automatically once enough new "
                "snapshots accumulate."
            )
        else:
            increased: list[dict[str, Any]] = []
            decreased: list[dict[str, Any]] = []
            for product in set(latest_map) & set(previous_map):
                change = latest_map[product] - previous_map[product]
                if change > 0:
                    increased.append({"product": product, "previous_stock": previous_map[product], "current_stock": latest_map[product], "change": change})
                elif change < 0:
                    decreased.append({"product": product, "previous_stock": previous_map[product], "current_stock": latest_map[product], "change": change})

            increased.sort(key=lambda r: r["change"], reverse=True)
            decreased.sort(key=lambda r: r["change"])
            major_changes = sorted(increased + decreased, key=lambda r: abs(r["change"]), reverse=True)[:MAJOR_CHANGES_LIMIT]

            per_product = {
                "status": "AVAILABLE",
                "reason": None,
                "products_increased_count": len(increased),
                "products_decreased_count": len(decreased),
                "major_changes": major_changes,
            }

    return {
        "latest_snapshot_date": aggregate_result.get("latest_snapshot_date"),
        "previous_snapshot_date": aggregate_result.get("previous_snapshot_date"),
        "aggregate": aggregate,
        "per_product": per_product,
    }
