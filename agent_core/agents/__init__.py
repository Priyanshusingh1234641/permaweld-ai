"""Real agent implementations built on the agent_core foundation.

Phase 2: FinancialAgent, BusinessMonitoringAgent.
Phase 3: InventoryAgent, OutstandingAgent.
Phase 4: SalesIntelligenceAgent, ForecastingAgent.
None are auto-registered on import — see
agent_core/integrations/registration.py for the explicit, opt-in registration
step, consistent with agent_core.registry's "no import side effects" design
from Phase 1.
"""
from agent_core.agents.financial_agent import FinancialAgent
from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
from agent_core.agents.inventory_agent import InventoryAgent
from agent_core.agents.outstanding_agent import OutstandingAgent
from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
from agent_core.agents.forecasting_agent import ForecastingAgent

__all__ = [
    "FinancialAgent", "BusinessMonitoringAgent", "InventoryAgent", "OutstandingAgent",
    "SalesIntelligenceAgent", "ForecastingAgent",
]
