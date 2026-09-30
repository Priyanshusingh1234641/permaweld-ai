"""Runs registered agents against a shared context and collects their results.

Deliberately simple — no concurrency, no retries, no LLM calls. That is
consistent with Phase 1's instruction not to introduce a complex orchestrator
yet; this is just the mechanical "look up an agent, run it, hand back a
result" piece that a future OrchestratorInterface implementation will use.
"""
from __future__ import annotations

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus
from agent_core.registry.agent_registry import AgentRegistry, get_registry


class AgentDispatcher:
    def __init__(self, registry: AgentRegistry | None = None) -> None:
        self._registry = registry or get_registry()

    def dispatch_one(self, agent_id: str, context: AgentContext) -> AgentResult:
        agent_cls = self._registry.get(agent_id)
        if agent_cls is None:
            return AgentResult(
                status=AgentStatus.FAILED,
                summary=f"Agent '{agent_id}' is not registered",
                errors=[f"unknown agent_id: {agent_id}"],
            )
        if context.user_role and not self._registry.is_permitted(agent_id, context.user_role):
            return AgentResult(
                status=AgentStatus.SKIPPED,
                summary=f"Agent '{agent_id}' not permitted for role '{context.user_role}'",
            )
        agent = agent_cls()
        return agent.execute(context)

    def dispatch_many(self, agent_ids: list[str], context: AgentContext) -> dict[str, AgentResult]:
        return {agent_id: self.dispatch_one(agent_id, context) for agent_id in agent_ids}
