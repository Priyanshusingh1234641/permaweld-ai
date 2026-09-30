"""Safe action availability registry — Phase 6 Part 6.

A single, explicit lookup table, checked before any execution attempt. All 6
`SafeActionType` members are marked available (backed by the record-store
mechanism described in `action_types.py`'s module docstring) — none required
inventing a fake production integration, so none needed to fall back to
`ACTION_NOT_AVAILABLE`. The mechanism exists and is exercised by
`tests/test_phase6_approval_engine.py::test_action_not_available_path` via a
synthetic unavailable action type, so the fallback path itself is proven to
work even though nothing in this phase's real vocabulary currently needs it.
"""
from __future__ import annotations

from agent_core.actions.action_types import FORBIDDEN_ACTION_TYPES, SafeActionType

AVAILABLE_SAFE_ACTIONS: dict[SafeActionType, bool] = {action: True for action in SafeActionType}


def is_available(action_type: SafeActionType) -> bool:
    return AVAILABLE_SAFE_ACTIONS.get(action_type, False)


def is_forbidden(action_type_value: str) -> bool:
    return action_type_value.upper() in FORBIDDEN_ACTION_TYPES


def resolve_action_type(value: str) -> SafeActionType | None:
    """Returns the matching SafeActionType for a caller-supplied string, or
    None if it isn't one — callers must separately check is_forbidden() for
    a clearer error on a forbidden value, since a forbidden string is never
    a valid SafeActionType member and would otherwise just look like "not a
    real action" rather than "explicitly disallowed"."""
    try:
        return SafeActionType(value)
    except ValueError:
        return None
