"""Tally stock summary — MASTER TASK v3, step 5/6.

Owner's explicit requirements: exclude service items (Survey/Monitoring
etc. — real Tally items under the "Services" stock group, confirmed
live: "Air Leak Survey", "Condition Monitoring Servey", "Carrying Out
Pressure Leak Survey", base_units "Survey"/"Days"/"Each", not physical
goods) from physical stock counts/value, and flag negative stock rather
than hide it.

Classification reuses business_unit_classification.py's real, Tally-
verified stock-group evidence (never a keyword guess on the product
name) — the SAME index already used for sales/purchase inventory-line
classification, so "SERVICES" means the same thing everywhere in this
app.
"""
from __future__ import annotations

import re
from typing import Any

from agent_core.tally_history.business_unit_classification import (
    build_stock_item_group_index,
    classify_stock_item,
)

_QTY_RE = re.compile(r"\d[\d,.]*")


def _to_float(v: Any) -> float:
    """Tally's closing_value/closing_rate come back as comma-formatted
    text — same parsing utils/sales_loader.py and utils/stock_loader.py
    already use."""
    try:
        return float(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return 0.0


def _parse_qty(display: str | None) -> float:
    """Tally's closing_balance is compound text with a unit, e.g.
    "(-)116 Each", "20 Kgs", "0 No's" — "(-)" prefix (confirmed live,
    this exact convention) or a leading "-" both mean negative. Returns
    0.0 for a blank/None display (a genuinely absent balance, not
    treated as unknown-but-nonzero)."""
    if not display:
        return 0.0
    m = _QTY_RE.search(display)
    if not m:
        return 0.0
    qty = float(m.group().replace(",", ""))
    if "(-)" in display or display.strip().startswith("-"):
        qty = -qty
    return qty


def build_stock_summary(stock_item_current_records: list[dict[str, Any]], stock_item_master_records: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure function — no I/O. Both arguments are exactly
    TallyHistoricalStore.list_all("stock_item_current")/("stock_item_
    master")'s own shape. Returns per-item rows plus a summary that
    separates physical products from service items (excluded from
    physical counts/value, never silently dropped — still present under
    their own `service_items` key) and flags negative current_stock
    (shown, never hidden, per the owner's explicit instruction)."""
    group_index = build_stock_item_group_index(stock_item_master_records)

    items = []
    for record in stock_item_current_records:
        data = record.get("data") or {}
        name = data.get("name")
        classification = classify_stock_item(name, group_index)
        business_unit = classification["business_unit"]
        qty = _parse_qty(data.get("closing_balance"))
        items.append({
            "product_name": name,
            "business_unit": business_unit,
            "is_service_item": business_unit == "SERVICES",
            "current_stock": qty,
            "current_stock_display": data.get("closing_balance"),
            "value": _to_float(data.get("closing_value")),
            "is_negative": qty < 0,
        })

    physical = [i for i in items if not i["is_service_item"]]
    service_items = [i for i in items if i["is_service_item"]]
    negative_items = [i for i in physical if i["is_negative"]]

    return {
        "total_items": len(items),
        "physical_product_count": len(physical),
        "service_item_count": len(service_items),
        "physical_total_value": sum(i["value"] for i in physical),
        "negative_stock_count": len(negative_items),
        "negative_stock_items": negative_items,
        "service_items": service_items,
        "items": items,
    }


def build_stock_summary_from_store(store: Any = None) -> dict[str, Any]:
    """Read-only convenience wrapper feeding build_stock_summary() above.
    `store` is injectable for tests; defaults to the real singleton.

    dedupe_cross_company_ledger_records() — real bug found live,
    2026-12-02 (MD-priority reconciliation pass): the same stock item
    can be synced under more than one company; see that function's own
    docstring (written for the identical ledger_outstanding case).

    SNAPSHOT MANIFEST, 2026-12-13 — the item rows now come from
    `latest_snapshot_records("stock_item_current")`, i.e. only the keys
    the LATEST sync actually returned, instead of `list_all()`.

    The real bug: `stock_item_current` is keyed by `name` alone and the
    store is append-only, so an item RENAMED in Tally leaves its
    pre-rename record behind forever and this function counted the item
    twice. Measured live — "JF5X-8-25MM  REPAIR KIT" was renamed to
    "JF5X-8-25MM  REPAIR KIT( Without Orifice)" between the 8-Dec and
    13-Dec syncs, both records holding 15 No's / Rs 69,830.42, so TLV
    Traps read Rs 30,55,596.79 against Tally's Rs 29,85,766.37. That
    Rs 69,830.42 was the 7 PM report's entire stock variance.

    `stock_item_master` deliberately still uses `list_all()`: it is only
    read to build the name -> stock-group index, where a leftover entry
    for a renamed-away item is harmless (nothing iterates it), and
    narrowing it would risk losing the group for an item whose master
    sync and current-balance sync disagree."""
    from agent_core.tally_history.bills_current import latest_snapshot_records
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records

    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()

    current_records, _company, _synced_at = latest_snapshot_records("stock_item_current", store=store)
    if not current_records:
        # No manifest AND no current-company rows — fall back to the old
        # behaviour rather than silently reporting zero stock. An empty
        # snapshot must never be mistaken for "the business holds nothing".
        current_records = store.list_all("stock_item_current")

    return build_stock_summary(
        dedupe_cross_company_ledger_records(current_records),
        dedupe_cross_company_ledger_records(store.list_all("stock_item_master")),
    )


def build_stock_summary_from_live_report(as_on_date: str | None = None, store: Any = None) -> dict[str, Any]:
    """Phase B, Tally Full Accuracy (2026-12-05) — same output shape as
    build_stock_summary_from_store() above, but current_stock/value come
    from Tally's own live "Stock Summary" report
    (utils.tally_connector.fetch_stock_summary_item_level_live()) instead
    of the stored `stock_item_current` entity type.

    Real bug this fixes: `stock_item_current` is built from
    fetch_stock_item_current_balances_live() (the StockItem OBJECT's own
    $ClosingBalance) — proven wrong against real data by
    agent_core/stock_intelligence/tally_stock_reconciliation.py's own
    investigation (returned a stale, months-old figure for "OMEGA 65
    5KG" — 5.00 KGS — while Tally's own Stock Summary screen showed
    185.00 KGS at the same moment). That module already uses the Stock
    Summary report correctly for its reconciliation engine; this
    function brings the SAME proven-correct source to
    utils/stock_loader.py's Tally-fallback path, which was still reading
    the disproven one. Classification (business_unit/service-item) still
    uses the stored `stock_item_master` entity — group names don't
    change day to day, so that part was never the problem; only the
    quantity/value fields were."""
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_ledger_records
    from utils.tally_connector import fetch_stock_groups_live, fetch_stock_summary_item_level_live

    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
    if as_on_date is None:
        from datetime import datetime

        as_on_date = datetime.now().strftime("%Y%m%d")

    master_records = dedupe_cross_company_ledger_records(store.list_all("stock_item_master"))
    group_index = build_stock_item_group_index(master_records)

    group_names = {g["name"] for g in fetch_stock_groups_live() if g.get("name")}
    live_rows = fetch_stock_summary_item_level_live(as_on_date, as_on_date)
    live_by_name = {r["name"]: r for r in live_rows if r.get("name") and r["name"] not in group_names}

    items = []
    for record in master_records:
        data = record.get("data") or {}
        name = data.get("name")
        if not name:
            continue
        classification = classify_stock_item(name, group_index)
        business_unit = classification["business_unit"]
        live = live_by_name.get(name)
        qty = live["closing_qty"] if live else 0.0
        value = live["closing_value"] if live else 0.0
        items.append({
            "product_name": name,
            "business_unit": business_unit,
            "is_service_item": business_unit == "SERVICES",
            "current_stock": qty,
            "current_stock_display": live["quantity_display"] if live else None,
            "value": value,
            "is_negative": qty < 0,
        })

    physical = [i for i in items if not i["is_service_item"]]
    service_items = [i for i in items if i["is_service_item"]]
    negative_items = [i for i in physical if i["is_negative"]]

    return {
        "total_items": len(items),
        "physical_product_count": len(physical),
        "service_item_count": len(service_items),
        "physical_total_value": sum(i["value"] for i in physical),
        "negative_stock_count": len(negative_items),
        "negative_stock_items": negative_items,
        "service_items": service_items,
        "items": items,
        "as_on_date": as_on_date,
    }
