"""Payment Collection Intelligence — configurable sweep rules, Phase 59 Section 8.

MD-only, same convention as agent_core/quotation_followup/followup_config_store.py.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "collection_intelligence"
DEFAULT_STORE_FILE = "collection_config.json"

RISK_ORDER = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


class UnauthorizedCollectionConfigChangeError(Exception):
    pass


def _check_role(role: str) -> None:
    if role != "md":
        raise UnauthorizedCollectionConfigChangeError(f"role {role!r} is not authorized to change collection configuration (md only)")


@dataclass
class CollectionConfig:
    auto_task_creation_enabled: bool = False  # Section 8 safety default — off until an MD explicitly enables it
    auto_task_min_risk: str = "HIGH"  # only customers at/above this risk level get an automatic task (HIGH or CRITICAL)
    default_task_due_in_days: int = 3
    updated_at: str | None = None
    updated_by: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CollectionConfig":
        return cls(
            auto_task_creation_enabled=bool(data.get("auto_task_creation_enabled", False)),
            auto_task_min_risk=data.get("auto_task_min_risk", "HIGH"),
            default_task_due_in_days=int(data.get("default_task_due_in_days", 3)),
            updated_at=data.get("updated_at"), updated_by=data.get("updated_by"),
            history=list(data.get("history") or []),
        )


class CollectionConfigStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._config: CollectionConfig | None = None
        self._loaded = False

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> CollectionConfig:
        if self._loaded:
            return self._config  # type: ignore[return-value]
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    self._config = CollectionConfig.from_dict(json.load(f))
            except (json.JSONDecodeError, OSError, KeyError):
                self._config = CollectionConfig()
        else:
            self._config = CollectionConfig()
        self._loaded = True
        return self._config

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._config.to_dict(), f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def get(self) -> CollectionConfig:
        with self._lock:
            return self._load()

    def update(self, role: str, username: str, **changes: Any) -> CollectionConfig:
        _check_role(role)
        if "auto_task_min_risk" in changes and changes["auto_task_min_risk"] is not None:
            if changes["auto_task_min_risk"] not in RISK_ORDER:
                raise ValueError(f"Invalid auto_task_min_risk: {changes['auto_task_min_risk']!r}")
        with self._lock:
            current = self._load()
            now = datetime.now(timezone.utc).isoformat()
            data = current.to_dict()
            applied = {k: v for k, v in changes.items() if v is not None}
            data.update(applied)
            data["updated_at"] = now
            data["updated_by"] = username
            new_config = CollectionConfig.from_dict(data)
            new_config.history = current.history + [{"timestamp": now, "username": username, "changes": applied}]
            self._config = new_config
            self._persist()
            return new_config

    def reset(self) -> None:
        self._config = None
        self._loaded = False


_STORE: CollectionConfigStore | None = None


def get_collection_config_store() -> CollectionConfigStore:
    global _STORE
    if _STORE is None:
        _STORE = CollectionConfigStore()
    return _STORE
