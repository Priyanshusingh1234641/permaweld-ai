"""Append-only, hash-chained audit log — MASTER TASK v4, Phase 7.

A SEPARATE file/store from the pre-existing `agent_activity_log.json`
(agent_core/integrations/activity_logging.py) — that one truncates to
the most recent MAX_ENTRIES_KEPT entries and has no integrity chain;
it stays exactly as-is for every existing caller. This module is the
genuinely tamper-evident record Phase 7 asks for: every entry's own
hash is computed over its own fields PLUS the previous entry's hash,
so altering or deleting any past entry breaks every hash after it —
detectable by verify_chain(), never silently accepted.

Every write is append-only: entries are appended to a JSON-lines file
(one JSON object per line) and the file is opened in append mode —
there is no code path in this module that rewrites, truncates, or
deletes a previously-written line.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "audit_log"
DEFAULT_LOG_FILE = "audit_log.jsonl"

GENESIS_HASH = "0" * 64

# The one real, permanent log. Anything resolving to this directory is
# the live business record, not a test artefact.
REAL_LOG_DIR = DEFAULT_LOG_DIR

# Set to "1" only by something that genuinely MEANS to write a real entry
# from inside a test or an isolated run (there is no such caller today —
# it exists so the guard below can be deliberately overridden in a
# one-off rather than being edited out of the code).
ALLOW_REAL_WRITE_ENV = "PERMAWELD_ALLOW_REAL_AUDIT_LOG"

_lock = threading.Lock()


class RealAuditLogWriteBlocked(RuntimeError):
    """Raised instead of appending a test artefact to the real log.

    THE INCIDENT THIS EXISTS FOR, 2026-12-14. A reproduction script for
    Mani's awarded-entry bug isolated its record stores with
    PortalPaths.under(tmpdir) — which did isolate them — and then wrote
    two entries (seq 483-484) into the real, permanent, hash-chained
    data/audit_log/audit_log.jsonl, naming a real member of staff as the
    actor because that is the string the script passed. They could not be
    removed: the log is append-only and hash-chained, which is the whole
    point of it. Only a correcting entry (seq 485) could be added.

    The hole was that PortalPaths.under() redirected four JSON files and
    the audit log's path is a separate module-level singleton, so
    "isolated" was true of the stores and false of the log. Isolating the
    log is now part of PortalPaths.under() (agent_core/portal/config.py),
    and this guard is the backstop for every other way in.
    """


def _running_under_pytest() -> bool:
    """True inside a pytest process. PYTEST_CURRENT_TEST is set per test;
    the sys.modules check also covers collection and fixture setup, and a
    helper imported by a test but executed at module scope."""
    return "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules


def _hard_real_log_dir() -> Path:
    """data/audit_log, recomputed from this file every call.

    DELIBERATELY NOT the REAL_LOG_DIR global. A test for "the real log
    refuses a write" has, by construction, a failure mode of writing to
    the real log, so such a test redirects REAL_LOG_DIR at a stand-in
    directory and asserts against that instead. That redirection must not
    be able to make the GENUINE path look safe — which is exactly what it
    did on the first attempt, and ten test entries (seq 486-495) went
    into the permanent log during mutation runs as a result.

    So this is a second, independent check that no patch of a module
    global can reach, and `_why_real_write_is_blocked` consults it
    separately from the configurable one. Defeating it takes editing this
    function, not pointing a name somewhere else.
    """
    return Path(__file__).resolve().parents[2] / "data" / "audit_log"


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        # An unresolvable path is not the directory in question.
        return False


def _why_real_write_is_blocked(log_dir: Path) -> str | None:
    """The reason this append must not happen, or None if it may.

    Two independent reasons, so that neutralising either one still leaves
    the other standing:

      1. the configured real log (REAL_LOG_DIR) from inside pytest, and
      2. the genuine data/audit_log path from inside pytest, recomputed
         rather than read from a global — see _hard_real_log_dir().
    """
    if os.environ.get(ALLOW_REAL_WRITE_ENV) == "1":
        return None
    if not _running_under_pytest():
        return None
    if _same_dir(log_dir, _hard_real_log_dir()):
        return (
            "a pytest process must never append to the permanent audit log at "
            "data/audit_log — this check is independent of REAL_LOG_DIR and of "
            "how the test is configured"
        )
    if _same_dir(log_dir, REAL_LOG_DIR):
        return "a pytest process must never append to the real audit log"
    return None


def _compute_hash(prev_hash: str, seq: int, timestamp: str, actor: str, action: str, details: dict[str, Any]) -> str:
    payload = json.dumps(
        {"prev_hash": prev_hash, "seq": seq, "timestamp": timestamp, "actor": actor, "action": action, "details": details},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, log_dir: Path | str = DEFAULT_LOG_DIR, log_file: str = DEFAULT_LOG_FILE) -> None:
        self._log_dir = Path(log_dir)
        self._log_file = log_file

    @property
    def _path(self) -> Path:
        return self._log_dir / self._log_file

    def _blocked_reason(self) -> str | None:
        """Why an append to THIS log must be refused, or None. Reads are
        never blocked — verifying or listing the real chain from a test is
        both safe and useful; only writing a test artefact into it is not.

        A caller that needs to know in advance (the Portal store does, so
        it can redirect rather than crash) can call this."""
        return _why_real_write_is_blocked(self._log_dir)

    def is_the_real_log(self) -> bool:
        """Against the CONFIGURED real log — so a test can stand one in.
        For "is this really data/audit_log", regardless of configuration,
        see _hard_real_log_dir()."""
        return _same_dir(self._log_dir, REAL_LOG_DIR) or _same_dir(self._log_dir, _hard_real_log_dir())

    def _read_all_lines(self) -> list[dict[str, Any]]:
        if not self._path.exists():
            return []
        entries: list[dict[str, Any]] = []
        with open(self._path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return entries

    def append(self, actor: str, action: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        """The one real write. Appends one JSON line; never rewrites or
        removes an existing line. Returns the persisted entry."""
        details = details or {}
        # Refuse BEFORE taking the lock or creating the directory — see
        # RealAuditLogWriteBlocked. A refusal must leave the real log
        # byte-identical, so nothing at all happens first.
        reason = self._blocked_reason()
        if reason is not None:
            raise RealAuditLogWriteBlocked(
                f"Refusing to append to the real audit log at {self._path}: {reason}. "
                f"Point the log at a temporary directory instead — "
                f"PortalPaths.under(tmp) now does this for you, or set "
                f"agent_core.integrations.audit_log._LOG = AuditLog(log_dir=tmp). "
                f"Override only with {ALLOW_REAL_WRITE_ENV}=1, and only if you really "
                f"mean to write a permanent entry."
            )
        with _lock:
            self._log_dir.mkdir(parents=True, exist_ok=True)
            existing = self._read_all_lines()
            seq = len(existing)
            prev_hash = existing[-1]["entry_hash"] if existing else GENESIS_HASH
            timestamp = datetime.now(timezone.utc).isoformat()
            entry_hash = _compute_hash(prev_hash, seq, timestamp, actor, action, details)
            entry = {
                "seq": seq,
                "timestamp": timestamp,
                "actor": actor,
                "action": action,
                "details": details,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
            }
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")
            return entry

    def list_all(self, limit: int | None = None, offset: int = 0) -> list[dict[str, Any]]:
        """Newest first. Never raises on a corrupt/truncated line — a
        malformed line is simply skipped (and would independently show
        up as a broken chain via verify_chain())."""
        entries = self._read_all_lines()
        entries = list(reversed(entries))
        if offset:
            entries = entries[offset:]
        if limit is not None:
            entries = entries[:limit]
        return entries

    def verify_chain(self) -> dict[str, Any]:
        """Recomputes every entry's hash from its own fields and
        compares against both the stored entry_hash and the next
        entry's prev_hash. Returns {"valid": bool, "total_entries": int,
        "broken_at_seq": int | None, "reason": str | None} — the first
        break found, never silently continuing past it."""
        entries = self._read_all_lines()
        expected_prev = GENESIS_HASH
        for entry in entries:
            recomputed = _compute_hash(entry["prev_hash"], entry["seq"], entry["timestamp"], entry["actor"], entry["action"], entry["details"])
            if entry["prev_hash"] != expected_prev:
                return {"valid": False, "total_entries": len(entries), "broken_at_seq": entry["seq"], "reason": "prev_hash does not match the preceding entry's real hash"}
            if entry["entry_hash"] != recomputed:
                return {"valid": False, "total_entries": len(entries), "broken_at_seq": entry["seq"], "reason": "entry_hash does not match this entry's own recomputed hash — content was altered"}
            expected_prev = entry["entry_hash"]
        return {"valid": True, "total_entries": len(entries), "broken_at_seq": None, "reason": None}


_LOG: AuditLog | None = None


def get_audit_log() -> AuditLog:
    global _LOG
    if _LOG is None:
        _LOG = AuditLog()
    return _LOG


def reset_audit_log() -> None:
    global _LOG
    _LOG = None


def record_decision(
    source_type: str,
    item_id: str,
    decision: str,
    decided_by: str,
    reason: str | None = None,
    extra: dict[str, Any] | None = None,
    log: "AuditLog | None" = None,
) -> dict[str, Any]:
    """The one helper every Phase 1-6 approve/reject service calls —
    never a bespoke logging call per phase. `action` is shaped
    "<source_type>.<decision>" (e.g. "rfq.approved") matching the
    action_firewall.py action_id convention (minus the _draft suffix)
    so an audit entry and its firewall classification are trivially
    cross-referenced by a human reading the log.

    `log` addresses a specific AuditLog instead of the process-wide one —
    an isolated PortalStore passes its own (agent_core/portal/store.py).
    It goes through this function rather than calling append() directly
    so that the entry SHAPE has exactly one definition, and so that the
    many tests which patch record_decision to inspect its arguments keep
    seeing every portal write.
    """
    details = {"item_id": item_id, "decision": decision, **({"reason": reason} if reason else {}), **(extra or {})}
    return (log or get_audit_log()).append(actor=decided_by, action=f"{source_type}.{decision}", details=details)
