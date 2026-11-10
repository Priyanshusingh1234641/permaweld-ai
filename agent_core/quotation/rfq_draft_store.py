"""RFQ draft persistence — MASTER TASK v4, Phase 1.

Same thread-locked, lazy-loaded JSON store pattern already established
throughout this codebase (agent_core.llm.feedback.AiFeedbackStore,
agent_core.stock_manager_reports.store.StockReportStore, etc.) — never
a new database. One record per draft, status draft -> approved/
rejected (one-way; a rejected or approved draft is never silently
reopened — create a new draft instead, same "never overwrite history"
discipline the stock-manager-report store already uses).

Deliberately NOT yet wired into the unified Approval Engine
(agent_core.approval.approval_engine) — MASTER TASK v4 Phase 7's own
explicit scope is making /approvals list every pending action type,
quotes included; this simpler status field is this phase's own smaller
step, not a shortcut around that later unification.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "quotations"
DEFAULT_STORE_FILE = "rfq_drafts.json"

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"


class RfqDraftStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    self._records = json.load(f)
            except (json.JSONDecodeError, OSError):
                self._records = {}
        else:
            self._records = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._records, f, indent=2, ensure_ascii=False, default=str)
        tmp.replace(self._path)

    def save_draft(self, draft: dict[str, Any], rfq_text: str, created_by: str) -> dict[str, Any]:
        with self._lock:
            self._load()
            draft_id = str(uuid.uuid4())
            record = {
                "draft_id": draft_id,
                "status": STATUS_DRAFT,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "created_by": created_by,
                "rfq_text": rfq_text,
                "draft": draft,
                "decided_at": None,
                "decided_by": None,
                "quote_no": None,
            }
            self._records[draft_id] = record
            self._persist()
            return record

    def get(self, draft_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._load()
            return self._records.get(draft_id)

    def list_all(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            self._load()
            records = list(self._records.values())
            if status is not None:
                records = [r for r in records if r.get("status") == status]
            return sorted(records, key=lambda r: r.get("created_at", ""), reverse=True)

    def decide(self, draft_id: str, status: str, decided_by: str, quote_no: str | None = None) -> dict[str, Any]:
        """status must be STATUS_APPROVED or STATUS_REJECTED. Raises
        KeyError if the draft doesn't exist, ValueError if it has
        already been decided — a decision is one-way, never silently
        overwritten by a second call."""
        if status not in (STATUS_APPROVED, STATUS_REJECTED):
            raise ValueError(f"status must be {STATUS_APPROVED!r} or {STATUS_REJECTED!r}, got {status!r}")
        with self._lock:
            self._load()
            record = self._records.get(draft_id)
            if record is None:
                raise KeyError(f"no draft with id {draft_id!r}")
            if record["status"] != STATUS_DRAFT:
                raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r}) — never re-decided")
            record["status"] = status
            record["decided_at"] = datetime.now(timezone.utc).isoformat()
            record["decided_by"] = decided_by
            record["quote_no"] = quote_no
            self._persist()
            return record

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._records = None


_STORE: RfqDraftStore | None = None


def get_rfq_draft_store() -> RfqDraftStore:
    global _STORE
    if _STORE is None:
        _STORE = RfqDraftStore()
    return _STORE


def reset_rfq_draft_store() -> None:
    global _STORE
    _STORE = None
