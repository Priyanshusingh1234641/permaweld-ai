"""Stock Health Summary — Smart Features Phase 4.

The overall HIGH/MEDIUM/LOW data-quality rating reuses
`agent_core.orchestration.insight_combiner.assess_data_quality()` — the
existing, already-tested cross-agent data-quality roll-up built in Phase 5
— rather than inventing a new aggregate quality formula for stock. Every
other count here is a plain aggregation of the already-computed
per-product table (`product_intelligence.build_product_table()`) — no new
business calculation.
"""
from __future__ import annotations

from typing import Any

from agent_core.stock_intelligence.product_intelligence import FAST_MOVING, NO_RECENT_MOVEMENT
from agent_core.stock_intelligence.stock_status import CRITICAL_STOCK, DATA_UNAVAILABLE, HEALTHY, LOW_STOCK


def build_stock_health_summary(product_table: list[dict[str, Any]], stock_value_section: dict[str, Any]) -> dict[str, Any]:
    from agent_core.orchestration.insight_combiner import assess_data_quality

    # MASTER TASK v3, Item 6 (2026-11-10): service items (surveys, audits,
    # demo, maintenance charges) have no real stock-status/movement
    # concept — every count below except `total` (which stays the full
    # catalog size, matching utils/stock_loader.get_stock_summary()'s own
    # "total_products") is computed over physical products only, same
    # is_service_item field that function already excludes on.
    total = len(product_table)
    physical = [p for p in product_table if not p.get("is_service_item")]
    healthy = sum(1 for p in physical if p["stock_status"] == HEALTHY)
    low_stock = sum(1 for p in physical if p["stock_status"] == LOW_STOCK)
    critical = sum(1 for p in physical if p["stock_status"] == CRITICAL_STOCK)
    unavailable = sum(1 for p in physical if p["stock_status"] == DATA_UNAVAILABLE)
    fast_moving = sum(1 for p in physical if p["movement_classification"] == FAST_MOVING)
    no_recent_movement = sum(1 for p in physical if p["movement_classification"] == NO_RECENT_MOVEMENT)

    components = [
        ("current_stock (live Excel)", "real" if total else None, None),
        ("dispatch_log (movement)", "real" if total else None, None),
        (
            "stock_value (SQLite)",
            stock_value_section.get("data_quality") if isinstance(stock_value_section, dict) else None,
            stock_value_section.get("freshness_warning") if isinstance(stock_value_section, dict) else None,
        ),
    ]
    quality, quality_reason = assess_data_quality(components)

    return {
        "total_products": total,
        "healthy_products": healthy,
        "low_stock_products": low_stock,
        "critical_stock_products": critical,
        "data_unavailable_products": unavailable,
        "fast_moving_products": fast_moving,
        "no_recent_movement_products": no_recent_movement,
        "data_quality": quality.value,
        "data_quality_reason": quality_reason,
    }
