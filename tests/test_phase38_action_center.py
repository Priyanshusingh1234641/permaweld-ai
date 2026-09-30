"""Phase 38 — Management Action Center — focused tests.

Every dependency is either a real, isolated instance (ApprovalEngine,
SafeActionExecutor, AutomationKillSwitch, CustomerIdentityStore — all
constructed fresh per test, never the real singletons/data files) or a
plain fixture dict shaped like Phase 37's own real
management_business_intelligence() output. No live Tally connection, no ML
training, no external integration anywhere in this file.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.action_center import service as ac
from agent_core.actions.action_types import ExecutionStatus, SafeActionType
from agent_core.actions.safe_action_executor import SafeActionExecutor
from agent_core.approval.approval_engine import ApprovalEngine
from agent_core.approval.approval_models import ApprovalState
from agent_core.customer_identity.matcher import CONFLICT as CONFLICT_STATUS, EXACT, REVIEW_REQUIRED
from agent_core.customer_identity.models import CanonicalCustomerRecord, ReviewCandidate
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.operations.kill_switch import AutomationKillSwitch


def _insight(
    insight_id="outstanding_cash_attention:1",
    category="OUTSTANDING_CASH_ATTENTION",
    title="High Overdue Amount",
    summary="Rs 5,00,000 is outstanding in the 90+ day aging buckets.",
    severity="HIGH",
    source_modules=None,
    evidence=None,
    data_quality="SUFFICIENT",
    existing_recommendation_reference=None,
):
    return {
        "insight_id": insight_id,
        "category": category,
        "title": title,
        "summary": summary,
        "severity": severity,
        "source_modules": source_modules or ["OutstandingAgent"],
        "evidence": evidence or {},
        "calculation_reason": "test",
        "data_quality": data_quality,
        "generated_at": "2026-09-18T00:00:00Z",
        "existing_recommendation_reference": existing_recommendation_reference,
    }


def _bi_result(insights):
    return {"what_needs_attention": insights, "insights": insights}


class _TmpDirMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _tmp_dir(self) -> str:
        d = tempfile.mkdtemp(dir=self._tmp.name)
        return d

    def _store(self) -> CustomerIdentityStore:
        return CustomerIdentityStore(store_dir=Path(self._tmp_dir()))

    def _engine(self) -> ApprovalEngine:
        return ApprovalEngine()

    def _kill_switch(self, active: bool = False) -> AutomationKillSwitch:
        ks = AutomationKillSwitch(state_dir=self._tmp_dir())
        if active:
            ks.activate("tester", "md", reason="test")
        return ks

    def _executor(self, engine, kill_switch=None) -> SafeActionExecutor:
        return SafeActionExecutor(engine=engine, record_dir=self._tmp_dir(), kill_switch=kill_switch or self._kill_switch())

    def _action_store(self):
        # Phase 39 — every ac.get_action_center/approve_action/reject_action/
        # execute_action call in this file must pass an isolated
        # ActionRecordStore; the default resolves to the REAL
        # data/agent_reports/action_center_records.json singleton.
        from agent_core.action_center.action_store import ActionRecordStore

        return ActionRecordStore(store_dir=Path(self._tmp_dir()))

    def _verified_customer(self, store: CustomerIdentityStore, name="Acme Ltd", normalized="acme ltd", canonical_id="cust-1"):
        record = CanonicalCustomerRecord(canonical_customer_id=canonical_id, display_name=name, normalized_customer_name=normalized, match_method=EXACT)
        store.save_canonical(record)
        return record


# ===========================================================================
# 1. Action generation from an existing BI insight
# ===========================================================================
class TestActionGenerationFromInsight(_TmpDirMixin, unittest.TestCase):
    def test_every_insight_gets_a_review_only_action(self):
        store = self._store()
        insights = [_insight(category="STOCK_ATTENTION", severity="MEDIUM")]
        intents = ac.generate_action_intents(_bi_result(insights), store=store)
        self.assertEqual(len(intents), 1)
        self.assertEqual(intents[0]["action_type"], "REVIEW_STOCK")
        self.assertEqual(intents[0]["execution_status"], "REVIEW_ONLY")
        self.assertEqual(intents[0]["related_page"], "/stock-intelligence")

    def test_all_required_fields_present(self):
        store = self._store()
        intents = ac.generate_action_intents(_bi_result([_insight()]), store=store)
        for field in (
            "action_id", "action_type", "title", "reason", "source_insight_id", "source_recommendation_id",
            "source_modules", "canonical_customer_id", "required_role", "risk_level", "approval_required",
            "execution_status", "created_at",
        ):
            self.assertIn(field, intents[0])

    def test_unknown_category_never_invents_an_action(self):
        store = self._store()
        intents = ac.generate_action_intents(_bi_result([_insight(category="SOME_FUTURE_CATEGORY")]), store=store)
        self.assertEqual(intents, [])

    def test_low_severity_never_gets_a_side_effect_action(self):
        store = self._store()
        intents = ac.generate_action_intents(_bi_result([_insight(category="CUSTOMER_ATTENTION", severity="LOW", evidence={"client": "Acme Ltd"})]), store=store)
        self.assertEqual(len(intents), 1)  # review-only only
        self.assertEqual(intents[0]["action_type"], "REVIEW_CUSTOMER")

    def test_stable_action_id_across_repeated_generation(self):
        store = self._store()
        first = ac.generate_action_intents(_bi_result([_insight()]), store=store)
        second = ac.generate_action_intents(_bi_result([_insight()]), store=store)
        self.assertEqual(first[0]["action_id"], second[0]["action_id"])


# ===========================================================================
# 2. Recommendation non-duplication
# ===========================================================================
class TestRecommendationNonDuplication(_TmpDirMixin, unittest.TestCase):
    def test_existing_recommendation_reference_carried_through_never_duplicated(self):
        store = self._store()
        ref = {"recommendation": "Review Acme Ltd", "source": "OutstandingAgent"}
        intents = ac.generate_action_intents(_bi_result([_insight(existing_recommendation_reference=ref)]), store=store)
        self.assertEqual(intents[0]["source_recommendation_reference"], ref)
        self.assertIsNotNone(intents[0]["source_recommendation_id"])

    def test_no_reference_is_none_not_fabricated(self):
        store = self._store()
        intents = ac.generate_action_intents(_bi_result([_insight(existing_recommendation_reference=None)]), store=store)
        self.assertIsNone(intents[0]["source_recommendation_reference"])
        self.assertIsNone(intents[0]["source_recommendation_id"])

    def test_module_never_imports_the_recommendation_feed_builder(self):
        import inspect

        source = inspect.getsource(ac)
        self.assertNotIn("build_recommendation_feed", source)


# ===========================================================================
# 3. REVIEW_ONLY behavior
# ===========================================================================
class TestReviewOnlyBehavior(_TmpDirMixin, unittest.TestCase):
    def test_review_only_action_cannot_be_approved(self):
        store = self._store()
        intent = ac.generate_action_intents(_bi_result([_insight(category="STOCK_ATTENTION", severity="LOW")]), store=store)[0]
        with self.assertRaises(ac.ReviewOnlyActionError):
            ac.approve_action(intent, "priya", "md", engine=self._engine(), action_store=self._action_store())

    def test_review_only_action_cannot_be_rejected(self):
        store = self._store()
        intent = ac.generate_action_intents(_bi_result([_insight(category="STOCK_ATTENTION", severity="LOW")]), store=store)[0]
        with self.assertRaises(ac.ReviewOnlyActionError):
            ac.reject_action(intent, "priya", "md", engine=self._engine(), action_store=self._action_store())

    def test_review_only_action_cannot_be_executed(self):
        store = self._store()
        intent = ac.generate_action_intents(_bi_result([_insight(category="STOCK_ATTENTION", severity="LOW")]), store=store)[0]
        with self.assertRaises(ac.ReviewOnlyActionError):
            ac.execute_action(intent, role="md", action_store=self._action_store())

    def test_review_only_status_never_implies_approval(self):
        store = self._store()
        result = ac.get_action_center(
            _bi_result([_insight(category="STOCK_ATTENTION", severity="LOW")]),
            role="md", store=store, engine=self._engine(), kill_switch=self._kill_switch(), action_store=self._action_store(),
        )
        review_action = result["actions"][0]
        self.assertEqual(review_action["execution_status"], "REVIEW_ONLY")
        self.assertFalse(review_action["approval_required"])
        self.assertIsNone(review_action["approval"])


# ===========================================================================
# 4. VERIFIED customer action
# ===========================================================================
class TestVerifiedCustomerAction(_TmpDirMixin, unittest.TestCase):
    def test_verified_customer_gets_a_contact_customer_action(self):
        store = self._store()
        self._verified_customer(store)
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intents = ac.generate_action_intents(_bi_result(insights), store=store)
        contact = [i for i in intents if i["action_type"] == "CONTACT_CUSTOMER"]
        self.assertEqual(len(contact), 1)
        self.assertEqual(contact[0]["canonical_customer_id"], "cust-1")
        self.assertEqual(contact[0]["customer_display_name"], "Acme Ltd")
        self.assertTrue(contact[0]["approval_required"])
        self.assertEqual(contact[0]["safe_action_type"], SafeActionType.GENERATE_FOLLOWUP_REMINDER.value)

    def test_contact_customer_title_never_implies_the_customer_was_actually_contacted(self):
        store = self._store()
        self._verified_customer(store)
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        self.assertIn("follow-up reminder", intent["title"].lower())
        self.assertNotIn("contacted", intent["title"].lower())

    def test_verified_customer_action_can_be_approved_and_executed(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        kill_switch = self._kill_switch(active=False)
        executor = self._executor(engine, kill_switch)
        action_store = self._action_store()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")

        approved = ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        self.assertEqual(approved["state"], "approved")

        executed = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(executed["execution_status"], "executed")


# ===========================================================================
# 5/6/7. Identity safety — MATCH_REVIEW_REQUIRED / CONFLICT / UNMATCHED
# ===========================================================================
class TestIdentitySafetyBlocking(_TmpDirMixin, unittest.TestCase):
    def _insights(self, name="Ambiguous Co"):
        return [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": name})]

    def test_match_review_required_never_gets_a_contact_customer_action(self):
        store = self._store()
        review = ReviewCandidate(
            review_id="rev-1", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id=None, similarity_score=0.8, status=REVIEW_REQUIRED,
        )
        store.save_review(review)
        intents = ac.generate_action_intents(_bi_result(self._insights()), store=store)
        self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents))
        self.assertTrue(any(i["action_type"] == "REVIEW_CUSTOMER" for i in intents))

    def test_conflict_never_gets_a_contact_customer_action(self):
        store = self._store()
        review = ReviewCandidate(
            review_id="rev-2", candidate_display_name="Ambiguous Co", candidate_normalized_name="ambiguous co",
            source_system="test", matched_canonical_id="cust-a", similarity_score=0.9, status=CONFLICT_STATUS,
            conflicting_canonical_id="cust-b",
        )
        store.save_review(review)
        intents = ac.generate_action_intents(_bi_result(self._insights()), store=store)
        self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents))

    def test_unmatched_never_gets_a_contact_customer_action(self):
        store = self._store()  # no canonical record, no review at all
        intents = ac.generate_action_intents(_bi_result(self._insights("Nobody Ever Seen Before Ltd")), store=store)
        self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents))
        self.assertTrue(any(i["action_type"] == "REVIEW_CUSTOMER" for i in intents))

    def test_never_fuzzy_matches_a_similar_but_not_identical_name(self):
        store = self._store()
        self._verified_customer(store, name="Acme Ltd", normalized="acme ltd", canonical_id="cust-1")
        # A near-miss name must NOT resolve to the real "Acme Ltd" record.
        intents = ac.generate_action_intents(_bi_result(self._insights("Acme Ltdd Pvt")), store=store)
        self.assertFalse(any(i["action_type"] == "CONTACT_CUSTOMER" for i in intents))


# ===========================================================================
# 8. MD authorization
# ===========================================================================
class TestAuthorization(_TmpDirMixin, unittest.TestCase):
    def test_get_action_center_rejects_non_md_role(self):
        store = self._store()
        with self.assertRaises(ac.UnauthorizedActionCenterError):
            ac.get_action_center(_bi_result([]), role="desk1", store=store, action_store=self._action_store())

    def test_approve_rejects_non_md_role(self):
        store = self._store()
        self._verified_customer(store)
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        from agent_core.approval.approval_engine import UnauthorizedApproverError

        with self.assertRaises(UnauthorizedApproverError):
            ac.approve_action(intent, "desk1.user", "desk1", engine=self._engine(), action_store=self._action_store())

    def test_execute_rejects_non_md_role(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        executor = self._executor(engine)
        action_store = self._action_store()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        result = ac.execute_action(intent, role="desk1", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(result["execution_status"], ExecutionStatus.NOT_APPROVED.value)


# ===========================================================================
# 9/10. Approval required before execution / rejected cannot execute
# ===========================================================================
class TestApprovalGatesExecution(_TmpDirMixin, unittest.TestCase):
    def _contact_customer_intent(self, store):
        self._verified_customer(store)
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        return next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")

    def test_execute_before_any_approval_is_refused(self):
        # No ApprovalRecord has ever been created for this action_id (the
        # user never called approve/reject) — SafeActionExecutor's own
        # existing check (no approval found at all) returns FAILED, the
        # distinct case from NOT_APPROVED (an approval exists but isn't
        # APPROVED yet — see test_rejected_action_cannot_execute below).
        store = self._store()
        engine = self._engine()
        executor = self._executor(engine)
        intent = self._contact_customer_intent(store)
        result = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=self._action_store())
        self.assertEqual(result["execution_status"], ExecutionStatus.FAILED.value)
        self.assertIn("no approval record found", result["error"])

    def test_rejected_action_cannot_execute(self):
        store = self._store()
        engine = self._engine()
        executor = self._executor(engine)
        action_store = self._action_store()
        intent = self._contact_customer_intent(store)
        ac.reject_action(intent, "priya", "md", engine=engine, action_store=action_store)
        result = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(result["execution_status"], ExecutionStatus.NOT_APPROVED.value)
        self.assertNotEqual(engine.get(intent["action_id"]).state, ApprovalState.EXECUTED)


# ===========================================================================
# 11. Kill Switch blocks execution
# ===========================================================================
class TestKillSwitchBlocksExecution(_TmpDirMixin, unittest.TestCase):
    def test_active_kill_switch_blocks_an_approved_execution(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        kill_switch = self._kill_switch(active=True)
        executor = self._executor(engine, kill_switch)
        action_store = self._action_store()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")

        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        result = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(result["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)
        # The side effect genuinely never happened — approval stays APPROVED, not EXECUTED.
        self.assertEqual(engine.get(intent["action_id"]).state, ApprovalState.APPROVED)

    def test_deactivating_the_switch_unblocks_a_previously_blocked_approved_action(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        kill_switch = self._kill_switch(active=True)
        executor = self._executor(engine, kill_switch)
        action_store = self._action_store()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        blocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(blocked["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)

        kill_switch.deactivate("priya", "md")
        unblocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(unblocked["execution_status"], ExecutionStatus.EXECUTED.value)


# ===========================================================================
# 12. Unsupported action cannot execute
# ===========================================================================
class TestUnsupportedActionCannotExecute(_TmpDirMixin, unittest.TestCase):
    def test_a_forbidden_safe_action_type_is_never_executable(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        executor = self._executor(engine)
        action_store = self._action_store()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = dict(next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER"))
        intent["safe_action_type"] = "TALLY_WRITES"  # a FORBIDDEN_ACTION_TYPES value
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        result = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(result["execution_status"], ExecutionStatus.FORBIDDEN.value)

    def test_review_only_action_type_is_structurally_never_sent_to_the_executor(self):
        # REVIEW_* action types never carry a safe_action_type at all —
        # execute_action() refuses them before the executor is even reached.
        store = self._store()
        intent = ac.generate_action_intents(_bi_result([_insight(category="STOCK_ATTENTION", severity="LOW")]), store=store)[0]
        self.assertIsNone(intent["safe_action_type"])


# ===========================================================================
# 13. Audit / activity logging
# ===========================================================================
class TestAuditLogging(unittest.TestCase):
    def test_router_log_helper_persists_a_well_formed_activity_log(self):
        from routers import action_center as router

        with patch("agent_core.integrations.activity_logging.persist_activity_log") as mock_persist:
            router._log("approve", "priya", "md", "act_123", "CONTACT_CUSTOMER", "PROPOSED", "approved", "test reason")
        mock_persist.assert_called_once()
        (log,), _kwargs = mock_persist.call_args
        self.assertEqual(log.agent_name, "action_center")
        self.assertEqual(log.trigger, "approve")
        self.assertIn("actor=priya", log.input_summary)
        self.assertIn("role=md", log.input_summary)
        self.assertIn("action_id=act_123", log.input_summary)
        self.assertIn("old_status=PROPOSED", log.input_summary)
        self.assertIn("new_status=approved", log.input_summary)

    def test_log_failure_never_raises(self):
        from routers import action_center as router

        with patch("agent_core.integrations.activity_logging.persist_activity_log", side_effect=OSError("disk full")):
            router._log("execute", "priya", "md", "act_123", "CONTACT_CUSTOMER", "APPROVED", "executed", "reason")  # must not raise


# ===========================================================================
# 14. Lifecycle transitions — thin mapping over the existing ApprovalState
# ===========================================================================
class TestLifecycleTransitions(_TmpDirMixin, unittest.TestCase):
    def test_no_approval_record_yet_is_proposed(self):
        store = self._store()
        self._verified_customer(store)
        engine = self._engine()
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        status, approval = ac._lifecycle_status(intent["action_id"], intent["approval_required"], engine=engine)
        self.assertEqual(status, "PROPOSED")
        self.assertIsNone(approval)

    def test_every_approval_state_maps_to_a_distinct_known_label(self):
        expected = {
            ApprovalState.PENDING: "PENDING_APPROVAL",
            ApprovalState.UNDER_REVIEW: "PENDING_APPROVAL",
            ApprovalState.APPROVED: "APPROVED",
            ApprovalState.EXECUTED: "EXECUTED",
            ApprovalState.REJECTED: "REJECTED",
            ApprovalState.EXPIRED: "CANCELLED",
            ApprovalState.FAILED: "FAILED",
        }
        store = self._store()
        self._verified_customer(store)
        insights = [_insight(category="CUSTOMER_ATTENTION", severity="CRITICAL", evidence={"client": "Acme Ltd"})]
        intent = next(i for i in ac.generate_action_intents(_bi_result(insights), store=store) if i["action_type"] == "CONTACT_CUSTOMER")
        for state, label in expected.items():
            engine = self._engine()
            record = engine.create(ac._build_candidate(intent))
            record.state = state
            status, _ = ac._lifecycle_status(intent["action_id"], intent["approval_required"], engine=engine)
            self.assertEqual(status, label, f"{state} should map to {label}")


# ===========================================================================
# 15. Learning semantics remain unchanged
# ===========================================================================
class TestLearningSemanticsUnchanged(unittest.TestCase):
    def test_module_never_touches_the_learning_package(self):
        import inspect

        source = inspect.getsource(ac)
        self.assertNotIn("agent_core.learning", source)
        self.assertNotIn("outcome_status", source)
        self.assertNotIn("SUCCESS", source)


if __name__ == "__main__":
    unittest.main()
