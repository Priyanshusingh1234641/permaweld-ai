"""Explicit, opt-in registration of the agents confirmed safe through
Phase 1 - Phase 4.

Nothing calls this automatically — no import in this codebase triggers agent
registration as a side effect (consistent with agent_core.registry's Phase 1
design). A future integration point (an Express/FastAPI startup hook, or the
manual test API in fastapi_service/routers/agent_core_test.py) calls
register_phase2_agents() explicitly when it wants a populated registry.

(Function name kept as `register_phase2_agents` for backward compatibility
with Phase 2's tests, which import it by this exact name — it now also
registers the Phase 3 and Phase 4 agents.)

Deliberately NOT registered:
  - agents/sales_agent.py   — confirmed to crash (KeyError) against real data (SALES_DATA_AUDIT.md)
  - agents/tender_agent.py  — schema mismatch vs real data (Preflight Issue 5)
  - agents/data_analysis_agent.py — broken import (Preflight Issue 3)
  - agents/financial_agent.py / agents/prediction_agent.py — Streamlit-only /
    superseded by inline logic in fastapi_service/routers/predictions.py,
    not adapted (Phase 2 built a NEW agent_core/agents/financial_agent.py
    using the real, live data sources directly instead)
"""
from __future__ import annotations

from agent_core.adapters.tally_agent_adapter import TallyAgentAdapter
from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
from agent_core.agents.financial_agent import FinancialAgent
from agent_core.agents.forecasting_agent import ForecastingAgent
from agent_core.agents.inventory_agent import InventoryAgent
from agent_core.agents.outstanding_agent import OutstandingAgent
from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
from agent_core.registry.agent_registry import AgentRegistry, get_registry


def register_phase2_agents(registry: AgentRegistry | None = None) -> AgentRegistry:
    """Registers exactly the agents verified safe through Phase 1 - Phase 4:
    the Tally adapter (Phase 1); FinancialAgent + BusinessMonitoringAgent
    (Phase 2); InventoryAgent + OutstandingAgent (Phase 3);
    SalesIntelligenceAgent + ForecastingAgent (Phase 4). Role restrictions
    mirror the equivalent live Express routes (accounts -> md/desk3, stock
    -> md/desk4, sales -> md/desk1, forecasting -> md, everything else -> md).
    """
    reg = registry or get_registry()
    if not reg.is_available("tally_agent"):
        reg.register("tally_agent", TallyAgentAdapter, allowed_roles=["md"])
    if not reg.is_available("financial_agent"):
        reg.register("financial_agent", FinancialAgent, allowed_roles=["md", "desk3"])
    if not reg.is_available("business_monitoring_agent"):
        reg.register("business_monitoring_agent", BusinessMonitoringAgent, allowed_roles=["md"])
    if not reg.is_available("inventory_agent"):
        reg.register("inventory_agent", InventoryAgent, allowed_roles=["md", "desk4"])
    if not reg.is_available("outstanding_agent"):
        reg.register("outstanding_agent", OutstandingAgent, allowed_roles=["md", "desk3"])
    if not reg.is_available("sales_intelligence_agent"):
        reg.register("sales_intelligence_agent", SalesIntelligenceAgent, allowed_roles=["md", "desk1"])
    if not reg.is_available("forecasting_agent"):
        reg.register("forecasting_agent", ForecastingAgent, allowed_roles=["md"])
    return reg
