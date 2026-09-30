"""Execution context passed into every agent's execute() call.

Deliberately plain data with no framework coupling, so it can be constructed
from an Express/FastAPI request, a scheduled job, or a unit test with equal
ease.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class AgentContext:
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    trigger: str = "manual"  # e.g. "schedule", "event", "manual", "threshold"
    user_role: str | None = None
    input_data: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def get(self, key: str, default: Any = None) -> Any:
        return self.input_data.get(key, default)
