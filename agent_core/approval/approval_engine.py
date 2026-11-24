"""ApprovalEngine — Phase 6 Part 3 / Phase 39 Part I.

Owns the `ApprovalRecord` store and every state transition. Storage is now a
pluggable repository (agent_core/approval/approval_store.py) rather than a
hardcoded dict:

  - `ApprovalEngine()` (bare constructor — every existing Phase 6 test, and
    any other direct instantiation) defaults to `InMemoryApprovalRecordStore`,
    which is byte-for-byte the same plain-dict behavior this class had
    before Phase 39. No existing test needed to change.
  - `get_approval_engine()` (the production singleton every FastAPI router
    and agent_core.action_center.service actually use) now backs onto
    `PersistentApprovalRecordStore` — a durable JSON file, surviving a
    process restart. See approval_store.py's module docstring for why this
    is this codebase's real "existing application database" for agent_core
    state (not a new persistence system).

Every transition method here still mutates the SAME ApprovalRecord object
`get()` returned and then explicitly calls `self._store.save(record)` — for
the in-memory store this is a no-op (same object, same dict slot); for the
persistent store this is what actually writes the change to disk. State
machine semantics (VALID_TRANSITIONS, expiry, approval authority) are
completely unchanged from Phase 6.

Persisted audit logging (Part 9) remains a separate concern handled at the
API layer via `agent_core/integrations/activity_logging.py` — unchanged.

This engine never executes anything — see `agent_core/actions/` for that.
It only ever answers "is this approved," never "make it happen."
"""
from __future__ import annotations

from datetime import datetime, timezone

from agent_core.approval.approval_models import ApprovalContext, ApprovalRecord, ApprovalState, TERMINAL_STATES
from agent_core.approval.approval_rules import can_approve, compute_expiry, is_expired, is_valid_transition
from agent_core.approval.approval_store import ApprovalRecordRepository, InMemoryApprovalRecordStore
from agent_core.approvals.approval_candidate import ApprovalCandidate


class ApprovalNotFoundError(Exception):
    pass


class InvalidStateTransitionError(Exception):
    pass


class UnauthorizedApproverError(Exception):
    pass


class MaterialChangeRequiresNewCandidateError(Exception):
    """Part 5: the approval context is immutable. A second `create()` call
    for the same candidate_id with a materially different
    recommended_action/reason is refused rather than silently overwriting
    the original context — the caller must mint a genuinely new
    ApprovalCandidate (new candidate_id) instead."""


class ApprovalEngine:
    def __init__(self, store: ApprovalRecordRepository | None = None) -> None:
        self._store: ApprovalRecordRepository = store or InMemoryApprovalRecordStore()

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------
    def create(self, candidate: ApprovalCandidate, data_quality: str | None = None) -> ApprovalRecord:
        new_context = ApprovalContext.from_candidate(candidate, data_quality)
        existing = self._store.get(candidate.candidate_id)
        if existing is not None:
            if (
                existing.context.recommended_action != new_context.recommended_action
                or existing.context.reason != new_context.reason
            ):
                raise MaterialChangeRequiresNewCandidateError(
                    f"candidate_id {candidate.candidate_id!r} already has an approval record with a "
                    "different recommended_action/reason. The approval context is immutable — mint a "
                    "new ApprovalCandidate (new candidate_id) for the changed recommendation instead of "
                    "reusing this one."
                )
            return existing  # identical re-submission — idempotent, not an error

        record = ApprovalRecord(
            context=new_context,
            expires_at=compute_expiry(new_context.risk_level, new_context.captured_at),
        )
        record.record_event("created", event_id=new_context.event_id)
        self._store.save(record)
        return record

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------
    def get(self, approval_id: str) -> ApprovalRecord:
        record = self._store.get(approval_id)
        if record is None:
            raise ApprovalNotFoundError(approval_id)
        self._lazy_expire(record)
        return record

    def list(self, state: ApprovalState | None = None) -> list[ApprovalRecord]:
        records = self._store.list_all()
        for record in records:
            self._lazy_expire(record)
        if state is not None:
            records = [r for r in records if r.state == state]
        return sorted(records, key=lambda r: r.created_at, reverse=True)

    def _lazy_expire(self, record: ApprovalRecord) -> None:
        # Checked on read, not swept by a background job — Phase 6 must not
        # touch the scheduler (explicit instruction), and a lazily-checked
        # expiry is just as safe: nothing can execute an expired approval
        # regardless of whether this check has "already run" for it yet,
        # since execute() re-derives the same check itself.
        if record.state not in TERMINAL_STATES and is_expired(record):
            record.state = ApprovalState.EXPIRED
            record.record_event("expired")
            self._store.save(record)

    # ------------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------------
    def _transition(self, record: ApprovalRecord, target: ApprovalState) -> None:
        if not is_valid_transition(record.state, target):
            raise InvalidStateTransitionError(
                f"{record.approval_id}: {record.state.value} -> {target.value} is not a valid transition"
            )
        record.state = target

    def begin_review(self, approval_id: str, username: str, role: str, person_name: str | None = None) -> ApprovalRecord:
        record = self.get(approval_id)
        if not can_approve(role):
            raise UnauthorizedApproverError(role)
        self._transition(record, ApprovalState.UNDER_REVIEW)
        record.reviewer, record.reviewer_role, record.reviewer_name = username, role, person_name
        record.record_event("under_review", reviewer=username, role=role, reviewer_name=person_name)
        self._store.save(record)
        return record

    def approve(self, approval_id: str, username: str, role: str, note: str | None = None, person_name: str | None = None) -> ApprovalRecord:
        record = self.get(approval_id)
        if not can_approve(role):
            raise UnauthorizedApproverError(role)
        self._transition(record, ApprovalState.APPROVED)
        record.reviewer, record.reviewer_role, record.reviewer_name = username, role, person_name
        record.decision_reason = note
        record.decided_at = datetime.now(timezone.utc)
        record.record_event("approved", reviewer=username, role=role, reviewer_name=person_name, note=note)
        self._store.save(record)
        return record

    def reject(self, approval_id: str, username: str, role: str, note: str | None = None, person_name: str | None = None) -> ApprovalRecord:
        record = self.get(approval_id)
        if not can_approve(role):
            raise UnauthorizedApproverError(role)
        self._transition(record, ApprovalState.REJECTED)
        record.reviewer, record.reviewer_role, record.reviewer_name = username, role, person_name
        record.decision_reason = note
        record.decided_at = datetime.now(timezone.utc)
        record.record_event("rejected", reviewer=username, role=role, reviewer_name=person_name, note=note)
        self._store.save(record)
        return record

    def mark_executed(self, approval_id: str, action_type: str, action_id: str) -> ApprovalRecord:
        record = self.get(approval_id)
        self._transition(record, ApprovalState.EXECUTED)
        record.executed_action_type = action_type
        record.record_event("executed", action_type=action_type, action_id=action_id)
        self._store.save(record)
        return record

    def mark_failed(self, approval_id: str, error: str) -> ApprovalRecord:
        record = self.get(approval_id)
        self._transition(record, ApprovalState.FAILED)
        record.record_event("execution_failed", error=error)
        self._store.save(record)
        return record


_ENGINE: ApprovalEngine | None = None


def get_approval_engine() -> ApprovalEngine:
    global _ENGINE
    if _ENGINE is None:
        from agent_core.approval.approval_store import get_approval_record_store

        _ENGINE = ApprovalEngine(store=get_approval_record_store())
    return _ENGINE
