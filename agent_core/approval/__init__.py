"""Human Approval Engine — Phase 6.

Turns a Phase 5 `ApprovalCandidate` (see `agent_core/approvals/`, singular —
that package still only defines the candidate vocabulary and is unchanged
this phase) into a reviewable, stateful `ApprovalRecord` that an authorized
human can approve or reject. Approving a record does NOT execute anything by
itself — see `agent_core/actions/` for the separate, explicitly-gated
execution step (Part 7's two-step execution safety).
"""
from agent_core.approval.approval_models import ApprovalContext, ApprovalRecord, ApprovalState
from agent_core.approval.approval_engine import ApprovalEngine, get_approval_engine

__all__ = [
    "ApprovalContext",
    "ApprovalRecord",
    "ApprovalState",
    "ApprovalEngine",
    "get_approval_engine",
]
