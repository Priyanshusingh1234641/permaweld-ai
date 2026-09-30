"""Phase 40 — Stable Business Insight Identity — focused tests.

Covers: the low-level canonicalization/hash utility
(agent_core.business_intelligence.identity), its wiring into
agent_core.business_intelligence.service._make_insight and every call
site, its natural propagation into agent_core.action_center.service's
already-deterministic action_id, and the Phase-39-record legacy-migration
strategy in agent_core.action_center.action_store (Requirement H). Every
test uses isolated temp stores/mocks — never the real data/agent_reports/
or data/customer_identity/ files.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.action_center import service as ac
from agent_core.action_center.action_store import ActionRecordStore
from agent_core.business_intelligence import service as bi
from agent_core.business_intelligence.identity import canonical_issue_key, stable_insight_id
from agent_core.customer_identity.matcher import CONFLICT as CONFLICT_STATUS, EXACT, REVIEW_REQUIRED
from agent_core.customer_identity.models import CanonicalCustomerRecord, ReviewCandidate
from agent_core.customer_identity.store import CustomerIdentityStore


# ---------------------------------------------------------------------------
# Shared BI fixtures (same shape as test_phase37_business_intelligence.py)
# ---------------------------------------------------------------------------
def _outstanding_fixture(alerts=None, top_priority=None, status="success"):
    return {
        "status": status,
        "alerts": alerts or [],
        "outstanding_agent_result": {"data": {"collection_priority": {"top_priority": top_priority or []}}},
    }


def _stock_fixture(alerts=None, status="success"):
    return {"status": status, "alerts": alerts or []}


def _sales_fixture(findings=None, status="success"):
    return {"status": status, "findings": findings or []}


def _tally_not_connected():
    return {"status": "NOT_AVAILABLE"}


def _quality_all_available():
    return {"categories": {}, "counts_by_status": {"AVAILABLE": 0, "LIMITED": 0, "NOT_AVAILABLE": 0}}


class _BIMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._identity_store = CustomerIdentityStore(store_dir=Path(self._tmp.name) / "identity")
        patch_identity = patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=self._identity_store)
        patch_identity.start()
        self.addCleanup(patch_identity.stop)

        self._patchers = [
            patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_stock_fixture()),
            patch("agent_core.business_intelligence.service._sales_dispatch", return_value=_sales_fixture()),
            patch("agent_core.tally_history.data_quality.assess_tally_data_quality", return_value=_quality_all_available()),
            patch("agent_core.tally_intelligence.analytics.business_summary", return_value=_tally_not_connected()),
        ]
        for p in self._patchers:
            p.start()
            self.addCleanup(p.stop)

    def _verified_customer(self, name, normalized, canonical_id):
        record = CanonicalCustomerRecord(canonical_customer_id=canonical_id, display_name=name, normalized_customer_name=normalized, match_method=EXACT)
        self._identity_store.save_canonical(record)
        return record

    def _run_bi(self, top_priority=None, alerts=None):
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(top_priority=top_priority, alerts=alerts),
        ):
            return bi.management_business_intelligence(role="md")


# ===========================================================================
# 1/2/3/8/9/10. Deterministic stable identity — the low-level utility
# ===========================================================================
class TestCanonicalizationUtility(unittest.TestCase):
    def test_same_input_same_identity(self):
        key1 = canonical_issue_key("OUTSTANDING_CASH_ATTENTION", "high_overdue_amount")
        key2 = canonical_issue_key("OUTSTANDING_CASH_ATTENTION", "high_overdue_amount")
        self.assertEqual(key1, key2)
        self.assertEqual(stable_insight_id(key1), stable_insight_id(key2))

    def test_different_issue_type_different_identity(self):
        a = stable_insight_id(canonical_issue_key("STOCK_ATTENTION", "low_stock"))
        b = stable_insight_id(canonical_issue_key("STOCK_ATTENTION", "critical_stock"))
        self.assertNotEqual(a, b)

    def test_different_category_different_identity(self):
        a = stable_insight_id(canonical_issue_key("STOCK_ATTENTION", "x"))
        b = stable_insight_id(canonical_issue_key("OUTSTANDING_CASH_ATTENTION", "x"))
        self.assertNotEqual(a, b)

    def test_different_customer_different_identity(self):
        a = stable_insight_id(canonical_issue_key("CUSTOMER_ATTENTION", "OUTSTANDING_EXPOSURE", customer_ref="cust-1"))
        b = stable_insight_id(canonical_issue_key("CUSTOMER_ATTENTION", "OUTSTANDING_EXPOSURE", customer_ref="cust-2"))
        self.assertNotEqual(a, b)

    def test_no_random_component_across_processes(self):
        # A fresh hash computed twice in this same process (simulating two
        # separate calls/processes) is byte-identical — no uuid4, no salt.
        key = canonical_issue_key("CUSTOMER_ATTENTION", "OUTSTANDING_EXPOSURE", customer_ref="cust-1")
        ids = {stable_insight_id(key) for _ in range(5)}
        self.assertEqual(len(ids), 1)

    def test_id_is_never_a_positional_style_string(self):
        key = canonical_issue_key("OUTSTANDING_CASH_ATTENTION", "high_overdue_amount")
        result = stable_insight_id(key)
        self.assertNotIn(":", result)  # old scheme was "category:seq"
        self.assertTrue(result.startswith("iss_"))


# ===========================================================================
# _make_insight wiring — no positional/rank/timestamp dependency
# ===========================================================================
class TestMakeInsightStability(unittest.TestCase):
    def _insight(self, issue_type, customer_ref=None, generated_at=None, summary="s"):
        return bi._make_insight(
            "STOCK_ATTENTION", "title", summary, severity="LOW", source_modules=[], evidence={},
            reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type=issue_type, customer_ref=customer_ref,
            generated_at=generated_at,
        )

    def test_no_rank_or_position_dependency(self):
        # _make_insight has no concept of "how many were made before this
        # one" any more — calling it 1st vs 5th for the same issue_type
        # yields the identical id.
        first_call = self._insight("high_overdue_amount")
        for _ in range(4):
            bi._make_insight("STOCK_ATTENTION", "t", "s", severity="LOW", source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="unrelated_filler")
        fifth_call = self._insight("high_overdue_amount")
        self.assertEqual(first_call["insight_id"], fifth_call["insight_id"])

    def test_no_timestamp_dependency(self):
        a = self._insight("high_overdue_amount", generated_at="2026-01-01T00:00:00Z")
        b = self._insight("high_overdue_amount", generated_at="2027-12-31T23:59:59Z")
        self.assertEqual(a["insight_id"], b["insight_id"])

    def test_summary_wording_change_does_not_change_identity(self):
        a = self._insight("high_overdue_amount", summary="Rs 5,00,000 overdue.")
        b = self._insight("high_overdue_amount", summary="A rephrased explanation of the same issue.")
        self.assertEqual(a["insight_id"], b["insight_id"])

    def test_changed_issue_type_changes_identity(self):
        a = self._insight("high_overdue_amount")
        b = self._insight("aging_reconciliation_issue")
        self.assertNotEqual(a["insight_id"], b["insight_id"])

    def test_issue_key_present_for_debugging_never_used_as_the_id_itself(self):
        item = self._insight("high_overdue_amount")
        self.assertIn("issue_key", item)
        self.assertNotEqual(item["issue_key"], item["insight_id"])


# ===========================================================================
# 4/5/6/7. Customer-scoped identity + identity safety
# ===========================================================================
class TestCustomerScopedIdentity(_BIMixin, unittest.TestCase):
    def test_verified_customer_gets_canonical_id_based_identity(self):
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        result = self._run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}])
        customer_insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertIn("customer=cust-1", customer_insight["issue_key"])

    def test_match_review_required_never_contributes_a_customer_id_to_identity(self):
        review = ReviewCandidate(
            review_id="rev-1", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id=None, similarity_score=0.8, status=REVIEW_REQUIRED,
        )
        self._identity_store.save_review(review)
        result = self._run_bi(top_priority=[{"client": "Ambiguous Co", "risk": "CRITICAL", "total_pending": 50000}])
        customer_insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertNotIn("customer=", customer_insight["issue_key"])

    def test_conflict_never_contributes_a_customer_id_to_identity(self):
        review = ReviewCandidate(
            review_id="rev-2", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id="cust-a", similarity_score=0.9, status=CONFLICT_STATUS,
            conflicting_canonical_id="cust-b",
        )
        self._identity_store.save_review(review)
        result = self._run_bi(top_priority=[{"client": "Ambiguous Co", "risk": "HIGH", "total_pending": 50000}])
        customer_insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertNotIn("customer=", customer_insight["issue_key"])

    def test_unmatched_never_contributes_a_customer_id_to_identity(self):
        result = self._run_bi(top_priority=[{"client": "Nobody Ever Seen Ltd", "risk": "CRITICAL", "total_pending": 20000}])
        customer_insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertNotIn("customer=", customer_insight["issue_key"])

    def test_changed_customer_creates_different_identity(self):
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        self._verified_customer("Beta Corp", "beta corp", "cust-2")
        result_a = self._run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1000}])
        result_b = self._run_bi(top_priority=[{"client": "Beta Corp", "risk": "CRITICAL", "total_pending": 1000}])
        id_a = next(i for i in result_a["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)["insight_id"]
        id_b = next(i for i in result_b["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)["insight_id"]
        self.assertNotEqual(id_a, id_b)


# ===========================================================================
# 11/12. Stable identity despite ordering / volatile data changes — full call
# ===========================================================================
class TestStableAcrossOrderingChanges(_BIMixin, unittest.TestCase):
    def test_insight_ordering_change_does_not_change_ids(self):
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        self._verified_customer("Beta Corp", "beta corp", "cust-2")

        order_1 = self._run_bi(top_priority=[
            {"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1000},
            {"client": "Beta Corp", "risk": "HIGH", "total_pending": 2000},
        ])
        order_2 = self._run_bi(top_priority=[
            {"client": "Beta Corp", "risk": "HIGH", "total_pending": 2000},
            {"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1000},
        ])

        ids_1 = {i["insight_id"] for i in order_1["insights"] if i["category"] == bi.CATEGORY_CUSTOMER}
        ids_2 = {i["insight_id"] for i in order_2["insights"] if i["category"] == bi.CATEGORY_CUSTOMER}
        self.assertEqual(ids_1, ids_2)

    def test_alert_list_ordering_change_does_not_change_ids(self):
        alert_a = {"type": "high_overdue_amount", "severity": "HIGH", "source": "OutstandingAgent", "explanation": "x"}
        alert_b = {"type": "aging_reconciliation_issue", "severity": "HIGH", "source": "OutstandingAgent", "explanation": "y"}

        order_1 = self._run_bi(alerts=[alert_a, alert_b])
        order_2 = self._run_bi(alerts=[alert_b, alert_a])

        ids_1 = {i["insight_id"] for i in order_1["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH}
        ids_2 = {i["insight_id"] for i in order_2["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH}
        self.assertEqual(ids_1, ids_2)


# ===========================================================================
# CRITICAL TEST — new higher-severity insight introduced before an existing
# one must not change the existing one's stable id (13/14 covered inline too)
# ===========================================================================
class TestCriticalReorderingScenario(_BIMixin, unittest.TestCase):
    def test_new_higher_severity_insight_does_not_change_an_existing_insights_id(self):
        alert_a = {"type": "aging_reconciliation_issue", "severity": "MEDIUM", "source": "OutstandingAgent", "explanation": "Existing issue A."}

        initial = self._run_bi(alerts=[alert_a])
        insight_a_initial = next(i for i in initial["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH)

        alert_b = {"type": "high_overdue_amount", "severity": "CRITICAL", "source": "OutstandingAgent", "explanation": "New higher-severity issue B."}
        regenerated = self._run_bi(alerts=[alert_b, alert_a])  # B now sorts/lists before A
        by_type = {i["evidence"]["type"]: i for i in regenerated["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH}

        self.assertEqual(by_type["aging_reconciliation_issue"]["insight_id"], insight_a_initial["insight_id"])
        self.assertNotEqual(by_type["high_overdue_amount"]["insight_id"], insight_a_initial["insight_id"])


# ===========================================================================
# 15/17/18. Action Center consumes the stable identity — no duplicate action
# ===========================================================================
class TestActionCenterUsesStableIdentity(_BIMixin, unittest.TestCase):
    def _action_store(self):
        return ActionRecordStore(store_dir=Path(self._tmp.name) / "actions")

    def test_action_id_unaffected_by_insight_reordering(self):
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        self._verified_customer("Beta Corp", "beta corp", "cust-2")
        top_priority_1 = [
            {"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1000},
            {"client": "Beta Corp", "risk": "HIGH", "total_pending": 2000},
        ]
        top_priority_2 = list(reversed(top_priority_1))

        bi_1 = self._run_bi(top_priority=top_priority_1)
        bi_2 = self._run_bi(top_priority=top_priority_2)
        intents_1 = {i["action_id"] for i in ac.generate_action_intents(bi_1, store=self._identity_store) if i["action_type"] == "CONTACT_CUSTOMER"}
        intents_2 = {i["action_id"] for i in ac.generate_action_intents(bi_2, store=self._identity_store) if i["action_type"] == "CONTACT_CUSTOMER"}
        self.assertEqual(intents_1, intents_2)

    def test_no_duplicate_action_after_new_higher_severity_insight_appears(self):
        # CRITICAL TEST, end to end through the persisted Action Center.
        action_store = self._action_store()
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.operations.kill_switch import AutomationKillSwitch

        real_engine = ApprovalEngine()
        kill_switch = AutomationKillSwitch(state_dir=Path(self._tmp.name) / "ks")

        alert_a = {"type": "aging_reconciliation_issue", "severity": "MEDIUM", "source": "OutstandingAgent", "explanation": "Existing issue A."}
        bi_initial = self._run_bi(alerts=[alert_a])
        center_initial = ac.get_action_center(bi_initial, role="md", store=self._identity_store, engine=real_engine, kill_switch=kill_switch, action_store=action_store)
        review_a = next(a for a in center_initial["actions"] if a["source_insight_id"] == next(i["insight_id"] for i in bi_initial["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH))
        action_x_id = review_a["action_id"]

        alert_b = {"type": "high_overdue_amount", "severity": "CRITICAL", "source": "OutstandingAgent", "explanation": "New higher-severity issue B."}
        bi_regenerated = self._run_bi(alerts=[alert_b, alert_a])
        center_regenerated = ac.get_action_center(bi_regenerated, role="md", store=self._identity_store, engine=real_engine, kill_switch=kill_switch, action_store=action_store)

        matching = [a for a in center_regenerated["actions"] if a["action_id"] == action_x_id]
        self.assertEqual(len(matching), 1)  # Action X still points to X — never duplicated
        review_only_outstanding = [a for a in center_regenerated["actions"] if a["action_type"] == "REVIEW_OUTSTANDING"]
        self.assertEqual(len(review_only_outstanding), 2)  # A and B, each exactly once


# ===========================================================================
# 16. Existing (pre-Phase-40) persisted actions remain valid — migration
# ===========================================================================
class TestLegacyActionMigration(_BIMixin, unittest.TestCase):
    def test_legacy_executed_action_is_migrated_not_duplicated(self):
        action_store = ActionRecordStore(store_dir=Path(self._tmp.name) / "actions")
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")

        bi_result = self._run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}])
        intent = next(i for i in ac.generate_action_intents(bi_result, store=self._identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        # Seed a pre-Phase-40 style record: same title/reason/action_type/
        # canonical_customer_id, but an OLD positional-style action_id and
        # NO source_issue_key field at all (exactly what Phase 39 wrote).
        legacy_action_id = "act_legacy_positional_0001"
        action_store._load()[legacy_action_id] = {
            "action_id": legacy_action_id,
            "action_type": intent["action_type"],
            "title": intent["title"],
            "reason": intent["reason"],
            "source_insight_id": "customer_attention:1",  # old positional scheme
            "source_recommendation_id": None,
            "source_recommendation_reference": None,
            "source_modules": intent["source_modules"],
            "canonical_customer_id": intent["canonical_customer_id"],
            "customer_display_name": intent["customer_display_name"],
            "required_role": "md",
            "risk_level": intent["risk_level"],
            "data_quality": intent["data_quality"],
            "approval_required": True,
            "safe_action_type": intent["safe_action_type"],
            "related_page": intent["related_page"],
            "status": "EXECUTED",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:05:00Z",
            "execution_result": "generate_followup_reminder record created (legacy-exec-1)",
            "failure_reason": None,
        }
        action_store._persist()

        migrated = action_store.upsert_proposal(intent)
        self.assertEqual(migrated["action_id"], intent["action_id"])
        self.assertNotEqual(migrated["action_id"], legacy_action_id)
        self.assertEqual(migrated["status"], "EXECUTED")  # preserved, not reset to PROPOSED
        self.assertEqual(migrated["execution_result"], "generate_followup_reminder record created (legacy-exec-1)")
        self.assertEqual(migrated["source_issue_key"], intent["source_issue_key"])

        # No duplicate: exactly one record total, the migrated one.
        self.assertEqual(len(action_store.list_all()), 1)
        self.assertIsNone(action_store.get(legacy_action_id))

    def test_ambiguous_legacy_match_is_never_auto_merged(self):
        action_store = ActionRecordStore(store_dir=Path(self._tmp.name) / "actions")
        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        bi_result = self._run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}])
        intent = next(i for i in ac.generate_action_intents(bi_result, store=self._identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        base = {
            "action_type": intent["action_type"], "title": intent["title"], "reason": intent["reason"],
            "source_insight_id": "x", "source_recommendation_id": None, "source_recommendation_reference": None,
            "source_modules": [], "canonical_customer_id": intent["canonical_customer_id"], "customer_display_name": None,
            "required_role": "md", "risk_level": intent["risk_level"], "data_quality": intent["data_quality"],
            "approval_required": True, "safe_action_type": intent["safe_action_type"], "related_page": intent["related_page"],
            "status": "PROPOSED", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
            "execution_result": None, "failure_reason": None,
        }
        action_store._load()["act_legacy_1"] = {**base, "action_id": "act_legacy_1"}
        action_store._load()["act_legacy_2"] = {**base, "action_id": "act_legacy_2"}
        action_store._persist()

        result = action_store.upsert_proposal(intent)
        # Ambiguous (two equally-good legacy matches) -> a fresh row is
        # created rather than guessing which legacy record to merge into.
        self.assertEqual(result["action_id"], intent["action_id"])
        self.assertEqual(len(action_store.list_all()), 3)


# ===========================================================================
# 19. Historical actions remain accessible (Phase 39 behavior preserved)
# ===========================================================================
class TestHistoricalActionsStillAccessible(_BIMixin, unittest.TestCase):
    def test_executed_action_remains_visible_after_insight_resolves(self):
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.operations.kill_switch import AutomationKillSwitch

        self._verified_customer("Acme Ltd", "acme ltd", "cust-1")
        action_store = ActionRecordStore(store_dir=Path(self._tmp.name) / "actions")
        engine = ApprovalEngine()
        kill_switch = AutomationKillSwitch(state_dir=Path(self._tmp.name) / "ks")
        executor = SafeActionExecutor(engine=engine, record_dir=Path(self._tmp.name) / "safe", kill_switch=kill_switch)

        bi_result = self._run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}])
        intent = next(i for i in ac.generate_action_intents(bi_result, store=self._identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)

        bi_resolved = self._run_bi(top_priority=[])
        center = ac.get_action_center(bi_resolved, role="md", store=self._identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        found = next((a for a in center["actions"] if a["action_id"] == intent["action_id"]), None)
        self.assertIsNotNone(found)
        self.assertEqual(found["execution_status"], "EXECUTED")
        self.assertEqual(found["source_status"], "HISTORICAL")


# ===========================================================================
# 23. Learning semantics unchanged / 24. Tally untouched
# ===========================================================================
class TestLearningUntouchedAndTallyUsesSameMechanism(_BIMixin, unittest.TestCase):
    def test_identity_modules_never_touch_learning(self):
        import inspect

        from agent_core.business_intelligence import identity as identity_module
        from agent_core.customer_identity import lookup as lookup_module

        for module in (identity_module, lookup_module):
            source = inspect.getsource(module)
            self.assertNotIn("agent_core.learning", source)

    def test_tally_insight_gets_a_stable_id_via_the_same_mechanism(self):
        result_1 = self._run_bi()
        result_2 = self._run_bi()
        tally_1 = next(i for i in result_1["insights"] if i["category"] == bi.CATEGORY_TALLY)
        tally_2 = next(i for i in result_2["insights"] if i["category"] == bi.CATEGORY_TALLY)
        self.assertEqual(tally_1["insight_id"], tally_2["insight_id"])
        self.assertTrue(tally_1["insight_id"].startswith("iss_"))


if __name__ == "__main__":
    unittest.main()
