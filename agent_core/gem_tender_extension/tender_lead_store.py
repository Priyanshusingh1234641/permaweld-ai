"""GeM Chrome Extension — captured tender leads, MASTER TASK v4, Phase 5.

The task's own wording: "'Send to Permaweld' button -> posts tender
summary + link to the app via authenticated API ... App stores it as a
TENDER LEAD" — deliberately a lighter, separate record from a confirmed
`SavedTenderEntry` (the existing tender module's own tracked-offer
record). A lead is just "something the extension spotted on a GeM page
that matched a keyword" — a human still reviews it and decides whether
to actually track it as a real tender (via the existing New Tender /
Tender Parser flows), never auto-promoted.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "gem_tender_extension"
DEFAULT_STORE_FILE = "leads.json"


class GemTenderLeadStore:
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

    def add_lead(
        self, offer_no: str, client_name: str, items_summary: str, link: str | None,
        category: str | None, validity: str | None, captured_by: str,
    ) -> dict[str, Any]:
        with self._lock:
            self._load()
            # Idempotent by offer_no — scanning the same GeM listing page
            # twice (or clicking Send twice) never duplicates a lead.
            for record in self._records.values():
                if record.get("offer_no") == offer_no:
                    return record
            lead_id = str(uuid.uuid4())
            record = {
                "lead_id": lead_id,
                "offer_no": offer_no,
                "client_name": client_name,
                "items_summary": items_summary,
                "link": link,
                "category": category,
                "validity": validity,
                "captured_by": captured_by,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "status": "new",
            }
            self._records[lead_id] = record
            self._persist()
            return record

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            self._load()
            return sorted(self._records.values(), key=lambda r: r.get("captured_at", ""), reverse=True)

    def mark_reviewed(self, lead_id: str) -> dict[str, Any]:
        with self._lock:
            self._load()
            record = self._records.get(lead_id)
            if record is None:
                raise KeyError(f"no lead with id {lead_id!r}")
            record["status"] = "reviewed"
            self._persist()
            return record

    def reset(self) -> None:
        self._records = None


_STORE: GemTenderLeadStore | None = None


def get_gem_tender_lead_store() -> GemTenderLeadStore:
    global _STORE
    if _STORE is None:
        _STORE = GemTenderLeadStore()
    return _STORE


def reset_gem_tender_lead_store() -> None:
    global _STORE
    _STORE = None
