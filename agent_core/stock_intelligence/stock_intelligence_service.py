"""Current Smart Stock Intelligence — Smart Features Phase 4.

Composes InventoryAgent (unmodified) with the per-product enrichment in
`product_intelligence.py`, the reconciliation check in
`stock_reconciliation.py`, the health rollup in `stock_health_summary.py`,
and the alert derivation in `stock_alerts.py`. No parallel stock
calculation exists anywhere in this module — InventoryAgent's own
SUMMARY/LOW_STOCK/STOCK_VALUE/MOVEMENT_ANALYSIS/FAST_MOVING modes are
dispatched unchanged, and `product_intelligence.py` reads the exact same
`_shared_inventory_data` accessors InventoryAgent itself uses.

md/desk4 only — mirrors InventoryAgent's own registered permission
(agent_core/integrations/registration.py: `inventory_agent -> md/desk4`)
and the existing Stock Overview/Stock Movement pages' role gate
(STOCK_ROLES).
"""
from __future__ import annotations

import time
from typing import Any

ALLOWED_ROLES = ("md", "desk4")

# MASTER TASK v4, Phase 9e — p95 latency fix, same reasoning as the
# identical cache added to outstanding_intelligence_service.py: measured
# live, this endpoint (the main dashboard's Stock Intelligence tile) took
# ~160-335ms on every request because it re-runs the full InventoryAgent
# dispatch + build_product_table() pipeline from scratch each time. A
# short TTL cache (same time.monotonic() idiom as agent_core/llm/
# conversation_context.py's CONTEXT_TTL_SECONDS) cuts repeated dashboard
# loads/polls to near-zero. NOT a DuckDB-store fix: this module's data
# (current stock, dispatch-verified movement) is sourced from the live
# Excel stock sheet + Dispatch Log, not the DuckDB analytics store
# query_metric() reads (see this module's own "data_authority_note"
# below) — rerouting it there would change the authoritative source for
# a real stock figure, out of scope for a "Fixes" phase.
_CACHE_TTL_SECONDS = 30.0
_cache: dict[str, Any] | None = None
_cache_time: float = 0.0


def reset_stock_intelligence_cache() -> None:
    """Test/utility helper — forces the next call to recompute."""
    global _cache, _cache_time
    _cache = None
    _cache_time = 0.0


class UnauthorizedStockIntelligenceError(Exception):
    pass


def get_current_stock_intelligence(role: str = "md") -> dict[str, Any]:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedStockIntelligenceError(
            f"role {role!r} is not permitted to access Stock Intelligence (md/desk4 only)"
        )

    global _cache, _cache_time
    if _cache is not None and (time.monotonic() - _cache_time) < _CACHE_TTL_SECONDS:
        return _cache

    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry
    from agent_core.stock_intelligence.product_intelligence import build_product_table
    from agent_core.stock_intelligence.stock_alerts import build_stock_alerts
    from agent_core.stock_intelligence.stock_health_summary import build_stock_health_summary
    from agent_core.stock_intelligence.stock_reconciliation import build_stock_reconciliation

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(
        trigger="stock_intelligence",
        user_role=role,
        input_data={
            "modes": ["SUMMARY", "LOW_STOCK", "STOCK_VALUE", "MOVEMENT_ANALYSIS", "FAST_MOVING", "REORDER_RECOMMENDATIONS"]
        },
    )
    inventory_result = dispatcher.dispatch_one("inventory_agent", context).to_dict()

    product_table = build_product_table()
    reconciliation = build_stock_reconciliation(product_table)
    alerts = build_stock_alerts(inventory_result, product_table, reconciliation)
    # MASTER TASK v4, Phase 0 — "if still missing after the 12:30 IST
    # retry, alert desk4 + md". The live Alert Center page reads THIS
    # function's own `alerts` list directly (never the separate hourly
    # Alert Observation pipeline) — see agent_core.alerts.
    # alert_observation's own identical call for why the condition
    # itself lives in ONE shared place rather than being duplicated.
    from agent_core.stock_manager_reports.email_ingest import check_todays_report_missing_alert

    missing_report_alert = check_todays_report_missing_alert()
    if missing_report_alert is not None:
        from datetime import datetime as _datetime
        from datetime import timezone as _timezone

        alerts = alerts + [{
            "type": missing_report_alert["type"],
            "severity": missing_report_alert["severity"],
            "source": missing_report_alert["source"],
            "timestamp": _datetime.now(_timezone.utc).isoformat(),
            "explanation": missing_report_alert["explanation"],
        }]
    stock_value_section = (inventory_result.get("data") or {}).get("stock_value") or {}
    health_summary = build_stock_health_summary(product_table, stock_value_section)
    # Phase 12: surface InventoryAgent's own already-implemented, already-tested
    # STRONG/WEAK reorder classification (Phase 3) — this was computed by every
    # dispatch of inventory_agent already since REORDER_RECOMMENDATIONS is in its
    # DEFAULT_MODES, but was never requested by this service, so it never reached
    # the live /stock-intelligence page. No new calculation added.
    reorder_recommendations = (inventory_result.get("data") or {}).get("reorder_recommendations") or {
        "status": "DATA_NOT_AVAILABLE"
    }

    result = {
        "status": inventory_result.get("status"),
        "inventory_agent_result": inventory_result,
        "health_summary": health_summary,
        "products": product_table,
        "reconciliation": reconciliation,
        "reorder_recommendations": reorder_recommendations,
        "alerts": alerts,
        "data_authority_note": (
            "Current stock and opening stock are read via utils/stock_loader.py, which uses "
            "the stock manager's latest daily report whenever one has ever been received "
            "(REAL, same-day), falling back to Tally/archived Excel only before any report "
            "has arrived. Verified dispatched quantity normally comes from the Dispatch Log "
            "(a multi-month window); when that log has no rows at all (true on this machine "
            "as of 2026-12-01 — see product_intelligence.py), it falls back to that same daily "
            "report's own same-day Dispatch column instead — see each product's own "
            "data_source for which applied to it. Stock VALUE (currency), where shown, comes "
            "only from the separate, already-known-STALE SQLite source and is never presented "
            "as a live current-stock figure."
        ),
    }
    _cache = result
    _cache_time = time.monotonic()
    return result
