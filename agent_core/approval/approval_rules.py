"""Approval permissions and state-transition rules — Phase 6 Part 2 / Part 4.

Approver roles are read from the *existing* application role system, not
invented. Full reasoning in APPROVAL_ARCHITECTURE_AUDIT.md — summary: `md`
is the only role in `server/src/auth/users.ts` / `users.json` with
cross-desk administrative authority (it is already the sole role permitted
to manage users, view/clear login history — see
`server/src/routes/admin.routes.ts::requireMd` — and, from Phase 5, the sole
role permitted to run a multi-agent workflow at all). `desk1`-`desk4` are
scoped to their own single business area and were never granted authority
outside it anywhere in this codebase. Extending approval authority to a desk
role would be inventing a permission this application has never had; `md`
alone is not an invention, it is the one role the audit found already
carries that authority.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from agent_core.approval.approval_models import ApprovalRecord, ApprovalState
from agent_core.approvals.approval_types import RiskCategory
from agent_core.config.approval_policy import DEFAULT_APPROVAL_POLICY, ApprovalPolicy

# See module docstring / APPROVAL_ARCHITECTURE_AUDIT.md for why this is `md`
# alone.
APPROVER_ROLES = frozenset({"md"})


def can_approve(role: str) -> bool:
    return role in APPROVER_ROLES


# Deliberately conservative: PENDING may go straight to APPROVED/REJECTED
# (a reviewer approving in one click) or through UNDER_REVIEW first (a
# reviewer explicitly marking "I'm looking at this" before deciding) — both
# are legitimate human workflows and neither should be disallowed. Every
# other edge is intentionally narrow: once a terminal state is reached
# (REJECTED, EXPIRED, EXECUTED) nothing may leave it, except FAILED, which
# may retry to EXECUTED (see FAILED's entry below) since a failed execution
# attempt does not un-approve the underlying human decision.
VALID_TRANSITIONS: dict[ApprovalState, frozenset[ApprovalState]] = {
    ApprovalState.PENDING: frozenset({ApprovalState.UNDER_REVIEW, ApprovalState.APPROVED, ApprovalState.REJECTED, ApprovalState.EXPIRED}),
    ApprovalState.UNDER_REVIEW: frozenset({ApprovalState.APPROVED, ApprovalState.REJECTED, ApprovalState.EXPIRED}),
    ApprovalState.APPROVED: frozenset({ApprovalState.EXECUTED, ApprovalState.FAILED, ApprovalState.EXPIRED}),
    ApprovalState.REJECTED: frozenset(),
    ApprovalState.EXPIRED: frozenset(),
    ApprovalState.EXECUTED: frozenset(),
    ApprovalState.FAILED: frozenset({ApprovalState.EXECUTED}),
}


def is_valid_transition(current: ApprovalState, target: ApprovalState) -> bool:
    return target in VALID_TRANSITIONS.get(current, frozenset())


def compute_expiry(risk_level: RiskCategory, created_at: datetime, policy: ApprovalPolicy = DEFAULT_APPROVAL_POLICY) -> datetime:
    hours = policy.expiration_hours_for(risk_level)
    return created_at + timedelta(hours=hours)


def is_expired(record: ApprovalRecord, now: datetime | None = None) -> bool:
    if record.expires_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    return now >= record.expires_at
