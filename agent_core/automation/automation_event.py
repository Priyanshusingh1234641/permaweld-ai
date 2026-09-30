"""Event model for the automation layer.

Does NOT replace server/src/services/scheduler.ts — that node-cron scheduler
stays exactly as-is and continues to run the three live jobs (dailyAlertCheck,
eveningSummary, autoStockReport). Phase 1 defined this model's shape;
Phase 5 (event-driven automation — see PHASE5_COMPLETION_REPORT.md) is the
first phase to actually route these through a multi-agent workflow.

event_type (TriggerType) describes HOW this event was created — manual,
test, a real schedule, a threshold crossing. domain_event_type (EventType,
added Phase 5) describes WHAT business condition it represents — a sales
drop, a stock risk, and so on. The two are independent: the same domain
condition (e.g. a sales drop) could in principle be raised manually or by a
future scheduled check; keeping them as separate fields (rather than
burying the domain meaning inside `payload`) keeps both explicit and easy
to route/query on, per agent_core/automation/event_router.py.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from agent_core.automation.event_types import EventType
from agent_core.automation.trigger_types import TriggerType

VALID_PRIORITIES = {"low", "normal", "high", "urgent"}
VALID_STATUSES = {"pending", "processing", "handled", "failed"}


@dataclass
class AutomationEvent:
    event_type: TriggerType
    source: str
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    priority: str = "normal"
    status: str = "pending"
    # Added Phase 5. None is valid — a plain trigger-shape event (e.g. the
    # Phase 3 automation_trigger.py path) has no domain meaning attached.
    domain_event_type: EventType | None = None

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not isinstance(self.event_type, TriggerType):
            errors.append("event_type must be a TriggerType")
        if not self.source:
            errors.append("source is required")
        if self.priority not in VALID_PRIORITIES:
            errors.append(f"invalid priority: {self.priority!r}")
        if self.status not in VALID_STATUSES:
            errors.append(f"invalid status: {self.status!r}")
        if self.domain_event_type is not None and not isinstance(self.domain_event_type, EventType):
            errors.append("domain_event_type must be an EventType or None")
        return errors

    def is_valid(self) -> bool:
        return not self.validate()

    def to_dict(self) -> dict[str, Any]:
        # event_type/domain_event_type may be invalid (e.g. a plain string)
        # on a *rejected* event — validate() catches that, but the
        # orchestrator's own FAILED-status path still needs to serialize
        # the offending event to report why, so this must not raise.
        return {
            "event_id": self.event_id,
            "event_type": getattr(self.event_type, "value", self.event_type),
            "domain_event_type": getattr(self.domain_event_type, "value", self.domain_event_type),
            "source": self.source,
            "payload": self.payload,
            "timestamp": self.timestamp.isoformat(),
            "priority": self.priority,
            "status": self.status,
        }
