"""Adapter connecting the existing, live, working Tally agent
(tally_agent.py::ask_tally_agent_simple, a genuine Claude tool-use loop over
tally_mcp.py's tools) to the new BaseAgent interface.

Why this agent, and only this one, got a real adapter in Phase 1:
  1. It is confirmed WORKING and LIVE — reachable today from
     fastapi_service/routers/tally.py::/tally/ask.
  2. This adapter does not modify tally_agent.py, tally_mcp.py, or
     fastapi_service/routers/tally.py in any way — it is a new, additive
     file only. The existing live route keeps calling
     ask_tally_agent_simple() directly, exactly as before; this adapter is
     an alternate entry point for future orchestrator/registry use, not a
     replacement.
  3. Its behavior can be tested structurally (input validation, result
     shape) without requiring a live Tally connection or an Anthropic API
     call — see tests/test_agent_core.py.

The import of tally_agent is deliberately LAZY (done inside run(), not at
module level): tally_agent.py constructs a real anthropic.Anthropic() client
at import time, which requires the `anthropic` package and a usable
ANTHROPIC_API_KEY. Importing agent_core.adapters must not fail in an
environment that lacks either of those, so the actual import only happens
when the adapter is executed.
"""
from __future__ import annotations

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent


class TallyAgentAdapter(BaseAgent):
    agent_id = "tally_agent"
    agent_name = "Tally AI Agent"
    description = (
        "Wraps the existing tally_agent.py Claude tool-use agent, which "
        "answers accounting questions by dynamically calling tally_mcp.py's "
        "live Tally tools (sales register, outstanding, stock, purchases, "
        "ledger balance, P&L)."
    )

    def validate_input(self, context: AgentContext) -> list[str]:
        errors: list[str] = []
        query = context.get("query")
        if not query or not isinstance(query, str) or not query.strip():
            errors.append("input_data['query'] is required and must be a non-empty string")
        history = context.get("history")
        if history is not None and not isinstance(history, list):
            errors.append("input_data['history'], if provided, must be a list")
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        # Lazy import — see module docstring.
        from tally_agent import ask_tally_agent_simple

        query = context.get("query")
        answer, tools_used = ask_tally_agent_simple(query)

        return AgentResult(
            status=AgentStatus.SUCCESS,
            summary=answer,
            data={"answer": answer, "tools_used": tools_used},
            risk_level=RiskLevel.LOW,
            requires_approval=False,
        )
