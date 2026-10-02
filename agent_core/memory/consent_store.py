"""Memory Consent Store — Phase 66.

Per-user, self-service opt-in flags for the two memory channels Phase 66
adds (text conversation memory, voice conversation history) plus a
per-user retention override (default DEFAULT_RETENTION_DAYS, user-chosen
and confirmed: 90 — matching the same "a quarter of silence" cadence
agent_core.config.monitoring_thresholds.CUSTOMER_INACTIVITY_DAYS already
established in Phase 65, rather than an arbitrary new number). Nothing is
remembered for a user — text or voice — until THEY explicitly opt in; this
store is the single source of truth every write path in agent_core/memory/
checks before persisting anything (defense in depth: both the caller and
the store itself check — see conversation_memory_store.py).

Fails CLOSED, not open — the opposite of
agent_core/operations/automation_config.py's deliberate fail-open
philosophy. That store fails open because silently disabling an
unconsented, already-running, already-trusted AUTOMATION would be a
surprising behavior change nobody asked for. Here the equivalent "safe
default" is the reverse: an unknown or unreadable consent record must
NEVER be treated as consent granted — it must always resolve to "memory is
off for this user" so a store read error can never cause data to be
collected a user never agreed to.

Self-service only: set() refuses to change any user's consent except
their own (acting_username must equal username) — the same
impersonation guard every other write-capable route in this codebase
already enforces by taking role/username from the verified JWT, never a
request body field.

Anchored to this file's own location (Phase 45/64/65 convention) — never a
bare relative path.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "memory"
DEFAULT_STORE_FILE = "consent.json"

DEFAULT_RETENTION_DAYS = 90


class UnauthorizedConsentChangeError(Exception):
    pass


@dataclass
class ConsentRecord:
    username: str
    text_memory_enabled: bool = False
    voice_history_enabled: bool = False
    retention_days: int = DEFAULT_RETENTION_DAYS
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConsentRecord":
        return cls(
            username=data["username"],
            text_memory_enabled=bool(data.get("text_memory_enabled", False)),
            voice_history_enabled=bool(data.get("voice_history_enabled", False)),
            retention_days=int(data.get("retention_days", DEFAULT_RETENTION_DAYS)),
            updated_at=data.get("updated_at"),
        )


class ConsentStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, ConsentRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: ConsentRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._records = {}
        else:
            self._records = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in self._records.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def get(self, username: str) -> ConsentRecord:
        """Never raises. An unknown user, or any store trouble, fails
        CLOSED to a record with both channels disabled (see module
        docstring) — never fails open the way automation_config.py does."""
        try:
            with self._lock:
                self._load()
                return self._records.get(username) or ConsentRecord(username=username)
        except Exception:  # noqa: BLE001
            return ConsentRecord(username=username)

    def set(
        self,
        username: str,
        *,
        text_memory_enabled: bool | None = None,
        voice_history_enabled: bool | None = None,
        retention_days: int | None = None,
        acting_username: str,
    ) -> ConsentRecord:
        if acting_username != username:
            raise UnauthorizedConsentChangeError(f"user {acting_username!r} cannot change consent for a different user {username!r}")
        if retention_days is not None and retention_days <= 0:
            raise ValueError("retention_days must be a positive integer")
        with self._lock:
            self._load()
            current = self._records.get(username) or ConsentRecord(username=username)
            updated = ConsentRecord(
                username=username,
                text_memory_enabled=current.text_memory_enabled if text_memory_enabled is None else bool(text_memory_enabled),
                voice_history_enabled=current.voice_history_enabled if voice_history_enabled is None else bool(voice_history_enabled),
                retention_days=current.retention_days if retention_days is None else int(retention_days),
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            self._records[username] = updated
            self._persist()
            return updated

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._records = None


_STORE: ConsentStore | None = None


def get_consent_store() -> ConsentStore:
    global _STORE
    if _STORE is None:
        _STORE = ConsentStore()
    return _STORE
