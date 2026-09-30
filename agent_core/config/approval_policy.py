"""Configurable Approval Engine policy — Phase 6.

Unlike `monitoring_thresholds.py` (Phase 2), which tunes thresholds against
real business metrics already present in the data, the values here have no
existing precedent anywhere in this codebase — there is no prior concept of
"how long is an agent-generated recommendation valid for." These are
therefore new, Phase-6-introduced defaults, not inherited from any existing
rule, and are called out as such rather than presented as derived from
established practice. They follow the same "policy default a business owner
can tune" pattern `monitoring_thresholds.py` established: nothing in this
module enforces anything by itself — `agent_core/approval/approval_rules.py`
reads these values.

Higher risk -> shorter validity window, on the reasoning that a
CRITICAL-risk recommendation reflects the freshest read of a fast-moving
situation and should not still be actionable a week later based on
data that has since changed; a LOW-risk recommendation is not expected to
occur in practice (Phase 5's `ApprovalCandidate` is only created for
HIGH/CRITICAL risk or a correlated finding — see
`multi_agent_orchestrator.py::_maybe_create_candidate`) but is given a
value anyway so `compute_expiry()` never has to guess.
"""
from __future__ import annotations

from dataclasses import dataclass

from agent_core.approvals.approval_types import RiskCategory


@dataclass(frozen=True)
class ApprovalPolicy:
    EXPIRATION_HOURS_CRITICAL: float = 24.0
    EXPIRATION_HOURS_HIGH: float = 72.0
    EXPIRATION_HOURS_MEDIUM: float = 168.0  # 7 days
    EXPIRATION_HOURS_LOW: float = 168.0

    def expiration_hours_for(self, risk: RiskCategory) -> float:
        return {
            RiskCategory.CRITICAL: self.EXPIRATION_HOURS_CRITICAL,
            RiskCategory.HIGH: self.EXPIRATION_HOURS_HIGH,
            RiskCategory.MEDIUM: self.EXPIRATION_HOURS_MEDIUM,
            RiskCategory.LOW: self.EXPIRATION_HOURS_LOW,
        }[risk]


DEFAULT_APPROVAL_POLICY = ApprovalPolicy()
