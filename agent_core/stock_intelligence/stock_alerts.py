"""Read-only Stock Intelligence alerts — Smart Features Phase 4.

Every alert is derived from an existing InventoryAgent finding/field, an
existing reused threshold, or the reconciliation check in this same
package — nothing invented. READ ONLY: no alert here can modify stock,
Tally, or trigger any purchase/order.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS
from agent_core.stock_intelligence.product_intelligence import NO_RECENT_MOVEMENT


def build_stock_alerts(inventory_agent_result: dict[str, Any], product_table: list[dict[str, Any]], reconciliation: dict[str, Any]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()

    # InventoryAgent's own existing findings (out_of_stock_high,
    # low_stock_elevated) — reused verbatim, not a new detection rule.
    for finding in inventory_agent_result.get("findings") or []:
        alerts.append({
            "type": finding.get("type", "stock_finding"),
            "severity": str(finding.get("severity", "medium")).upper(),
            "source": "InventoryAgent.findings (existing, deterministic)",
            "timestamp": now,
            "explanation": finding.get("message", ""),
        })

    # NO RECENT MOVEMENT — count-based, gated by the EXISTING
    # INVENTORY_RISK_COUNT_THRESHOLD (BusinessMonitoringAgent already uses
    # this same constant to decide "how many affected products before this
    # is worth surfacing," originally scoped for its stricter excess-stock
    # definition; the underlying policy question is identical, so it is
    # reused here rather than inventing a new count threshold).
    no_movement_count = sum(1 for p in product_table if p.get("movement_classification") == NO_RECENT_MOVEMENT)
    if no_movement_count >= DEFAULT_THRESHOLDS.INVENTORY_RISK_COUNT_THRESHOLD:
        alerts.append({
            "type": "no_recent_movement_elevated",
            "severity": "MEDIUM",
            "source": (
                "agent_core.stock_intelligence.product_intelligence (Dispatch Log-based), "
                f"threshold reused from monitoring_thresholds.INVENTORY_RISK_COUNT_THRESHOLD ({DEFAULT_THRESHOLDS.INVENTORY_RISK_COUNT_THRESHOLD})"
            ),
            "timestamp": now,
            "explanation": f"{no_movement_count} product(s) show zero recorded dispatch activity in the Dispatch Log's coverage window.",
        })

    # STOCK DATA DISCREPANCY — from this package's own reconciliation check
    # (Opening - Verified Dispatched vs. entered Balance), never a second
    # data source fetched solely to manufacture this warning.
    discrepancy_count = reconciliation.get("discrepancy_count", 0)
    if discrepancy_count > 0:
        alerts.append({
            "type": "stock_data_discrepancy",
            "severity": "MEDIUM",
            "source": "agent_core.stock_intelligence.stock_reconciliation (Opening - Verified Dispatched vs. entered Balance)",
            "timestamp": now,
            "explanation": (
                f"{discrepancy_count} product(s) show a discrepancy between calculated "
                "(Opening - Dispatched) and actual entered stock — see Stock Reconciliation for "
                "detail. This is common given known Dispatch Log coverage limitations and does "
                "not necessarily indicate an error."
            ),
        })

    return alerts
