"""Payment Chaser — per-party cooldown store, MASTER TASK v4, Phase 2.

Records when a payment-chaser draft was last approved (i.e. queued to
the TEST MODE outbox) for a customer, so the service never generates a
fresh reminder draft for the same customer again before the cooldown
window elapses — avoids pestering the same customer with reminder after
reminder on every sweep.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "collection_intelligence"
DEFAULT_STORE_FILE = "chaser_cooldown.json"

DEFAULT_COOLDOWN_DAYS = 7


class ChaserCooldownStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._data: dict[str, str] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, str]:
        if self._data is not None:
            return self._data
        data: dict[str, str] = {}
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    data = {str(k): str(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                data = {}
        self._data = data
        return data

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)  # type: ignore[arg-type]

    def record_sent(self, customer_key: str, when: datetime | None = None) -> None:
        with self._lock:
            data = self._load()
            data[customer_key] = (when or datetime.now(timezone.utc)).isoformat()
            self._persist()

    def get_last_sent(self, customer_key: str) -> str | None:
        with self._lock:
            return self._load().get(customer_key)

    def is_in_cooldown(self, customer_key: str | None, cooldown_days: int = DEFAULT_COOLDOWN_DAYS, now: datetime | None = None) -> bool:
        if not customer_key:
            return False
        last_sent_iso = self.get_last_sent(customer_key)
        if not last_sent_iso:
            return False
        try:
            last_sent = datetime.fromisoformat(last_sent_iso)
        except ValueError:
            return False
        reference = now or datetime.now(timezone.utc)
        if last_sent.tzinfo is None:
            last_sent = last_sent.replace(tzinfo=timezone.utc)
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=timezone.utc)
        return reference < last_sent + timedelta(days=cooldown_days)

    def reset(self) -> None:
        self._data = None


_STORE: ChaserCooldownStore | None = None


def get_chaser_cooldown_store() -> ChaserCooldownStore:
    global _STORE
    if _STORE is None:
        _STORE = ChaserCooldownStore()
    return _STORE


def reset_chaser_cooldown_store() -> None:
    global _STORE
    _STORE = None
