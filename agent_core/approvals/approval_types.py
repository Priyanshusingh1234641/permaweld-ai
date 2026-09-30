"""Risk categories and action types for a future Approval Engine.

Phase 1 does NOT implement the Approval Engine itself — only the vocabulary
(risk categories, action types) and a policy-default lookup table it will
read from. No enforcement happens here; nothing in the live app calls this
module yet.
"""
from __future__ import annotations

from enum import Enum


class RiskCategory(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ActionType(str, Enum):
    ANALYSIS = "analysis"
    ALERT = "alert"
    REPORT = "report"
    TASK = "task"
    COMMUNICATION = "communication"
    PURCHASE = "purchase"
    PAYMENT = "payment"
    DATA_MODIFICATION = "data_modification"


# Policy default: LOW risk actions can proceed automatically; everything else
# requires human approval by default. A future Approval Engine reads this
# table (and may override it per action type) rather than hardcoding the rule
# in multiple places.
REQUIRES_APPROVAL_BY_DEFAULT: dict[RiskCategory, bool] = {
    RiskCategory.LOW: False,
    RiskCategory.MEDIUM: True,
    RiskCategory.HIGH: True,
    RiskCategory.CRITICAL: True,
}


def requires_approval(risk: RiskCategory) -> bool:
    return REQUIRES_APPROVAL_BY_DEFAULT.get(risk, True)
