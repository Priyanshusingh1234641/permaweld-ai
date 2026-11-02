"""Sarvam TTS usage telemetry + daily character budget — Voice Phase 3
(master task Part 6).

Per reference/GENERATIVE_VOICE_PLAN.md §4b: "new small module... same
singleton pattern as agent_core/llm/telemetry.py... written to its own
data file..., read back by the FastAPI endpoint to decide whether the
daily cap has been hit." Deliberately disk-persisted (unlike
agent_core/llm/telemetry.py's in-memory-only AiChatTelemetry) — a
character budget must survive a process restart, or restarting the
server would silently reset anyone's daily spend limit. Same atomic-
write/lazy-load/thread-lock shape as agent_core/memory/consent_store.py
(this codebase's established disk-backed-store convention), anchored to
this file's own location, never a bare relative path.

Only a per-day running character TOTAL is persisted — never the text
itself, never which user, never which voice turn. Matches Phase 43's
"no secret/business-data logging" finding, same as agent_core/llm/
telemetry.py's own aggregate-only philosophy.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "sarvam_tts_usage.json"

DEFAULT_DAILY_CHAR_LIMIT = 50000


@dataclass
class _DayUsage:
    date: str
    characters: int = 0
    requests: int = 0
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "_DayUsage":
        return cls(
            date=data["date"],
            characters=int(data.get("characters", 0)),
            requests=int(data.get("requests", 0)),
            updated_at=data.get("updated_at"),
        )


class SarvamTelemetry:
    """Thread-safe — FastAPI/uvicorn may serve requests from multiple
    worker threads within one process. Keyed by ISO calendar date, so the
    daily cap resets naturally at midnight without any cron/scheduled job —
    a day with no recorded usage simply has no entry and reads as 0."""

    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._days: dict[str, _DayUsage] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._days is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._days = {k: _DayUsage.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._days = {}
        else:
            self._days = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in self._days.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def _today_key(self) -> str:
        return date.today().isoformat()

    def today_characters(self) -> int:
        """Never raises — any store trouble reads as 0 used today (fails
        toward "the cap hasn't been hit," matching this field's actual
        purpose: a false positive here would wrongly block Sarvam entirely
        for the rest of the day over a transient file-read glitch; the
        worst case of failing the other way is one over-budget day, a far
        smaller real cost)."""
        try:
            with self._lock:
                self._load()
                today = self._days.get(self._today_key())
                return today.characters if today else 0
        except Exception:  # noqa: BLE001
            return 0

    def would_exceed(self, additional_characters: int, daily_limit: int) -> bool:
        return self.today_characters() + max(0, additional_characters) > daily_limit

    def record(self, characters: int) -> None:
        """Records a successful Sarvam call's character count against
        today's running total. Never called for a failed/unavailable
        call — there is nothing to bill against the budget for a request
        Sarvam never actually fulfilled."""
        if characters <= 0:
            return
        with self._lock:
            self._load()
            key = self._today_key()
            current = self._days.get(key) or _DayUsage(date=key)
            self._days[key] = _DayUsage(
                date=key,
                characters=current.characters + characters,
                requests=current.requests + 1,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            self._persist()

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._days = None


_TELEMETRY: SarvamTelemetry | None = None


def get_sarvam_telemetry() -> SarvamTelemetry:
    global _TELEMETRY
    if _TELEMETRY is None:
        _TELEMETRY = SarvamTelemetry()
    return _TELEMETRY
