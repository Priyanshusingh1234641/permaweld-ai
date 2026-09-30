"""Quotation Follow-up — configurable rules, Phase 58 Section 2/6.

MD-only (the narrowest of the three allowed roles — configuration of the
automated sweep's own rules is a management decision, distinct from
day-to-day task work which md/desk1/desk2 can all do).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "quotation_followup"
DEFAULT_STORE_FILE = "followup_config.json"


class UnauthorizedFollowUpConfigChangeError(Exception):
    pass


def _check_role(role: str) -> None:
    if role != "md":
        raise UnauthorizedFollowUpConfigChangeError(f"role {role!r} is not authorized to change follow-up configuration (md only)")


@dataclass
class FollowUpConfig:
    default_validity_days: int = 30  # matches QUOTE_TERMS_DEFAULT's own boilerplate
    expiry_warning_days: int = 7  # "nearing expiry" window
    auto_task_days_after_send: int = 5  # create a follow-up task this many days after a quotation with no recorded follow-up
    default_follow_up_interval_days: int = 7  # suggested spacing between follow-ups
    auto_task_creation_enabled: bool = False  # Section 10 safety default — off until an MD explicitly enables it
    updated_at: str | None = None
    updated_by: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FollowUpConfig":
        return cls(
            default_validity_days=int(data.get("default_validity_days", 30)),
            expiry_warning_days=int(data.get("expiry_warning_days", 7)),
            auto_task_days_after_send=int(data.get("auto_task_days_after_send", 5)),
            default_follow_up_interval_days=int(data.get("default_follow_up_interval_days", 7)),
            auto_task_creation_enabled=bool(data.get("auto_task_creation_enabled", False)),
            updated_at=data.get("updated_at"), updated_by=data.get("updated_by"),
            history=list(data.get("history") or []),
        )


class FollowUpConfigStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._config: FollowUpConfig | None = None
        self._loaded = False

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> FollowUpConfig:
        if self._loaded:
            return self._config  # type: ignore[return-value]
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    self._config = FollowUpConfig.from_dict(json.load(f))
            except (json.JSONDecodeError, OSError, KeyError):
                self._config = FollowUpConfig()
        else:
            self._config = FollowUpConfig()
        self._loaded = True
        return self._config

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._config.to_dict(), f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def get(self) -> FollowUpConfig:
        with self._lock:
            return self._load()

    def update(self, role: str, username: str, **changes: Any) -> FollowUpConfig:
        _check_role(role)
        with self._lock:
            current = self._load()
            now = datetime.now(timezone.utc).isoformat()
            data = current.to_dict()
            applied = {k: v for k, v in changes.items() if v is not None}
            data.update(applied)
            data["updated_at"] = now
            data["updated_by"] = username
            new_config = FollowUpConfig.from_dict(data)
            new_config.history = current.history + [{"timestamp": now, "username": username, "changes": applied}]
            self._config = new_config
            self._persist()
            return new_config

    def reset(self) -> None:
        self._config = None
        self._loaded = False


_STORE: FollowUpConfigStore | None = None


def get_followup_config_store() -> FollowUpConfigStore:
    global _STORE
    if _STORE is None:
        _STORE = FollowUpConfigStore()
    return _STORE
