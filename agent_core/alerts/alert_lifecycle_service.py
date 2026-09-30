"""Alert Lifecycle Service — Smart Features Phase 9.

Framework-agnostic orchestration: fastapi_service/routers/alert_lifecycle.py
is a thin HTTP wrapper around this module only (matches this codebase's
established convention — see acknowledgement_service.py / Phase 8).
"""
from __future__ import annotations

from typing import Any

from agent_core.alerts.acknowledgement_service import UnknownRoleError
from agent_core.alerts.alert_categories import KNOWN_ROLES, role_can_see_category
from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
from agent_core.alerts.alert_acknowledgement_store import get_acknowledgement_store
from agent_core.alerts.alert_observation import APPROVED_LIFECYCLE_CATEGORIES, observe_current_alerts

# Must match the cadence documented in ALERT_OBSERVATION_SCHEDULER.md —
# used only to detect and honestly disclose real observation gaps, never
# to infer or fabricate continuity between runs.
EXPECTED_INTERVAL_MINUTES = 60

# Reuses the SAME UnknownRoleError acknowledgement_service.py already
# defines — one exception type for "role string not recognized" across
# this whole package, not a second one.
__all__ = ["UnknownRoleError", "run_observation", "list_lifecycle_for_role", "EXPECTED_INTERVAL_MINUTES"]


def run_observation() -> dict[str, Any]:
    """Called ONLY by the scheduled Alert Observation job — never reachable
    from a normal user-facing request path. Computes the current real
    alert set (alert_observation.observe_current_alerts()) and records it
    into the lifecycle store. Never touches business data; never creates
    an ApprovalCandidate; never executes anything."""
    observed = observe_current_alerts()
    summary = get_lifecycle_store().record_observation(observed)
    return summary.to_dict()


def list_lifecycle_for_role(role: str) -> dict[str, Any]:
    """Returns lifecycle records for only the categories `role` is already
    authorized to see (ALERT_CATEGORY_ROLES — the identical mapping the
    Smart Alert Center already uses), each joined with its current
    acknowledgement status from the SEPARATE, unmodified Phase 8
    acknowledgement store. Also returns real activation/run metadata and
    any genuinely-detected observation gaps — never fabricated."""
    if role not in KNOWN_ROLES:
        raise UnknownRoleError(f"role '{role}' is not recognized")

    allowed_categories = [c for c in APPROVED_LIFECYCLE_CATEGORIES if role_can_see_category(role, c)]
    lifecycle_store = get_lifecycle_store()
    ack_store = get_acknowledgement_store()
    ack_by_id = {a.alert_id: a for a in ack_store.list_all()}

    items: list[dict[str, Any]] = []
    for record in lifecycle_store.list_all(categories=allowed_categories):
        ack_status = ack_store.get_status(record.alert_id, record.explanation)
        ack_record = ack_by_id.get(record.alert_id)
        item = record.to_dict()
        item["acknowledgement_status"] = ack_status
        item["acknowledgement"] = (
            {"acknowledged_by": ack_record.acknowledged_by, "role": ack_record.role, "acknowledged_at": ack_record.acknowledged_at}
            if ack_status == "ACKNOWLEDGED" and ack_record
            else None
        )
        items.append(item)

    return {
        "records": items,
        "meta": lifecycle_store.get_meta(),
        "observation_gaps": lifecycle_store.detect_gaps(EXPECTED_INTERVAL_MINUTES),
    }
