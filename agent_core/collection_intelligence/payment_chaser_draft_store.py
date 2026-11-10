"""Payment Chaser draft persistence — MASTER TASK v4, Phase 2.

Same thread-locked, lazy-loaded JSON store pattern as
agent_core.quotation.rfq_draft_store.RfqDraftStore (Phase 1) — one record
per draft, status draft -> approved/rejected (one-way; never reopened).
Deliberately NOT yet wired into the unified Approval Engine, for the
exact same reason Phase 1's own draft store isn't: Phase 7's own scope
is unifying every pending-action type (quotes, payment reminders
included) under ONE /approvals page.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "collection_intelligence"
DEFAULT_STORE_FILE = "payment_chaser_drafts.json"

STATUS_DRAFT = "draft"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"


class PaymentChaserDraftStore:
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

    def has_open_draft_for_customer(self, customer_key: str) -> bool:
        """True if a non-decided draft already exists for this customer
        — stops the generate step from piling up duplicate reminders for
        the same party before an existing one has been approved/rejected."""
        with self._lock:
            self._load()
            return any(
                r.get("customer_key") == customer_key and r.get("status") == STATUS_DRAFT
                for r in self._records.values()
            )

    def save_draft(self, chaser: dict[str, Any], customer_key: str | None, created_by: str) -> dict[str, Any]:
        with self._lock:
            self._load()
            draft_id = str(uuid.uuid4())
            record = {
                "draft_id": draft_id,
                "status": STATUS_DRAFT,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "created_by": created_by,
                "customer_key": customer_key,
                "chaser": chaser,
                "decided_at": None,
                "decided_by": None,
                "sent_channel": None,
                "sent_language": None,
                "outbox_id": None,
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

    def decide(
        self, draft_id: str, status: str, decided_by: str,
        sent_channel: str | None = None, sent_language: str | None = None, outbox_id: str | None = None,
    ) -> dict[str, Any]:
        if status not in (STATUS_APPROVED, STATUS_REJECTED):
            raise ValueError(f"status must be {STATUS_APPROVED!r} or {STATUS_REJECTED!r}, got {status!r}")
        with self._lock:
            self._load()
            record = self._records.get(draft_id)
            if record is None:
                raise KeyError(f"no payment chaser draft with id {draft_id!r}")
            if record["status"] != STATUS_DRAFT:
                raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r}) — never re-decided")
            record["status"] = status
            record["decided_at"] = datetime.now(timezone.utc).isoformat()
            record["decided_by"] = decided_by
            record["sent_channel"] = sent_channel
            record["sent_language"] = sent_language
            record["outbox_id"] = outbox_id
            self._persist()
            return record

    def reset(self) -> None:
        self._records = None


_STORE: PaymentChaserDraftStore | None = None


def get_payment_chaser_draft_store() -> PaymentChaserDraftStore:
    global _STORE
    if _STORE is None:
        _STORE = PaymentChaserDraftStore()
    return _STORE


def reset_payment_chaser_draft_store() -> None:
    global _STORE
    _STORE = None
