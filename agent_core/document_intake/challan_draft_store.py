"""Challan Vision OCR draft persistence — MASTER TASK v4, Phase 3.

Same thread-locked, lazy-loaded JSON store pattern as
agent_core.quotation.rfq_draft_store / agent_core.collection_intelligence.
payment_chaser_draft_store — one record per uploaded challan, status
draft -> approved/rejected (one-way; never reopened; a corrected re-scan
is a new draft, not an edit of an old one — same "never overwrite
history" discipline).
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "document_intake"
DEFAULT_STORE_FILE = "challan_drafts.json"

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"


class ChallanDraftStore:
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

    def save_draft(self, extraction: dict[str, Any], match_report: dict[str, Any], source_filename: str, created_by: str) -> dict[str, Any]:
        with self._lock:
            self._load()
            draft_id = str(uuid.uuid4())
            record = {
                "draft_id": draft_id,
                "status": STATUS_DRAFT,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "created_by": created_by,
                "source_filename": source_filename,
                "extraction": extraction,
                "match_report": match_report,
                "decided_at": None,
                "decided_by": None,
                "saved_entries": None,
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

    def decide(self, draft_id: str, status: str, decided_by: str, saved_entries: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        if status not in (STATUS_APPROVED, STATUS_REJECTED):
            raise ValueError(f"status must be {STATUS_APPROVED!r} or {STATUS_REJECTED!r}, got {status!r}")
        with self._lock:
            self._load()
            record = self._records.get(draft_id)
            if record is None:
                raise KeyError(f"no challan draft with id {draft_id!r}")
            if record["status"] != STATUS_DRAFT:
                raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r}) — never re-decided")
            record["status"] = status
            record["decided_at"] = datetime.now(timezone.utc).isoformat()
            record["decided_by"] = decided_by
            record["saved_entries"] = saved_entries
            self._persist()
            return record

    def reset(self) -> None:
        self._records = None


_STORE: ChallanDraftStore | None = None


def get_challan_draft_store() -> ChallanDraftStore:
    global _STORE
    if _STORE is None:
        _STORE = ChallanDraftStore()
    return _STORE


def reset_challan_draft_store() -> None:
    global _STORE
    _STORE = None
