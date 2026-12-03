"""Shared primitives for a JSON store several desks can write concurrently.

Urgent fix, 2026-12-03: `quote_log.json`/`quote_counter.json` (and the same
read-whole/write-whole pattern in PortalStore's tenders.json/awarded.json/
sales_invoices.json) had no lock around their read-check-write cycle. Two
near-simultaneous saves — two desks, or one fast double-click — could both
read the same prior state, both pass the uniqueness check, and the second
write would silently discard the first save's new entry, since each writer
serializes its OWN full in-memory list without knowing about the other's.

`lock_for()` gives every caller one process-wide lock per file path, so the
whole read-check-write sequence can be held under one `with` block.
`atomic_write_json()` is the other half: write a temp file, fsync it, then
`os.replace()` it into place, so a crash or power loss mid-write can never
leave the real file truncated or half-written — it is always either fully
the old content or fully the new content.

Why an in-process `threading.Lock` is enough: this app runs FastAPI as a
single uvicorn process (no `--workers`, no `--reload` — see
task_launch_fastapi.bat), so there is exactly one Python interpreter ever
writing these files. The race is between CONCURRENT REQUEST THREADS in
Starlette's own threadpool (every route here is a sync `def`, which
Starlette runs off the event loop in a thread), not separate OS processes
— a lock scoped to this one process's memory is both necessary and
sufficient. It would NOT be enough if this ever ran with multiple worker
processes; flag that to the owner before changing `--workers`.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from typing import Any

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def lock_for(path: str) -> threading.Lock:
    """One process-wide lock per normalized file path, created on first
    use and reused by every later caller for that same path — including
    callers in other modules, as long as they resolve to the same file."""
    key = os.path.normcase(os.path.abspath(path))
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _locks[key] = lock
        return lock


def atomic_write_json(path: str, data: Any, *, indent: int | None = 2) -> None:
    """Write temp file -> fsync -> rename. `os.replace` alone (the
    pre-existing PortalStore behavior) already stopped an interrupted
    write from truncating the real file, but without the fsync here the
    temp file's bytes could still be sitting in the OS page cache, not
    actually on disk, at the moment of the rename — a power loss in that
    window could rename in a file whose content never made it to disk.
    This call MUST happen while the caller holds lock_for(path); it does
    not lock internally, so two callers writing the same path without a
    shared lock could still interleave their renames."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
