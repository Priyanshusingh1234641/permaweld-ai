"""Payment Chaser — dispute-flag store, MASTER TASK v4, Phase 2.

Tracks which customers (by customer_key) are currently flagged as having
a payment dispute. A flagged customer is never offered a payment-chaser
draft — the Payment Chaser service checks this store before generating
one. Same small-JSON-store convention as collection_config_store.py.

md/desk3 can set or clear a flag (the same ALLOWED_ROLES gate the rest
of Payment Collection Intelligence already uses) — never derived
automatically from any other data, since "is this customer disputing a
bill" is a judgment call only a human on the ground can make.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "collection_intelligence"
DEFAULT_STORE_FILE = "dispute_flags.json"


@dataclass
class DisputeFlag:
    customer_key: str
    client_name: str
    flagged: bool
    reason: str
    updated_by: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DisputeFlagStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._flags: dict[str, DisputeFlag] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, DisputeFlag]:
        if self._flags is not None:
            return self._flags
        flags: dict[str, DisputeFlag] = {}
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                for key, data in raw.items():
                    flags[key] = DisputeFlag(**data)
            except (json.JSONDecodeError, OSError, TypeError):
                flags = {}
        self._flags = flags
        return flags

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in self._flags.items()}, f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def set_flag(self, customer_key: str, client_name: str, flagged: bool, reason: str, username: str) -> DisputeFlag:
        with self._lock:
            flags = self._load()
            record = DisputeFlag(
                customer_key=customer_key, client_name=client_name, flagged=flagged, reason=reason,
                updated_by=username, updated_at=datetime.now(timezone.utc).isoformat(),
            )
            flags[customer_key] = record
            self._persist()
            return record

    def is_flagged(self, customer_key: str | None) -> bool:
        if not customer_key:
            return False
        with self._lock:
            record = self._load().get(customer_key)
            return bool(record and record.flagged)

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            return [v.to_dict() for v in self._load().values()]

    def reset(self) -> None:
        self._flags = None


_STORE: DisputeFlagStore | None = None


def get_dispute_flag_store() -> DisputeFlagStore:
    global _STORE
    if _STORE is None:
        _STORE = DisputeFlagStore()
    return _STORE


def reset_dispute_flag_store() -> None:
    global _STORE
    _STORE = None
