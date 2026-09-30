"""Alert Acknowledgement — Smart Features Phase 8 Part 3.

Persists a human's acknowledgement of an alert shown in the Smart Alert
Center (next-app/lib/domain/alert-center.ts). This is explicitly NOT
business execution — see ALERT_ACKNOWLEDGEMENT_ARCHITECTURE.md — and is
never routed through the Approval Engine or Safe Action Framework, both of
which remain unmodified by this package.
"""
from agent_core.alerts.alert_categories import ALERT_CATEGORY_ROLES, KNOWN_ROLES, role_can_see_category
from agent_core.alerts.alert_acknowledgement_store import AlertAcknowledgementStore, get_acknowledgement_store
from agent_core.alerts.acknowledgement_service import (
    UnauthorizedAcknowledgementError,
    UnknownRoleError,
    acknowledge_alert,
    list_acknowledgements_for_role,
)
from agent_core.alerts.legacy_alert_access import LEGACY_GROUP_ROLES, filter_legacy_alerts_for_role
from agent_core.alerts.alert_observation import APPROVED_LIFECYCLE_CATEGORIES, observe_current_alerts
from agent_core.alerts.alert_lifecycle_store import AlertLifecycleStore, get_lifecycle_store
from agent_core.alerts.alert_lifecycle_service import run_observation, list_lifecycle_for_role

__all__ = [
    "ALERT_CATEGORY_ROLES",
    "KNOWN_ROLES",
    "role_can_see_category",
    "AlertAcknowledgementStore",
    "get_acknowledgement_store",
    "UnauthorizedAcknowledgementError",
    "UnknownRoleError",
    "acknowledge_alert",
    "list_acknowledgements_for_role",
    "LEGACY_GROUP_ROLES",
    "filter_legacy_alerts_for_role",
    "APPROVED_LIFECYCLE_CATEGORIES",
    "observe_current_alerts",
    "AlertLifecycleStore",
    "get_lifecycle_store",
    "run_observation",
    "list_lifecycle_for_role",
]
