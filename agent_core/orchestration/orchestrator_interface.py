"""Lightweight interface future orchestrators should follow.

Phase 1 deliberately does NOT implement a new AI master agent or introduce
extra LLM calls here — this is a contract, not an implementation. The
existing live orchestrator (agents/orchestrator.py::MasterOrchestrator) is
untouched and continues to serve the Command Center directly; a future phase
may wrap it in an implementation of this interface via an adapter, the same
way the Tally agent adapter is planned (see PHASE1_COMPLETION_REPORT.md).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult


class OrchestratorInterface(ABC):
    @abstractmethod
    def determine_agents(self, context: AgentContext) -> list[str]:
        """Given a request/event, decide which registered agent_ids are needed."""
        raise NotImplementedError

    @abstractmethod
    def dispatch(self, agent_ids: list[str], context: AgentContext) -> dict[str, AgentResult]:
        """Run the given agents and collect their results (typically via AgentDispatcher)."""
        raise NotImplementedError

    @abstractmethod
    def combine_results(self, results: dict[str, AgentResult]) -> AgentResult:
        """Merge multiple AgentResults into one combined result."""
        raise NotImplementedError

    def handle(self, context: AgentContext) -> AgentResult:
        """Convenience method wiring the three abstract steps together.

        1. Receive request/event (the context is already that).
        2. determine_agents() — decide requirements.
        3. dispatch() — run agents, collect results.
        4. combine_results() — return one combined result.
        Logging execution (step 6 in the Phase 1 spec) is the caller's
        responsibility via agent_core.logging.agent_activity_models, kept
        separate here so this interface stays framework/storage-agnostic.
        """
        agent_ids = self.determine_agents(context)
        results = self.dispatch(agent_ids, context)
        return self.combine_results(results)
