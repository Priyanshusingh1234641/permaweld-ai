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


def _latest_report_dispatched_by_product() -> dict[str, float] | None:
    """Stock-Intelligence-local fallback for verified_dispatched_qty ONLY
    — deliberately does NOT touch utils/stock_loader.get_dispatch_df() /
    agent_core.agents._shared_inventory_data.compute_dispatch_totals_by_
    product() themselves, since ~20 other call sites (daily reports,
    alerts, forecasting, PDFs) depend on that shared function's existing
    column shape and multi-month-window semantics; changing it here would
    risk silently breaking all of them.

    Live-verified finding (2026-12-01): the legacy Dispatch Log (the
    Billing & Dispatch sheet inside data/stock/stock_entries.xlsx, the
    ONLY file utils/stock_loader._get_files() finds) parses to a
    completely EMPTY DataFrame — 0 rows, not merely stale — because that
    workbook is a small leftover bootstrap file with no real dispatch
    rows. This silently made verified_dispatched_qty None for every
    product, which made build_stock_reconciliation() skip every single
    row as "unavailable for check" — the Reconciliation tab showed
    nothing at all, for every product, regardless of staleness.

    The stock manager's daily report (already the PRIMARY source for
    current/opening stock quantity since the 2026-11-10 owner decision —
    see utils/stock_loader._load_stock_from_stock_manager_report()) also
    carries a real per-item Dispatch column for THAT report's own day.
    Live-verified: opening_qty - dispatched_qty == current_qty exactly
    for real items in the 2026-12-01 report, so it is a sound same-day
    reconciliation source. This is a SINGLE DAY's dispatched quantity,
    not a multi-month cumulative total like the legacy log — honest
    about that distinction via the data_source label below, and never
    used for movement-classification ranking (see build_product_table),
    since one day's activity is too thin a signal for a fast/slow-mover
    ranking.
    """
    try:
        from agent_core.stock_manager_reports.store import get_stock_report_store
    except Exception:  # noqa: BLE001 — availability check must never raise
        return None

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return None

    # Known limitation, live-verified 2026-12-01: ~20 tally_item_names in
    # a real report resolve from more than one distinct pack/size SKU
    # (e.g. "OMEGA 99 454gm" covers both a 1LB and a 5 KGS pack — an
    # item_mapping.resolve_all() collision, not introduced here). Summing
    # here means a colliding name's dispatched total gets attributed to
    # EVERY row sharing that name in build_product_table() (each SKU
    # still keeps its own opening_stock/current_stock), which can produce
    # a false DISCREPANCY DETECTED for a collision's other SKU(s) even
    # when that specific SKU's own day was clean. Not fixed here — same
    # "judgment call on product-identity, left for explicit review"
    # stance STOCK_DATA_AUTHORITY_REPORT.md already took on an identical
    # duplicate-name characteristic elsewhere in this data.
    totals: dict[str, float] = {}
    for item in report.get("items", []):
        name = item.get("tally_item_name") or item.get("excel_label")
        if not name:
            continue
        totals[name] = totals.get(name, 0.0) + float(item.get("dispatched_qty") or 0.0)
    return totals or None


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
    # See _latest_report_dispatched_by_product()'s own docstring: only
    # consulted when the legacy log has nothing at all, and only for the
    # per-product verified_dispatched_qty figure — movement classification
    # below stays keyed on dispatch_log_available exactly as before, never
    # ranking off this single-day fallback.
    report_dispatch_fallback = None if dispatch_log_available else _latest_report_dispatched_by_product()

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
        if dispatch_log_available:
            verified_dispatched = dispatch_totals.get(product, 0.0)
        elif report_dispatch_fallback is not None:
            verified_dispatched = report_dispatch_fallback.get(product, 0.0)
        else:
            verified_dispatched = None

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
                    "Dispatch Log unavailable, and no stock manager report to fall back on — "
                    "dispatched quantity cannot be verified"
                    if verified_dispatched is None
                    else "Dispatch Log (utils/stock_loader.get_dispatch_df()) — REAL, verified"
                    if dispatch_log_available and verified_dispatched > 0
                    else "Dispatch Log (utils/stock_loader.get_dispatch_df()) — REAL, verified zero (no recorded dispatch for this product)"
                    if dispatch_log_available
                    else "Stock manager's daily report, this report's own Dispatch column — REAL, "
                    "SAME-DAY figure only (not a multi-month total like the Dispatch Log)"
                ),
            },
        })

    return table
