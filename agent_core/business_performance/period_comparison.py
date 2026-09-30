"""Business Performance Intelligence — sales period comparison, Phase 60 Section 3.

Computes NOTHING new for the comparison itself: dispatches the EXISTING,
already-tested `sales_intelligence_agent` (the same AgentDispatcher/registry
path every other phase already uses — agent_core.business_intelligence.
service, agent_core.llm.tools) requesting its own PERIOD_COMPARISON and
PRODUCT_TRENDS capabilities, and passes those results through unchanged.
No revenue, growth rate, or trend classification is recalculated here — see
agent_core/agents/sales_intelligence_agent.py::_period_comparison() /
_product_trends() for the real calculation.

`compared_years` for driver_analysis.py is taken from PRODUCT_TRENDS'
own year-selection (it already excludes still-accumulating fiscal years —
see PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO), not recomputed — this
guarantees the customer-level driver breakdown always compares the exact
same two years the product breakdown does.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = ("md", "desk1")  # mirrors sales_intelligence_agent's own registered permission


class UnauthorizedPeriodComparisonError(Exception):
    pass


def _dispatch_sales(role: str, capabilities: list[str]) -> dict[str, Any]:
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(trigger="business_performance", user_role=role, input_data={"capabilities": capabilities})
    return dispatcher.dispatch_one("sales_intelligence_agent", context).to_dict()


def compute_sales_period_comparison(role: str = "md") -> dict[str, Any]:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedPeriodComparisonError(f"role {role!r} is not permitted to view sales period comparison")

    result = _dispatch_sales(role, ["SALES_SUMMARY", "PERIOD_COMPARISON", "PRODUCT_TRENDS"])
    if result.get("status") not in ("success", "partial"):
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "; ".join(result.get("errors") or []) or "Sales data could not be retrieved.",
            "source_modules": ["sales_intelligence_agent"],
        }

    data = result.get("data") or {}
    sales_summary = data.get("sales_summary") or {}
    period_comparison = data.get("period_comparison") or {}
    product_trends = data.get("product_trends") or {}

    return {
        "status": "AVAILABLE" if period_comparison.get("status") != "DATA_NOT_AVAILABLE" else "DATA_NOT_AVAILABLE",
        "reason": period_comparison.get("reason"),
        "freshness_warning": sales_summary.get("freshness_warning"),
        "date_range": sales_summary.get("date_range"),
        "revenue_comparison": {
            k: v for k, v in period_comparison.items() if k not in ("status", "reason")
        } if period_comparison.get("status") != "DATA_NOT_AVAILABLE" else None,
        "product_trends": product_trends,
        "compared_years": product_trends.get("compared_years"),
        "source_modules": ["sales_intelligence_agent (PERIOD_COMPARISON, PRODUCT_TRENDS)"],
        "data_quality": "real",
    }
