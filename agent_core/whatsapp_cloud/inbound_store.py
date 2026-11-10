"""WhatsApp Cloud API — inbound message store, MASTER TASK v4, Phase 6.

Idempotent by Meta's own message id (`wamid...`) — Meta's webhook
delivery is at-least-once, so the same message can legitimately arrive
more than once; this store ensures it is only ever routed/processed
the first time. Also the "store media" half of the task's own
requirement: a media message's real `media_id` (never the media bytes
themselves — those are fetched on demand when actually routed) is
recorded here.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "whatsapp_cloud"
DEFAULT_STORE_FILE = "inbound_messages.json"


class WhatsAppInboundStore:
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

    def already_processed(self, message_id: str) -> bool:
        with self._lock:
            self._load()
            return message_id in self._records

    def record(
        self, message_id: str, from_number: str, message_type: str,
        text: str | None, media_id: str | None, routed_to: str | None, routed_result: dict[str, Any] | None,
    ) -> dict[str, Any]:
        with self._lock:
            self._load()
            entry = {
                "message_id": message_id,
                "from_number": from_number,
                "message_type": message_type,
                "text": text,
                "media_id": media_id,
                "received_at": datetime.now(timezone.utc).isoformat(),
                "routed_to": routed_to,
                "routed_result": routed_result,
            }
            self._records[message_id] = entry
            self._persist()
            return entry

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            self._load()
            return sorted(self._records.values(), key=lambda r: r.get("received_at", ""), reverse=True)

    def reset(self) -> None:
        self._records = None


_STORE: WhatsAppInboundStore | None = None


def get_whatsapp_inbound_store() -> WhatsAppInboundStore:
    global _STORE
    if _STORE is None:
        _STORE = WhatsAppInboundStore()
    return _STORE


def reset_whatsapp_inbound_store() -> None:
    global _STORE
    _STORE = None
