"""Smart Features Phase 9 tests: Alert Observation Engine (5 approved
categories, data_quality excluded), Alert Lifecycle Store (first
observation, repeated observation/idempotency, active->resolved,
resolved->reactivated, observation gaps), the Alert Lifecycle Service
(role-based category filtering, acknowledgement join), and scheduler
failure handling.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_smart_phase9_alert_lifecycle -v
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ======================================================================
# Alert Observation Engine
# ======================================================================

class TestAlertObservation(unittest.TestCase):
    def test_data_quality_is_never_observed(self):
        """Phase 9 Decision 2: data_quality is excluded from persisted
        lifecycle tracking entirely — it must never appear in an
        observation, by construction (no observer function exists for it)."""
        from agent_core.alerts.alert_observation import APPROVED_LIFECYCLE_CATEGORIES, observe_current_alerts

        self.assertNotIn("data_quality", APPROVED_LIFECYCLE_CATEGORIES)
        alerts = observe_current_alerts()
        self.assertNotIn("data_quality", {a["category"] for a in alerts})

    def test_every_observed_alert_has_the_required_fields(self):
        from agent_core.alerts.alert_observation import APPROVED_LIFECYCLE_CATEGORIES, observe_current_alerts

        for alert in observe_current_alerts():
            for key in ("id", "category", "type", "source", "severity", "explanation"):
                self.assertIn(key, alert)
            self.assertIn(alert["category"], APPROVED_LIFECYCLE_CATEGORIES)
            self.assertIn(alert["severity"], ("CRITICAL", "HIGH", "MEDIUM", "LOW"))

    def test_ids_are_deterministic_across_repeated_calls(self):
        from agent_core.alerts.alert_observation import observe_current_alerts

        first = {a["id"] for a in observe_current_alerts()}
        second = {a["id"] for a in observe_current_alerts()}
        self.assertEqual(first, second)

    def test_a_single_category_failure_does_not_block_the_others(self):
        """Scheduler failure handling: if one observer raises, the others
        must still run and contribute their real alerts — never a total
        blackout because one category's source was unavailable."""
        import agent_core.alerts.alert_observation as ao

        def broken_stock():
            raise RuntimeError("stock source unavailable")

        original_observers = ao._OBSERVERS
        ao._OBSERVERS = (ao._observe_outstanding, broken_stock, ao._observe_quotation, ao._observe_sales, ao._observe_automation)
        try:
            alerts = ao.observe_current_alerts()
            categories = {a["category"] for a in alerts}
            self.assertNotIn("stock", categories)
            # Outstanding (a real, always-available source in this test
            # environment) must still be observed despite stock's failure.
            self.assertIn("outstanding", categories)
        finally:
            ao._OBSERVERS = original_observers

    def test_quotation_duplicate_grouping_never_touches_financial_fields(self):
        from agent_core.alerts.alert_observation import _observe_quotation

        for alert in _observe_quotation():
            self.assertNotIn("grand_total", alert)
            self.assertNotIn("discount", alert)
            self.assertEqual(alert["severity"], "MEDIUM")  # fixed, disclosed — never computed


# ======================================================================
# Alert Lifecycle Store
# ======================================================================

def _alert(alert_id: str, category: str = "outstanding", severity: str = "HIGH", explanation: str = "e") -> dict:
    return {"id": alert_id, "category": category, "type": "t", "source": "s", "severity": severity, "explanation": explanation}


class TestAlertLifecycleStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self):
        from agent_core.alerts.alert_lifecycle_store import AlertLifecycleStore

        return AlertLifecycleStore(store_dir=self._tmp.name)

    def test_first_observation_creates_a_new_active_record(self):
        store = self._store()
        summary = store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        self.assertEqual(summary.new_ids, ["outstanding:x:y"])
        self.assertEqual(summary.total_active, 1)
        record = store.list_all()[0]
        self.assertEqual(record.status, "ACTIVE")
        self.assertEqual(record.first_seen_at, "2026-09-06T07:00:00Z")
        self.assertEqual(record.last_seen_at, "2026-09-06T07:00:00Z")
        self.assertEqual(record.history[0]["event"], "first_seen")

    def test_repeated_observation_updates_last_seen_without_creating_a_duplicate(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        summary = store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T08:00:00Z")
        self.assertEqual(summary.new_ids, [])
        self.assertEqual(len(store.list_all()), 1)
        record = store.list_all()[0]
        self.assertEqual(record.first_seen_at, "2026-09-06T07:00:00Z")  # unchanged
        self.assertEqual(record.last_seen_at, "2026-09-06T08:00:00Z")  # updated

    def test_duplicate_prevention_across_many_repeated_calls(self):
        store = self._store()
        for i in range(10):
            store.record_observation([_alert("outstanding:x:y")], observed_at=f"2026-09-06T{7+i:02d}:00:00Z")
        self.assertEqual(len(store.list_all()), 1)

    def test_active_to_resolved_when_genuinely_absent(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        summary = store.record_observation([], observed_at="2026-09-06T08:00:00Z")
        self.assertEqual(summary.resolved_ids, ["outstanding:x:y"])
        record = store.list_all()[0]
        self.assertEqual(record.status, "RESOLVED")
        self.assertEqual(record.history[-1]["event"], "resolved")

    def test_resolved_to_reactivated_when_genuinely_seen_again(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        store.record_observation([], observed_at="2026-09-06T08:00:00Z")  # resolved
        summary = store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T09:00:00Z")
        self.assertEqual(summary.reactivated_ids, ["outstanding:x:y"])
        record = store.list_all()[0]
        self.assertEqual(record.status, "ACTIVE")  # normalizes back to ACTIVE
        self.assertEqual(record.history[-1]["event"], "reactivated")

    def test_severity_and_explanation_update_to_the_latest_real_observation(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y", severity="MEDIUM", explanation="2 clients")], observed_at="2026-09-06T07:00:00Z")
        store.record_observation([_alert("outstanding:x:y", severity="CRITICAL", explanation="5 clients")], observed_at="2026-09-06T08:00:00Z")
        record = store.list_all()[0]
        self.assertEqual(record.severity, "CRITICAL")
        self.assertEqual(record.explanation, "5 clients")

    def test_state_persists_across_instances_same_dir(self):
        from agent_core.alerts.alert_lifecycle_store import AlertLifecycleStore

        store1 = AlertLifecycleStore(store_dir=self._tmp.name)
        store1.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        store2 = AlertLifecycleStore(store_dir=self._tmp.name)
        self.assertEqual(len(store2.list_all()), 1)

    def test_activation_date_is_set_only_on_the_first_ever_observation(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        store.record_observation([_alert("stock:a:b", category="stock")], observed_at="2026-09-06T08:00:00Z")
        meta = store.get_meta()
        self.assertEqual(meta["activation_date"], "2026-09-06T07:00:00Z")
        self.assertEqual(meta["last_run_at"], "2026-09-06T08:00:00Z")
        self.assertEqual(meta["run_count"], 2)

    def test_no_activation_date_before_any_observation_ever_ran(self):
        store = self._store()
        meta = store.get_meta()
        self.assertIsNone(meta["activation_date"])
        self.assertIsNone(meta["last_run_at"])
        self.assertEqual(meta["run_count"], 0)

    def test_observation_gap_is_honestly_detected(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T20:00:00Z")  # 13h gap, 60min expected
        gaps = store.detect_gaps(expected_interval_minutes=60)
        self.assertEqual(len(gaps), 1)
        self.assertGreater(gaps[0]["missed_minutes"], 60)

    def test_no_gap_reported_for_normal_cadence(self):
        store = self._store()
        for i in range(5):
            store.record_observation([_alert("outstanding:x:y")], observed_at=f"2026-09-06T{7+i:02d}:00:00Z")
        self.assertEqual(store.detect_gaps(expected_interval_minutes=60), [])

    def test_lifecycle_store_never_contains_financial_fields(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        raw = store.list_all()[0].to_dict()
        for forbidden in ("amount", "total_outstanding", "grand_total", "client_name", "customer_name"):
            self.assertNotIn(forbidden, raw)

    def test_reset_clears_the_in_memory_view(self):
        store = self._store()
        store.record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        store.reset()
        self.assertEqual(store.list_all(), [])
        self.assertIsNone(store.get_meta()["activation_date"])


# ======================================================================
# Alert Lifecycle Service — role filtering + acknowledgement join
# ======================================================================

class TestAlertLifecycleService(unittest.TestCase):
    def setUp(self):
        self._lifecycle_tmp = tempfile.TemporaryDirectory()
        self._ack_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._lifecycle_tmp.cleanup)
        self.addCleanup(self._ack_tmp.cleanup)

        import agent_core.alerts.alert_lifecycle_store as lifecycle_module
        import agent_core.alerts.alert_acknowledgement_store as ack_module

        self._orig_lifecycle_store = lifecycle_module._STORE
        self._orig_ack_store = ack_module._STORE
        lifecycle_module._STORE = lifecycle_module.AlertLifecycleStore(store_dir=self._lifecycle_tmp.name)
        ack_module._STORE = ack_module.AlertAcknowledgementStore(store_dir=self._ack_tmp.name)
        self.addCleanup(self._restore, lifecycle_module, ack_module)

    def _restore(self, lifecycle_module, ack_module):
        lifecycle_module._STORE = self._orig_lifecycle_store
        ack_module._STORE = self._orig_ack_store

    def test_unrecognized_role_is_rejected(self):
        from agent_core.alerts.alert_lifecycle_service import UnknownRoleError, list_lifecycle_for_role

        with self.assertRaises(UnknownRoleError):
            list_lifecycle_for_role("ceo")

    def test_desk3_only_sees_outstanding_category_lifecycle_records(self):
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation(
            [_alert("outstanding:x:y", category="outstanding"), _alert("stock:a:b", category="stock")],
            observed_at="2026-09-06T07:00:00Z",
        )
        result = list_lifecycle_for_role("desk3")
        categories = {r["category"] for r in result["records"]}
        self.assertEqual(categories, {"outstanding"})

    def test_desk1_never_receives_sales_category_lifecycle_records(self):
        """Sales alerts remain md-only (Part H) — SALES_ROLES != sales
        alert permissions, explicitly preserved from the Phase 8 audit."""
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation([_alert("sales:x:y", category="sales")], observed_at="2026-09-06T07:00:00Z")
        result = list_lifecycle_for_role("desk1")
        self.assertEqual(result["records"], [])

    def test_md_sees_every_approved_category(self):
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation(
            [
                _alert("outstanding:a:b", category="outstanding"),
                _alert("stock:a:b", category="stock"),
                _alert("quotation:a:b", category="quotation"),
                _alert("sales:a:b", category="sales"),
                _alert("automation:a:b", category="automation"),
            ],
            observed_at="2026-09-06T07:00:00Z",
        )
        result = list_lifecycle_for_role("md")
        categories = {r["category"] for r in result["records"]}
        self.assertEqual(categories, {"outstanding", "stock", "quotation", "sales", "automation"})

    def test_acknowledgement_status_is_joined_correctly(self):
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_acknowledgement_store import get_acknowledgement_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation([_alert("outstanding:x:y", explanation="2 clients critical")], observed_at="2026-09-06T07:00:00Z")
        get_acknowledgement_store().acknowledge("outstanding:x:y", "2 clients critical", "priyanshu", "md")

        result = list_lifecycle_for_role("md")
        record = next(r for r in result["records"] if r["alert_id"] == "outstanding:x:y")
        self.assertEqual(record["acknowledgement_status"], "ACKNOWLEDGED")
        self.assertEqual(record["acknowledgement"]["acknowledged_by"], "priyanshu")

    def test_unacknowledged_alert_reports_active_acknowledgement_status(self):
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        result = list_lifecycle_for_role("md")
        record = result["records"][0]
        self.assertEqual(record["acknowledgement_status"], "ACTIVE")
        self.assertIsNone(record["acknowledgement"])

    def test_response_includes_real_meta_and_gap_info(self):
        from agent_core.alerts.alert_lifecycle_store import get_lifecycle_store
        from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role

        get_lifecycle_store().record_observation([_alert("outstanding:x:y")], observed_at="2026-09-06T07:00:00Z")
        result = list_lifecycle_for_role("md")
        self.assertEqual(result["meta"]["activation_date"], "2026-09-06T07:00:00Z")
        self.assertEqual(result["observation_gaps"], [])

    def test_run_observation_is_a_real_end_to_end_call(self):
        """run_observation() (the function the scheduler triggers) really
        calls the live observers and persists whatever comes back — not a
        mock. This environment has real data, so at least the machinery
        must complete without raising."""
        from agent_core.alerts.alert_lifecycle_service import run_observation

        result = run_observation()
        for key in ("observed_at", "new", "reactivated", "resolved", "total_active", "total_observed"):
            self.assertIn(key, result)
