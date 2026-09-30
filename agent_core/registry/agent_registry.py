"""Central Agent Registry.

Phase 1 policy: register only agents/services that actually exist today and
can safely be adapted (see PHASE1_COMPLETION_REPORT.md). Do not pre-register
future/unbuilt agents.
"""
from __future__ import annotations

from typing import Type

from agent_core.base.base_agent import BaseAgent


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, Type[BaseAgent]] = {}
        self._permissions: dict[str, list[str]] = {}  # agent_id -> allowed roles ([] = any role)

    def register(
        self,
        agent_id: str,
        agent_cls: Type[BaseAgent],
        allowed_roles: list[str] | None = None,
    ) -> None:
        if agent_id in self._agents:
            raise ValueError(f"Agent '{agent_id}' is already registered")
        self._agents[agent_id] = agent_cls
        self._permissions[agent_id] = allowed_roles or []

    def get(self, agent_id: str) -> Type[BaseAgent] | None:
        return self._agents.get(agent_id)

    def list_agents(self) -> list[str]:
        return sorted(self._agents.keys())

    def is_available(self, agent_id: str) -> bool:
        return agent_id in self._agents

    def is_permitted(self, agent_id: str, role: str) -> bool:
        """True if `role` may invoke `agent_id`. An agent registered with no
        allowed_roles list is permitted for any role."""
        allowed = self._permissions.get(agent_id, [])
        return not allowed or role in allowed

    def clear(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._agents.clear()
        self._permissions.clear()


_default_registry = AgentRegistry()


def get_registry() -> AgentRegistry:
    """Returns the process-wide default registry singleton."""
    return _default_registry
