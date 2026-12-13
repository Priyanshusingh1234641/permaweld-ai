"""Tally sync run status + cross-process "only one at a time" lock.

Owner request, 2026-11-25 — the Tally voucher ingestion (run_scheduled_
ingestion(), ~4-8 minutes for a full pass: run_ingestion() + the line-
item detail legs) was being called SYNCHRONOUSLY by the Node scheduler
with a 180-second client timeout. The timeout never stopped the real
Python-side work (axios's timeout only abandons the client-side wait —
no cancellation signal reaches FastAPI), so a timed-out tick left
genuine ingestion work still running in a FastAPI worker thread while
the NEXT tick (or startup catch-up) could start ANOTHER overlapping run
against the same Tally connection and the same historical store —
confirmed live in logs/express_task.log's own repeating "today's 5:30am
slot already passed" + "timeout of 180000ms exceeded" pattern.

This module gives both the Tally ingestion job AND the stock/ledger
master sync (agent_core.tally_history.master_sync.
run_stock_and_outstanding_sync()) ONE shared answer to two questions:
"is a sync already running right now" (an OS-level file lock — via the
same `filelock` library agent_core.tally_history.store.py's own
append_records() already depends on, so no new dependency) and "what
happened the last time each job type ran" (a small per-job-type status
record, same lazy-load/atomic-write JSON-file convention every other
agent_core store already uses).

Why a REAL OS-level lock (filelock), not a "write a marker file and
check if it exists" convention: an OS-level lock is released
automatically by the operating system the instant the holding process
exits or the file descriptor closes — including a hard crash — so there
is no "stale lock file left behind by a dead process" cleanup problem,
unlike a plain marker file. This is deliberately a DIFFERENT lock file
from TallyHistoricalStore's own per-write append lock (store.py's
_lock_path) — that one protects a single read-merge-write and is held
for milliseconds, many times per sync; this one is held for the WHOLE
sync (minutes) and exists only to stop two whole sync runs overlapping,
not to protect any one file write.

Why a background thread, not FastAPI's BackgroundTasks: this app has no
existing use of BackgroundTasks anywhere (confirmed by search), and a
plain daemon thread is simpler to reason about and to unit-test (no
TestClient/event-loop machinery needed to exercise the real "did the
lock actually get released" behavior).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from filelock import FileLock, Timeout as FileLockTimeout

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_history"
DEFAULT_STORE_FILE = "sync_run_status.json"
DEFAULT_LOCK_FILE = "sync_run.lock"

STATUS_IDLE = "idle"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_ERROR = "error"

JOB_TALLY_INGESTION = "tally_ingestion"
JOB_STOCK_MASTER_SYNC = "stock_master_sync"
# Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
# (ledgers/groups/stock items/etc.) was never on any schedule at all —
# only run_stock_and_outstanding_sync() was, and that function never
# writes to the ledger_master entity type, which is why it sat stale
# since 2026-10-15 with no job ever refreshing it. Shares this module's
# ONE cross-process lock with the other two job types, same as them.
JOB_MASTER_DATA_SYNC = "master_data_sync"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class JobRunStatus:
    status: str = STATUS_IDLE
    started_at: str | None = None
    completed_at: str | None = None
    duration_seconds: float | None = None
    result: dict[str, Any] | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JobRunStatus":
        return cls(
            status=data.get("status", STATUS_IDLE),
            started_at=data.get("started_at"),
            completed_at=data.get("completed_at"),
            duration_seconds=data.get("duration_seconds"),
            result=data.get("result"),
            error=data.get("error"),
        )


class SyncRunStatusStore:
    """Per-job-type status record. NOT what enforces "only one at a
    time" (that's the separate FileLock in try_start_run() below) — this
    only answers "what's the current/last known state of job X,"
    independent of whichever job (if any) currently holds the lock."""

    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRunStatus] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, JobRunStatus]:
        if self._jobs is not None:
            return self._jobs
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._jobs = {k: JobRunStatus.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                self._jobs = {}
        else:
            self._jobs = {}
        return self._jobs

    def _persist(self) -> None:
        jobs = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in jobs.items()}, f, indent=2, ensure_ascii=False, default=str)

    def get(self, job_type: str) -> JobRunStatus:
        with self._lock:
            return self._load().get(job_type) or JobRunStatus()

    def get_all(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {k: v.to_dict() for k, v in self._load().items()}

    def mark_running(self, job_type: str, started_at: str) -> None:
        with self._lock:
            jobs = self._load()
            jobs[job_type] = JobRunStatus(status=STATUS_RUNNING, started_at=started_at)
            self._persist()

    def mark_completed(self, job_type: str, started_at: str, result: dict[str, Any]) -> None:
        with self._lock:
            jobs = self._load()
            completed_at = _now()
            duration = (datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)).total_seconds()
            jobs[job_type] = JobRunStatus(
                status=STATUS_SUCCESS, started_at=started_at, completed_at=completed_at,
                duration_seconds=round(duration, 2), result=result,
            )
            self._persist()

    def mark_failed(self, job_type: str, started_at: str, error: str) -> None:
        with self._lock:
            jobs = self._load()
            completed_at = _now()
            duration = (datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)).total_seconds()
            jobs[job_type] = JobRunStatus(
                status=STATUS_ERROR, started_at=started_at, completed_at=completed_at,
                duration_seconds=round(duration, 2), error=error,
            )
            self._persist()

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._jobs = None


_STATUS_STORE: SyncRunStatusStore | None = None


def get_sync_run_status_store() -> SyncRunStatusStore:
    global _STATUS_STORE
    if _STATUS_STORE is None:
        _STATUS_STORE = SyncRunStatusStore()
    return _STATUS_STORE


_lock_dir_for_tests: Path | None = None


def _lock_path() -> Path:
    base = _lock_dir_for_tests or DEFAULT_STORE_DIR
    return Path(base) / DEFAULT_LOCK_FILE


_LOCK_ANSWER_WAIT_SECONDS = 5.0


def try_start_run(
    job_type: str,
    work_fn: Callable[[], dict[str, Any]],
    status_store: SyncRunStatusStore | None = None,
) -> bool:
    """Attempts to start `work_fn` in a background thread, guarded by the
    ONE shared cross-process sync lock (so a Tally ingestion run and a
    stock-master-sync run — or two overlapping triggers of the same job
    — can never run at the same time). Returns True if the run was
    started, False if another sync already holds the lock (caller
    should treat False as "already running," never as a failure to
    report or retry immediately).

    The acquire AND the release both happen INSIDE the same background
    thread — confirmed live (and covered by this module's own test)
    that `filelock`'s Windows backend does not fully release a lock when
    `.acquire()` and `.release()` run on different threads: the OS-level
    lock stays held forever even though `.release()` reports no error,
    permanently wedging every future sync attempt. The background thread
    signals back (via a plain threading.Event, not the lock itself) the
    instant it knows whether it got the lock — `lock.acquire(timeout=0)`
    is non-blocking, so that signal arrives near-instantly, and this
    function still returns a fast, synchronous True/False to the caller
    without waiting for `work_fn()` itself to finish."""
    store = status_store or get_sync_run_status_store()
    lock = FileLock(str(_lock_path()))
    acquired = threading.Event()
    outcome: dict[str, bool] = {"started": False}

    def _run() -> None:
        try:
            lock.acquire(timeout=0)
        except FileLockTimeout:
            outcome["started"] = False
            acquired.set()
            return
        outcome["started"] = True
        started_at = _now()
        store.mark_running(job_type, started_at)
        acquired.set()
        try:
            result = work_fn()
            store.mark_completed(job_type, started_at, result)
        except Exception as exc:  # noqa: BLE001 — a failed sync must be recorded, never silently lost
            store.mark_failed(job_type, started_at, f"{type(exc).__name__}: {exc}")
        finally:
            lock.release()

    threading.Thread(target=_run, daemon=True, name=f"sync-run-{job_type}").start()
    acquired.wait(timeout=_LOCK_ANSWER_WAIT_SECONDS)
    return outcome["started"]


def run_under_sync_lock(
    job_type: str,
    work_fn: Callable[[], dict[str, Any]],
    status_store: SyncRunStatusStore | None = None,
) -> tuple[bool, dict[str, Any] | None]:
    """Synchronous twin of try_start_run(): runs `work_fn` INLINE on the
    calling thread under the SAME shared cross-process lock, and returns
    `(True, result)`. Returns `(False, None)` immediately if another sync
    already holds the lock — the caller decides what to tell its client.

    Added 2026-12-13. The synchronous POST /tally-connect/ingest-historical
    route took no lock at all, so it could run concurrently with a
    scheduled/background sync — or with another copy of itself — against
    Tally's single HTTP worker and the same historical store. Hit for
    real on 2026-12-13: a 10-minute client timeout on that route led to a
    re-run while the first was still working server-side (the HTTP
    client's timeout abandons the wait, it does not cancel the work), so
    two full ingestions overlapped. Nothing was corrupted — store writes
    hold their own file lock and are key-idempotent — but it is precisely
    the overlap the lock exists to prevent.

    Unlike try_start_run(), NO background thread is involved, because
    acquire and release both happen here on one thread. That is required,
    not incidental: `filelock`'s Windows backend does not fully release a
    lock acquired on a different thread (see try_start_run()'s own
    docstring for the wedge that causes). A synchronous caller is the one
    case where same-thread acquire/release is naturally satisfied.

    Status bookkeeping is identical to try_start_run()'s, so
    /tally-connect/sync-status reports a synchronous run exactly as it
    reports a background one."""
    store = status_store or get_sync_run_status_store()
    lock = FileLock(str(_lock_path()))
    try:
        lock.acquire(timeout=0)
    except FileLockTimeout:
        return False, None

    started_at = _now()
    store.mark_running(job_type, started_at)
    try:
        result = work_fn()
        store.mark_completed(job_type, started_at, result)
        return True, result
    except Exception as exc:  # noqa: BLE001 — recorded, then re-raised for the caller's own error handling
        store.mark_failed(job_type, started_at, f"{type(exc).__name__}: {exc}")
        raise
    finally:
        lock.release()
