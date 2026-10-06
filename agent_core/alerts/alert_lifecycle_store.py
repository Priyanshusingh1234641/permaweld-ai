"""Alert Lifecycle Store — Smart Features Phase 9 Part B/C.

Persists WHEN each alert (from the 5 approved categories — outstanding,
stock, quotation, sales, automation; `data_quality` is excluded, see Phase
9 Decision 2 / ALERT_LIFECYCLE_ARCHITECTURE.md) was first and last
observed by the scheduled Alert Observation job (alert_observation.py),
and its current lifecycle status.

This is a SEPARATE store from the Phase 8 `AlertAcknowledgementStore`
(alert_acknowledgement_store.py — completely unmodified by this module).
Acknowledgement answers "has a human reviewed this"; lifecycle answers
"when did this appear/disappear." The two are joined by the same
deterministic `alert_id` at the API layer (fastapi_service/routers/
alert_lifecycle.py), never merged into one file or one dataclass — so
Phase 8's existing, tested acknowledgement behavior is completely
unaffected by this phase.

Reuses the exact durable-JSON-file convention every other store in this
package already uses: `data/agent_reports/alert_lifecycle.json`, a plain
dict keyed by `alert_id`, loaded lazily and rewritten wholesale on each
change (identical shape to kill_switch.py / alert_acknowledgement_store.py).

Contains ONLY alert lifecycle metadata — never a copy of underlying
business figures (no customer names beyond the `source` field an alert
already carries, no rupee amounts, no stock quantities).

States: ACTIVE, RESOLVED. "REACTIVATED" is not a persistent status an
alert is stuck in — it is the transition recorded in `lifecycle_history`
the moment a RESOLVED alert is observed again; the stored `status`
normalizes to ACTIVE immediately after, exactly mirroring how a real alert
simply "is active again," not "permanently in a reactivated state."
Callers that want "recently reactivated" alerts read the history for a
`"reactivated"` event within a recent window, not a separate status value.

Idempotent by construction: every observation is keyed by the same
deterministic `alert_id` next-app/lib/domain/alert-center.ts and
alert_observation.py both compute — repeating the same observation only
ever updates `last_seen_at` on the SAME record, never creates a second one.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). alert_lifecycle.json
# was split between the repo-root and fastapi_service-cwd-resolved
# locations — same 8 alert identities in both, but the fastapi_service
# copy had a 126-entry continuous run_log vs. the repo-root copy's single
# stale entry. The fastapi_service copy's content (which strictly
# dominates on every one of the 8 shared records) was adopted as the
# repo-root canonical file's content before this fix was applied — the
# pre-adoption repo-root content was archived, never deleted. See
# PHASE73A_DATA_INTEGRITY_REPORT.md / PHASE73A_RECONCILIATION_PROPOSAL.md
# for the full migration record.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "alert_lifecycle.json"
MAX_HISTORY_KEPT = 100
MAX_RUN_LOG_KEPT = 500


@dataclass
class LifecycleRecord:
    alert_id: str
    category: str
    type: str
    source: str
    severity: str
    explanation: str
    first_seen_at: str
    last_seen_at: str
    status: str  # "ACTIVE" | "RESOLVED"
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "category": self.category,
            "type": self.type,
            "source": self.source,
            "severity": self.severity,
            "explanation": self.explanation,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
            "status": self.status,
            "history": self.history,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "LifecycleRecord":
        return LifecycleRecord(
            alert_id=raw["alert_id"],
            category=raw.get("category", ""),
            type=raw.get("type", ""),
            source=raw.get("source", ""),
            severity=raw.get("severity", ""),
            explanation=raw.get("explanation", ""),
            first_seen_at=raw.get("first_seen_at", ""),
            last_seen_at=raw.get("last_seen_at", ""),
            status=raw.get("status", "ACTIVE"),
            history=list(raw.get("history", [])),
        )


@dataclass
class ObservationSummary:
    observed_at: str
    new_ids: list[str]
    reactivated_ids: list[str]
    resolved_ids: list[str]
    total_active: int
    total_observed: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "observed_at": self.observed_at,
            "new": self.new_ids,
            "reactivated": self.reactivated_ids,
            "resolved": self.resolved_ids,
            "total_active": self.total_active,
            "total_observed": self.total_observed,
        }


class AlertLifecycleStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, LifecycleRecord] | None = None
        self._meta: dict[str, Any] | None = None

    # ------------------------------------------------------------------
    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: LifecycleRecord.from_dict(v) for k, v in raw.get("records", {}).items()}
                self._meta = raw.get("meta", {})
            except (json.JSONDecodeError, OSError):
                self._records, self._meta = {}, {}
        else:
            self._records, self._meta = {}, {}
        self._meta.setdefault("activation_date", None)
        self._meta.setdefault("run_log", [])

    def _persist(self) -> None:
        self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "records": {k: v.to_dict() for k, v in self._records.items()},
            "meta": self._meta,
        }
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)

    # ------------------------------------------------------------------
    def record_observation(self, observed_alerts: list[dict[str, Any]], observed_at: str | None = None) -> ObservationSummary:
        """The core, honest lifecycle update. `observed_alerts` must be a
        REAL, current observation (alert_observation.observe_current_alerts())
        — never a fabricated or backfilled list. Idempotent: calling this
        twice with the identical `observed_alerts` only updates
        `last_seen_at`, never creates a duplicate record or a spurious
        reactivation."""
        self._load()
        now = observed_at or datetime.now(timezone.utc).isoformat()

        if self._meta.get("activation_date") is None:
            self._meta["activation_date"] = now

        current_ids: set[str] = set()
        new_ids: list[str] = []
        reactivated_ids: list[str] = []

        for a in observed_alerts:
            alert_id = a["id"]
            current_ids.add(alert_id)
            existing = self._records.get(alert_id)
            if existing is None:
                self._records[alert_id] = LifecycleRecord(
                    alert_id=alert_id,
                    category=a["category"],
                    type=a["type"],
                    source=a["source"],
                    severity=a["severity"],
                    explanation=a["explanation"],
                    first_seen_at=now,
                    last_seen_at=now,
                    status="ACTIVE",
                    history=[{"event": "first_seen", "timestamp": now}],
                )
                new_ids.append(alert_id)
            else:
                was_resolved = existing.status == "RESOLVED"
                existing.last_seen_at = now
                existing.severity = a["severity"]
                existing.explanation = a["explanation"]
                existing.status = "ACTIVE"
                if was_resolved:
                    existing.history.append({"event": "reactivated", "timestamp": now})
                    reactivated_ids.append(alert_id)
                existing.history = existing.history[-MAX_HISTORY_KEPT:]

        resolved_ids: list[str] = []
        for alert_id, rec in self._records.items():
            if alert_id not in current_ids and rec.status == "ACTIVE":
                rec.status = "RESOLVED"
                rec.history.append({"event": "resolved", "timestamp": now})
                rec.history = rec.history[-MAX_HISTORY_KEPT:]
                resolved_ids.append(alert_id)

        run_log: list[dict[str, Any]] = self._meta.get("run_log", [])
        run_log.append({"observed_at": now, "observed_count": len(observed_alerts)})
        self._meta["run_log"] = run_log[-MAX_RUN_LOG_KEPT:]

        self._persist()

        total_active = sum(1 for r in self._records.values() if r.status == "ACTIVE")
        return ObservationSummary(
            observed_at=now,
            new_ids=new_ids,
            reactivated_ids=reactivated_ids,
            resolved_ids=resolved_ids,
            total_active=total_active,
            total_observed=len(observed_alerts),
        )

    # ------------------------------------------------------------------
    def list_all(self, categories: Iterable[str] | None = None) -> list[LifecycleRecord]:
        self._load()
        records = list(self._records.values())
        if categories is not None:
            allowed = set(categories)
            records = [r for r in records if r.category in allowed]
        return records

    def get_meta(self) -> dict[str, Any]:
        self._load()
        run_log = self._meta.get("run_log", [])
        return {
            "activation_date": self._meta.get("activation_date"),
            "last_run_at": run_log[-1]["observed_at"] if run_log else None,
            "run_count": len(run_log),
        }

    def detect_gaps(self, expected_interval_minutes: float) -> list[dict[str, Any]]:
        """Real gap detection derived only from actually-recorded run
        timestamps — never inferred or assumed. A gap is flagged when the
        real elapsed time between two consecutive genuine runs exceeds
        2x the expected interval, honestly signalling that the scheduler
        was not running (or failed) for that stretch, per Part D's
        explicit 'do not infer continuity' rule."""
        self._load()
        run_log: list[dict[str, Any]] = self._meta.get("run_log", [])
        if len(run_log) < 2:
            return []
        threshold_seconds = expected_interval_minutes * 60 * 2
        gaps: list[dict[str, Any]] = []
        for prev, curr in zip(run_log, run_log[1:]):
            try:
                t_prev = datetime.fromisoformat(prev["observed_at"])
                t_curr = datetime.fromisoformat(curr["observed_at"])
            except (KeyError, ValueError):
                continue
            elapsed = (t_curr - t_prev).total_seconds()
            if elapsed > threshold_seconds:
                gaps.append({"gap_start": prev["observed_at"], "gap_end": curr["observed_at"], "missed_minutes": round(elapsed / 60, 1)})
        return gaps

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._records, self._meta = {}, {"activation_date": None, "run_log": []}


_STORE: AlertLifecycleStore | None = None


def get_lifecycle_store() -> AlertLifecycleStore:
    global _STORE
    if _STORE is None:
        _STORE = AlertLifecycleStore()
    return _STORE
