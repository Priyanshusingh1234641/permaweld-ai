"""Safe Action Framework — Phase 6 Part 6.

Execution is only ever reachable through `SafeActionExecutor.execute()`,
which itself only ever runs after `agent_core/approval/` confirms a human
has explicitly approved the underlying recommendation. See
`action_types.py` for the full list of allowed vs. structurally-forbidden
action types.
"""
from agent_core.actions.action_types import ExecutionStatus, FORBIDDEN_ACTION_TYPES, SafeActionType
from agent_core.actions.safe_action_executor import ActionRecord, SafeActionExecutor, get_safe_action_executor

__all__ = [
    "SafeActionType",
    "ExecutionStatus",
    "FORBIDDEN_ACTION_TYPES",
    "ActionRecord",
    "SafeActionExecutor",
    "get_safe_action_executor",
]
