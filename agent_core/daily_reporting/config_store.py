"""Daily Business Reporting — scheduler/delivery configuration, Phase 57
Section 7/10.

`enabled` defaults to False — Section 10's explicit "keep live delivery
disabled by default." `recipient_emails`/`whatsapp_recipient` default to
empty — Section 8's explicit "do not hardcode Sir's email or phone
number." MD-only to change (same `APPROVER_ROLES` gate as
`opening_balances.py`).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "daily_reporting"
DEFAULT_STORE_FILE = "config.json"

DEFAULT_SEND_TIME = "09:00"
DEFAULT_TIMEZONE = "Asia/Kolkata"
DEFAULT_LOW_STOCK_THRESHOLD = 10.0


class UnauthorizedConfigChangeError(Exception):
    pass


def _check_role(role: str) -> None:
    from agent_core.approval.approval_rules import APPROVER_ROLES

    if role not in APPROVER_ROLES:
        raise UnauthorizedConfigChangeError(f"role {role!r} is not authorized to change daily report configuration (md only)")


@dataclass
class DailyReportConfig:
    enabled: bool = False
    send_time: str = DEFAULT_SEND_TIME  # "HH:MM", 24h, interpreted in `timezone`
    timezone: str = DEFAULT_TIMEZONE
    recipient_emails: list[str] = field(default_factory=list)
    whatsapp_recipient: str | None = None
    whatsapp_enabled: bool = False
    low_stock_threshold: float = DEFAULT_LOW_STOCK_THRESHOLD
    updated_at: str | None = None
    updated_by: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DailyReportConfig":
        return cls(
            enabled=bool(data.get("enabled", False)),
            send_time=data.get("send_time", DEFAULT_SEND_TIME),
            timezone=data.get("timezone", DEFAULT_TIMEZONE),
            recipient_emails=list(data.get("recipient_emails") or []),
            whatsapp_recipient=data.get("whatsapp_recipient"),
            whatsapp_enabled=bool(data.get("whatsapp_enabled", False)),
            low_stock_threshold=float(data.get("low_stock_threshold", DEFAULT_LOW_STOCK_THRESHOLD)),
            updated_at=data.get("updated_at"),
            updated_by=data.get("updated_by"),
            history=list(data.get("history") or []),
        )


class DailyReportConfigStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._config: DailyReportConfig | None = None
        self._loaded = False

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> DailyReportConfig:
        if self._loaded:
            return self._config  # type: ignore[return-value]
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._config = DailyReportConfig.from_dict(raw)
            except (json.JSONDecodeError, OSError, KeyError):
                self._config = DailyReportConfig()
        else:
            self._config = DailyReportConfig()
        self._loaded = True
        return self._config

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._config.to_dict(), f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def get(self) -> DailyReportConfig:
        with self._lock:
            return self._load()

    def update(self, role: str, username: str, **changes: Any) -> DailyReportConfig:
        _check_role(role)
        with self._lock:
            current = self._load()
            now = datetime.now(timezone.utc).isoformat()
            before = current.to_dict()
            data = current.to_dict()
            data.update({k: v for k, v in changes.items() if v is not None or k in ("whatsapp_recipient",)})
            data["updated_at"] = now
            data["updated_by"] = username
            new_config = DailyReportConfig.from_dict(data)
            new_config.history = current.history + [
                {"timestamp": now, "username": username, "role": role, "changes": {k: v for k, v in changes.items()}, "before": {k: before[k] for k in changes if k in before}}
            ]
            self._config = new_config
            self._persist()
            return new_config

    def reset(self) -> None:
        self._config = None
        self._loaded = False


_STORE: DailyReportConfigStore | None = None


def get_daily_report_config_store() -> DailyReportConfigStore:
    global _STORE
    if _STORE is None:
        _STORE = DailyReportConfigStore()
    return _STORE
