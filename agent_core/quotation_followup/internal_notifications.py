"""Quotation Follow-up — internal notifications, Phase 58 Section 6.

Reuses the EXISTING internal cross-desk notification channel
(`data/cross_desk_notifications.json`, already written by
`fastapi_service/routers/tender.py::_add_cross_notif()` and already read
by `fastapi_service/routers/alerts.py`'s `/notifications*` endpoints and
the existing frontend notification bell) — the exact same schema
(`id`/`from_desk`/`to_desks`/`type`/`title`/`message`/`data`/`created_at`/
`read_by`), not a second notification system. No shared helper function
existed to import (tender.py's `_add_cross_notif` is a private, file-local
function) — this module reimplements the same schema/file-write, not a
new one, following the file's own precedent exactly.

Section 6: "Prevent duplicate tasks and duplicate notifications." Neither
tender.py nor alerts.py has a dedup mechanism of their own (tender.py only
ever fires once per real Won/Lost transition, which is naturally
non-repeating) — this module adds its own, since the automated follow-up
sweep runs repeatedly and must not re-notify for the same
(reference, notification type, day) more than once.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CDN_PATH = Path(__file__).resolve().parents[2] / "data" / "cross_desk_notifications.json"
DEDUP_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "quotation_followup"
DEDUP_STORE_FILE = "notification_dedup.json"

_lock = threading.Lock()


def _load_cdn() -> list[dict[str, Any]]:
    if not CDN_PATH.exists():
        return []
    try:
        with open(CDN_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_cdn(notifs: list[dict[str, Any]]) -> None:
    CDN_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CDN_PATH, "w", encoding="utf-8") as f:
        json.dump(notifs, f, indent=2, ensure_ascii=False, default=str)


class _DedupStore:
    """{dedup_key: iso_timestamp} — a dedup_key already present means a
    notification for that exact (reference, type, cycle) was already sent
    and must not be sent again."""

    def __init__(self, store_dir: Path | str = DEDUP_STORE_DIR, store_file: str = DEDUP_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._keys: dict[str, str] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, str]:
        if self._keys is not None:
            return self._keys
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._keys = raw if isinstance(raw, dict) else {}
            except (json.JSONDecodeError, OSError):
                self._keys = {}
        else:
            self._keys = {}
        return self._keys

    def _persist(self) -> None:
        keys = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(keys, f, indent=2)

    def already_sent(self, dedup_key: str) -> bool:
        return dedup_key in self._load()

    def mark_sent(self, dedup_key: str) -> None:
        keys = self._load()
        keys[dedup_key] = datetime.now(timezone.utc).isoformat()
        self._persist()

    def reset(self) -> None:
        self._keys = None


_DEDUP: _DedupStore | None = None


def get_dedup_store() -> _DedupStore:
    global _DEDUP
    if _DEDUP is None:
        _DEDUP = _DedupStore()
    return _DEDUP


def push_internal_notification(
    to_desks: list[str], ntype: str, title: str, message: str, data: dict[str, Any],
    dedup_key: str | None = None, dedup_store: _DedupStore | None = None,
    from_desk: str = "quotation_followup", id_prefix: str = "QFU",
) -> dict[str, Any] | None:
    """Returns the created notification dict, or None if skipped as a real
    duplicate (dedup_key already sent). No customer-facing content is ever
    included here — `to_desks` is always an internal role, `message` is
    internal-only text (Section 6: "Default to internal notifications...
    Do not automatically send customer-facing email/WhatsApp")."""
    dedup_store = dedup_store or get_dedup_store()
    if dedup_key is not None:
        with _lock:
            if dedup_store.already_sent(dedup_key):
                return None

    with _lock:
        notifs = _load_cdn()
        entry = {
            "id": f"{id_prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S%f')}",
            "from_desk": from_desk,
            "to_desks": to_desks,
            "type": ntype,
            "title": title,
            "message": message,
            "data": data,
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "read_by": [],
        }
        notifs.append(entry)
        _save_cdn(notifs)
        if dedup_key is not None:
            dedup_store.mark_sent(dedup_key)
        return entry
