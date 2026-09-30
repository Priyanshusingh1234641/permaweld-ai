"""Aggregate Automation Health — Phase 7 Part 2 / Part 3.

Runs every check in component_health.ALL_CHECKS and rolls them up into one
overall status. Rollup rule (deterministic, worst-component-wins):
    any component FAILED   -> overall FAILED
    else any DEGRADED      -> overall DEGRADED
    else any UNKNOWN       -> overall DEGRADED (can't confirm healthy, but
                               not a confirmed failure either — see
                               component_health.py's HealthStatus docstring)
    else                   -> HEALTHY
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.operations.component_health import ALL_CHECKS, HealthStatus


def get_automation_health() -> dict[str, Any]:
    components = {name: check() for name, check in ALL_CHECKS.items()}

    statuses = {c.status for c in components.values()}
    if HealthStatus.FAILED in statuses:
        overall = HealthStatus.FAILED
    elif HealthStatus.DEGRADED in statuses or HealthStatus.UNKNOWN in statuses:
        overall = HealthStatus.DEGRADED
    else:
        overall = HealthStatus.HEALTHY

    return {
        "overall_status": overall.value,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "components": {name: c.to_dict() for name, c in components.items()},
    }
