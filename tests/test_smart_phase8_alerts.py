"""Smart Features Phase 8 tests: Alert Acknowledgement Store (persistence,
ACTIVE/ACKNOWLEDGED transitions, explanation-mismatch reactivation, audit
history), alert category -> role mapping, the legacy /alerts endpoint's new
role-based filtering, and the Alert Acknowledgement service's per-category
permission checks. All real logic lives in agent_core (framework-agnostic);
fastapi_service/routers/{alerts,alert_acknowledgements}.py are thin HTTP
wrappers around it, matching this codebase's existing test convention of
testing agent_core directly rather than importing fastapi_service.routers
(which requires fastapi_service/ on sys.path for its own `from core import
config` sibling import).

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_smart_phase8_alerts -v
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
# Alert Acknowledgement Store
# ======================================================================

class TestAlertAcknowledgementStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self):
        from agent_core.alerts.alert_acknowledgement_store import AlertAcknowledgementStore

        return AlertAcknowledgementStore(store_dir=self._tmp.name)

    def test_defaults_to_active(self):
        store = self._store()
        self.assertEqual(store.get_status("outstanding:x:y", "some explanation"), "ACTIVE")

    def test_acknowledge_marks_active_alert_as_acknowledged(self):
        store = self._store()
        store.acknowledge("outstanding:x:y", "2 clients at critical risk.", "priyanshu", "md")
        self.assertEqual(store.get_status("outstanding:x:y", "2 clients at critical risk."), "ACKNOWLEDGED")

    def test_changed_explanation_reactivates_the_alert(self):
        """Part 3's explicit requirement: acknowledgement must never hide a
        NEW critical alert. If the same alert_id's real explanation changes
        (a materially different occurrence), it must report ACTIVE again."""
        store = self._store()
        store.acknowledge("outstanding:x:y", "2 clients at critical risk.", "priyanshu", "md")
        self.assertEqual(store.get_status("outstanding:x:y", "3 clients at critical risk."), "ACTIVE")

    def test_audit_history_captures_alert_id_user_role_timestamp(self):
        store = self._store()
        record = store.acknowledge("outstanding:x:y", "explanation A", "priyanshu", "md")
        self.assertEqual(record.alert_id, "outstanding:x:y")
        self.assertEqual(record.acknowledged_by, "priyanshu")
        self.assertEqual(record.role, "md")
        self.assertTrue(record.acknowledged_at)
        entry = record.history[-1]
        for key in ("event", "username", "role", "timestamp", "explanation"):
            self.assertIn(key, entry)
        self.assertEqual(entry["username"], "priyanshu")
        self.assertEqual(entry["role"], "md")

    def test_re_acknowledging_the_same_explanation_appends_to_history_not_overwrites(self):
        store = self._store()
        store.acknowledge("outstanding:x:y", "explanation A", "priyanshu", "md")
        record = store.acknowledge("outstanding:x:y", "explanation A", "someone_else", "desk3")
        self.assertEqual(len(record.history), 2)
        self.assertEqual(record.acknowledged_by, "someone_else")  # most recent acknowledger

    def test_state_persists_across_instances_same_dir(self):
        from agent_core.alerts.alert_acknowledgement_store import AlertAcknowledgementStore

        store1 = AlertAcknowledgementStore(store_dir=self._tmp.name)
        store1.acknowledge("stock:x:y", "explanation A", "priyanshu", "md")
        store2 = AlertAcknowledgementStore(store_dir=self._tmp.name)  # fresh instance, same store_dir
        self.assertEqual(store2.get_status("stock:x:y", "explanation A"), "ACKNOWLEDGED")

    def test_acknowledgement_never_touches_business_data_files(self):
        """Acknowledging writes ONLY to its own JSON file — never to
        outstanding/stock/quotation source data."""
        store = self._store()
        store.acknowledge("outstanding:x:y", "explanation A", "priyanshu", "md")
        written_files = list(Path(self._tmp.name).iterdir())
        self.assertEqual(len(written_files), 1)
        self.assertEqual(written_files[0].name, "alert_acknowledgements.json")

    def test_list_all_returns_every_record(self):
        store = self._store()
        store.acknowledge("outstanding:x:y", "e1", "a", "md")
        store.acknowledge("stock:x:y", "e2", "b", "md")
        self.assertEqual(len(store.list_all()), 2)

    def test_unrelated_alert_id_is_unaffected_by_an_acknowledgement(self):
        store = self._store()
        store.acknowledge("outstanding:x:y", "explanation A", "priyanshu", "md")
        self.assertEqual(store.get_status("outstanding:other:z", "explanation A"), "ACTIVE")


# ======================================================================
# Alert category -> role mapping (Smart Alert Center taxonomy)
# ======================================================================

class TestAlertCategories(unittest.TestCase):
    def test_outstanding_matches_accounts_roles(self):
        from agent_core.alerts.alert_categories import role_can_see_category

        self.assertTrue(role_can_see_category("md", "outstanding"))
        self.assertTrue(role_can_see_category("desk3", "outstanding"))
        for role in ("desk1", "desk2", "desk4"):
            self.assertFalse(role_can_see_category(role, "outstanding"))

    def test_stock_matches_stock_roles(self):
        from agent_core.alerts.alert_categories import role_can_see_category

        self.assertTrue(role_can_see_category("md", "stock"))
        self.assertTrue(role_can_see_category("desk4", "stock"))
        for role in ("desk1", "desk2", "desk3"):
            self.assertFalse(role_can_see_category(role, "stock"))

    def test_quotation_matches_quotation_roles(self):
        from agent_core.alerts.alert_categories import role_can_see_category

        for role in ("md", "desk1", "desk2"):
            self.assertTrue(role_can_see_category(role, "quotation"))
        for role in ("desk3", "desk4"):
            self.assertFalse(role_can_see_category(role, "quotation"))

    def test_automation_data_quality_and_sales_are_md_only(self):
        from agent_core.alerts.alert_categories import role_can_see_category

        for category in ("automation", "data_quality", "sales"):
            self.assertTrue(role_can_see_category("md", category))
            for role in ("desk1", "desk2", "desk3", "desk4"):
                self.assertFalse(role_can_see_category(role, category))

    def test_unknown_category_is_never_visible_to_anyone(self):
        from agent_core.alerts.alert_categories import role_can_see_category

        self.assertFalse(role_can_see_category("md", "made_up_category"))


# ======================================================================
# Legacy /alerts endpoint — Phase 8 Part 1 role-based filtering
# ======================================================================

class TestLegacyAlertsRoleFiltering(unittest.TestCase):
    def _sample_data(self):
        return {
            "groups": {
                "outstanding": [{"priority": "CRITICAL", "message": "x"}],
                "billing": [{"priority": "MEDIUM", "message": "y"}],
                "stock": [{"priority": "CRITICAL", "message": "z"}],
                "tender": [{"priority": "HIGH", "message": "w"}],
            },
            "critical_count": 2,
            "high_count": 1,
            "total_count": 4,
        }

    def test_md_sees_every_group(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "md")
        for group in ("outstanding", "billing", "stock", "tender"):
            self.assertEqual(len(filtered["groups"][group]), 1)
        self.assertEqual(filtered["total_count"], 4)

    def test_desk1_sees_only_billing_never_outstanding_stock_or_tender(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "desk1")
        self.assertEqual(filtered["groups"]["billing"], [{"priority": "MEDIUM", "message": "y"}])
        self.assertEqual(filtered["groups"]["outstanding"], [])
        self.assertEqual(filtered["groups"]["stock"], [])
        self.assertEqual(filtered["groups"]["tender"], [])

    def test_desk3_sees_only_outstanding(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "desk3")
        self.assertEqual(len(filtered["groups"]["outstanding"]), 1)
        self.assertEqual(filtered["groups"]["billing"], [])
        self.assertEqual(filtered["groups"]["stock"], [])
        self.assertEqual(filtered["groups"]["tender"], [])

    def test_desk4_sees_only_stock(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "desk4")
        self.assertEqual(len(filtered["groups"]["stock"]), 1)
        self.assertEqual(filtered["groups"]["outstanding"], [])

    def test_desk2_sees_only_tender(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "desk2")
        self.assertEqual(len(filtered["groups"]["tender"]), 1)
        self.assertEqual(filtered["groups"]["outstanding"], [])

    def test_counts_always_match_the_actually_visible_groups_never_the_unfiltered_total(self):
        from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

        filtered = filter_legacy_alerts_for_role(self._sample_data(), "desk1")
        visible = [a for items in filtered["groups"].values() for a in items]
        self.assertEqual(filtered["total_count"], len(visible))
        self.assertEqual(filtered["critical_count"], len([a for a in visible if a["priority"] == "CRITICAL"]))
        self.assertNotEqual(filtered["total_count"], 4)  # never the unfiltered total for a desk role

    def test_an_unrecognized_role_is_outside_known_roles(self):
        from agent_core.alerts.legacy_alert_access import KNOWN_ROLES

        # This is the exact guard fastapi_service/routers/alerts.py::alerts()
        # applies before calling filter_legacy_alerts_for_role() at all.
        self.assertNotIn("not_a_real_role", KNOWN_ROLES)
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            self.assertIn(role, KNOWN_ROLES)


# ======================================================================
# Alert Acknowledgement service — role/category permission checks
# ======================================================================

class TestAcknowledgementService(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        import agent_core.alerts.alert_acknowledgement_store as store_module

        self._original_store = store_module._STORE
        store_module._STORE = store_module.AlertAcknowledgementStore(store_dir=self._tmp.name)
        self.addCleanup(self._restore_store, store_module)

    def _restore_store(self, store_module):
        store_module._STORE = self._original_store

    def test_md_can_acknowledge_an_outstanding_alert(self):
        from agent_core.alerts.acknowledgement_service import acknowledge_alert

        record = acknowledge_alert("outstanding:x:y", "outstanding", "e", "md", "priyanshu")
        self.assertEqual(record.acknowledged_by, "priyanshu")

    def test_desk3_can_acknowledge_outstanding_but_not_stock(self):
        from agent_core.alerts.acknowledgement_service import UnauthorizedAcknowledgementError, acknowledge_alert

        record = acknowledge_alert("outstanding:x:y", "outstanding", "e", "desk3", "acct_user")
        self.assertEqual(record.role, "desk3")

        with self.assertRaises(UnauthorizedAcknowledgementError):
            acknowledge_alert("stock:x:y", "stock", "e", "desk3", "acct_user")

    def test_desk1_cannot_acknowledge_an_automation_alert(self):
        from agent_core.alerts.acknowledgement_service import UnauthorizedAcknowledgementError, acknowledge_alert

        with self.assertRaises(UnauthorizedAcknowledgementError):
            acknowledge_alert("automation:x:y", "automation", "e", "desk1", "sales_user")

    def test_unrecognized_role_is_rejected(self):
        from agent_core.alerts.acknowledgement_service import UnknownRoleError, acknowledge_alert

        with self.assertRaises(UnknownRoleError):
            acknowledge_alert("outstanding:x:y", "outstanding", "e", "ceo", "x")

    def test_list_only_returns_categories_the_requesting_role_can_see(self):
        from agent_core.alerts.acknowledgement_service import acknowledge_alert, list_acknowledgements_for_role

        acknowledge_alert("outstanding:x:y", "outstanding", "e", "md", "m")
        acknowledge_alert("stock:x:y", "stock", "e", "md", "m")

        desk3_view = list_acknowledgements_for_role("desk3")
        ids = [r.alert_id for r in desk3_view]
        self.assertIn("outstanding:x:y", ids)
        self.assertNotIn("stock:x:y", ids)  # desk3 is not authorized for stock

        md_view = list_acknowledgements_for_role("md")
        self.assertEqual(len(md_view), 2)

    def test_list_rejects_an_unrecognized_role(self):
        from agent_core.alerts.acknowledgement_service import UnknownRoleError, list_acknowledgements_for_role

        with self.assertRaises(UnknownRoleError):
            list_acknowledgements_for_role("ceo")

    def test_acknowledging_never_creates_an_approval_candidate_or_touches_the_approval_engine(self):
        """Part 10: acknowledgement is NOT business execution and must
        never be routed through the Approval Engine."""
        from agent_core.approval.approval_engine import get_approval_engine
        from agent_core.alerts.acknowledgement_service import acknowledge_alert

        engine = get_approval_engine()
        before = len(engine.list())
        acknowledge_alert("outstanding:x:y", "outstanding", "e", "md", "m")
        after = len(engine.list())
        self.assertEqual(before, after)
