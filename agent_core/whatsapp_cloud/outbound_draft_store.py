"""WhatsApp Cloud API — outbound draft persistence, MASTER TASK v4,
Phase 6.

Same small draft/approved/rejected pattern as the other MASTER TASK v4
stores — a human must approve the specific (template, recipient,
params) combination before send_approved_template() is ever called,
and even then it is still gated by WHATSAPP_ENABLED + the kill switch.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "whatsapp_cloud"
DEFAULT_STORE_FILE = "outbound_drafts.json"

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"


class WhatsAppOutboundDraftStore:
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

    def save_draft(self, template_name: str, to_number: str, params: dict[str, Any], created_by: str) -> dict[str, Any]:
        with self._lock:
            self._load()
            draft_id = str(uuid.uuid4())
            record = {
                "draft_id": draft_id,
                "status": STATUS_DRAFT,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "created_by": created_by,
                "template_name": template_name,
                "to_number": to_number,
                "params": params,
                "decided_at": None,
                "decided_by": None,
                "send_result": None,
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

    def decide(self, draft_id: str, status: str, decided_by: str, send_result: dict[str, Any] | None = None) -> dict[str, Any]:
        if status not in (STATUS_APPROVED, STATUS_REJECTED):
            raise ValueError(f"status must be {STATUS_APPROVED!r} or {STATUS_REJECTED!r}, got {status!r}")
        with self._lock:
            self._load()
            record = self._records.get(draft_id)
            if record is None:
                raise KeyError(f"no outbound draft with id {draft_id!r}")
            if record["status"] != STATUS_DRAFT:
                raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r}) — never re-decided")
            record["status"] = status
            record["decided_at"] = datetime.now(timezone.utc).isoformat()
            record["decided_by"] = decided_by
            record["send_result"] = send_result
            self._persist()
            return record

    def reset(self) -> None:
        self._records = None


_STORE: WhatsAppOutboundDraftStore | None = None


def get_whatsapp_outbound_draft_store() -> WhatsAppOutboundDraftStore:
    global _STORE
    if _STORE is None:
        _STORE = WhatsAppOutboundDraftStore()
    return _STORE


def reset_whatsapp_outbound_draft_store() -> None:
    global _STORE
    _STORE = None
