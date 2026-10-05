"""Unified Conversation Memory Store — Phase 66 Part 2/3.

ONE store for both text and voice turns (`channel` distinguishes them) —
deliberately not two near-identical stores, matching the phase's own
"unified conversation memory system... support both text and voice"
framing literally. The SAME integration point
(agent_core.llm.service.ask_business_question(), already shared by both
channels since Phase 52/63) is the only place that calls append_turn(),
so no change to the voice pipeline's own recognition/reconnect/mute
internals was needed to wire this in.

Consent-gated at TWO layers (defense in depth): the caller
(ask_business_question()) is expected to check
agent_core.memory.consent_store before calling append_turn(), AND
append_turn() re-checks internally — so even a caller that forgets can
never cause a write that bypasses consent. A channel with consent off is
a silent no-op, never an error (declining to remember something is not a
failure).

Per-user isolation: every read/write/delete method takes username as a
mandatory, non-optional first argument and only ever touches that user's
own key in the stored dict — there is no "list all users" or
cross-username read path anywhere in this file. This is the first store
in this codebase with genuine per-individual-user row isolation (every
earlier store — Kill Switch, automation_config — gates by ROLE, not by
individual user; see PHASE66_COMPLETION_REPORT.md for the audit that
established this was a new pattern this phase had to introduce).

Bounded, not unbounded: each turn's content is truncated to
_MAX_CONTENT_CHARS; each user's total stored entries are capped at
_MAX_ENTRIES_PER_USER (oldest pruned first); every read additionally
prunes anything older than the user's own consent_store.retention_days
(so even if the scheduled prune has not run, data minimization still
holds on every read). No raw tool payload is ever stored — only the
already-final question/answer text a user actually said or was shown.

"Search" is honest about what it is: a deterministic, case-insensitive
substring match over stored content, returning the most recent matches
first — there is no embeddings/vector-similarity infrastructure anywhere
in this codebase to build genuine semantic relevance ranking on top of,
and this phase does not invent one. This limitation is stated here
instead of implying a smarter retrieval than actually exists.

Anchored to this file's own location (Phase 45/64/65 convention) — never a
bare relative path.
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "memory"
DEFAULT_STORE_FILE = "conversation_memory.json"

TEXT_CHANNEL = "text"
VOICE_CHANNEL = "voice"
VALID_CHANNELS = frozenset({TEXT_CHANNEL, VOICE_CHANNEL})

USER_ROLE = "user"
ASSISTANT_ROLE = "assistant"
VALID_TURN_ROLES = frozenset({USER_ROLE, ASSISTANT_ROLE})

_MAX_CONTENT_CHARS = 2000
_MAX_ENTRIES_PER_USER = 500


@dataclass
class MemoryEntry:
    entry_id: str
    username: str
    conversation_id: str
    channel: str
    turn_role: str
    content: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MemoryEntry":
        return cls(
            entry_id=data["entry_id"],
            username=data["username"],
            conversation_id=data["conversation_id"],
            channel=data["channel"],
            turn_role=data["turn_role"],
            content=data["content"],
            created_at=data["created_at"],
        )


class ConversationMemoryStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._by_user: dict[str, list[MemoryEntry]] | None = None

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
                self._by_user = {u: [MemoryEntry.from_dict(e) for e in entries] for u, entries in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._by_user = {}
        else:
            self._by_user = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {u: [e.to_dict() for e in entries] for u, entries in self._by_user.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def _prune_expired_locked(self, username: str, retention_days: int) -> None:
        """Caller must hold self._lock. Removes entries older than
        retention_days for this user only — never touches another user's
        list."""
        entries = self._by_user.get(username)
        if not entries:
            return
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        kept = []
        for e in entries:
            try:
                created = datetime.fromisoformat(e.created_at)
            except ValueError:
                kept.append(e)  # malformed timestamp — never silently discard data
                continue
            if created >= cutoff:
                kept.append(e)
        if len(kept) != len(entries):
            self._by_user[username] = kept

    def append_turn(
        self,
        username: str,
        conversation_id: str,
        channel: str,
        turn_role: str,
        content: str,
        *,
        consent_store: Any = None,
    ) -> MemoryEntry | None:
        """Returns the persisted entry, or None if this channel's consent
        is off for this user (a silent, expected no-op — never an error).
        `consent_store` defaults to the real singleton; tests inject an
        isolated instance."""
        if channel not in VALID_CHANNELS:
            raise ValueError(f"Unknown channel: {channel!r}")
        if turn_role not in VALID_TURN_ROLES:
            raise ValueError(f"Unknown turn_role: {turn_role!r}")
        if not content or not content.strip():
            return None

        from agent_core.memory.consent_store import get_consent_store

        consent_store = consent_store or get_consent_store()
        consent = consent_store.get(username)
        consented = consent.text_memory_enabled if channel == TEXT_CHANNEL else consent.voice_history_enabled
        if not consented:
            return None

        now = datetime.now(timezone.utc).isoformat()
        entry = MemoryEntry(
            entry_id=f"mem_{uuid.uuid4().hex[:16]}",
            username=username,
            conversation_id=conversation_id,
            channel=channel,
            turn_role=turn_role,
            content=content.strip()[:_MAX_CONTENT_CHARS],
            created_at=now,
        )
        with self._lock:
            self._load()
            self._prune_expired_locked(username, consent.retention_days)
            user_entries = self._by_user.setdefault(username, [])
            user_entries.append(entry)
            if len(user_entries) > _MAX_ENTRIES_PER_USER:
                del user_entries[: len(user_entries) - _MAX_ENTRIES_PER_USER]
            self._persist()
            return entry

    def get_recent(self, username: str, *, limit: int = 5, channel: str | None = None, consent_store: Any = None) -> list[MemoryEntry]:
        """Newest-first, bounded to `limit`. Prunes anything past this
        user's own current retention_days on every read, so data
        minimization holds even if a scheduled prune never ran."""
        from agent_core.memory.consent_store import get_consent_store

        consent_store = consent_store or get_consent_store()
        retention_days = consent_store.get(username).retention_days
        with self._lock:
            self._load()
            self._prune_expired_locked(username, retention_days)
            entries = list(self._by_user.get(username, []))
            self._persist()
        if channel is not None:
            entries = [e for e in entries if e.channel == channel]
        entries.sort(key=lambda e: e.created_at, reverse=True)
        return entries[:limit]

    def search(self, username: str, query: str, *, limit: int = 5) -> list[MemoryEntry]:
        """Deterministic, case-insensitive substring match only — see
        module docstring. Never a semantic/embedding search this codebase
        has no infrastructure to honestly provide."""
        if not query or not query.strip():
            return []
        needle = query.strip().lower()
        matches = [e for e in self.get_recent(username, limit=_MAX_ENTRIES_PER_USER) if needle in e.content.lower()]
        return matches[:limit]

    def delete_all(self, username: str) -> int:
        """Returns the number of entries deleted."""
        with self._lock:
            self._load()
            existing = self._by_user.pop(username, [])
            if existing:
                self._persist()
            return len(existing)

    def delete_conversation(self, username: str, conversation_id: str) -> int:
        """Returns the number of entries deleted."""
        with self._lock:
            self._load()
            entries = self._by_user.get(username)
            if not entries:
                return 0
            kept = [e for e in entries if e.conversation_id != conversation_id]
            deleted = len(entries) - len(kept)
            if deleted:
                self._by_user[username] = kept
                self._persist()
            return deleted

    def count(self, username: str) -> int:
        with self._lock:
            self._load()
            return len(self._by_user.get(username, []))

    def get_entry(self, username: str, entry_id: str) -> MemoryEntry | None:
        """Phase 67 — single-entry lookup, scoped to one already-known
        username (never a cross-all-users search). Exists for MD reviewing
        an agent_core.learning.example_proposals proposal: a proposal's
        source_record_id is only ever an entry_id the proposer (proposal.
        proposed_by) saved of their OWN conversation memory, so the review
        lookup is always (that exact username, that exact entry_id) — never
        an arbitrary id searched across every user's store. Does not prune
        expired entries (a pure read of whatever currently exists)."""
        with self._lock:
            self._load()
            for entry in self._by_user.get(username, []):
                if entry.entry_id == entry_id:
                    return entry
            return None

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._by_user = None


_STORE: ConversationMemoryStore | None = None


def get_conversation_memory_store() -> ConversationMemoryStore:
    global _STORE
    if _STORE is None:
        _STORE = ConversationMemoryStore()
    return _STORE
