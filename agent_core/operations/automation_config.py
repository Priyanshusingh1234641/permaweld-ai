"""Per-automation enable/disable configuration — Phase 64.

Same convention as agent_core/collection_intelligence/collection_config_store.py
(MD-only, JSON-persisted, append-only history) — this is the one new piece
of state Phase 64 genuinely needs: today the only way to stop an
automation is the all-or-nothing Kill Switch, or editing code. This gives
each individually-known automation its own on/off flag, checked by that
automation itself before it does any real work, so a disabled automation
cannot run via its own cron tick OR a manual "Run Now" trigger OR a
voice/chat "run this now" request — there is exactly one flag, read by
every caller.

Deliberately lives in agent_core (Python), not server/ (Express), even
though every scheduler that checks it is a TypeScript cron job: Express
already calls FastAPI for the real work almost every tick (pyClient), so
one more such call to check "am I enabled" adds no new hard dependency —
and keeping the flag here means Claude's own automation-control tool
(agent_core/llm/tools.py) can read and write it directly, in-process,
with no new cross-service call in the other direction (Express has no
established way to call back into itself from FastAPI, and building one
only for this would be new, unnecessary coupling — see
PHASE64_COMPLETION_REPORT.md).

Default is enabled=True for every known job — these are all pre-existing,
already-trusted, already-running automations; defaulting to disabled
would be a silent behavior change the first time this file is imported,
which is the opposite of safe.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "automation_config"
DEFAULT_STORE_FILE = "automation_job_config.json"

# The canonical set of known automation job keys — MUST stay in sync with
# server/src/routes/scheduler.routes.ts's own job `key` values (the same
# keys the Automation Center's "Scheduled Jobs" list already uses), so a
# toggle here and a toggle there are always talking about the same job.
# Validated against on every write — never an arbitrary caller-supplied
# string, which would let a typo silently create a dead, never-checked key.
KNOWN_JOB_KEYS: tuple[str, ...] = (
    "core.dailyAlertCheck",
    "core.eveningSummary",
    "core.autoStockReport",
    "snapshot",
    "tallyIngestion",
    # Owner request, 2026-11-25 — agent_core.tally_history.master_sync.
    # run_stock_and_outstanding_sync(), newly scheduled daily (see
    # server/src/services/stockMasterSyncScheduler.ts).
    "stockMasterSync",
    # Added 2026-12-04 (TASK BATCH item 1 follow-up) —
    # agent_core.tally_history.master_sync.run_master_sync() (ledgers/
    # groups/stock items/etc.), newly scheduled daily — see
    # server/src/services/masterDataSyncScheduler.ts.
    "masterDataSync",
    "alertObservation",
    "dataIngestion",
    "dailyReport",
    "quotationFollowup",
    "collectionFollowup",
    # MASTER TASK v4, Phase 8 — found missing while centralizing
    # schedules: both schedulers already called isJobEnabled() with
    # these exact keys and already failed open to enabled (never
    # broken), but neither could ever be PAUSED from the Automation
    # Center, since set_enabled() rejects any key not in this tuple and
    # list_all() never surfaced them to the UI.
    "morningBriefing",
    "businessReportDigest",
    # MASTER TASK v4, Phase 0 — read-only stock manager email fetch
    # (server/src/services/stockManagerEmailFetchScheduler.ts).
    "stockManagerEmailFetch",
    # MASTER TASK v4, Phase 4 — in-app tender deadline reminders
    # (server/src/services/tenderDeadlineReminderScheduler.ts).
    "tenderDeadlineReminder",
)


class UnauthorizedAutomationConfigChangeError(Exception):
    pass


class UnknownAutomationJobError(Exception):
    pass


def _check_role(role: str) -> None:
    if role != "md":
        raise UnauthorizedAutomationConfigChangeError(f"role {role!r} is not authorized to change automation configuration (md only)")


@dataclass
class JobConfig:
    enabled: bool = True
    updated_at: str | None = None
    updated_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JobConfig":
        return cls(enabled=bool(data.get("enabled", True)), updated_at=data.get("updated_at"), updated_by=data.get("updated_by"))


class AutomationConfigStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._jobs: dict[str, JobConfig] | None = None
        self._history: list[dict[str, Any]] = []
        self._loaded = False

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._loaded:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._jobs = {k: JobConfig.from_dict(v) for k, v in (raw.get("jobs") or {}).items()}
                self._history = list(raw.get("history") or [])
            except (json.JSONDecodeError, OSError, KeyError):
                self._jobs = {}
                self._history = []
        else:
            self._jobs = {}
            self._history = []
        self._loaded = True

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({"jobs": {k: v.to_dict() for k, v in self._jobs.items()}, "history": self._history}, f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def is_enabled(self, job_key: str) -> bool:
        """Never raises — an unknown key or any store trouble fails open
        (enabled), the same fail-open philosophy schedulerLock.ts and the
        Kill Switch's own callers already use elsewhere in this codebase:
        a config-read problem must never silently disable an automation
        nobody asked to disable."""
        try:
            with self._lock:
                self._load()
                config = self._jobs.get(job_key)  # type: ignore[union-attr]
                return config.enabled if config else True
        except Exception:  # noqa: BLE001
            return True

    def list_all(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            self._load()
            # Every KNOWN key is always present in the response, even if
            # never explicitly configured (defaulting honestly to enabled).
            return {key: (self._jobs.get(key) or JobConfig()).to_dict() for key in KNOWN_JOB_KEYS}  # type: ignore[union-attr]

    def set_enabled(self, job_key: str, enabled: bool, role: str, username: str) -> JobConfig:
        _check_role(role)
        if job_key not in KNOWN_JOB_KEYS:
            raise UnknownAutomationJobError(f"{job_key!r} is not a known automation job key")
        with self._lock:
            self._load()
            now = datetime.now(timezone.utc).isoformat()
            config = JobConfig(enabled=enabled, updated_at=now, updated_by=username)
            self._jobs[job_key] = config  # type: ignore[index]
            self._history.append({"timestamp": now, "username": username, "job_key": job_key, "enabled": enabled})
            self._history = self._history[-200:]  # bounded, mirrors login_history.json's own cap convention
            self._persist()
            return config

    def history(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            self._load()
            return list(reversed(self._history[-limit:]))

    def reset(self) -> None:
        self._jobs = None
        self._history = []
        self._loaded = False


_STORE: AutomationConfigStore | None = None


def get_automation_config_store() -> AutomationConfigStore:
    global _STORE
    if _STORE is None:
        _STORE = AutomationConfigStore()
    return _STORE
