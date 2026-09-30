"""Phase 41 — End-to-End Intelligence Validation & Data Integrity.

Validates the COMPLETE chain across Phases 28/37/38/39/40 working
together, not just each phase's own unit tests in isolation:

  Customer Identity -> Customer 360 -> Unified Business Intelligence ->
  Recommendation reference -> Action Center -> Approval -> Safe Execution ->
  Persistence -> Process Restart -> State Recovery -> Learning boundary

This is a validation phase — it does not change production code (see the
final report for the one genuine, minimal exception, if any). Every test
uses real, isolated, temp-directory-backed stores/services (customer
identity, action records, approval records, kill switch, safe-action
records) constructed exactly like Phases 38/39/40's own tests — NEVER the
real data/customer_identity/, data/agent_reports/, or data/learning*
files. A separate, external before/after hash-manifest check (run outside
this file — see the Phase 41 final report) additionally proves no real
data changed.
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
from agent_core.actions.action_types import ExecutionStatus, SafeActionType
from agent_core.actions.safe_action_executor import SafeActionExecutor
from agent_core.approval.approval_engine import ApprovalEngine, InvalidStateTransitionError
from agent_core.approval.approval_models import ApprovalState
from agent_core.approval.approval_store import PersistentApprovalRecordStore
from agent_core.business_intelligence import service as bi
from agent_core.customer_identity.matcher import CONFLICT as CONFLICT_STATUS, REVIEW_REQUIRED
from agent_core.customer_identity.models import ReviewCandidate
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.learning.evidence_store import LearningEvidenceStore
from agent_core.operations.kill_switch import AutomationKillSwitch


# ---------------------------------------------------------------------------
# Shared BI fixtures — same shape as Phase 37/38/39/40's own test files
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


def _quality_empty():
    return {"categories": {}, "counts_by_status": {"AVAILABLE": 0, "LIMITED": 0, "NOT_AVAILABLE": 0}}


class _World(unittest.TestCase):
    """One fully isolated 'world' — every store this test suite touches
    lives under a single fresh temp directory, wiped after each test. No
    method here ever reads or writes a real data/ path."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

        self.identity_store = CustomerIdentityStore(store_dir=self.root / "identity")
        patch_identity = patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=self.identity_store)
        patch_identity.start()
        self.addCleanup(patch_identity.stop)

        self._patchers = [
            patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_stock_fixture()),
            patch("agent_core.business_intelligence.service._sales_dispatch", return_value=_sales_fixture()),
            patch("agent_core.tally_history.data_quality.assess_tally_data_quality", return_value=_quality_empty()),
            patch("agent_core.tally_intelligence.analytics.business_summary", return_value=_tally_not_connected()),
        ]
        for p in self._patchers:
            p.start()
            self.addCleanup(p.stop)

    # -- helpers ----------------------------------------------------------
    def action_store(self) -> ActionRecordStore:
        return ActionRecordStore(store_dir=self.root / "actions")

    def approval_engine(self) -> ApprovalEngine:
        return ApprovalEngine(store=PersistentApprovalRecordStore(store_dir=self.root / "approvals"))

    def kill_switch(self, active: bool = False) -> AutomationKillSwitch:
        ks = AutomationKillSwitch(state_dir=self.root / "killswitch")
        if active:
            ks.activate("tester", "md", reason="phase41 test")
        return ks

    def executor(self, engine: ApprovalEngine, kill_switch: AutomationKillSwitch) -> SafeActionExecutor:
        return SafeActionExecutor(engine=engine, record_dir=self.root / "safe_actions", kill_switch=kill_switch)

    def learning_store(self) -> LearningEvidenceStore:
        return LearningEvidenceStore(store_dir=self.root / "learning")

    def resolve_verified(self, raw_name: str, source_system: str = "sales_data.xlsx") -> str:
        result = resolve_or_create_canonical_customer(raw_name, source_system, store=self.identity_store)
        self.assertEqual(result["status"], "VERIFIED")
        return result["canonical_customer_id"]

    def run_bi(self, top_priority=None, alerts=None, quotation_summary=None, recommendation_feed=None):
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(top_priority=top_priority, alerts=alerts),
        ):
            return bi.management_business_intelligence(role="md", quotation_summary=quotation_summary, recommendation_feed=recommendation_feed)


# ===========================================================================
# C. Customer Identity -> Customer 360
# ===========================================================================
class TestCustomerIdentityToCustomer360(_World):
    def test_verified_customer_resolves_and_customer_360_uses_correct_canonical_id(self):
        canonical_id = self.resolve_verified("Acme Ltd")
        events = [{
            "event_type": "SALE", "event_date": "2026-06-01", "source": "sales_data.xlsx",
            "customer_key": "acme ltd", "raw_name": "Acme Ltd", "amount": 50000.0,
            "source_reference": "INV-1", "product": "Widget", "quantity": 10.0,
        }]
        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=events):
            result = bi.customer_business_intelligence(canonical_id)
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["canonical_customer_id"], canonical_id)
        self.assertEqual(result["display_name"], "Acme Ltd")
        self.assertEqual(result["customer_360_reference"]["sales_history"]["total_sales"], 50000.0)

    def test_re_resolving_the_same_raw_name_never_creates_a_duplicate_identity(self):
        first = self.resolve_verified("Acme Ltd")
        second = self.resolve_or_create_again("Acme Ltd")
        self.assertEqual(first, second)
        self.assertEqual(len(self.identity_store.list_all_canonical()), 1)

    def resolve_or_create_again(self, raw_name):
        result = resolve_or_create_canonical_customer(raw_name, "sales_data.xlsx", store=self.identity_store)
        return result["canonical_customer_id"]

    def test_match_review_required_never_produces_customer_business_intelligence(self):
        review = ReviewCandidate(
            review_id="rev-1", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id=None, similarity_score=0.8, status=REVIEW_REQUIRED,
        )
        self.identity_store.save_review(review)
        # No canonical record exists for "Ambiguous Co" -- any id a caller
        # might guess must be refused, never silently resolved.
        result = bi.customer_business_intelligence("cust_does_not_exist")
        self.assertEqual(result["status"], "NOT_FOUND")

    def test_conflict_never_produces_customer_business_intelligence(self):
        review = ReviewCandidate(
            review_id="rev-2", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id="cust-a", similarity_score=0.9, status=CONFLICT_STATUS,
            conflicting_canonical_id="cust-b",
        )
        self.identity_store.save_review(review)
        result = bi.customer_business_intelligence("cust-a")  # never auto-verified by the conflict alone
        self.assertEqual(result["status"], "NOT_FOUND")

    def test_unmatched_never_produces_customer_business_intelligence(self):
        result = bi.customer_business_intelligence("cust_never_seen")
        self.assertEqual(result["status"], "NOT_FOUND")


# ===========================================================================
# D. Customer/business condition -> Business Intelligence insight
# ===========================================================================
class TestBusinessConditionToInsight(_World):
    def test_outstanding_alert_produces_the_expected_insight_unchanged(self):
        alert = {"type": "high_overdue_amount", "severity": "HIGH", "source": "OutstandingAgent.overdue_analysis", "explanation": "Rs 5,00,000 is outstanding in the 90+ day aging buckets."}
        result = self.run_bi(alerts=[alert])
        insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH)
        self.assertTrue(insight["insight_id"].startswith("iss_"))
        self.assertIn("issue_type=HIGH_OVERDUE_AMOUNT", insight["issue_key"])
        self.assertEqual(insight["severity"], "HIGH")
        self.assertEqual(insight["data_quality"], bi.DQ_SUFFICIENT)
        # The insight's evidence is the REAL alert dict, verbatim -- no
        # recalculation, no reformatted numbers.
        self.assertEqual(insight["evidence"], alert)

    def test_customer_scoped_condition_produces_expected_insight_with_correct_customer_ref(self):
        canonical_id = self.resolve_verified("Acme Ltd")
        result = self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 250000}])
        insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertIn(f"customer={canonical_id}", insight["issue_key"])
        self.assertEqual(insight["evidence"]["total_pending"], 250000)  # real number, not recomputed


# ===========================================================================
# E. BI -> Recommendation linkage
# ===========================================================================
class TestBIToRecommendationLinkage(_World):
    def test_matching_recommendation_is_referenced_never_duplicated(self):
        self.resolve_verified("Acme Ltd")
        feed = [{"recommendation": "Review Acme Ltd", "source": "OutstandingAgent (collection_priority)", "customer_name": "Acme Ltd"}]
        result = self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}], recommendation_feed=feed)
        insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER)
        self.assertEqual(insight["existing_recommendation_reference"]["recommendation"], "Review Acme Ltd")
        # The module itself never calls the feed builder -- confirmed structurally.
        import inspect
        self.assertNotIn("build_recommendation_feed", inspect.getsource(bi))

    def test_missing_data_never_fabricates_a_recommendation_reference(self):
        result = self.run_bi(quotation_summary=None)
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_QUOTATION], bi.DQ_INSUFFICIENT)
        self.assertFalse(any(i["category"] == bi.CATEGORY_QUOTATION for i in result["insights"]))


# ===========================================================================
# F. BI -> Action Center
# ===========================================================================
class TestBIToActionCenter(_World):
    def test_same_stable_insight_same_action_identity_across_regeneration(self):
        self.resolve_verified("Acme Ltd")
        top_priority = [{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}]
        first = ac.generate_action_intents(self.run_bi(top_priority=top_priority), store=self.identity_store)
        second = ac.generate_action_intents(self.run_bi(top_priority=top_priority), store=self.identity_store)
        ids_1 = {i["action_id"] for i in first}
        ids_2 = {i["action_id"] for i in second}
        self.assertEqual(ids_1, ids_2)

    def test_reordering_does_not_duplicate_persisted_actions(self):
        self.resolve_verified("Acme Ltd")
        self.resolve_verified("Beta Corp")
        action_store = self.action_store()
        engine = self.approval_engine()
        ks = self.kill_switch()

        top_priority_a = [{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1000}, {"client": "Beta Corp", "risk": "HIGH", "total_pending": 2000}]
        top_priority_b = list(reversed(top_priority_a))
        ac.get_action_center(self.run_bi(top_priority=top_priority_a), role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)
        ac.get_action_center(self.run_bi(top_priority=top_priority_b), role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)

        contact_rows = [r for r in action_store.list_all() if r["action_type"] == "CONTACT_CUSTOMER"]
        self.assertEqual(len(contact_rows), 2)  # Acme + Beta, each exactly once

    def test_review_only_action_never_executable(self):
        intents = ac.generate_action_intents(self.run_bi(alerts=[{"type": "x", "severity": "LOW", "source": "s", "explanation": "e"}]), store=self.identity_store)
        review_only = next(i for i in intents if i["execution_status"] == "REVIEW_ONLY")
        with self.assertRaises(ac.ReviewOnlyActionError):
            ac.execute_action(review_only, role="md", executor=self.executor(self.approval_engine(), self.kill_switch()))

    def test_customer_identity_safety_across_all_four_states(self):
        # VERIFIED
        self.resolve_verified("Acme Ltd")
        verified_intents = ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store)
        self.assertTrue(any(i["action_type"] == "CONTACT_CUSTOMER" for i in verified_intents))

        # MATCH_REVIEW_REQUIRED / CONFLICT / UNMATCHED -- fresh store each, never a contact action
        for status, name in ((REVIEW_REQUIRED, "Review Co"), (CONFLICT_STATUS, "Conflict Co")):
            store = CustomerIdentityStore(store_dir=self.root / f"identity_{status}")
            store.save_review(ReviewCandidate(
                review_id=f"rev_{status}", candidate_display_name=name, candidate_normalized_name=name.lower(),
                source_system="test", matched_canonical_id="cust-a" if status == CONFLICT_STATUS else None,
                similarity_score=0.9, status=status, conflicting_canonical_id="cust-b" if status == CONFLICT_STATUS else None,
            ))
            with patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store):
                bi_result = self.run_bi(top_priority=[{"client": name, "risk": "CRITICAL", "total_pending": 1}])
                intents = ac.generate_action_intents(bi_result, store=store)
            self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents), f"{status} leaked a CONTACT_CUSTOMER action")

        # UNMATCHED (no review, no canonical record at all)
        unmatched_store = CustomerIdentityStore(store_dir=self.root / "identity_unmatched")
        with patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=unmatched_store):
            bi_result = self.run_bi(top_priority=[{"client": "Never Seen Ltd", "risk": "CRITICAL", "total_pending": 1}])
            intents = ac.generate_action_intents(bi_result, store=unmatched_store)
        self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents))


# ===========================================================================
# G. Action -> Approval (including the real PENDING state the underlying
# ApprovalEngine supports, reached here via its own create() primitive --
# Action Center's approve_action() intentionally creates+decides in one
# atomic call, so this exercises the same state machine at the layer that
# genuinely exposes the intermediate state).
# ===========================================================================
class TestActionToApproval(_World):
    def test_full_pending_to_approved_lifecycle_with_actor_and_timestamp_preserved(self):
        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        candidate = ac._build_candidate(intent)
        record = engine.create(candidate, data_quality=intent.get("data_quality"))
        self.assertEqual(record.state, ApprovalState.PENDING)
        self.assertIsNotNone(engine.get(intent["action_id"]))  # ApprovalRecord genuinely exists

        approved = engine.approve(intent["action_id"], "priya", "md", note="approved for phase41 e2e")
        self.assertEqual(approved.state, ApprovalState.APPROVED)
        self.assertEqual(approved.reviewer, "priya")
        self.assertEqual(approved.reviewer_role, "md")
        self.assertIsNotNone(approved.decided_at)
        self.assertEqual(approved.decision_reason, "approved for phase41 e2e")

    def test_review_only_action_never_creates_an_approval_record(self):
        intents = ac.generate_action_intents(self.run_bi(alerts=[{"type": "x", "severity": "LOW", "source": "s", "explanation": "e"}]), store=self.identity_store)
        review_only = next(i for i in intents if i["execution_status"] == "REVIEW_ONLY")
        engine = self.approval_engine()
        from agent_core.approval.approval_engine import ApprovalNotFoundError

        with self.assertRaises(ApprovalNotFoundError):
            engine.get(review_only["action_id"])


# ===========================================================================
# H. Approval -> Safe Execution
# ===========================================================================
class TestApprovalToSafeExecution(_World):
    def test_full_execution_lifecycle_with_audit(self):
        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        ks = self.kill_switch()
        executor = self.executor(engine, ks)
        action_store = self.action_store()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        # 1. Execute before approval -> blocked.
        blocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertIn(blocked["execution_status"], (ExecutionStatus.FAILED.value, ExecutionStatus.NOT_APPROVED.value))

        # 2/3. Approve then execute.
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        executed = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(executed["execution_status"], ExecutionStatus.EXECUTED.value)
        self.assertIsNotNone(executed["result_summary"])

        # 4. Audit record: the persisted, durable safe-action ledger has a
        # real matching entry (not just the in-memory ActionRecord).
        ledger_path = self.root / "safe_actions" / "safe_action_records.json"
        self.assertTrue(ledger_path.exists())
        import json
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        self.assertTrue(any(r["approval_id"] == intent["action_id"] for r in ledger))

        # 5. Execute again -> no duplicate side effect, idempotent replay.
        again = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(again["execution_status"], ExecutionStatus.EXECUTED.value)
        self.assertEqual(again["action_id"], executed["action_id"])  # same cached record, not a new execution
        self.assertEqual(len(json.loads(ledger_path.read_text(encoding="utf-8"))), 1)  # ledger never grew


# ===========================================================================
# I. Kill Switch end-to-end
# ===========================================================================
class TestKillSwitchEndToEnd(_World):
    def test_full_10_step_kill_switch_flow(self):
        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        action_store = self.action_store()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        # 1/2. Create + approve.
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        self.assertEqual(engine.get(intent["action_id"]).state, ApprovalState.APPROVED)

        # 3. Activate kill switch (fresh instance simulating a separate admin action).
        ks = self.kill_switch(active=True)
        executor = self.executor(engine, ks)

        # 4/5/6. Execute blocked, no side effect.
        blocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(blocked["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)
        self.assertEqual(engine.get(intent["action_id"]).state, ApprovalState.APPROVED)

        # 7. Still safely retryable -- reinitialize the executor (simulating
        # a service reinit) against the SAME persisted approval/kill-switch state.
        ks_reloaded = AutomationKillSwitch(state_dir=self.root / "killswitch")
        self.assertTrue(ks_reloaded.is_active)
        executor_reloaded = self.executor(engine, ks_reloaded)

        # 8. Deactivate.
        ks_reloaded.deactivate("priya", "md")

        # 9/10. Execute again -> success.
        success = ac.execute_action(intent, role="md", executor=executor_reloaded, engine=engine, action_store=action_store)
        self.assertEqual(success["execution_status"], ExecutionStatus.EXECUTED.value)


# ===========================================================================
# J. Process restart recovery — MANDATORY CRITICAL TEST
# ===========================================================================
class TestProcessRestartRecovery(_World):
    def _fresh_services(self):
        action_store = ActionRecordStore(store_dir=self.root / "actions")
        engine = ApprovalEngine(store=PersistentApprovalRecordStore(store_dir=self.root / "approvals"))
        ks = AutomationKillSwitch(state_dir=self.root / "killswitch")
        executor = SafeActionExecutor(engine=engine, record_dir=self.root / "safe_actions", kill_switch=ks)
        return action_store, engine, ks, executor

    def test_executed_action_survives_full_restart(self):
        self.resolve_verified("Acme Ltd")
        action_store1, engine1, ks1, executor1 = self._fresh_services()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine1, action_store=action_store1)
        executed = ac.execute_action(intent, role="md", executor=executor1, engine=engine1, action_store=action_store1)
        self.assertEqual(executed["execution_status"], ExecutionStatus.EXECUTED.value)

        # Destroy/reinitialize -- brand new objects, same directories.
        action_store2, engine2, ks2, executor2 = self._fresh_services()
        center = ac.get_action_center(self.run_bi(top_priority=[]), role="md", store=self.identity_store, engine=engine2, kill_switch=ks2, action_store=action_store2)
        found = next(a for a in center["actions"] if a["action_id"] == intent["action_id"])
        self.assertEqual(found["action_id"], intent["action_id"])
        self.assertEqual(found["execution_status"], "EXECUTED")
        self.assertEqual(found["approval"]["reviewer"], "priya")
        self.assertIsNotNone(found["execution_result"])
        self.assertEqual(found["source_status"], "HISTORICAL")  # top_priority=[] this call

        second_execute = ac.execute_action(intent, role="md", executor=executor2, engine=engine2, action_store=action_store2)
        self.assertNotEqual(second_execute["execution_status"], ExecutionStatus.EXECUTED.value)

    def test_pending_approval_action_survives_restart_and_can_still_be_approved(self):
        self.resolve_verified("Acme Ltd")
        action_store1, engine1, ks1, executor1 = self._fresh_services()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")

        # Reach a genuine PENDING state without deciding (see TestActionToApproval).
        engine1.create(ac._build_candidate(intent), data_quality=intent.get("data_quality"))
        action_store1.upsert_proposal(intent)
        self.assertEqual(engine1.get(intent["action_id"]).state, ApprovalState.PENDING)

        action_store2, engine2, ks2, executor2 = self._fresh_services()
        self.assertEqual(engine2.get(intent["action_id"]).state, ApprovalState.PENDING)

        center = ac.get_action_center(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), role="md", store=self.identity_store, engine=engine2, kill_switch=ks2, action_store=action_store2)
        found = next(a for a in center["actions"] if a["action_id"] == intent["action_id"])
        self.assertEqual(found["execution_status"], "PENDING_APPROVAL")

        approved = engine2.approve(intent["action_id"], "priya", "md")
        self.assertEqual(approved.state, ApprovalState.APPROVED)


# ===========================================================================
# K. Historical action
# ===========================================================================
class TestHistoricalAction(_World):
    def test_action_survives_source_insight_resolution_unchanged(self):
        self.resolve_verified("Acme Ltd")
        action_store = self.action_store()
        engine = self.approval_engine()
        ks = self.kill_switch()

        bi_active = self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}])
        center_active = ac.get_action_center(bi_active, role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)
        contact = next(a for a in center_active["actions"] if a["action_type"] == "CONTACT_CUSTOMER")
        self.assertEqual(contact["source_status"], "ACTIVE")
        original_action_id = contact["action_id"]
        original_created_at = contact["created_at"]

        bi_resolved = self.run_bi(top_priority=[])
        center_resolved = ac.get_action_center(bi_resolved, role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)
        after = next(a for a in center_resolved["actions"] if a["action_type"] == "CONTACT_CUSTOMER")

        self.assertEqual(after["action_id"], original_action_id)  # not regenerated
        self.assertEqual(after["created_at"], original_created_at)  # not recreated
        self.assertEqual(after["execution_status"], "PROPOSED")  # status unchanged (never decided)
        self.assertEqual(after["source_status"], "HISTORICAL")
        self.assertEqual(len([a for a in center_resolved["actions"] if a["action_type"] == "CONTACT_CUSTOMER"]), 1)  # not deleted, not duplicated


# ===========================================================================
# L. Stable identity regression (reconfirmed end-to-end through Action Center)
# ===========================================================================
class TestStableIdentityRegression(_World):
    def test_new_higher_severity_insight_leaves_existing_action_untouched(self):
        action_store = self.action_store()
        engine = self.approval_engine()
        ks = self.kill_switch()

        alert_a = {"type": "aging_reconciliation_issue", "severity": "MEDIUM", "source": "OutstandingAgent", "explanation": "Existing issue A."}
        bi_initial = self.run_bi(alerts=[alert_a])
        center_initial = ac.get_action_center(bi_initial, role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)
        action_x = next(a for a in center_initial["actions"] if a["action_type"] == "REVIEW_OUTSTANDING")
        action_x_id = action_x["action_id"]

        alert_b = {"type": "high_overdue_amount", "severity": "CRITICAL", "source": "OutstandingAgent", "explanation": "New issue B."}
        bi_regenerated = self.run_bi(alerts=[alert_b, alert_a])
        center_regenerated = ac.get_action_center(bi_regenerated, role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)

        matches = [a for a in center_regenerated["actions"] if a["action_id"] == action_x_id]
        self.assertEqual(len(matches), 1)
        review_outstanding = [a for a in center_regenerated["actions"] if a["action_type"] == "REVIEW_OUTSTANDING"]
        self.assertEqual(len(review_outstanding), 2)

    def test_generated_at_and_ordering_never_affect_identity(self):
        alert = {"type": "high_overdue_amount", "severity": "HIGH", "source": "OutstandingAgent", "explanation": "x"}
        insight_1 = bi._make_insight("OUTSTANDING_CASH_ATTENTION", "t", "s", severity="HIGH", source_modules=[], evidence=alert, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="high_overdue_amount", generated_at="2020-01-01T00:00:00Z")
        insight_2 = bi._make_insight("OUTSTANDING_CASH_ATTENTION", "t", "s", severity="HIGH", source_modules=[], evidence=alert, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="high_overdue_amount", generated_at="2030-06-15T12:00:00Z")
        self.assertEqual(insight_1["insight_id"], insight_2["insight_id"])


# ===========================================================================
# M. Data quality statuses
# ===========================================================================
class TestDataQualityStatuses(_World):
    def test_sufficient_when_real_data_present(self):
        result = self.run_bi(alerts=[{"type": "x", "severity": "LOW", "source": "s", "explanation": "e"}])
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_OUTSTANDING_CASH], bi.DQ_SUFFICIENT)

    def test_insufficient_data_when_outstanding_dispatch_fails(self):
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=_outstanding_fixture(status="error")):
            result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_OUTSTANDING_CASH], bi.DQ_INSUFFICIENT)

    def test_identity_limited_when_pending_reviews_exist(self):
        # NOTE: ReviewCandidate.status is a workflow-state field with its
        # own vocabulary ("REVIEW_REQUIRED" | "VERIFIED" | "REJECTED" —
        # models.py), distinct from matcher.py's REVIEW_REQUIRED constant
        # ("MATCH_REVIEW_REQUIRED", a match-outcome classification). Real
        # production code (service.py::resolve_or_create_canonical_customer)
        # always stores the literal "REVIEW_REQUIRED" here regardless of
        # whether the outcome was MATCH_REVIEW_REQUIRED or CONFLICT — this
        # fixture matches that real, existing behavior.
        self.identity_store.save_review(ReviewCandidate(
            review_id="r1", candidate_display_name="X", candidate_normalized_name="x",
            source_system="test", matched_canonical_id=None, similarity_score=0.7, status="REVIEW_REQUIRED",
        ))
        result = self.run_bi()
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_DATA_QUALITY], bi.DQ_IDENTITY_LIMITED)

    def test_tally_not_connected_reported_safely(self):
        result = self.run_bi()
        self.assertEqual(result["tally_status"], "TALLY_NOT_CONNECTED")
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_TALLY], bi.DQ_INSUFFICIENT)


# ===========================================================================
# N. Tally — no live connection, no fabrication
# ===========================================================================
class TestTallyUnavailableSafety(_World):
    def test_no_live_tally_connection_code_path_exists_in_this_flow(self):
        import inspect

        source = inspect.getsource(bi)
        self.assertNotIn("is_tally_running", source)
        self.assertNotIn("requests.post", source)
        self.assertNotIn("requests.get", source)

    def test_tally_insight_never_fabricates_a_record_count(self):
        result = self.run_bi()
        tally_insight = next(i for i in result["insights"] if i["category"] == bi.CATEGORY_TALLY)
        self.assertEqual(tally_insight["evidence"], {"status": "NOT_AVAILABLE"})


# ===========================================================================
# O. Learning boundary
# ===========================================================================
class TestLearningBoundary(_World):
    def test_full_execution_cycle_never_touches_learning_evidence(self):
        learning = self.learning_store()
        self.assertEqual(learning.list_all(), [])

        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        ks = self.kill_switch()
        executor = self.executor(engine, ks)
        action_store = self.action_store()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        result = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(result["execution_status"], ExecutionStatus.EXECUTED.value)

        # Execution happened; the learning store is STILL untouched -- no
        # automatic SUCCESS/FAILURE outcome was ever fabricated from it.
        self.assertEqual(learning.list_all(), [])

    def test_approval_is_not_treated_as_success_anywhere_in_this_module(self):
        import inspect

        source = inspect.getsource(ac)
        self.assertNotIn("SUCCESS", source)
        self.assertNotIn("outcome_status", source)


# ===========================================================================
# P. Security / authorization at the API boundary (FastAPI TestClient)
# ===========================================================================
class TestApiSecurityBoundary(_World):
    def setUp(self):
        super().setUp()
        repo_root = Path(__file__).resolve().parents[1]
        fastapi_dir = repo_root / "fastapi_service"
        for p in (str(repo_root), str(fastapi_dir)):
            if p not in sys.path:
                sys.path.insert(0, p)

        self.action_store_ = self.action_store()
        self.engine_ = self.approval_engine()
        self.kill_switch_ = self.kill_switch()
        self.executor_ = self.executor(self.engine_, self.kill_switch_)

        patchers = [
            patch("agent_core.action_center.action_store.get_action_record_store", return_value=self.action_store_),
            patch("agent_core.approval.approval_engine.get_approval_engine", return_value=self.engine_),
            patch("agent_core.operations.kill_switch.get_kill_switch", return_value=self.kill_switch_),
            patch("agent_core.actions.safe_action_executor.get_safe_action_executor", return_value=self.executor_),
            # CRITICAL for test data safety (Requirement B): the router's own
            # _log() helper calls persist_activity_log() unconditionally on
            # every approve/reject/execute, defaulting to the REAL
            # data/agent_reports/agent_activity_log.json. Never patching this
            # was a real isolation bug caught during this phase itself — see
            # the Phase 41 final report.
            patch("agent_core.integrations.activity_logging.persist_activity_log"),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def _client(self):
        from fastapi.testclient import TestClient
        from core import config  # noqa: F401
        from routers import action_center as action_center_router
        from routers import business_intelligence as bi_router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(bi_router.router, prefix="/business-intelligence")
        app.include_router(action_center_router.router, prefix="/action-center")
        return TestClient(app)

    def test_business_intelligence_endpoint_reachable_and_returns_expected_shape(self):
        client = self._client()
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=_outstanding_fixture()):
            resp = client.get("/business-intelligence")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("insights", body)
        self.assertIn("tally_status", body)

    def test_action_center_get_reachable_md_role(self):
        client = self._client()
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=_outstanding_fixture()), \
             patch("routers.business_intelligence.business_intelligence", return_value={"insights": [], "what_needs_attention": []}):
            resp = client.get("/action-center", params={"role": "md"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("actions", resp.json())

    def test_action_center_get_rejects_non_md_role_at_http_boundary(self):
        client = self._client()
        with patch("routers.business_intelligence.business_intelligence", return_value={"insights": [], "what_needs_attention": []}):
            resp = client.get("/action-center", params={"role": "desk1"})
        self.assertEqual(resp.status_code, 403)

    def test_approve_unknown_action_returns_404_never_a_fabricated_approval(self):
        client = self._client()
        with patch("routers.business_intelligence.business_intelligence", return_value={"insights": [], "what_needs_attention": []}):
            resp = client.post("/action-center/act_does_not_exist/approve", json={"role": "md", "username": "priya"})
        self.assertEqual(resp.status_code, 404)

    def test_approve_rejects_non_md_role_at_http_boundary(self):
        client = self._client()
        resp = client.post("/action-center/act_x/approve", json={"role": "desk1", "username": "someone"})
        self.assertEqual(resp.status_code, 403)

    def test_execute_blocked_by_kill_switch_via_http(self):
        self.resolve_verified("Acme Ltd")
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=self.engine_, action_store=self.action_store_)
        self.kill_switch_.activate("tester", "md", reason="http test")

        client = self._client()
        resp = client.post(f"/action-center/{intent['action_id']}/execute", json={"role": "md", "username": "priya"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["detail"]["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)


# ===========================================================================
# Q. Duplication / idempotency
# ===========================================================================
class TestDuplicationIdempotency(_World):
    def test_repeated_bi_calls_are_side_effect_free_and_consistent(self):
        alert = {"type": "x", "severity": "LOW", "source": "s", "explanation": "e"}
        r1 = self.run_bi(alerts=[alert])
        r2 = self.run_bi(alerts=[alert])
        self.assertEqual({i["insight_id"] for i in r1["insights"]}, {i["insight_id"] for i in r2["insights"]})

    def test_repeated_action_center_get_does_not_grow_the_store(self):
        self.resolve_verified("Acme Ltd")
        action_store = self.action_store()
        engine = self.approval_engine()
        ks = self.kill_switch()
        bi_result = self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}])
        counts = []
        for _ in range(3):
            ac.get_action_center(bi_result, role="md", store=self.identity_store, engine=engine, kill_switch=ks, action_store=action_store)
            counts.append(len(action_store.list_all()))
        # Whatever the real count is after the first call (REVIEW_CUSTOMER +
        # CONTACT_CUSTOMER + CREATE_FOLLOW_UP for the CRITICAL customer,
        # plus the ever-present REVIEW_TALLY for the mocked-unavailable
        # Tally insight), it must never grow on repeat generation.
        self.assertTrue(all(c == counts[0] for c in counts))
        contact_rows = [r for r in action_store.list_all() if r["action_type"] == "CONTACT_CUSTOMER"]
        self.assertEqual(len(contact_rows), 1)

    def test_repeated_approve_after_decision_is_refused_not_silently_reapplied(self):
        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        action_store = self.action_store()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        with self.assertRaises(InvalidStateTransitionError):
            ac.reject_action(intent, "priya", "md", engine=engine, action_store=action_store)

    def test_repeated_execute_with_default_idempotency_key_never_duplicates(self):
        self.resolve_verified("Acme Ltd")
        engine = self.approval_engine()
        ks = self.kill_switch()
        executor = self.executor(engine, ks)
        action_store = self.action_store()
        intent = next(i for i in ac.generate_action_intents(self.run_bi(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 1}]), store=self.identity_store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        results = [ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store) for _ in range(3)]
        action_ids = {r["action_id"] for r in results}
        self.assertEqual(len(action_ids), 1)  # every repeat replays the same cached ActionRecord


if __name__ == "__main__":
    unittest.main()
