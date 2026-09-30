"""Event deduplication — Phase 5 Part 7.

In-memory only, per explicit instruction: "Do not create unnecessary
database infrastructure... If persistent deduplication cannot safely be
implemented: Use in-memory deduplication and clearly document limitations."

LIMITATIONS (documented, not hidden):
  - State lives in a process-local dict. It is lost on every restart —
    including the FastAPI --reload cycles this whole project's dev
    environment goes through routinely (see PHASE5_ENVIRONMENT_HEALTH.md
    for how often that happens in this session alone).
  - Not shared across multiple worker processes if this service is ever
    scaled horizontally — the same caveat Phase 2's cache.py already
    carries (see PHASE2_COMPLETION_REPORT.md §16), not a new limitation
    specific to this module.
  - This is sufficient for Phase 5's stated scope (preventing the SAME
    event from re-triggering a workflow 10 times in a short window during
    a single run of the service) — it is explicitly NOT a durable
    audit trail. Persisted history is agent_core/integrations/
    activity_logging.py's job (data/agent_reports/agent_activity_log.json),
    not this module's.

Fingerprint = (domain_event_type, source) by default — deliberately coarse
(not including the payload) so that "25 products out of stock" firing
repeatedly counts as the same event, not a new one each time a slightly
different count is included. A caller needing finer-grained fingerprints
can pass their own.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from agent_core.automation.automation_event import AutomationEvent

DEFAULT_WINDOW_SECONDS = 300  # 5 minutes


@dataclass
class _DedupEntry:
    fingerprint: str
    first_seen: float
    last_seen: float
    count: int
    event_id: str
    status: str  # "active" | "expired"


class EventDeduplicator:
    """Process-local, in-memory. See module docstring for limitations."""

    def __init__(self, window_seconds: int = DEFAULT_WINDOW_SECONDS) -> None:
        self._window = window_seconds
        self._entries: dict[str, _DedupEntry] = {}

    @staticmethod
    def fingerprint(event: AutomationEvent) -> str:
        domain = event.domain_event_type.value if event.domain_event_type else "none"
        return f"{domain}:{event.source}"

    def check(self, event: AutomationEvent) -> dict[str, Any]:
        """Returns {"is_duplicate": bool, "fingerprint": str, "count": int,
        "first_seen": float, "status": str}. Does NOT mutate state — call
        record() separately once the caller has decided to accept the
        event, so a rejected/invalid event never counts toward dedup state.
        """
        fp = self.fingerprint(event)
        now = time.time()
        entry = self._entries.get(fp)
        if entry is None or (now - entry.last_seen) > self._window:
            return {"is_duplicate": False, "fingerprint": fp, "count": 0, "first_seen": None, "status": "new"}
        return {
            "is_duplicate": True,
            "fingerprint": fp,
            "count": entry.count,
            "first_seen": entry.first_seen,
            "status": entry.status,
        }

    def record(self, event: AutomationEvent) -> _DedupEntry:
        fp = self.fingerprint(event)
        now = time.time()
        entry = self._entries.get(fp)
        if entry is None or (now - entry.last_seen) > self._window:
            entry = _DedupEntry(fingerprint=fp, first_seen=now, last_seen=now, count=1, event_id=event.event_id, status="active")
        else:
            entry.last_seen = now
            entry.count += 1
        self._entries[fp] = entry
        return entry

    def clear_expired(self) -> int:
        now = time.time()
        expired = [fp for fp, e in self._entries.items() if (now - e.last_seen) > self._window]
        for fp in expired:
            del self._entries[fp]
        return len(expired)

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._entries.clear()


_default_deduplicator = EventDeduplicator()


def get_deduplicator() -> EventDeduplicator:
    return _default_deduplicator
