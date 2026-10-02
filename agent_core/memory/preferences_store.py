"""User Preferences / Communication Style Store — Phase 66 Part 4.

Consent-based preference memory. Two things keep this safe:

1. ALLOWED_PREFERENCE_KEYS is a closed allowlist — set()/set_inferred()
   reject any key outside it. This is the structural enforcement of "never
   use private conversations to infer sensitive personal attributes": the
   store cannot hold an arbitrary inferred attribute (health, politics,
   family, etc.) because nothing outside this explicit, business-purpose
   keyset can ever be written, regardless of what a caller tries to pass.
2. CONFIRMED and INFERRED preferences are structurally separate
   (`source` field, never conflated) — an inference is never silently
   promoted to "confirmed" by anything in this file; only a user's own
   explicit set_confirmed() call (self-service only, same acting_username
   impersonation guard every other write-capable store in this codebase
   already uses) can do that. "Do not automatically treat every
   conversation as a permanent preference" is satisfied by this file
   simply never being called from ask_business_question() per-turn for
   set_confirmed() — only an explicit user action in the UI calls it.

Per-user isolation: every method takes username as a mandatory argument;
there is no cross-user read path. Anchored to this file's own location
(Phase 45/64/65 convention).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "memory"
DEFAULT_STORE_FILE = "preferences.json"

CONFIRMED = "user_confirmed"
INFERRED = "ai_inferred"
VALID_SOURCES = frozenset({CONFIRMED, INFERRED})

# Closed allowlist — see module docstring point 1. Business-communication
# preferences only; nothing resembling a sensitive personal attribute.
PREFERENCE_RESPONSE_LANGUAGE = "response_language"
PREFERENCE_DETAIL_LEVEL = "detail_level"
PREFERENCE_COMMUNICATION_TONE = "communication_tone"
PREFERENCE_EMAIL_WRITING_EXAMPLE = "email_writing_example"
PREFERENCE_BUSINESS_WORKFLOW = "business_workflow_preference"

ALLOWED_PREFERENCE_KEYS = frozenset(
    {
        PREFERENCE_RESPONSE_LANGUAGE,
        PREFERENCE_DETAIL_LEVEL,
        PREFERENCE_COMMUNICATION_TONE,
        PREFERENCE_EMAIL_WRITING_EXAMPLE,
        PREFERENCE_BUSINESS_WORKFLOW,
    }
)

_MAX_VALUE_CHARS = 1000


class UnknownPreferenceKeyError(Exception):
    pass


class UnauthorizedPreferenceChangeError(Exception):
    pass


@dataclass
class PreferenceRecord:
    username: str
    key: str
    value: str
    source: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PreferenceRecord":
        return cls(
            username=data["username"],
            key=data["key"],
            value=data["value"],
            source=data["source"],
            updated_at=data["updated_at"],
        )


class PreferencesStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        # {username: {key: PreferenceRecord}} — one record per (user, key);
        # setting the same key again overwrites, never appends a duplicate.
        self._by_user: dict[str, dict[str, PreferenceRecord]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._by_user is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._by_user = {
                    u: {k: PreferenceRecord.from_dict(v) for k, v in prefs.items()} for u, prefs in raw.items()
                }
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._by_user = {}
        else:
            self._by_user = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {u: {k: v.to_dict() for k, v in prefs.items()} for u, prefs in self._by_user.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def _set(self, username: str, key: str, value: str, source: str) -> PreferenceRecord:
        if key not in ALLOWED_PREFERENCE_KEYS:
            raise UnknownPreferenceKeyError(f"{key!r} is not an allowed preference key")
        if source not in VALID_SOURCES:
            raise ValueError(f"Invalid source: {source!r}")
        record = PreferenceRecord(
            username=username,
            key=key,
            value=(value or "")[:_MAX_VALUE_CHARS],
            source=source,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._load()
            self._by_user.setdefault(username, {})[key] = record
            self._persist()
            return record

    def set_confirmed(self, username: str, key: str, value: str, *, acting_username: str) -> PreferenceRecord:
        """Self-service only — a user may set only their OWN confirmed
        preferences. This is the ONLY way a preference's source becomes
        user_confirmed; nothing in this file promotes an inferred
        preference to confirmed automatically."""
        if acting_username != username:
            raise UnauthorizedPreferenceChangeError(f"user {acting_username!r} cannot change preferences for a different user {username!r}")
        return self._set(username, key, value, CONFIRMED)

    def set_inferred(self, username: str, key: str, value: str) -> PreferenceRecord:
        """Called by the system (e.g. a future observation of repeated
        behavior), never directly by an end-user request — no
        acting_username check, but the ALLOWED_PREFERENCE_KEYS allowlist
        still applies identically, so an inference can never introduce a
        new, unapproved kind of attribute even from trusted code."""
        return self._set(username, key, value, INFERRED)

    def get_all(self, username: str) -> dict[str, list[PreferenceRecord]]:
        """Returns {"confirmed": [...], "inferred": [...]} — always kept
        as two visibly separate lists, never merged into one undated
        "preferences" blob a caller could mistake as all user-approved."""
        with self._lock:
            self._load()
            records = list(self._by_user.get(username, {}).values())
        return {
            "confirmed": sorted((r for r in records if r.source == CONFIRMED), key=lambda r: r.key),
            "inferred": sorted((r for r in records if r.source == INFERRED), key=lambda r: r.key),
        }

    def delete(self, username: str, key: str, *, acting_username: str) -> bool:
        """Self-service only. Returns True if a record existed and was
        deleted."""
        if acting_username != username:
            raise UnauthorizedPreferenceChangeError(f"user {acting_username!r} cannot delete preferences for a different user {username!r}")
        with self._lock:
            self._load()
            user_prefs = self._by_user.get(username)
            if not user_prefs or key not in user_prefs:
                return False
            del user_prefs[key]
            self._persist()
            return True

    def delete_all(self, username: str, *, acting_username: str) -> int:
        """Self-service only. Returns the number of records deleted."""
        if acting_username != username:
            raise UnauthorizedPreferenceChangeError(f"user {acting_username!r} cannot delete preferences for a different user {username!r}")
        with self._lock:
            self._load()
            existing = self._by_user.pop(username, {})
            if existing:
                self._persist()
            return len(existing)

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._by_user = None


_STORE: PreferencesStore | None = None


def get_preferences_store() -> PreferencesStore:
    global _STORE
    if _STORE is None:
        _STORE = PreferencesStore()
    return _STORE
