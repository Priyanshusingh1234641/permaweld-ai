"""Safe cooperation between SalesIntelligenceAgent and ForecastingAgent —
Phase 4 Part 5.

    Sales Intelligence Agent
            |
    Sales Trend Finding
            |
    Forecasting Agent
            |
    Forecast
            |
    Combined Recommendation

Same pattern as Phase 2's ExistingOrchestratorAdapter — a small
OrchestratorInterface implementation that dispatches both agents and merges
their results, adding one cross-referencing step: if SalesIntelligenceAgent
found a revenue-drop finding AND ForecastingAgent's sales forecast shows a
declining trend, that agreement is surfaced as a single, stronger combined
finding (agreement between two independently-computed signals is more
informative than either alone) — no new calculation is introduced, only a
comparison of two existing results.

NOT automatically triggered in production — nothing in server/src or
fastapi_service calls this. Reachable only via manual dispatch (the test
API) or Phase 3's automation_trigger.py with MANUAL_TRIGGER/TEST_TRIGGER
(SCHEDULE_TRIGGER etc. still refused by default there, unchanged).
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.orchestration.agent_dispatcher import AgentDispatcher
from agent_core.orchestration.orchestrator_interface import OrchestratorInterface
from agent_core.registry.agent_registry import AgentRegistry, get_registry

_RISK_ORDER = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]


class SalesForecastingIntegration(OrchestratorInterface):
    def __init__(self, registry: AgentRegistry | None = None) -> None:
        self._registry = registry or get_registry()
        self._dispatcher = AgentDispatcher(self._registry)

    def determine_agents(self, context: AgentContext) -> list[str]:
        requested = context.get("agents")
        if requested:
            return [a for a in requested if self._registry.is_available(a)]
        return [a for a in ("sales_intelligence_agent", "forecasting_agent") if self._registry.is_available(a)]

    def dispatch(self, agent_ids: list[str], context: AgentContext) -> dict[str, AgentResult]:
        return self._dispatcher.dispatch_many(agent_ids, context)

    def combine_results(self, results: dict[str, AgentResult]) -> AgentResult:
        if not results:
            return AgentResult(status=AgentStatus.SKIPPED, summary="No agents were dispatched")

        data: dict[str, Any] = {name: r.data for name, r in results.items()}
        findings: list[dict[str, Any]] = []
        recommendations: list[str] = []
        errors: list[str] = []
        risk_levels: list[RiskLevel] = []

        for name, r in results.items():
            for f in r.findings:
                findings.append({**f, "agent": name})
            recommendations.extend(r.recommendations)
            errors.extend(f"{name}: {e}" for e in r.errors)
            risk_levels.append(r.risk_level)

        combined_finding = self._cross_reference(results)
        if combined_finding:
            findings.append(combined_finding)
            recommendations.append(
                "Sales anomaly and revenue forecast trend agree — treat this as a higher-confidence signal worth investigating."
            )
            risk_levels.append(RiskLevel.HIGH)

        overall_status = (
            AgentStatus.SUCCESS if all(r.is_ok() for r in results.values())
            else AgentStatus.PARTIAL if any(r.is_ok() for r in results.values())
            else AgentStatus.FAILED
        )
        risk = max(risk_levels, key=_RISK_ORDER.index) if risk_levels else RiskLevel.LOW
        high = [f for f in findings if f.get("severity") == "high"]
        summary = (
            f"Combined sales+forecasting analysis — {len(high)} high-severity finding(s)."
            if high else f"Combined sales+forecasting analysis from {len(results)} agent(s) — no high-severity findings."
        )

        return AgentResult(
            status=overall_status,
            summary=summary,
            data=data,
            findings=findings,
            recommendations=recommendations,
            actions=[],
            risk_level=risk,
            requires_approval=False,
            errors=errors,
        )

    @staticmethod
    def _cross_reference(results: dict[str, AgentResult]) -> dict[str, Any] | None:
        """Compares (does not recompute) a sales-agent revenue-drop finding
        against the forecasting agent's own trend direction."""
        sales_result = results.get("sales_intelligence_agent")
        forecast_result = results.get("forecasting_agent")
        if not sales_result or not forecast_result:
            return None

        sales_drop = any(f.get("type") == "monthly_revenue_drop" for f in sales_result.findings)
        forecast_data = forecast_result.data.get("sales_forecast", {})
        forecast_declining = str(forecast_data.get("trend", "")).lower().find("declin") != -1

        if sales_drop and forecast_declining:
            return {
                "type": "sales_and_forecast_agree_declining",
                "severity": "high",
                "message": (
                    "SalesIntelligenceAgent detected a recent revenue drop AND "
                    "ForecastingAgent's independent moving-average forecast also shows a "
                    "declining trend — two independently-computed signals agree."
                ),
                "agent": "sales_forecasting_integration",
            }
        return None
