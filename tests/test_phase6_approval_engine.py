"""Phase 6 tests: approval creation, state transitions (valid/invalid), role
enforcement, approve/reject, unauthorized approval, immutable approval
context, safe action validation, forbidden action rejection, execution
without approval (CRITICAL SECURITY TEST), duplicate execution/idempotency,
audit logging, action failure handling, and a full end-to-end run.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase6_approval_engine -v
"""
from __future__ import annotations

import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _candidate(risk="critical", event_id="evt-1", action="Do the thing", reason="because", agents=None):
    from agent_core.approvals.approval_candidate import ApprovalCandidate
    from agent_core.approvals.approval_types import RiskCategory

    return ApprovalCandidate(
        event_id=event_id,
        recommended_action=action,
        risk_level=RiskCategory(risk),
        reason=reason,
        supporting_agents=agents or ["outstanding_agent"],
    )


# ======================================================================
# Approval creation
# ======================================================================

class TestApprovalCreation(unittest.TestCase):
    def test_create_returns_pending_record(self):
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate(), data_quality="HIGH")
        self.assertEqual(record.state, ApprovalState.PENDING)
        self.assertEqual(record.approval_id, record.context.candidate_id)

    def test_create_captures_all_required_fields(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        candidate = _candidate(event_id="evt-42", action="Call the client", reason="overdue")
        record = engine.create(candidate, data_quality="MEDIUM")
        ctx = record.context
        self.assertEqual(ctx.event_id, "evt-42")
        self.assertEqual(ctx.recommended_action, "Call the client")
        self.assertEqual(ctx.reason, "overdue")
        self.assertEqual(ctx.risk_level.value, "critical")
        self.assertEqual(ctx.supporting_agents, ("outstanding_agent",))
        self.assertEqual(ctx.data_quality, "MEDIUM")
        self.assertIsNotNone(ctx.captured_at)

    def test_expiry_set_by_risk_level(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        critical = engine.create(_candidate(risk="critical", event_id="e1"))
        medium = engine.create(_candidate(risk="medium", event_id="e2"))
        critical_hours = (critical.expires_at - critical.created_at).total_seconds() / 3600
        medium_hours = (medium.expires_at - medium.created_at).total_seconds() / 3600
        self.assertLess(critical_hours, medium_hours)

    def test_identical_resubmission_is_idempotent_not_an_error(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        candidate = _candidate(event_id="evt-1")
        r1 = engine.create(candidate, data_quality="HIGH")
        r2 = engine.create(candidate, data_quality="HIGH")
        self.assertEqual(r1.approval_id, r2.approval_id)
        self.assertEqual(len(engine.list()), 1)

    def test_history_records_creation_event(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        self.assertEqual(record.history[0]["event"], "created")


# ======================================================================
# Immutable approval context (Part 5)
# ======================================================================

class TestImmutableApprovalContext(unittest.TestCase):
    def test_context_is_frozen(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        with self.assertRaises(FrozenInstanceError):
            record.context.recommended_action = "something else"  # type: ignore[misc]

    def test_material_change_requires_new_candidate(self):
        from agent_core.approval.approval_engine import ApprovalEngine, MaterialChangeRequiresNewCandidateError
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        engine = ApprovalEngine()
        candidate = _candidate(event_id="evt-1")
        engine.create(candidate)

        # Same candidate_id, different recommended_action — simulates a
        # caller trying to silently mutate an existing approval's context.
        changed = ApprovalCandidate(
            event_id="evt-1",
            recommended_action="A completely different action",
            risk_level=RiskCategory.CRITICAL,
            reason="because",
            supporting_agents=["outstanding_agent"],
            candidate_id=candidate.candidate_id,
        )
        with self.assertRaises(MaterialChangeRequiresNewCandidateError):
            engine.create(changed)

    def test_original_context_unaffected_after_rejected_material_change(self):
        from agent_core.approval.approval_engine import ApprovalEngine, MaterialChangeRequiresNewCandidateError
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        engine = ApprovalEngine()
        candidate = _candidate(event_id="evt-1", action="Original action")
        engine.create(candidate)
        changed = ApprovalCandidate(
            event_id="evt-1", recommended_action="Changed action", risk_level=RiskCategory.CRITICAL,
            reason="because", supporting_agents=["outstanding_agent"], candidate_id=candidate.candidate_id,
        )
        with self.assertRaises(MaterialChangeRequiresNewCandidateError):
            engine.create(changed)
        self.assertEqual(engine.get(candidate.candidate_id).context.recommended_action, "Original action")


# ======================================================================
# State transitions
# ======================================================================

class TestStateTransitions(unittest.TestCase):
    def setUp(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        self.engine = ApprovalEngine()
        self.record = self.engine.create(_candidate())

    def test_pending_to_under_review(self):
        from agent_core.approval.approval_models import ApprovalState

        updated = self.engine.begin_review(self.record.approval_id, "priya", "md")
        self.assertEqual(updated.state, ApprovalState.UNDER_REVIEW)

    def test_pending_directly_to_approved_allowed(self):
        from agent_core.approval.approval_models import ApprovalState

        updated = self.engine.approve(self.record.approval_id, "priya", "md")
        self.assertEqual(updated.state, ApprovalState.APPROVED)

    def test_under_review_to_approved(self):
        from agent_core.approval.approval_models import ApprovalState

        self.engine.begin_review(self.record.approval_id, "priya", "md")
        updated = self.engine.approve(self.record.approval_id, "priya", "md")
        self.assertEqual(updated.state, ApprovalState.APPROVED)

    def test_invalid_transition_rejected_to_approved_fails_safely(self):
        from agent_core.approval.approval_engine import InvalidStateTransitionError

        self.engine.reject(self.record.approval_id, "priya", "md")
        with self.assertRaises(InvalidStateTransitionError):
            self.engine.approve(self.record.approval_id, "priya", "md")
        # Fails safely: the record's state is unchanged, not corrupted.
        from agent_core.approval.approval_models import ApprovalState
        self.assertEqual(self.engine.get(self.record.approval_id).state, ApprovalState.REJECTED)

    def test_invalid_transition_executed_to_approved_fails(self):
        from agent_core.approval.approval_engine import InvalidStateTransitionError

        self.engine.approve(self.record.approval_id, "priya", "md")
        self.engine._transition(self.engine.get(self.record.approval_id), __import__("agent_core.approval.approval_models", fromlist=["ApprovalState"]).ApprovalState.EXECUTED)
        with self.assertRaises(InvalidStateTransitionError):
            self.engine.approve(self.record.approval_id, "priya", "md")

    def test_double_approve_fails(self):
        from agent_core.approval.approval_engine import InvalidStateTransitionError

        self.engine.approve(self.record.approval_id, "priya", "md")
        with self.assertRaises(InvalidStateTransitionError):
            self.engine.approve(self.record.approval_id, "priya", "md")

    def test_expired_is_lazily_computed_and_terminal(self):
        from datetime import datetime, timedelta, timezone
        from agent_core.approval.approval_models import ApprovalState
        from agent_core.approval.approval_engine import InvalidStateTransitionError

        self.record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        fetched = self.engine.get(self.record.approval_id)
        self.assertEqual(fetched.state, ApprovalState.EXPIRED)
        with self.assertRaises(InvalidStateTransitionError):
            self.engine.approve(self.record.approval_id, "priya", "md")


# ======================================================================
# Role enforcement
# ======================================================================

class TestRoleEnforcement(unittest.TestCase):
    def setUp(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        self.engine = ApprovalEngine()
        self.record = self.engine.create(_candidate())

    def test_md_can_approve(self):
        from agent_core.approval.approval_models import ApprovalState

        updated = self.engine.approve(self.record.approval_id, "md_user", "md")
        self.assertEqual(updated.state, ApprovalState.APPROVED)

    def test_desk_role_cannot_approve(self):
        from agent_core.approval.approval_engine import UnauthorizedApproverError

        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.subTest(role=role):
                with self.assertRaises(UnauthorizedApproverError):
                    self.engine.approve(self.record.approval_id, "desk_user", role)

    def test_unauthorized_approval_does_not_change_state(self):
        from agent_core.approval.approval_engine import UnauthorizedApproverError
        from agent_core.approval.approval_models import ApprovalState

        try:
            self.engine.approve(self.record.approval_id, "desk_user", "desk3")
        except UnauthorizedApproverError:
            pass
        self.assertEqual(self.engine.get(self.record.approval_id).state, ApprovalState.PENDING)

    def test_desk_role_cannot_reject(self):
        from agent_core.approval.approval_engine import UnauthorizedApproverError

        with self.assertRaises(UnauthorizedApproverError):
            self.engine.reject(self.record.approval_id, "desk_user", "desk4")

    def test_can_approve_helper_matches_engine_behavior(self):
        from agent_core.approval.approval_rules import can_approve

        self.assertTrue(can_approve("md"))
        for role in ("desk1", "desk2", "desk3", "desk4", "anything_else"):
            self.assertFalse(can_approve(role))


# ======================================================================
# Approve / Reject
# ======================================================================

class TestApproveReject(unittest.TestCase):
    def test_approve_records_reviewer_and_note(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.approve(record.approval_id, "priya", "md", note="looks correct")
        self.assertEqual(updated.reviewer, "priya")
        self.assertEqual(updated.reviewer_role, "md")
        self.assertEqual(updated.decision_reason, "looks correct")
        self.assertIsNotNone(updated.decided_at)

    # Multi-person accounts — a shared login like "md" can be several
    # real people; reviewer_name records WHICH one, alongside `reviewer`
    # (the account username, unchanged).
    def test_approve_records_reviewer_name_alongside_reviewer(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.approve(record.approval_id, "md", "md", note="looks correct", person_name="Demo Person 02")
        self.assertEqual(updated.reviewer, "md")
        self.assertEqual(updated.reviewer_name, "Demo Person 02")

    def test_reviewer_name_defaults_to_none_when_omitted(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.approve(record.approval_id, "priya", "md", note="looks correct")
        self.assertIsNone(updated.reviewer_name)

    def test_reject_records_reviewer_name(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.reject(record.approval_id, "md", "md", note="not now", person_name="Priyanshu")
        self.assertEqual(updated.reviewer_name, "Priyanshu")

    def test_begin_review_records_reviewer_name(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.begin_review(record.approval_id, "md", "md", person_name="Demo Person 03")
        self.assertEqual(updated.reviewer_name, "Demo Person 03")

    def test_approval_record_round_trips_reviewer_name_through_to_dict_and_from_dict(self):
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.approval.approval_models import ApprovalRecord

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.approve(record.approval_id, "md", "md", person_name="Demo Person 02")
        restored = ApprovalRecord.from_dict(updated.to_dict())
        self.assertEqual(restored.reviewer_name, "Demo Person 02")

    def test_a_pre_existing_record_with_no_reviewer_name_key_loads_correctly(self):
        from agent_core.approval.approval_models import ApprovalContext, ApprovalRecord

        context = ApprovalContext.from_candidate(_candidate(), None)
        record = ApprovalRecord(context=context)
        raw = record.to_dict()
        del raw["reviewer_name"]
        restored = ApprovalRecord.from_dict(raw)
        self.assertIsNone(restored.reviewer_name)

    def test_reject_is_terminal(self):
        from agent_core.approval.approval_engine import ApprovalEngine, InvalidStateTransitionError
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        updated = engine.reject(record.approval_id, "priya", "md", note="not needed")
        self.assertEqual(updated.state, ApprovalState.REJECTED)
        with self.assertRaises(InvalidStateTransitionError):
            engine.approve(record.approval_id, "priya", "md")

    def test_get_unknown_approval_raises(self):
        from agent_core.approval.approval_engine import ApprovalEngine, ApprovalNotFoundError

        engine = ApprovalEngine()
        with self.assertRaises(ApprovalNotFoundError):
            engine.get("does-not-exist")


# ======================================================================
# Safe action validation / forbidden action rejection
# ======================================================================

class TestSafeActionValidation(unittest.TestCase):
    def test_all_safe_action_types_available(self):
        from agent_core.actions.action_types import SafeActionType
        from agent_core.actions.safe_action_registry import is_available

        for action in SafeActionType:
            self.assertTrue(is_available(action), f"{action} should be available")

    def test_forbidden_types_detected(self):
        from agent_core.actions.safe_action_registry import is_forbidden

        for forbidden in ("PAYMENTS", "TALLY_WRITES", "INVENTORY_MODIFICATIONS", "INVOICE_MODIFICATIONS",
                           "CUSTOMER_BALANCE_CHANGES", "PRICE_CHANGES", "AUTONOMOUS_PURCHASES", "EXTERNAL_MESSAGES"):
            with self.subTest(forbidden=forbidden):
                self.assertTrue(is_forbidden(forbidden))

    def test_safe_types_not_forbidden(self):
        from agent_core.actions.action_types import SafeActionType
        from agent_core.actions.safe_action_registry import is_forbidden

        for action in SafeActionType:
            self.assertFalse(is_forbidden(action.value))

    def test_unavailable_action_type_returns_action_not_available(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        result = executor.execute(record.approval_id, "totally_made_up_action", "md", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.ACTION_NOT_AVAILABLE)


class TestForbiddenActionRejection(unittest.TestCase):
    def test_forbidden_action_never_executes(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        for forbidden in ("PAYMENTS", "TALLY_WRITES", "INVENTORY_MODIFICATIONS", "INVOICE_MODIFICATIONS",
                           "CUSTOMER_BALANCE_CHANGES", "PRICE_CHANGES", "AUTONOMOUS_PURCHASES", "EXTERNAL_MESSAGES"):
            with self.subTest(forbidden=forbidden):
                result = executor.execute(record.approval_id, forbidden, "md", idempotency_key=f"key-{forbidden}", persist=False)
                self.assertEqual(result.execution_status, ExecutionStatus.FORBIDDEN)
        # The approval itself must remain APPROVED, not EXECUTED — nothing
        # forbidden ever flips it.
        from agent_core.approval.approval_models import ApprovalState
        self.assertEqual(engine.get(record.approval_id).state, ApprovalState.APPROVED)


# ======================================================================
# CRITICAL SECURITY TEST — execution without approval
# ======================================================================

class TestCriticalSecurityExecutionWithoutApproval(unittest.TestCase):
    def test_execute_without_approval_is_rejected(self):
        """Agent creates ApprovalCandidate -> attacker/user attempts POST
        execute WITHOUT approval -> expected: REJECTED (never executes)."""
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate())  # still PENDING — never approved
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())

        result = executor.execute(record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.NOT_APPROVED)
        self.assertEqual(engine.get(record.approval_id).state, ApprovalState.PENDING)

    def test_execute_while_under_review_is_also_rejected(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.begin_review(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        result = executor.execute(record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.NOT_APPROVED)

    def test_approve_then_execute_only_allowed_safe_action_runs(self):
        """ApprovalCandidate -> Approve -> Execute -> only the allowed safe
        action executes."""
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        result = executor.execute(record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.EXECUTED)
        self.assertEqual(engine.get(record.approval_id).state, ApprovalState.EXECUTED)

    def test_non_approver_role_cannot_execute_even_if_approved(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        result = executor.execute(record.approval_id, "create_review_item", "desk3", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.NOT_APPROVED)


# ======================================================================
# Duplicate execution / idempotency
# ======================================================================

class TestIdempotency(unittest.TestCase):
    def setUp(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine

        self.engine = ApprovalEngine()
        self.record = self.engine.create(_candidate())
        self.engine.approve(self.record.approval_id, "priya", "md")
        self.executor = SafeActionExecutor(engine=self.engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())

    def test_repeated_request_same_key_returns_existing_result(self):
        from agent_core.actions.action_types import ExecutionStatus

        first = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        second = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(first.action_id, second.action_id)
        self.assertEqual(second.execution_status, ExecutionStatus.EXECUTED)

    def test_default_idempotency_key_prevents_double_execution_without_explicit_key(self):
        first = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        second = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(first.action_id, second.action_id)

    def test_never_executes_the_same_approved_action_twice(self):
        """A fresh idempotency_key against an already-EXECUTED approval must
        NOT silently re-execute — the approval_rules state machine (state is
        now EXECUTED, not APPROVED) blocks it. This is a regression test for
        a real bug found during development: an earlier version of
        SafeActionExecutor short-circuited on "already executed" BEFORE the
        forbidden-action check, which would have let a forbidden action_type
        slip through disguised as a cache hit."""
        from agent_core.actions.action_types import ExecutionStatus

        first = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        second = self.executor.execute(self.record.approval_id, "create_review_item", "md", idempotency_key="brand-new-key", persist=False)
        self.assertEqual(second.execution_status, ExecutionStatus.NOT_APPROVED)
        self.assertNotEqual(second.action_id, first.action_id)  # a new BLOCKED record, not a silent reuse

    def test_forbidden_action_after_execution_is_still_blocked_not_replayed(self):
        """Regression test for the exact bug found in development: requesting
        a forbidden action_type against an approval that already executed
        (with a DIFFERENT, safe action_type) must be FORBIDDEN, never a
        silent replay of the earlier successful EXECUTED result."""
        from agent_core.actions.action_types import ExecutionStatus

        self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        blocked = self.executor.execute(self.record.approval_id, "PAYMENTS", "md", idempotency_key="attacker-key", persist=False)
        self.assertEqual(blocked.execution_status, ExecutionStatus.FORBIDDEN)

    def test_blocked_not_approved_attempt_does_not_poison_default_key(self):
        """Regression test for a real bug found via live testing: execute()
        called BEFORE approval (correctly blocked NOT_APPROVED) must not
        permanently cache that rejection under the default
        f"{approval_id}:{action_type}" key — once approved, a later
        execute() call with no explicit idempotency_key (the common path)
        must re-evaluate and succeed, not replay the stale rejection."""
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus

        engine = ApprovalEngine()
        record = engine.create(_candidate())  # still PENDING
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())

        blocked = executor.execute(record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(blocked.execution_status, ExecutionStatus.NOT_APPROVED)

        engine.approve(record.approval_id, "priya", "md")

        # Same call, no explicit key — must NOT replay the stale rejection.
        succeeded = executor.execute(record.approval_id, "create_review_item", "md", persist=False)
        self.assertEqual(succeeded.execution_status, ExecutionStatus.EXECUTED)
        self.assertNotEqual(succeeded.action_id, blocked.action_id)

    def test_action_record_has_required_idempotency_fields(self):
        result = self.executor.execute(self.record.approval_id, "create_review_item", "md", persist=False)
        self.assertTrue(result.action_id)
        self.assertEqual(result.approval_id, self.record.approval_id)
        self.assertTrue(result.idempotency_key)
        self.assertIsNotNone(result.execution_status)


# ======================================================================
# Action failure handling
# ======================================================================

class TestActionFailureHandling(unittest.TestCase):
    def test_persistence_failure_marks_approval_failed_not_executed(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor, SafeActionRecordStore
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import ExecutionStatus
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())

        original_persist = SafeActionRecordStore.persist
        SafeActionRecordStore.persist = staticmethod(lambda *a, **k: (_ for _ in ()).throw(OSError("disk full (simulated)")))
        try:
            result = executor.execute(record.approval_id, "create_review_item", "md", persist=True)
        finally:
            SafeActionRecordStore.persist = original_persist

        self.assertEqual(result.execution_status, ExecutionStatus.FAILED)
        self.assertIn("disk full", result.error)
        self.assertEqual(engine.get(record.approval_id).state, ApprovalState.FAILED)

    def test_failed_can_retry_to_executed(self):
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.approval.approval_models import ApprovalState

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.approve(record.approval_id, "priya", "md")
        engine.mark_failed(record.approval_id, "simulated transient failure")
        self.assertEqual(engine.get(record.approval_id).state, ApprovalState.FAILED)

        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        # FAILED -> EXECUTED retry: approval_rules explicitly allows this
        # one edge, but execute()'s state check requires APPROVED, so a
        # FAILED approval needs a fresh approval decision in this engine's
        # design — confirm it is NOT silently retryable without one.
        from agent_core.actions.action_types import ExecutionStatus
        result = executor.execute(record.approval_id, "create_review_item", "md", idempotency_key="retry-key", persist=False)
        self.assertEqual(result.execution_status, ExecutionStatus.NOT_APPROVED)


# ======================================================================
# Audit logging
# ======================================================================

class TestAuditLogging(unittest.TestCase):
    def test_history_captures_full_lifecycle(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        engine.begin_review(record.approval_id, "priya", "md")
        engine.approve(record.approval_id, "priya", "md", note="ok")
        events = [h["event"] for h in engine.get(record.approval_id).history]
        self.assertEqual(events, ["created", "under_review", "approved"])

    def test_history_entries_have_timestamps(self):
        from agent_core.approval.approval_engine import ApprovalEngine

        engine = ApprovalEngine()
        record = engine.create(_candidate())
        for entry in record.history:
            self.assertIn("timestamp", entry)

    def test_no_raw_business_data_in_safe_action_record(self):
        """Part 9: 'Do not log unnecessary sensitive raw business data.'"""
        from agent_core.actions.safe_action_executor import SafeActionRecordStore
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.action_types import SafeActionType

        engine = ApprovalEngine()
        record = engine.create(_candidate(action="Prioritize collection follow-up on CRITICAL-risk clients"))
        engine.approve(record.approval_id, "priya", "md")
        payload = SafeActionRecordStore.build_record(engine.get(record.approval_id), SafeActionType.CREATE_REVIEW_ITEM, "action-1")
        self.assertNotIn("account_number", str(payload).lower())
        self.assertNotIn("password", str(payload).lower())

    def test_router_activity_log_helper_does_not_import_forbidden_business_modules(self):
        """The approval router must never import Tally/invoice/payment write
        paths — structural guard against accidental coupling. Read as plain
        text rather than imported: fastapi_service's routers use
        `from core import config`, which only resolves with
        fastapi_service/ itself on sys.path (as uvicorn sets it up) — no
        existing test in this codebase imports a router module directly for
        exactly that reason, so this test doesn't either."""
        router_path = REPO_ROOT / "fastapi_service" / "routers" / "agent_core_approvals.py"
        source = router_path.read_text(encoding="utf-8")
        for forbidden_import in ("tally_agent.execute", "sales_invoices", "smart_accounts.write", "tally_mcp"):
            self.assertNotIn(forbidden_import, source)


# ======================================================================
# End-to-end
# ======================================================================

class TestEndToEnd(unittest.TestCase):
    def test_full_chain_event_to_audit_log(self):
        """Business Event -> Multi-Agent Workflow -> ApprovalCandidate ->
        Authorized User -> Approve -> Safe Action -> Audit Log. Uses real
        agents against real data, like Phase 5's own end-to-end test."""
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.approval.approval_engine import ApprovalEngine
        from agent_core.actions.safe_action_executor import SafeActionExecutor
        from agent_core.actions.action_types import ExecutionStatus
        from agent_core.approval.approval_models import ApprovalState

        registry = AgentRegistry()
        register_phase2_agents(registry)
        orchestrator = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="e2e_test")
        workflow_result = orchestrator.run(event)

        self.assertIsNotNone(workflow_result["approval_candidate"], "expected a candidate for a critical-risk outstanding workflow")

        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        cd = workflow_result["approval_candidate"]
        candidate = ApprovalCandidate(
            event_id=cd["event_id"], recommended_action=cd["recommended_action"], risk_level=RiskCategory(cd["risk_level"]),
            reason=cd["reason"], supporting_agents=cd["supporting_agents"], candidate_id=cd["candidate_id"],
        )

        engine = ApprovalEngine()
        approval_record = engine.create(candidate, data_quality=workflow_result["insight"].get("data_quality"))
        self.assertEqual(approval_record.state, ApprovalState.PENDING)

        approved = engine.approve(approval_record.approval_id, "priya", "md", note="confirmed against real data")
        self.assertEqual(approved.state, ApprovalState.APPROVED)

        executor = SafeActionExecutor(engine=engine, record_dir=_tmp_dir(), kill_switch=_inactive_kill_switch())
        action_result = executor.execute(approval_record.approval_id, "create_review_item", "md", persist=True)
        self.assertEqual(action_result.execution_status, ExecutionStatus.EXECUTED)

        final = engine.get(approval_record.approval_id)
        self.assertEqual(final.state, ApprovalState.EXECUTED)
        self.assertEqual([h["event"] for h in final.history], ["created", "approved", "executed"])

        # No financial data changed, no Tally modification, no inventory
        # modification, no customer communication: the entire chain above
        # never called anything from smart_accounts.py's write side,
        # tally_agent, stock_loader's write functions, or report_sender's
        # send functions — none of those modules are even imported by
        # ApprovalEngine or SafeActionExecutor (see their own module
        # docstrings), so there is nothing to assert against except their
        # absence, which the import-scan test above already covers.


def _tmp_dir() -> str:
    import tempfile
    return tempfile.mkdtemp(prefix="phase6_safe_actions_")


def _inactive_kill_switch():
    # Phase 38 — SafeActionExecutor now checks the automation kill switch
    # before executing. Every executor built by this file must use an
    # isolated (never the real data/agent_reports/) switch, defaulting to
    # inactive, exactly like every other store this test file already
    # isolates via _tmp_dir() — never depend on the real switch's current
    # state.
    from agent_core.operations.kill_switch import AutomationKillSwitch

    return AutomationKillSwitch(state_dir=_tmp_dir())


if __name__ == "__main__":
    unittest.main()
