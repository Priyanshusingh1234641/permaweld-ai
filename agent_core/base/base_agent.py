"""BaseAgent — the interface every future agent should implement.

Existing working agents (tally_agent.py, agents/accounts_agent.py,
agents/gmail_agent.py, agents/orchestrator.py's sub-agents, etc.) are NOT
required to inherit this immediately — Phase 1 only defines the interface.
Adapters will wrap existing agents in a later phase without modifying their
source (see DUPLICATION_ANALYSIS.md and PHASE1_COMPLETION_REPORT.md for the
adapter strategy and which existing agent is the first candidate).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus


class BaseAgent(ABC):
    agent_id: str = "base_agent"
    agent_name: str = "Base Agent"
    description: str = ""

    def validate_input(self, context: AgentContext) -> list[str]:
        """Return a list of validation error strings; empty list = valid.

        Override in subclasses that require specific input_data keys. Default
        implementation performs no validation.
        """
        return []

    @abstractmethod
    def run(self, context: AgentContext) -> AgentResult:
        """Subclasses implement their actual logic here."""
        raise NotImplementedError

    def execute(self, context: AgentContext) -> AgentResult:
        """The single public entry point.

        Wraps run() with input validation and error handling so no subclass
        has to repeat that boilerplate, and so a broken agent can never raise
        an exception into the caller (dispatcher/orchestrator/API route) —
        it always gets back a structured AgentResult instead.
        """
        errors = self.validate_input(context)
        if errors:
            return AgentResult(
                status=AgentStatus.FAILED,
                summary=f"{self.agent_name}: input validation failed",
                errors=errors,
            )
        try:
            return self.run(context)
        except Exception as exc:  # noqa: BLE001 — agents must never crash the caller
            return AgentResult(
                status=AgentStatus.FAILED,
                summary=f"{self.agent_name}: execution error",
                errors=[str(exc)],
            )
