"""Adapters connecting existing, already-working agents to the Agent Core
interfaces WITHOUT modifying the existing agent's source or the live API
routes that call it. See PHASE1_COMPLETION_REPORT.md for the adapter
strategy and why only the Tally agent qualified for an adapter in Phase 1.
"""
from agent_core.adapters.tally_agent_adapter import TallyAgentAdapter

__all__ = ["TallyAgentAdapter"]
