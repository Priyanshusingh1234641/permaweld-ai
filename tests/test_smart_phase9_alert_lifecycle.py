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
from unittest import mock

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

        # Updated 2026-12-06. This used to call the REAL outstanding
        # observer and assert it produced an alert, on the stated
        # assumption that outstanding is "a real, always-available source
        # in this test environment". That was never guaranteed: whether
        # it yields an alert depends on ambient business data AND on
        # whether some earlier import happened to call load_dotenv() and
        # put TALLY_COMPANIES into os.environ, so the test passed alone
        # and failed in a full run depending on file order. Caught while
        # adding tests/test_no_excel_data_sources.py, which changed that
        # order.
        #
        # The property under test is the SCHEDULER's failure handling —
        # one observer raising must not suppress the others — so a
        # healthy observer is stubbed in. That tests the thing the
        # docstring describes, and tests it deterministically.
        def healthy_outstanding():
            return [{
                "id": "outstanding:stub:test", "category": "outstanding",
                "type": "stub", "source": "test", "severity": "HIGH",
                "explanation": "a healthy observer alongside the broken one",
            }]

        original_observers = ao._OBSERVERS
        ao._OBSERVERS = (healthy_outstanding, broken_stock, ao._observe_quotation, ao._observe_sales, ao._observe_automation)
        try:
            alerts = ao.observe_current_alerts()
            categories = {a["category"] for a in alerts}
            self.assertNotIn("stock", categories)
            # The healthy observer still ran despite stock's failure.
            self.assertIn("outstanding", categories)
        finally:
            ao._OBSERVERS = original_observers

    def test_quotation_duplicate_grouping_never_touches_financial_fields(self):
        from agent_core.alerts.alert_observation import _observe_quotation

        for alert in _observe_quotation():
            self.assertNotIn("grand_total", alert)
            self.assertNotIn("discount", alert)
            self.assertEqual(alert["severity"], "MEDIUM")  # fixed, disclosed — never computed


class TestObserveSmartStock(unittest.TestCase):
    """MASTER TASK v3, Item 8b (2026-11-10) — wires Part 4's Smart Stock
    Calculator into this pipeline for the first time. Mocked at
    build_smart_stock_plan_from_store() — never the real store."""

    def _plan(self, items):
        return {"status": "OK", "data_as_of": "2026-10-05", "service_item_count_excluded": 0, "items": items}

    def test_ok_items_are_never_surfaced_as_alerts(self):
        from agent_core.alerts.alert_observation import _observe_smart_stock

        plan = self._plan([{"product_name": "Omega 85", "status": "OK", "days_of_cover": 30.0, "confidence": "HIGH"}])
        with mock.patch("agent_core.stock_intelligence.smart_stock_calculator.build_smart_stock_plan_from_store", return_value=plan):
            self.assertEqual(_observe_smart_stock(), [])

    def test_out_of_stock_is_critical_severity(self):
        from agent_core.alerts.alert_observation import _observe_smart_stock

        plan = self._plan([{"product_name": "Omega 35", "status": "OUT_OF_STOCK", "days_of_cover": 0.0, "confidence": "HIGH"}])
        with mock.patch("agent_core.stock_intelligence.smart_stock_calculator.build_smart_stock_plan_from_store", return_value=plan):
            alerts = _observe_smart_stock()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["severity"], "CRITICAL")
        self.assertEqual(alerts[0]["category"], "smart_stock")
        self.assertEqual(alerts[0]["source"], "Omega 35")

    def test_critical_and_watch_statuses_map_to_high_and_medium(self):
        from agent_core.alerts.alert_observation import _observe_smart_stock

        plan = self._plan([
            {"product_name": "Omega 65", "status": "CRITICAL", "days_of_cover": 2.0, "confidence": "MEDIUM"},
            {"product_name": "Omega 95", "status": "WATCH", "days_of_cover": 6.0, "confidence": "LOW"},
        ])
        with mock.patch("agent_core.stock_intelligence.smart_stock_calculator.build_smart_stock_plan_from_store", return_value=plan):
            alerts = _observe_smart_stock()
        by_source = {a["source"]: a["severity"] for a in alerts}
        self.assertEqual(by_source["Omega 65"], "HIGH")
        self.assertEqual(by_source["Omega 95"], "MEDIUM")

    def test_data_not_available_plan_is_an_empty_list_never_an_error(self):
        from agent_core.alerts.alert_observation import _observe_smart_stock

        plan = {"status": "DATA_NOT_AVAILABLE", "reason": "no Tally data-as-of date available", "items": []}
        with mock.patch("agent_core.stock_intelligence.smart_stock_calculator.build_smart_stock_plan_from_store", return_value=plan):
            self.assertEqual(_observe_smart_stock(), [])

    def test_ids_are_deterministic_and_distinct_from_the_legacy_stock_category(self):
        from agent_core.alerts.alert_observation import _observe_smart_stock

        plan = self._plan([{"product_name": "Omega 35", "status": "OUT_OF_STOCK", "days_of_cover": 0.0, "confidence": "HIGH"}])
        with mock.patch("agent_core.stock_intelligence.smart_stock_calculator.build_smart_stock_plan_from_store", return_value=plan):
            alerts = _observe_smart_stock()
        self.assertTrue(alerts[0]["id"].startswith("smart_stock:"))

    def test_registered_in_the_real_observer_tuple_and_approved_categories(self):
        from agent_core.alerts.alert_observation import APPROVED_LIFECYCLE_CATEGORIES, _OBSERVERS, _observe_smart_stock

        self.assertIn(_observe_smart_stock, _OBSERVERS)
        self.assertIn("smart_stock", APPROVED_LIFECYCLE_CATEGORIES)


class TestObserveStockManagerEmailIngest(unittest.TestCase):
    """MASTER TASK v4, Phase 0 — "if still missing after the 12:30 IST
    retry, alert desk4 + md." Reuses the pre-existing "stock"
    category/role gate (md, desk4) — never a new category. The real
    time/absence CONDITION lives in, and is tested by, agent_core.
    stock_manager_reports.email_ingest's own test suite
    (check_todays_report_missing_alert()) — this observer only wraps
    that shared function's result into the lifecycle pipeline's own
    id/category shape, mocked here at the shared-function boundary."""

    def test_no_condition_is_an_empty_list(self):
        from agent_core.alerts.alert_observation import _observe_stock_manager_email_ingest

        with mock.patch("agent_core.stock_manager_reports.email_ingest.check_todays_report_missing_alert", return_value=None):
            self.assertEqual(_observe_stock_manager_email_ingest(), [])

    def test_condition_present_wraps_into_the_stock_category_shape(self):
        from agent_core.alerts.alert_observation import _observe_stock_manager_email_ingest

        shared_alert = {
            "date_iso": "2026-11-10",
            "type": "report_not_received",
            "source": "stock_manager_email_ingest",
            "severity": "HIGH",
            "explanation": "Today's stock report (2026-11-10) has not been received after the 12:30 IST retry.",
        }
        with mock.patch("agent_core.stock_manager_reports.email_ingest.check_todays_report_missing_alert", return_value=shared_alert):
            alerts = _observe_stock_manager_email_ingest()
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["category"], "stock")
        self.assertEqual(alerts[0]["severity"], "HIGH")
        self.assertEqual(alerts[0]["type"], "report_not_received")
        self.assertEqual(alerts[0]["id"], "stock:report_not_received:2026-11-10")
        self.assertIn("2026-11-10", alerts[0]["explanation"])

    def test_uses_the_existing_stock_category_never_a_new_one(self):
        """The "stock" category already gates to {md, desk4} in
        alert_categories.py — exactly the audience Phase 0 asks for,
        with zero new role-gating code."""
        from agent_core.alerts.alert_categories import ALERT_CATEGORY_ROLES
        from agent_core.alerts.alert_observation import _observe_stock_manager_email_ingest

        shared_alert = {"date_iso": "2026-11-10", "type": "report_not_received", "source": "x", "severity": "HIGH", "explanation": "e"}
        with mock.patch("agent_core.stock_manager_reports.email_ingest.check_todays_report_missing_alert", return_value=shared_alert):
            alerts = _observe_stock_manager_email_ingest()
        self.assertEqual(ALERT_CATEGORY_ROLES[alerts[0]["category"]], frozenset({"md", "desk4"}))

    def test_registered_in_the_real_observer_tuple(self):
        from agent_core.alerts.alert_observation import _OBSERVERS, _observe_stock_manager_email_ingest

        self.assertIn(_observe_stock_manager_email_ingest, _OBSERVERS)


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
        must complete without raising.

        send_email_fn is explicitly mocked here — Phase 61 added a real
        email side effect to run_observation() for any genuinely CRITICAL
        new/reactivated alert, and this environment's real data may well
        contain one (critical outstanding dues are real and current).
        Without this, a pure "does the machinery complete" test would
        risk sending a real email on every test run."""
        from agent_core.alerts.alert_lifecycle_service import run_observation

        mock_send = mock.Mock(return_value=True)
        result = run_observation(send_email_fn=mock_send)
        for key in ("observed_at", "new", "reactivated", "resolved", "total_active", "total_observed", "critical_notification_sent"):
            self.assertIn(key, result)


class TestCriticalAlertNotification(unittest.TestCase):
    """Phase 61 — notifies on a genuinely new/reactivated CRITICAL alert,
    reusing the exact AlertAgent.send_email() mechanism health_monitor.py
    already uses. Every test here injects send_email_fn as a mock — none
    ever opens a real SMTP connection."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self):
        from agent_core.alerts.alert_lifecycle_store import AlertLifecycleStore

        return AlertLifecycleStore(store_dir=self._tmp.name)

    def test_no_email_when_nothing_is_new_or_reactivated(self):
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        store = self._store()
        summary = store.record_observation([_alert("outstanding:x:y", severity="CRITICAL")])
        # Second, identical observation — same alert, already active, so
        # new_ids/reactivated_ids are both empty even though it IS critical.
        summary2 = store.record_observation([_alert("outstanding:x:y", severity="CRITICAL")])
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary2, store, send_email_fn=mock_send)
        self.assertFalse(sent)
        mock_send.assert_not_called()

    def test_no_email_when_the_new_alert_is_not_critical(self):
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        store = self._store()
        summary = store.record_observation([_alert("stock:x:y", severity="HIGH")])
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary, store, send_email_fn=mock_send)
        self.assertFalse(sent)
        mock_send.assert_not_called()

    def test_email_sent_when_a_new_alert_is_critical(self):
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        store = self._store()
        summary = store.record_observation([_alert("outstanding:x:y", severity="CRITICAL", explanation="ClientX overdue")])
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary, store, send_email_fn=mock_send)
        self.assertTrue(sent)
        mock_send.assert_called_once()
        subject, body = mock_send.call_args[0]
        self.assertIn("Critical Alert", subject)
        self.assertIn("ClientX overdue", body)

    def test_no_email_when_the_kill_switch_is_active(self):
        """PHASE11_SMART_FEATURE_ROADMAP.md's own original design for this
        exact feature says "Kill-Switch-gated send" — verified here with
        an isolated kill switch instance (never the real, shared one)."""
        import agent_core.operations.kill_switch as ks_module
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        ks_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(ks_tmp.cleanup)
        orig_switch = ks_module._KILL_SWITCH
        ks_module._KILL_SWITCH = ks_module.AutomationKillSwitch(state_dir=ks_tmp.name)
        self.addCleanup(setattr, ks_module, "_KILL_SWITCH", orig_switch)
        ks_module.get_kill_switch().activate("test_md", "md", reason="Phase 61 test")

        store = self._store()
        summary = store.record_observation([_alert("outstanding:x:y", severity="CRITICAL", explanation="ClientX overdue")])
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary, store, send_email_fn=mock_send)
        self.assertFalse(sent)
        mock_send.assert_not_called()

    def test_email_sent_when_a_resolved_then_reactivated_alert_is_critical(self):
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        store = self._store()
        store.record_observation([_alert("stock:x:y", severity="CRITICAL")])
        store.record_observation([])  # genuinely absent -> resolved
        summary = store.record_observation([_alert("stock:x:y", severity="CRITICAL")])  # seen again -> reactivated
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary, store, send_email_fn=mock_send)
        self.assertTrue(sent)
        mock_send.assert_called_once()

    def test_multiple_new_criticals_produce_exactly_one_combined_email(self):
        from agent_core.alerts.alert_lifecycle_service import _notify_new_critical_alerts

        store = self._store()
        summary = store.record_observation([
            _alert("outstanding:a:b", severity="CRITICAL", explanation="Client A overdue"),
            _alert("stock:c:d", severity="CRITICAL", explanation="Item C out of stock"),
            _alert("quotation:e:f", severity="MEDIUM", explanation="possible duplicate"),
        ])
        mock_send = mock.Mock(return_value=True)

        sent = _notify_new_critical_alerts(summary, store, send_email_fn=mock_send)
        self.assertTrue(sent)
        mock_send.assert_called_once()
        subject, body = mock_send.call_args[0]
        self.assertIn("2 new", subject)
        self.assertIn("Client A overdue", body)
        self.assertIn("Item C out of stock", body)
        self.assertNotIn("possible duplicate", body)

    def test_run_observation_wires_the_notification_through(self):
        """End-to-end through run_observation() itself (the real function
        the scheduler calls), with the store isolated and send_email_fn
        mocked — proves the wiring, not just the helper in isolation."""
        import agent_core.alerts.alert_lifecycle_store as lifecycle_module
        from agent_core.alerts.alert_lifecycle_service import run_observation
        import agent_core.alerts.alert_observation as ao

        orig_store = lifecycle_module._STORE
        orig_observers = ao._OBSERVERS
        lifecycle_module._STORE = lifecycle_module.AlertLifecycleStore(store_dir=self._tmp.name)
        ao._OBSERVERS = (lambda: [_alert("outstanding:z:z", severity="CRITICAL", explanation="forced critical for this test")],)
        try:
            mock_send = mock.Mock(return_value=True)
            result = run_observation(send_email_fn=mock_send)
            self.assertTrue(result["critical_notification_sent"])
            mock_send.assert_called_once()
        finally:
            lifecycle_module._STORE = orig_store
            ao._OBSERVERS = orig_observers
