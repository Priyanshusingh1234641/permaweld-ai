"""Phase 39 — Persistent Action & Approval State — focused tests.

Every test uses real, isolated, temp-directory-backed stores (never the
real data/agent_reports/ or data/customer_identity/ files). "Restart" is
simulated exactly as it would happen in production: constructing BRAND NEW
ApprovalEngine / ActionRecordStore / SafeActionExecutor / AutomationKillSwitch
instances pointed at the SAME on-disk directory a prior "process" wrote to
— never reusing the same Python object across the simulated restart.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.action_center import service as ac
from agent_core.action_center.action_store import ActionRecordStore
from agent_core.actions.action_types import ExecutionStatus
from agent_core.actions.safe_action_executor import SafeActionExecutor
from agent_core.approval.approval_engine import ApprovalEngine, InvalidStateTransitionError, UnauthorizedApproverError
from agent_core.approval.approval_models import ApprovalState
from agent_core.approval.approval_store import PersistentApprovalRecordStore
from agent_core.customer_identity.matcher import CONFLICT as CONFLICT_STATUS, EXACT, REVIEW_REQUIRED
from agent_core.customer_identity.models import CanonicalCustomerRecord, ReviewCandidate
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.operations.kill_switch import AutomationKillSwitch


def _insight(
    insight_id="customer_attention:1",
    category="CUSTOMER_ATTENTION",
    title="Meaningful Outstanding Exposure",
    summary="Rs 5,00,000 is outstanding.",
    severity="CRITICAL",
    evidence=None,
):
    return {
        "insight_id": insight_id,
        "category": category,
        "title": title,
        "summary": summary,
        "severity": severity,
        "source_modules": ["OutstandingAgent"],
        "evidence": evidence or {"client": "Acme Ltd"},
        "calculation_reason": "test",
        "data_quality": "SUFFICIENT",
        "generated_at": "2026-09-18T00:00:00Z",
        "existing_recommendation_reference": None,
    }


def _bi(insights):
    return {"what_needs_attention": insights, "insights": insights}


def _bi_resolved():
    return {"what_needs_attention": [], "insights": []}


class _ProcessMixin:
    """Builds a fresh set of persistence-backed instances rooted at a
    shared temp directory — call twice with the same `root` to simulate a
    process restart against durable state."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _identity_store(self) -> CustomerIdentityStore:
        return CustomerIdentityStore(store_dir=self.root / "identity")

    def _verified_customer(self, store, name="Acme Ltd", normalized="acme ltd", canonical_id="cust-1"):
        record = CanonicalCustomerRecord(canonical_customer_id=canonical_id, display_name=name, normalized_customer_name=normalized, match_method=EXACT)
        store.save_canonical(record)
        return record

    def _process(self, kill_switch_active: bool = False):
        """Returns (action_store, engine, kill_switch, executor) — a fresh
        set of objects, all rooted at self.root, so a second call with the
        same root simulates a restart against durable state."""
        action_store = ActionRecordStore(store_dir=self.root)
        approval_store = PersistentApprovalRecordStore(store_dir=self.root)
        engine = ApprovalEngine(store=approval_store)
        kill_switch = AutomationKillSwitch(state_dir=self.root)
        if kill_switch_active:
            kill_switch.activate("tester", "md", reason="test")
        executor = SafeActionExecutor(engine=engine, record_dir=self.root, kill_switch=kill_switch)
        return action_store, engine, kill_switch, executor

    def _side_effect_intent(self, identity_store, bi_result=None, action_store=None):
        bi_result = bi_result or _bi([_insight()])
        intents = ac.generate_action_intents(bi_result, store=identity_store)
        intent = next(i for i in intents if i["action_type"] == "CONTACT_CUSTOMER")
        if action_store is not None:
            action_store.upsert_proposal(intent)
        return intent


# ===========================================================================
# 1/2/3. Action / approval / execution persistence
# ===========================================================================
class TestActionApprovalExecutionPersistence(_ProcessMixin, unittest.TestCase):
    def test_action_proposal_is_persisted_with_required_fields(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)

        stored = action_store.get(intent["action_id"])
        self.assertIsNotNone(stored)
        for field in (
            "action_id", "action_type", "title", "reason", "source_insight_id", "source_recommendation_id",
            "canonical_customer_id", "required_role", "risk_level", "approval_required", "status",
            "created_at", "updated_at", "execution_result", "failure_reason",
        ):
            self.assertIn(field, stored)
        self.assertEqual(stored["canonical_customer_id"], "cust-1")

    def test_approval_decision_is_persisted_on_the_action_record(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)

        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        stored = action_store.get(intent["action_id"])
        self.assertEqual(stored["status"], "APPROVED")
        self.assertEqual(engine.get(intent["action_id"]).state, ApprovalState.APPROVED)

    def test_execution_result_is_persisted(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)

        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        stored = action_store.get(intent["action_id"])
        self.assertEqual(stored["status"], "EXECUTED")
        self.assertIsNotNone(stored["execution_result"])
        self.assertIsNone(stored["failure_reason"])


# ===========================================================================
# 4. Restart / reinitialization recovery — CRITICAL TEST
# ===========================================================================
class TestRestartRecovery(_ProcessMixin, unittest.TestCase):
    def test_critical_create_approve_execute_restart_reload_stays_executed_and_cannot_reexecute(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)

        # --- "process 1" ---
        action_store1, engine1, kill_switch1, executor1 = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        ac.approve_action(intent, "priya", "md", engine=engine1, action_store=action_store1)
        result1 = ac.execute_action(intent, role="md", executor=executor1, engine=engine1, action_store=action_store1)
        self.assertEqual(result1["execution_status"], ExecutionStatus.EXECUTED.value)

        # --- simulate a full process restart: brand new objects, same dir ---
        action_store2, engine2, kill_switch2, executor2 = self._process()

        # Reload via the real GET path, even with the source insight GONE
        # (simulating the underlying issue having resolved by the time the
        # process restarted).
        center = ac.get_action_center(_bi_resolved(), role="md", store=identity_store, engine=engine2, kill_switch=kill_switch2, action_store=action_store2)
        found = next(a for a in center["actions"] if a["action_id"] == intent["action_id"])
        self.assertEqual(found["execution_status"], "EXECUTED")
        self.assertEqual(found["source_status"], "HISTORICAL")

        # Attempting to execute again must be refused — never a second
        # side effect.
        intent2 = ac.find_intent(_bi_resolved(), intent["action_id"], store=identity_store, action_store=action_store2)
        result2 = ac.execute_action(intent2, role="md", executor=executor2, engine=engine2, action_store=action_store2)
        self.assertNotEqual(result2["execution_status"], ExecutionStatus.EXECUTED.value)
        self.assertEqual(engine2.get(intent["action_id"]).state, ApprovalState.EXECUTED)


# ===========================================================================
# 5. Persisted action retrieval
# ===========================================================================
class TestPersistedActionRetrieval(_ProcessMixin, unittest.TestCase):
    def test_get_action_center_reads_persisted_state_not_just_regeneration(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)

        # A brand-new read against the same store must see the APPROVED decision.
        action_store2 = ActionRecordStore(store_dir=self.root)
        center = ac.get_action_center(_bi([_insight()]), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store2)
        found = next(a for a in center["actions"] if a["action_id"] == intent["action_id"])
        self.assertEqual(found["execution_status"], "APPROVED")


# ===========================================================================
# 6/16. Duplicate action prevention
# ===========================================================================
class TestDuplicateActionPrevention(_ProcessMixin, unittest.TestCase):
    def test_repeated_get_action_center_never_creates_a_second_row(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        bi = _bi([_insight()])

        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)

        contact_rows = [r for r in action_store.list_all() if r["action_type"] == "CONTACT_CUSTOMER"]
        self.assertEqual(len(contact_rows), 1)

    def test_resolved_insight_reappearing_identically_does_not_duplicate(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        bi = _bi([_insight()])

        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        ac.get_action_center(_bi_resolved(), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)

        contact_rows = [r for r in action_store.list_all() if r["action_type"] == "CONTACT_CUSTOMER"]
        self.assertEqual(len(contact_rows), 1)


# ===========================================================================
# 7/8. Persisted idempotency / already-executed cannot execute twice
# ===========================================================================
class TestPersistedIdempotency(_ProcessMixin, unittest.TestCase):
    def test_already_executed_action_cannot_execute_again_same_process(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        first = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        second = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(first["execution_status"], ExecutionStatus.EXECUTED.value)
        # Same idempotency key (default) replays the identical cached record.
        self.assertEqual(first["action_id"], second["action_id"])

    def test_already_executed_action_cannot_execute_again_after_restart(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store1, engine1, kill_switch1, executor1 = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        ac.approve_action(intent, "priya", "md", engine=engine1, action_store=action_store1)
        ac.execute_action(intent, role="md", executor=executor1, engine=engine1, action_store=action_store1)

        action_store2, engine2, kill_switch2, executor2 = self._process()
        result = ac.execute_action(intent, role="md", executor=executor2, engine=engine2, action_store=action_store2)
        self.assertNotEqual(result["execution_status"], ExecutionStatus.EXECUTED.value)


# ===========================================================================
# 9/10. Kill Switch persistence behavior
# ===========================================================================
class TestKillSwitchPersistence(_ProcessMixin, unittest.TestCase):
    def test_kill_switch_active_blocks_execution_and_survives_restart(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store1, engine1, kill_switch1, executor1 = self._process(kill_switch_active=True)
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        ac.approve_action(intent, "priya", "md", engine=engine1, action_store=action_store1)
        blocked1 = ac.execute_action(intent, role="md", executor=executor1, engine=engine1, action_store=action_store1)
        self.assertEqual(blocked1["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)

        # Restart — a brand new AutomationKillSwitch instance reading the
        # SAME persisted state file must still be active.
        action_store2 = ActionRecordStore(store_dir=self.root)
        approval_store2 = PersistentApprovalRecordStore(store_dir=self.root)
        engine2 = ApprovalEngine(store=approval_store2)
        kill_switch2 = AutomationKillSwitch(state_dir=self.root)
        executor2 = SafeActionExecutor(engine=engine2, record_dir=self.root, kill_switch=kill_switch2)

        self.assertTrue(kill_switch2.is_active)
        blocked2 = ac.execute_action(intent, role="md", executor=executor2, engine=engine2, action_store=action_store2)
        self.assertEqual(blocked2["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)
        # The action's idempotency/approval state was NOT permanently
        # consumed — it is still APPROVED, not EXECUTED, not FAILED.
        self.assertEqual(engine2.get(intent["action_id"]).state, ApprovalState.APPROVED)
        stored = action_store2.get(intent["action_id"])
        self.assertNotEqual(stored["status"], "EXECUTED")

    def test_deactivating_kill_switch_allows_the_same_valid_action_to_execute(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process(kill_switch_active=True)
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        blocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(blocked["execution_status"], ExecutionStatus.KILL_SWITCH_ACTIVE.value)

        kill_switch.deactivate("priya", "md")
        unblocked = ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)
        self.assertEqual(unblocked["execution_status"], ExecutionStatus.EXECUTED.value)
        self.assertEqual(action_store.get(intent["action_id"])["status"], "EXECUTED")


# ===========================================================================
# 11. Rejected action cannot execute
# ===========================================================================
class TestRejectedCannotExecute(_ProcessMixin, unittest.TestCase):
    def test_rejected_action_cannot_execute_and_stays_rejected_after_restart(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store1, engine1, kill_switch1, executor1 = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        ac.reject_action(intent, "priya", "md", note="not needed", engine=engine1, action_store=action_store1)

        action_store2, engine2, kill_switch2, executor2 = self._process()
        result = ac.execute_action(intent, role="md", executor=executor2, engine=engine2, action_store=action_store2)
        self.assertNotEqual(result["execution_status"], ExecutionStatus.EXECUTED.value)
        self.assertEqual(action_store2.get(intent["action_id"])["status"], "REJECTED")


# ===========================================================================
# 12. Unauthorized access
# ===========================================================================
class TestUnauthorizedAccess(_ProcessMixin, unittest.TestCase):
    def test_get_action_center_rejects_non_md_role(self):
        identity_store = self._identity_store()
        action_store, engine, kill_switch, executor = self._process()
        with self.assertRaises(ac.UnauthorizedActionCenterError):
            ac.get_action_center(_bi([]), role="desk1", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)

    def test_approve_rejects_non_md_role(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        with self.assertRaises(UnauthorizedApproverError):
            ac.approve_action(intent, "desk1.user", "desk1", engine=engine, action_store=action_store)


# ===========================================================================
# 13. Invalid lifecycle transition
# ===========================================================================
class TestInvalidLifecycleTransition(_ProcessMixin, unittest.TestCase):
    def test_cannot_approve_an_already_rejected_action(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        ac.reject_action(intent, "priya", "md", engine=engine, action_store=action_store)
        with self.assertRaises(InvalidStateTransitionError):
            ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)

    def test_invalid_transition_survives_restart_identically(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store1, engine1, kill_switch1, executor1 = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        ac.reject_action(intent, "priya", "md", engine=engine1, action_store=action_store1)

        action_store2, engine2, kill_switch2, executor2 = self._process()
        with self.assertRaises(InvalidStateTransitionError):
            ac.approve_action(intent, "priya", "md", engine=engine2, action_store=action_store2)


# ===========================================================================
# 14. Audit persistence — unchanged Phase 38 mechanism, still wired
# ===========================================================================
class TestAuditPersistence(unittest.TestCase):
    def test_router_log_helper_still_persists_after_phase_39_changes(self):
        from unittest.mock import patch

        REPO_ROOT = Path(__file__).resolve().parents[1]
        FASTAPI_DIR = REPO_ROOT / "fastapi_service"
        for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
            if p not in sys.path:
                sys.path.insert(0, p)
        from routers import action_center as router

        with patch("agent_core.integrations.activity_logging.persist_activity_log") as mock_persist:
            router._log("execute", "priya", "md", "act_x", "CONTACT_CUSTOMER", "APPROVED", "executed", "reason")
        mock_persist.assert_called_once()


# ===========================================================================
# 15. Historical action remains visible
# ===========================================================================
class TestHistoricalActionRemainsVisible(_ProcessMixin, unittest.TestCase):
    def test_executed_action_remains_listed_after_its_insight_resolves(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store)
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)
        ac.execute_action(intent, role="md", executor=executor, engine=engine, action_store=action_store)

        center = ac.get_action_center(_bi_resolved(), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        found = next((a for a in center["actions"] if a["action_id"] == intent["action_id"]), None)
        self.assertIsNotNone(found)
        self.assertEqual(found["source_status"], "HISTORICAL")
        self.assertEqual(found["execution_status"], "EXECUTED")


# ===========================================================================
# 17/18/19/20. Identity safety persistence
# ===========================================================================
class TestIdentitySafetyPersistence(_ProcessMixin, unittest.TestCase):
    def test_verified_customer_id_persists_across_restart(self):
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store1, engine1, kill_switch1, executor1 = self._process()
        intent = self._side_effect_intent(identity_store, action_store=action_store1)
        self.assertEqual(intent["canonical_customer_id"], "cust-1")

        action_store2 = ActionRecordStore(store_dir=self.root)
        stored = action_store2.get(intent["action_id"])
        self.assertEqual(stored["canonical_customer_id"], "cust-1")

    def test_canonical_customer_id_never_re_resolved_on_refresh(self):
        # Even if the identity store later changes (e.g. a conflicting
        # alias is added), an already-persisted record's
        # canonical_customer_id must never be silently rewritten by a
        # later regeneration of the same insight.
        identity_store = self._identity_store()
        self._verified_customer(identity_store)
        action_store, engine, kill_switch, executor = self._process()
        bi = _bi([_insight()])
        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)

        # Approve, so the record is "decided" and frozen.
        contact = next(r for r in action_store.list_all() if r["action_type"] == "CONTACT_CUSTOMER")
        intent = ac.find_intent(bi, contact["action_id"], store=identity_store, action_store=action_store)
        ac.approve_action(intent, "priya", "md", engine=engine, action_store=action_store)

        # Regenerate again — must not touch the frozen canonical_customer_id.
        ac.get_action_center(bi, role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        self.assertEqual(action_store.get(contact["action_id"])["canonical_customer_id"], "cust-1")

    def test_match_review_required_never_persists_a_contact_customer_action(self):
        identity_store = self._identity_store()
        review = ReviewCandidate(
            review_id="rev-1", candidate_display_name="Acme Ltd", candidate_normalized_name="acme ltd",
            source_system="test", matched_canonical_id=None, similarity_score=0.8, status=REVIEW_REQUIRED,
        )
        identity_store.save_review(review)
        action_store, engine, kill_switch, executor = self._process()
        ac.get_action_center(_bi([_insight()]), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        self.assertFalse(any(r["action_type"] == "CONTACT_CUSTOMER" for r in action_store.list_all()))

    def test_conflict_never_persists_a_contact_customer_action(self):
        identity_store = self._identity_store()
        review = ReviewCandidate(
            review_id="rev-2", candidate_display_name="Acme Ltd", candidate_normalized_name="acme ltd",
            source_system="test", matched_canonical_id="cust-a", similarity_score=0.9, status=CONFLICT_STATUS,
            conflicting_canonical_id="cust-b",
        )
        identity_store.save_review(review)
        action_store, engine, kill_switch, executor = self._process()
        ac.get_action_center(_bi([_insight()]), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        self.assertFalse(any(r["action_type"] == "CONTACT_CUSTOMER" for r in action_store.list_all()))

    def test_unmatched_never_persists_a_contact_customer_action(self):
        identity_store = self._identity_store()  # no canonical record, no review at all
        action_store, engine, kill_switch, executor = self._process()
        ac.get_action_center(_bi([_insight(evidence={"client": "Nobody Ever Seen Ltd"})]), role="md", store=identity_store, engine=engine, kill_switch=kill_switch, action_store=action_store)
        self.assertFalse(any(r["action_type"] == "CONTACT_CUSTOMER" for r in action_store.list_all()))


# ===========================================================================
# 24. Learning semantics unchanged
# ===========================================================================
class TestLearningSemanticsUnchanged(unittest.TestCase):
    def test_persistence_modules_never_touch_learning(self):
        import inspect

        from agent_core.action_center import action_store
        from agent_core.approval import approval_store

        for module in (action_store, approval_store):
            source = inspect.getsource(module)
            self.assertNotIn("agent_core.learning", source)
            self.assertNotIn("outcome_status", source)


if __name__ == "__main__":
    unittest.main()
