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
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "audit_log"
DEFAULT_LOG_FILE = "audit_log.jsonl"

GENESIS_HASH = "0" * 64

_lock = threading.Lock()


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


def record_decision(source_type: str, item_id: str, decision: str, decided_by: str, reason: str | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """The one helper every Phase 1-6 approve/reject service calls —
    never a bespoke logging call per phase. `action` is shaped
    "<source_type>.<decision>" (e.g. "rfq.approved") matching the
    action_firewall.py action_id convention (minus the _draft suffix)
    so an audit entry and its firewall classification are trivially
    cross-referenced by a human reading the log."""
    details = {"item_id": item_id, "decision": decision, **({"reason": reason} if reason else {}), **(extra or {})}
    return get_audit_log().append(actor=decided_by, action=f"{source_type}.{decision}", details=details)
