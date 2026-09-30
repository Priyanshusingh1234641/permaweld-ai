"""Alert Acknowledgement orchestration — Smart Features Phase 8 Part 3.

Framework-agnostic: fastapi_service/routers/alert_acknowledgements.py is a
thin HTTP wrapper around this module only (mirrors this codebase's own
established "thin HTTP layer, real logic in agent_core" convention — see
e.g. fastapi_service/routers/outstanding_intelligence.py's own docstring).
"""
from __future__ import annotations

from agent_core.alerts.alert_acknowledgement_store import AcknowledgementRecord, get_acknowledgement_store
from agent_core.alerts.alert_categories import KNOWN_ROLES, role_can_see_category


class UnknownRoleError(Exception):
    pass


class UnauthorizedAcknowledgementError(Exception):
    pass


def acknowledge_alert(alert_id: str, category: str, explanation: str, role: str, username: str) -> AcknowledgementRecord:
    if role not in KNOWN_ROLES:
        raise UnknownRoleError(f"role '{role}' is not recognized")
    if not role_can_see_category(role, category):
        raise UnauthorizedAcknowledgementError(f"role '{role}' is not authorized to acknowledge '{category}' alerts")
    return get_acknowledgement_store().acknowledge(alert_id, explanation, username, role)


def list_acknowledgements_for_role(role: str) -> list[AcknowledgementRecord]:
    if role not in KNOWN_ROLES:
        raise UnknownRoleError(f"role '{role}' is not recognized")
    # Never returns an acknowledgement for a category this role can't see —
    # the alert_id's own category prefix (types/alerts.ts's identity
    # scheme: `${category}:${type}:${source}`) is derived and re-checked
    # here, not trusted from whatever the record happens to contain.
    return [r for r in get_acknowledgement_store().list_all() if role_can_see_category(role, r.alert_id.split(":", 1)[0])]
