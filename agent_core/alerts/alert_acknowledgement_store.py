"""Alert Acknowledgement Store — Smart Features Phase 8 Part 3.

Persists a human's acknowledgement of an alert shown in the Smart Alert
Center. Acknowledgement means ONLY "an authorized user has seen/reviewed
this alert" — it never means the underlying business condition changed,
that outstanding was collected, that stock was replenished, or that a
duplicate quotation was corrected. Nothing here reads or writes any
business data (outstanding, stock, quotation, Tally); this module is pure
state about a human reviewing a read-only alert.

Persistence reuses the exact durable-JSON-file convention
agent_core/operations/kill_switch.py already established (a plain
`data/agent_reports/*.json` file) — deliberately, since an acknowledgement
that silently reset on every routine FastAPI restart would defeat the
entire point of asking a human to review an alert once. This is the same
considered exception to this codebase's in-memory-only convention the kill
switch already makes, for the same reason.

Only two states exist anywhere in this module: ACTIVE (the implicit
default — no matching acknowledgement record) and ACKNOWLEDGED. No
RESOLVED state is added — there is no existing rule anywhere in this
codebase for when a business issue is considered "fixed," and inventing
one was explicitly out of scope for Phase 8.

Acknowledgement scope — the mechanism that satisfies Part 3's "must not
hide a new critical alert": an acknowledgement is recorded against the
EXACT `(alert_id, explanation)` pair a human actually reviewed, not the
alert_id alone. `alert_id` is deliberately coarse
(`category:type:source`, excluding the free-text explanation — see
ALERT_DEDUPLICATION_RULES.md), so if the same alert_id's explanation later
changes (e.g. "2 client(s) classified CRITICAL risk" becomes "3
client(s)..."), that is materially new information the acknowledging user
never saw. `get_status()` below reports that case as ACTIVE again — a
non-arbitrary rule derived directly from data already being compared
(the stored vs. current explanation text), not a fabricated time-based
expiry.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/customer_identity/store.py, agent_core/snapshots/
# daily_snapshot_store.py, agent_core/learning/model_registry.py): this
# was a bare relative Path("data") / "agent_reports", resolved against
# the *importing process's* cwd. Confirmed safe to anchor with zero
# data-migration risk — a repo-wide search found alert_acknowledgements.json
# does not exist anywhere on disk (neither at the repo-root nor the
# fastapi_service-cwd-resolved location) — no alert has ever been
# acknowledged through this store yet, so there is no existing data at
# any cwd-relative location this fix could orphan. Anchored to this
# file's own location (agent_core/alerts/alert_acknowledgement_store.py
# -> parents[2] == repo root), matching the established fix pattern
# exactly. See PHASE73A_DATA_INTEGRITY_REPORT.md for the full forensic
# confirmation and why the other agent_reports stores sharing this same
# bug class were NOT touched this phase.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "alert_acknowledgements.json"
MAX_HISTORY_KEPT = 50


@dataclass
class AcknowledgementRecord:
    alert_id: str
    explanation: str
    acknowledged_by: str
    role: str
    acknowledged_at: str
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "explanation": self.explanation,
            "acknowledged_by": self.acknowledged_by,
            "role": self.role,
            "acknowledged_at": self.acknowledged_at,
            "history": self.history,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "AcknowledgementRecord":
        return AcknowledgementRecord(
            alert_id=raw["alert_id"],
            explanation=raw.get("explanation", ""),
            acknowledged_by=raw.get("acknowledged_by", ""),
            role=raw.get("role", ""),
            acknowledged_at=raw.get("acknowledged_at", ""),
            history=list(raw.get("history", [])),
        )


class AlertAcknowledgementStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, AcknowledgementRecord] | None = None  # lazy-loaded, keyed by alert_id

    # ------------------------------------------------------------------
    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, AcknowledgementRecord]:
        if self._records is not None:
            return self._records
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: AcknowledgementRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                self._records = {}
        else:
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in records.items()}, f, indent=2, default=str)

    # ------------------------------------------------------------------
    def acknowledge(self, alert_id: str, explanation: str, username: str, role: str) -> AcknowledgementRecord:
        records = self._load()
        now = datetime.now(timezone.utc).isoformat()
        entry = {"event": "acknowledged", "username": username, "role": role, "timestamp": now, "explanation": explanation}
        existing = records.get(alert_id)
        history = list(existing.history) if existing else []
        history.append(entry)
        history = history[-MAX_HISTORY_KEPT:]
        record = AcknowledgementRecord(
            alert_id=alert_id,
            explanation=explanation,
            acknowledged_by=username,
            role=role,
            acknowledged_at=now,
            history=history,
        )
        records[alert_id] = record
        self._persist()
        return record

    def get_status(self, alert_id: str, current_explanation: str) -> str:
        record = self._load().get(alert_id)
        if record is None:
            return "ACTIVE"
        return "ACKNOWLEDGED" if record.explanation == current_explanation else "ACTIVE"

    def list_all(self) -> list[AcknowledgementRecord]:
        return list(self._load().values())

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only. A test
        using a real temp store_dir gets a clean slate simply by using a
        fresh directory, matching kill_switch.py's own test convention."""
        self._records = {}


_STORE: AlertAcknowledgementStore | None = None


def get_acknowledgement_store() -> AlertAcknowledgementStore:
    global _STORE
    if _STORE is None:
        _STORE = AlertAcknowledgementStore()
    return _STORE
