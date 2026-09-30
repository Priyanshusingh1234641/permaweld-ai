"""Outstanding-specific historical comparison — Smart Features Phase 3.

Wraps Phase 2's `agent_core.snapshots.snapshot_comparison.build_daily_comparison()`
unchanged — this module does NOT alter Phase 2's snapshot architecture,
storage, or generic comparison shape (see SMART_PHASE3_IMPLEMENTATION_REPORT.md
§18). It only extracts the `outstanding` entry and adds the `direction`
field (INCREASE / DECREASE / NO_CHANGE / DATA_NOT_AVAILABLE) Phase 3 asks
for, derived purely from the sign of the already-computed `absolute_change`
— never a new calculation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _direction(comparison: dict[str, Any]) -> str:
    if comparison.get("status") != "AVAILABLE":
        return "DATA_NOT_AVAILABLE"
    change = comparison.get("absolute_change", 0)
    if change > 0:
        return "INCREASE"
    if change < 0:
        return "DECREASE"
    return "NO_CHANGE"


def get_outstanding_comparison_with_direction(store=None) -> dict[str, Any]:
    from agent_core.snapshots.snapshot_comparison import build_daily_comparison

    result = build_daily_comparison(store=store)
    outstanding_comparison = dict((result.get("comparisons") or {}).get("outstanding") or {"status": "DATA_NOT_AVAILABLE"})
    direction = _direction(outstanding_comparison)
    outstanding_comparison["direction"] = direction

    alert: dict[str, Any] | None = None
    if direction == "INCREASE":
        alert = {
            "type": "outstanding_increased",
            "severity": "MEDIUM",
            "source": "agent_core.snapshots.snapshot_comparison.build_daily_comparison()['comparisons']['outstanding']",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "explanation": (
                f"Outstanding increased by Rs {outstanding_comparison.get('absolute_change', 0):,.0f} "
                f"since the previous snapshot ({outstanding_comparison.get('previous_snapshot_date')})."
            ),
        }

    return {
        "latest_snapshot_date": result.get("latest_snapshot_date"),
        "previous_snapshot_date": result.get("previous_snapshot_date"),
        "comparison": outstanding_comparison,
        "alert": alert,
    }
