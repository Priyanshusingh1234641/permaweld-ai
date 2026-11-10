"""Alert Lifecycle Service — Smart Features Phase 9, extended Phase 61.

Framework-agnostic orchestration: fastapi_service/routers/alert_lifecycle.py
is a thin HTTP wrapper around this module only (matches this codebase's
established convention — see acknowledgement_service.py / Phase 8).

Phase 61 addition — critical-alert notification. Audit finding: the
hourly observation this module already performs correctly detects
exactly which alerts are newly new/reactivated each run
(ObservationSummary.new_ids/reactivated_ids), but nothing ever told a
human when one of those was CRITICAL severity — a human had to open the
Alert Center to notice. The *legacy* alerts/alert_agent.py::
check_outstanding_critical()/check_stock() do send email, but only via
legacy/run_daily_alerts.py, a dead, unregistered task (confirmed again, Item 8e
2026-11-10, via a live schtasks query — no such scheduled task exists; see
PRODUCTION_READINESS_AUDIT.md).
`_notify_new_critical_alerts()` below closes this on the real, live path
instead: reuses the exact same AlertAgent.send_email() Gmail-SMTP
mechanism health_monitor.py's active-recovery extension already uses (no
new alerting channel), gated strictly on real, already-computed
severity — never a new threshold, never a new data source — and on the
Automation Kill Switch, matching PHASE11_SMART_FEATURE_ROADMAP.md's own
original design intent for this exact feature ("Kill-Switch-gated
send").
"""
from __future__ import annotations

from typing import Any, Callable

from agent_core.alerts.acknowledgement_service import UnknownRoleError
from agent_core.alerts.alert_categories import KNOWN_ROLES, role_can_see_category
from agent_core.alerts.alert_lifecycle_store import AlertLifecycleStore, ObservationSummary, get_lifecycle_store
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


def _notify_new_critical_alerts(
    summary: ObservationSummary,
    store: AlertLifecycleStore,
    send_email_fn: Callable[[str, str], bool] | None = None,
) -> bool:
    """Sends exactly one email when this run's new/reactivated alerts
    (summary.new_ids/reactivated_ids — real transitions this same run
    just detected, never fabricated) include at least one CRITICAL
    severity record. Looks severity up from the store (list_all(); the
    store has no get-by-id, so this avoids adding one just for this) —
    never invents a severity, only reads what record_observation() just
    persisted. send_email_fn is injected (defaults to the real
    AlertAgent.send_email, imported lazily so importing this module for
    unit testing never requires alerts/alert_agent.py's pandas/dotenv
    dependencies) so this is fully unit-testable without ever opening a
    real SMTP connection.

    Kill-Switch-gated, per PHASE11_SMART_FEATURE_ROADMAP.md's own
    original design intent for this exact feature ("New scheduled check
    + Kill-Switch-gated send") — the observation/lifecycle recording
    above still always happens (it's the same read-only tracking Phase 9
    already does regardless of the switch), only this notification SEND
    is skipped while automation is disabled, mirroring how Action Center
    automation already respects the same switch."""
    candidate_ids = list(dict.fromkeys(summary.new_ids + summary.reactivated_ids))
    if not candidate_ids:
        return False

    candidate_id_set = set(candidate_ids)
    critical_records = [r for r in store.list_all() if r.alert_id in candidate_id_set and r.severity == "CRITICAL"]
    if not critical_records:
        return False

    from agent_core.operations.kill_switch import get_kill_switch

    if get_kill_switch().is_active:
        return False

    if send_email_fn is None:
        from alerts.alert_agent import AlertAgent

        send_email_fn = AlertAgent().send_email

    subject = f"Permaweld Critical Alert{'s' if len(critical_records) > 1 else ''} — {len(critical_records)} new"
    body = "".join(
        f'<p><strong>{r.category.upper()}</strong>: {r.explanation}</p>' for r in critical_records
    )
    return send_email_fn(subject, body)


def run_observation(send_email_fn: Callable[[str, str], bool] | None = None) -> dict[str, Any]:
    """Called ONLY by the scheduled Alert Observation job — never reachable
    from a normal user-facing request path. Computes the current real
    alert set (alert_observation.observe_current_alerts()) and records it
    into the lifecycle store. Never touches business data; never creates
    an ApprovalCandidate; never executes anything beyond that store write
    and (Phase 61) one notification email when a CRITICAL alert newly
    appeared or reactivated this run. send_email_fn is injected the same
    way health_monitor.py's main() already injects its own send_email_fn
    — see _notify_new_critical_alerts()."""
    store = get_lifecycle_store()
    observed = observe_current_alerts()
    summary = store.record_observation(observed)
    notified = _notify_new_critical_alerts(summary, store, send_email_fn=send_email_fn)
    result = summary.to_dict()
    result["critical_notification_sent"] = notified
    return result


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
