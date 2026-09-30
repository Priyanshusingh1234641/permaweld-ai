from __future__ import annotations

from enum import Enum


class TriggerType(str, Enum):
    SCHEDULE_TRIGGER = "schedule_trigger"
    EVENT_TRIGGER = "event_trigger"
    THRESHOLD_TRIGGER = "threshold_trigger"
    MANUAL_TRIGGER = "manual_trigger"
    # Added in Phase 2: a trigger kind explicitly for exercising the
    # automation integration point (agent_core/integrations/
    # automation_trigger.py) without it counting as a real schedule/event/
    # threshold firing. See that module's docstring.
    TEST_TRIGGER = "test_trigger"
    # Added in Phase 5: lets a controlled test simulate "what would happen
    # if the production scheduler fired this event" WITHOUT actually being
    # wired to server/src/services/scheduler.ts (which remains untouched —
    # see AUTOMATION_ARCHITECTURE_AUDIT.md). Treated as a SAFE trigger by
    # agent_core/integrations/automation_trigger.py and the Phase 5 event
    # router — same as MANUAL_TRIGGER/TEST_TRIGGER — explicitly so a
    # scheduled-shaped test never needs allow_unsafe_trigger=True.
    SCHEDULED_TEST_TRIGGER = "scheduled_test_trigger"
