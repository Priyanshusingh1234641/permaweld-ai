"""Product-wise Stock Intelligence — Smart Features Phase 4.

Builds one enriched row per product by combining:
- `agent_core.agents._shared_inventory_data.load_combined_stock_df()` — the
  live Excel stock source (`utils/stock_loader.py`), for current_stock
  (authoritative) and qty_in (opening — a raw entered value, not derived).
- `agent_core.agents._shared_inventory_data.compute_dispatch_totals_by_product()`
  — the Dispatch Log, the ONLY verified reliable movement source (the stock
  sheet's own `dispatched` column is ~99% empty, confirmed again this
  phase: of the first 3 rows read live, all 3 had `dispatched: nan`).

Movement classification — deliberately does NOT invent a graduated
FAST/SLOW split. Only two thresholds exist anywhere in this codebase for
movement, both already defined by `InventoryAgent`:
- "zero recorded dispatches" (InventoryAgent's own SLOW_MOVING mode
  definition — relabeled NO RECENT MOVEMENT here, which is what it actually
  measures) — reused exactly.
- "top 20 by total dispatched quantity" (InventoryAgent's own FAST_MOVING
  mode) — reused exactly, as a RANK cutoff, not a magnitude threshold.
Every other product that has *some* recorded dispatch activity but isn't
in the top 20 is labeled NORMAL. A distinct graduated "SLOW MOVING" tier
(some movement, but less than X) does not correspond to any existing
deterministic rule in this codebase — see
SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md's "DATA THRESHOLD DECISION
REQUIRED" note. No such tier is fabricated here.
"""
from __future__ import annotations

from typing import Any

from agent_core.stock_intelligence.stock_status import classify_stock_status

FAST_MOVING_TOP_N = 20  # InventoryAgent._fast_moving()'s own existing cap — a rank cutoff, not a magnitude threshold.

NO_RECENT_MOVEMENT = "NO RECENT MOVEMENT"
FAST_MOVING = "FAST MOVING"
NORMAL = "NORMAL"
MOVEMENT_DATA_NOT_AVAILABLE = "DATA NOT AVAILABLE"


def build_product_table() -> list[dict[str, Any]]:
    from agent_core.agents._shared_inventory_data import (
        compute_dispatch_totals_by_product,
        load_combined_stock_df,
        load_dispatch_df,
    )

    df = load_combined_stock_df()
    dispatch_totals = compute_dispatch_totals_by_product()
    # A product absent from dispatch_totals means something different depending
    # on whether the Dispatch Log itself has any rows at all: with a real,
    # populated log, absence is a genuine, real "0 dispatched" fact — not
    # missing data. Only an entirely empty/unreadable log makes the per-product
    # dispatched figure genuinely unavailable.
    dispatch_log_available = not load_dispatch_df().empty

    if df is None or df.empty:
        return []

    import pandas as pd

    df = df.copy()
    df["current_stock"] = pd.to_numeric(df.get("current_stock"), errors="coerce")
    df["qty_in"] = pd.to_numeric(df.get("qty_in"), errors="coerce")

    fast_moving_products = {
        product for product, _ in sorted(dispatch_totals.items(), key=lambda kv: kv[1], reverse=True)[:FAST_MOVING_TOP_N]
    }

    table: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        product = str(row.get("product_name", ""))
        current_stock = None if pd.isna(row.get("current_stock")) else float(row["current_stock"])
        opening_stock = None if pd.isna(row.get("qty_in")) else float(row["qty_in"])
        verified_dispatched = dispatch_totals.get(product, 0.0) if dispatch_log_available else None

        # Movement classification depends only on verified dispatch activity,
        # never on the current stock level — a product's "zero dispatches in
        # the log" fact is equally well-known whether it currently holds
        # stock or not, so it must not be downgraded to DATA NOT AVAILABLE
        # just because it also happens to be out of stock.
        if not dispatch_log_available:
            movement = MOVEMENT_DATA_NOT_AVAILABLE
        elif product in fast_moving_products:
            movement = FAST_MOVING
        elif verified_dispatched and verified_dispatched > 0:
            movement = NORMAL
        else:
            movement = NO_RECENT_MOVEMENT

        table.append({
            "product": product,
            "category": row.get("category"),
            "unit": row.get("pack") or row.get("size") or None,
            "current_stock": current_stock,
            "opening_stock": opening_stock,
            "verified_dispatched_qty": verified_dispatched,
            # MASTER TASK v3, Item 6 (2026-11-10): passed through (never
            # re-derived here — same classify_stock_item() evidence
            # utils/stock_loader.py's Tally path already attaches) so
            # callers can exclude service items from physical-stock
            # counts while this table itself still lists every real
            # product, services included ("still show them under
            # Services where useful" — see stock_health_summary.py).
            "is_service_item": bool(row.get("is_service_item", False)),
            "stock_status": classify_stock_status(current_stock),
            "movement_classification": movement,
            "data_source": {
                "current_stock": "utils/stock_loader.py (live Excel) — REAL",
                "opening_stock": "utils/stock_loader.py (live Excel, entered value) — REAL",
                "dispatched_qty": (
                    "Dispatch Log unavailable — dispatched quantity cannot be verified"
                    if verified_dispatched is None
                    else "Dispatch Log (utils/stock_loader.get_dispatch_df()) — REAL, verified"
                    if verified_dispatched > 0
                    else "Dispatch Log (utils/stock_loader.get_dispatch_df()) — REAL, verified zero (no recorded dispatch for this product)"
                ),
            },
        })

    return table
