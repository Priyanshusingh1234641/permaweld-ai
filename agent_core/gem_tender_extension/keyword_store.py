"""GeM Chrome Extension — editable keyword list, MASTER TASK v4, Phase 5.

The task's own explicit requirement: "Matches tender titles/items against
a keyword list editable in the app." Before this store existed, the
keyword list lived hardcoded inside the extension's own content.js —
editing it meant shipping a new extension build. This store moves it
into the app (md-only edit), fetched live by the extension at scan time
(GET, intentionally public/unauthenticated — a keyword string carries no
business-sensitive data, and a content script has no simple way to hold
a login session); the extension's own FALLBACK_KEYWORDS stays as a
built-in fallback for when the backend is unreachable, never silently
doing nothing.

Seeded with the exact same list the extension shipped with, each marked
`owner_confirmed: false` — product/service keywords from Permaweld's own
product groups + services, picked by this session, not yet confirmed by
the owner (MASTER TASK v4 Phase 5's own "owner to confirm" instruction).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "gem_tender_extension"
DEFAULT_STORE_FILE = "keywords.json"

SEED_KEYWORDS = [
    "leak survey", "psv", "air leak", "compressed air", "nitrogen", "n2",
    "insulation audit", "insulation survey", "grease", "lubricant", "omega",
    "ctrl", "valve", "high temp", "industrial paint", "mro", "iocl",
    "indian oil", "nayara", "hpcl", "bpcl", "ongc", "gail", "refinery",
]


@dataclass
class KeywordEntry:
    keyword: str
    owner_confirmed: bool
    added_by: str
    added_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GemKeywordStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._entries: dict[str, KeywordEntry] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, KeywordEntry]:
        if self._entries is not None:
            return self._entries
        entries: dict[str, KeywordEntry] = {}
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                for key, data in raw.items():
                    entries[key] = KeywordEntry(**data)
            except (json.JSONDecodeError, OSError, TypeError):
                entries = {}
        else:
            now = datetime.now(timezone.utc).isoformat()
            for kw in SEED_KEYWORDS:
                entries[kw] = KeywordEntry(keyword=kw, owner_confirmed=False, added_by="system:seed", added_at=now)
        self._entries = entries
        return entries

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in self._entries.items()}, f, indent=2, ensure_ascii=False)  # type: ignore[union-attr]

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            entries = self._load()
            return sorted((e.to_dict() for e in entries.values()), key=lambda e: e["keyword"])

    def add(self, keyword: str, username: str) -> KeywordEntry:
        keyword = keyword.strip().lower()
        if not keyword:
            raise ValueError("keyword must not be blank")
        with self._lock:
            entries = self._load()
            if keyword in entries:
                return entries[keyword]
            entry = KeywordEntry(keyword=keyword, owner_confirmed=False, added_by=username, added_at=datetime.now(timezone.utc).isoformat())
            entries[keyword] = entry
            self._persist()
            return entry

    def remove(self, keyword: str) -> bool:
        keyword = keyword.strip().lower()
        with self._lock:
            entries = self._load()
            if keyword not in entries:
                return False
            del entries[keyword]
            self._persist()
            return True

    def confirm(self, keyword: str, confirmed: bool) -> KeywordEntry:
        keyword = keyword.strip().lower()
        with self._lock:
            entries = self._load()
            if keyword not in entries:
                raise KeyError(f"no keyword {keyword!r}")
            entries[keyword].owner_confirmed = confirmed
            self._persist()
            return entries[keyword]

    def reset(self) -> None:
        self._entries = None


_STORE: GemKeywordStore | None = None


def get_gem_keyword_store() -> GemKeywordStore:
    global _STORE
    if _STORE is None:
        _STORE = GemKeywordStore()
    return _STORE


def reset_gem_keyword_store() -> None:
    global _STORE
    _STORE = None
