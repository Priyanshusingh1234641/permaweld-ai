"""Domain event types for Phase 5's event-driven layer.

Distinct from TriggerType (agent_core/automation/trigger_types.py), which
describes HOW an event was created (manual/test/schedule/threshold).
EventType describes WHAT business condition the event represents.

Every non-generic value here is backed by a REAL, already-existing agent
signal — none are speculative. See EVENT_ROUTING_MAP.md for the exact
finding -> EventType mapping, cited by file and line.

| EventType | Backed by (real, existing) |
|---|---|
| FINANCIAL_ANOMALY | FinancialAgent's anomaly_detection (revenue_drop, outstanding_aging_critical) |
| SALES_DROP | SalesIntelligenceAgent's monthly_revenue_drop finding / BusinessMonitoringAgent's revenue signal |
| INVENTORY_RISK | BusinessMonitoringAgent's inventory_risk signal (excess/slow-moving) |
| LOW_STOCK | BusinessMonitoringAgent's inventory signal (out_of_stock_high/low_stock_elevated) |
| EXCESS_STOCK | InventoryAgent's EXCESS_STOCK mode |
| OUTSTANDING_RISK | OutstandingAgent's RISK_ANALYSIS / BusinessMonitoringAgent's outstanding_risk signal |
| FORECAST_RISK | ForecastingAgent's TREND_PROJECTION / BusinessMonitoringAgent's forecast_risk signal |
| MANUAL_EVENT | generic — no specific finding, an operator asks for a workflow directly |
| SCHEDULED_EVENT | generic — shape of what a real scheduler firing would look like (never wired to the real scheduler — see AUTOMATION_ARCHITECTURE_AUDIT.md) |
| TEST_EVENT | generic — for automated tests / the manual test API |

No EXPENSE_ANOMALY, PROFIT_DROP, or similar was added — consistent with every prior
phase's finding that profit/expense figures in this codebase are synthetic estimates,
not real data (agent_core/config/monitoring_thresholds.py's module docstring).
"""
from __future__ import annotations

from enum import Enum


class EventType(str, Enum):
    FINANCIAL_ANOMALY = "financial_anomaly"
    SALES_DROP = "sales_drop"
    INVENTORY_RISK = "inventory_risk"
    LOW_STOCK = "low_stock"
    EXCESS_STOCK = "excess_stock"
    OUTSTANDING_RISK = "outstanding_risk"
    FORECAST_RISK = "forecast_risk"
    MANUAL_EVENT = "manual_event"
    SCHEDULED_EVENT = "scheduled_event"
    TEST_EVENT = "test_event"
