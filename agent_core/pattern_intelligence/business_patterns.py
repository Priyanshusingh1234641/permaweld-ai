"""Business-level (aggregate, not customer-scoped) Pattern Intelligence —
Phase 32.

Reads the SAME trusted raw loaders agent_core.customer_history.timeline
already reads (utils.sales_loader, utils.outstanding_loader, quote_log.json)
rather than re-invoking the heavier SalesIntelligenceAgent/OutstandingAgent/
InventoryAgent dispatcher pipelines (agent_core/agents/sales_intelligence_
agent.py, agent_core/outstanding_intelligence/, agent_core/stock_intelligence/).
Those agents compute business concepts this phase is explicitly forbidden
from producing or duplicating — aging/overdue "RISK_ANALYSIS", stock
"reorder"/"FAST_MOVING" classification — so reusing them would either pull
in out-of-scope output or require a large refactor to strip it back out.
A fresh, small, deterministic aggregator over the same raw source data is
the smallest additive implementation location (Phase 32 Part 3/6).

Stock/product MOVEMENT TREND is intentionally NOT reimplemented here — it
already exists (agent_core.stock_intelligence, MOVEMENT_ANALYSIS/FAST_MOVING)
and Part 6 explicitly forbids duplicating an existing calculation.
"""
from __future__ import annotations

from typing import Any

from agent_core.customer_identity.customer_360 import build_customer_360
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store
from agent_core.pattern_intelligence.models import (
    STATUS_INSUFFICIENT_DATA,
    STATUS_NO_DATA,
    STATUS_OBSERVED,
    build_pattern_record,
)
from agent_core.pattern_intelligence.trend import classify_change, is_unusual_change, split_periods

SCOPE = "BUSINESS"
TOP_N_PRODUCTS = 10
TOP_N_CUSTOMERS = 10


def _iso(value: Any) -> str | None:
    import pandas as pd

    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return None
    return ts.date().isoformat()


def business_sales_trend() -> dict[str, Any]:
    from utils.sales_loader import load_all_years

    df = load_all_years()
    if df is None or df.empty or "date" not in df.columns or "gross_total" not in df.columns:
        return build_pattern_record(
            pattern_type="BUSINESS_SALES_TREND", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA, summary="No sales register data available.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    dated_values: list[tuple[str, float]] = []
    for _, row in df.iterrows():
        d = _iso(row.get("date"))
        if not d:
            continue
        amount = row.get("gross_total")
        if amount is None:
            continue
        dated_values.append((d, float(amount)))

    split = split_periods(dated_values)
    if split is None:
        return build_pattern_record(
            pattern_type="BUSINESS_SALES_TREND", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_INSUFFICIENT_DATA,
            summary=f"Not enough dated sales history to compute a period-over-period trend ({len(dated_values)} dated record(s)).",
            metrics={"total_records": len(df), "dated_records": len(dated_values)},
            period=None, evidence_count=len(df), source_categories=["sales_data.xlsx"],
        )
    change = classify_change(split["period_1_total"], split["period_2_total"])
    unusual = is_unusual_change(change["pct_change"])
    pct_note = f", {change['pct_change']}% change" if change["pct_change"] is not None else ""
    summary = (
        f"Business sales amount {change['direction'].lower()} "
        f"({split['period_1_total']} -> {split['period_2_total']}{pct_note}) "
        f"comparing {split['period_1_start']}..{split['period_1_end']} to {split['period_2_start']}..{split['period_2_end']}."
    )
    return build_pattern_record(
        pattern_type="BUSINESS_SALES_TREND", scope=SCOPE, canonical_customer_id=None,
        status=STATUS_OBSERVED, summary=summary, metrics={**change, "unusual_change": unusual},
        period=split, evidence_count=len(df), source_categories=["sales_data.xlsx"],
        provenance={"engineering_default_trend_threshold_pct": 15.0, "engineering_default_anomaly_threshold_pct": 40.0},
    )


def top_products() -> dict[str, Any]:
    from utils.sales_loader import load_all_years

    df = load_all_years()
    if df is None or df.empty or "product" not in df.columns:
        return build_pattern_record(
            pattern_type="BUSINESS_TOP_PRODUCTS", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA, summary="No product-bearing sales rows available.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    by_product: dict[str, dict[str, Any]] = {}
    total_rows = 0
    for _, row in df.iterrows():
        product = row.get("product")
        if not product or (isinstance(product, float) and product != product):
            continue
        product = str(product)
        total_rows += 1
        entry = by_product.setdefault(product, {"product": product, "sales_count": 0, "total_amount": 0.0, "total_quantity": 0.0})
        entry["sales_count"] += 1
        amount = row.get("gross_total")
        if amount:
            entry["total_amount"] += float(amount)
        qty = row.get("quantity")
        if qty:
            entry["total_quantity"] += float(qty)
    if not by_product:
        return build_pattern_record(
            pattern_type="BUSINESS_TOP_PRODUCTS", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA, summary="No product-bearing sales rows available.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    for entry in by_product.values():
        entry["total_amount"] = round(entry["total_amount"], 2)
        entry["total_quantity"] = round(entry["total_quantity"], 2)
    ranked = sorted(by_product.values(), key=lambda e: e["total_amount"], reverse=True)[:TOP_N_PRODUCTS]
    summary = f"Top observed product by sales amount: {ranked[0]['product']} ({ranked[0]['total_amount']})." if ranked else "No products observed."
    return build_pattern_record(
        pattern_type="BUSINESS_TOP_PRODUCTS", scope=SCOPE, canonical_customer_id=None,
        status=STATUS_OBSERVED, summary=summary, metrics={"top_products": ranked},
        period=None, evidence_count=total_rows, source_categories=["sales_data.xlsx"],
    )


def business_outstanding_trend() -> dict[str, Any]:
    from utils.outstanding_loader import load_outstanding

    data = load_outstanding()
    import pandas as pd

    df = data.get("sheet1", pd.DataFrame()) if isinstance(data, dict) else pd.DataFrame()
    if df is None or df.empty or "total_outstanding" not in df.columns:
        return build_pattern_record(
            pattern_type="BUSINESS_OUTSTANDING_TREND", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA, summary="No outstanding data available.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    latest_total = round(float(df["total_outstanding"].fillna(0).sum()), 2)
    date_col = "Date" if "Date" in df.columns else ("due_date" if "due_date" in df.columns else None)
    dated_values: list[tuple[str, float]] = []
    if date_col:
        for _, row in df.iterrows():
            d = _iso(row.get(date_col))
            amount = row.get("total_outstanding")
            if d and amount is not None:
                dated_values.append((d, float(amount)))

    split = split_periods(dated_values)
    if split is None:
        return build_pattern_record(
            pattern_type="BUSINESS_OUTSTANDING_TREND", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_INSUFFICIENT_DATA,
            summary=(
                f"Latest observed total outstanding across {len(df)} bill(s): {latest_total}. "
                "The outstanding source is a current snapshot, not a dated time series, so no "
                "trend direction can be computed from it honestly."
            ),
            metrics={"latest_observed_total_outstanding": latest_total, "bill_count": len(df)},
            period=None, evidence_count=len(df), source_categories=["outstanding_data.xlsx"],
        )
    change = classify_change(split["period_1_total"], split["period_2_total"])
    return build_pattern_record(
        pattern_type="BUSINESS_OUTSTANDING_TREND", scope=SCOPE, canonical_customer_id=None,
        status=STATUS_OBSERVED,
        summary=f"Outstanding amount {change['direction'].lower()} ({split['period_1_total']} -> {split['period_2_total']}).",
        metrics={**change, "latest_observed_total_outstanding": latest_total},
        period=split, evidence_count=len(df), source_categories=["outstanding_data.xlsx"],
        provenance={"engineering_default_trend_threshold_pct": 15.0, "note": "An outstanding observation is a point-in-time balance snapshot, not proof of payment behavior."},
    )


def business_quotation_activity() -> dict[str, Any]:
    import json
    from pathlib import Path

    # Phase 69 — same class of bug Phase 45/65 already fixed elsewhere: a
    # bare relative Path("data") / ..., resolved against the importing
    # process's cwd. Read-only and already gracefully degrades to
    # STATUS_NO_DATA when the file can't be found, so this was a silent
    # under-reporting bug (this pattern-intelligence read could miss the
    # real quote_log.json depending on the calling process's cwd), never a
    # data-loss risk — confirmed the real file exists only at the
    # repo-root data/quotations/quote_log.json this now anchors to.
    quote_log = Path(__file__).resolve().parents[2] / "data" / "quotations" / "quote_log.json"
    if not quote_log.exists():
        return build_pattern_record(
            pattern_type="BUSINESS_QUOTATION_ACTIVITY", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA, summary="No quotation log found.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    with open(quote_log, encoding="utf-8") as f:
        rows = json.load(f)
    dated_values = [(r["date"], float(r.get("grand_total") or 0)) for r in rows if r.get("date")]

    split = split_periods(dated_values)
    base_metrics = {"quotation_count": len(rows), "quotation_to_sale_linkage": "UNAVAILABLE"}
    if split is None:
        return build_pattern_record(
            pattern_type="BUSINESS_QUOTATION_ACTIVITY", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_INSUFFICIENT_DATA if rows else STATUS_NO_DATA,
            summary=f"{len(rows)} quotation(s) on record; not enough dated history to compute a trend.",
            metrics=base_metrics, period=None, evidence_count=len(rows), source_categories=["quote_log.json"],
        )
    change = classify_change(split["period_1_total"], split["period_2_total"])
    return build_pattern_record(
        pattern_type="BUSINESS_QUOTATION_ACTIVITY", scope=SCOPE, canonical_customer_id=None,
        status=STATUS_OBSERVED,
        summary=f"Quotation value {change['direction'].lower()} ({split['period_1_total']} -> {split['period_2_total']}).",
        metrics={**change, **base_metrics}, period=split, evidence_count=len(rows),
        source_categories=["quote_log.json"],
    )


def customer_activity_concentration(store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    """Top VERIFIED canonical customers by observed sales amount. Never
    computed for a MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED identity —
    store.list_all_canonical() only ever contains real canonical records
    (Phase 32 Part 8)."""
    store = store or get_customer_identity_store()
    canonical = store.list_all_canonical()
    if not canonical:
        return build_pattern_record(
            pattern_type="BUSINESS_CUSTOMER_ACTIVITY_CONCENTRATION", scope=SCOPE, canonical_customer_id=None,
            status=STATUS_NO_DATA,
            summary="No VERIFIED canonical customers exist yet in the identity store.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    rows = []
    total_amount = 0.0
    for record in canonical:
        c360 = build_customer_360(record.canonical_customer_id, store)
        sales_history = c360.get("sales_history")
        amount = sales_history.get("total_sales") if isinstance(sales_history, dict) else None
        amount = float(amount or 0)
        total_amount += amount
        rows.append({"canonical_customer_id": record.canonical_customer_id, "display_name": record.display_name, "total_sales": round(amount, 2)})
    rows.sort(key=lambda r: r["total_sales"], reverse=True)
    top = rows[:TOP_N_CUSTOMERS]
    top_share_pct = round(sum(r["total_sales"] for r in top) / total_amount * 100, 1) if total_amount else None
    summary = (
        f"Top {len(top)} of {len(rows)} VERIFIED customer(s) account for {top_share_pct}% of observed sales amount."
        if top_share_pct is not None
        else f"{len(rows)} VERIFIED customer(s); no observed sales amount yet."
    )
    return build_pattern_record(
        pattern_type="BUSINESS_CUSTOMER_ACTIVITY_CONCENTRATION", scope=SCOPE, canonical_customer_id=None,
        status=STATUS_OBSERVED, summary=summary,
        metrics={"top_customers": top, "total_verified_customers": len(rows), "top_n_share_pct": top_share_pct},
        period=None, evidence_count=len(rows), source_categories=["customer_identity_store"],
    )


def generate_business_patterns(store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    return {
        "status": "OK",
        "patterns": [
            business_sales_trend(),
            top_products(),
            business_outstanding_trend(),
            business_quotation_activity(),
            customer_activity_concentration(store),
        ],
    }
