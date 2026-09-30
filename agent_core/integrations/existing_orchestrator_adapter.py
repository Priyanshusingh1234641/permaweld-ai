"""Safe integration layer between the existing, live MasterOrchestrator
(agents/orchestrator.py — powers the Command Center, UNCHANGED by this
phase) and the new agent_core agents.

Diagram (as specified for Phase 2):

    Existing Command Center
            |
    Existing Orchestrator (agents/orchestrator.py::MasterOrchestrator)
            |
    Agent Core Adapter (THIS FILE)
            |
    Financial Agent / Business Monitoring Agent

What this adapter actually does: implements agent_core's OrchestratorInterface
to dispatch the two new Phase 2 agents and combine their results — this part
is real, tested, working code (see tests/test_phase2_agents.py).

What this adapter deliberately does NOT do, and why (per the instruction "if
the existing orchestrator cannot safely integrate, do not force it — create a
documented integration plan"): it does not call
MasterOrchestrator.run_all() or .query() automatically, because both make a
real Claude API call and have side effects (run_all() persists a report to
data/agent_reports/) — invoking either silently as part of composing a
"combined result" would mean every use of this adapter costs money and
writes files, which is not appropriate for something that might be called
from a test endpoint or a future automation trigger. The one MasterOrchestrator
method that IS safe to call — read-only, no Claude call, no side effect — is
load_last_report(), which just reads back whatever the existing orchestrator
already saved. This adapter uses that one, optionally, to include the
existing orchestrator's last known state alongside the new agents' fresh
analysis, without ever triggering new AI spend or new writes to the existing
report file.

DOCUMENTED INTEGRATION PLAN for anything deeper (e.g., MasterOrchestrator's
own daily briefing consuming agent_core's findings, or vice versa): would
require either (a) MasterOrchestrator gaining a way to accept external
findings as input, which means modifying agents/orchestrator.py — explicitly
out of scope this phase ("DO NOT replace/rewrite the existing orchestrator"),
or (b) Command Center's FastAPI router calling both independently and merging
client-side, which is a frontend/API-layer decision belonging to a future
phase, not this adapter. Recommended as a Phase 3 discussion item.
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.orchestration.agent_dispatcher import AgentDispatcher
from agent_core.orchestration.orchestrator_interface import OrchestratorInterface
from agent_core.registry.agent_registry import AgentRegistry, get_registry

_RISK_ORDER = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]


class ExistingOrchestratorAdapter(OrchestratorInterface):
    """Composes agent_core's FinancialAgent + BusinessMonitoringAgent.
    Optionally includes the existing orchestrator's last saved report
    (read-only, no new Claude call) for context."""

    def __init__(self, registry: AgentRegistry | None = None, include_last_existing_report: bool = False) -> None:
        self._registry = registry or get_registry()
        self._dispatcher = AgentDispatcher(self._registry)
        self._include_last_existing_report = include_last_existing_report

    def determine_agents(self, context: AgentContext) -> list[str]:
        requested = context.get("agents")
        if requested:
            return [a for a in requested if self._registry.is_available(a)]
        return [a for a in ("financial_agent", "business_monitoring_agent") if self._registry.is_available(a)]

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

        if self._include_last_existing_report:
            existing = self._safe_load_last_existing_report()
            data["existing_orchestrator_last_report"] = existing

        overall_status = (
            AgentStatus.SUCCESS if all(r.is_ok() for r in results.values())
            else AgentStatus.PARTIAL if any(r.is_ok() for r in results.values())
            else AgentStatus.FAILED
        )
        risk = max(risk_levels, key=_RISK_ORDER.index) if risk_levels else RiskLevel.LOW
        high = [f for f in findings if f.get("severity") == "high"]
        summary = (
            f"Combined analysis from {len(results)} agent(s) — {len(high)} high-severity finding(s)."
            if high else f"Combined analysis from {len(results)} agent(s) — no high-severity findings."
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
    def _safe_load_last_existing_report() -> dict[str, Any]:
        """Read-only, no Claude call, no write — see module docstring."""
        try:
            from agents.orchestrator import get_orchestrator

            return get_orchestrator().load_last_report()
        except Exception as exc:  # noqa: BLE001
            return {"status": "DATA_NOT_AVAILABLE", "error": str(exc)}
