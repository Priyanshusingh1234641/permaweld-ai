"""Structured Automation Status object — Phase 7 Part 9.

Combines every operations-layer signal into one read-only snapshot. Exposes
exactly the fields the spec lists, nothing about raw business data (client
names, amounts, invoice numbers never appear here — only counts, states,
and the same kind of generic error strings failure_tracker.py already
restricts itself to).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.operations.automation_health import get_automation_health
from agent_core.operations.circuit_breaker import get_circuit_breaker_registry
from agent_core.operations.failure_tracker import get_failure_tracker
from agent_core.operations.kill_switch import get_kill_switch
from agent_core.operations.rate_limiter import get_rate_limiter_registry
from agent_core.operations.workflow_tracker import get_workflow_tracker


def get_automation_status() -> dict[str, Any]:
    health = get_automation_health()
    kill_switch = get_kill_switch()
    tracker = get_workflow_tracker()
    failures = get_failure_tracker()
    breakers = get_circuit_breaker_registry()
    limiters = get_rate_limiter_registry()

    recent_failures = failures.list(limit=10)

    return {
        "system_status": health["overall_status"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "kill_switch": kill_switch.status(),
        "active_workflows": tracker.active_count(),
        "failed_workflows": tracker.failed_count(),
        "recent_workflows": tracker.recent(limit=10),
        "recent_failures": [f.to_dict() for f in recent_failures],
        "failure_summary": failures.summary(),
        "circuit_breakers": breakers.all_states(),
        "event_rate_limits": limiters.snapshot(),
        "last_activity": tracker.last_activity(),
        "data_quality_summary": tracker.data_quality_summary(),
        "component_health": health["components"],
    }
