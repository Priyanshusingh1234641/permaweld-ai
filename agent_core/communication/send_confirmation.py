"""Explicit confirm-before-send gate for outbound communication drafts.

Per the Phase 63 brief's Email Copilot safety requirement: "Before sending,
read or show the final draft and require explicit confirmation for that
specific message." A plain POST-to-send endpoint cannot enforce this by
itself — nothing stops a caller (a buggy frontend, a careless voice flow,
or a replayed request) from sending arbitrary text that was never actually
shown to the user as a draft.

This module closes that gap with a minimal two-step pattern: a caller must
first `issue()` a token for the EXACT final (to, subject, body, ...) it is
about to show the user as "here is what will be sent"; only that exact
payload can later `consume()` the token to authorize a real send. Editing
the draft after issuing (a dictated correction, a manual edit) silently
invalidates the old token — the caller must issue a fresh one for the new
text, which structurally forces "show the CURRENT final draft" before any
send can succeed, rather than relying on frontend discipline alone.

No business action is gated here — this module only tracks "was this exact
text shown and confirmed," nothing about WHO may send or whether automation
is currently allowed (that stays the Kill Switch's job, checked separately
by the caller — see fastapi_service/routers/gmail.py).

LIMITATIONS (documented, not hidden — same standing rule every prior
in-memory store in this codebase follows, e.g.
agent_core/operations/rate_limiter.py): resets on process restart (a lost
token just means the user re-confirms the draft, not a security gap); not
shared across worker processes if this service is ever scaled
horizontally.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

DEFAULT_TTL_SECONDS = 600.0  # 10 minutes — long enough to read/edit a draft, short enough to limit replay exposure


def _payload_hash(role: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(f"{role}:{canonical}".encode("utf-8")).hexdigest()


@dataclass
class _ConfirmationRecord:
    payload_hash: str
    expires_at: float


class SendConfirmationStore:
    def __init__(self, ttl_seconds: float = DEFAULT_TTL_SECONDS) -> None:
        self._ttl_seconds = ttl_seconds
        self._records: dict[str, _ConfirmationRecord] = {}
        self._lock = threading.Lock()

    def _purge_expired(self, now: float) -> None:
        expired = [token for token, rec in self._records.items() if rec.expires_at <= now]
        for token in expired:
            del self._records[token]

    def issue(self, role: str, payload: dict[str, Any]) -> str:
        """Call this when a draft is generated/shown — never when sending."""
        token = uuid.uuid4().hex
        now = time.time()
        with self._lock:
            self._purge_expired(now)
            self._records[token] = _ConfirmationRecord(payload_hash=_payload_hash(role, payload), expires_at=now + self._ttl_seconds)
        return token

    def consume(self, token: str, role: str, payload: dict[str, Any]) -> bool:
        """Single-use: a valid consume deletes the token so it can never
        authorize a second send. Returns False (never raises) for a
        missing, expired, role-mismatched, or payload-mismatched token —
        the caller is responsible for turning that into a clear, honest
        error ("please re-confirm the draft"), never a silent send."""
        now = time.time()
        with self._lock:
            self._purge_expired(now)
            record = self._records.get(token)
            if record is None:
                return False
            if record.payload_hash != _payload_hash(role, payload):
                return False
            del self._records[token]
            return True


_default_store: SendConfirmationStore | None = None
_default_store_lock = threading.Lock()


def get_send_confirmation_store() -> SendConfirmationStore:
    global _default_store
    if _default_store is None:
        with _default_store_lock:
            if _default_store is None:
                _default_store = SendConfirmationStore()
    return _default_store


def reset_send_confirmation_store_for_tests() -> None:
    global _default_store
    with _default_store_lock:
        _default_store = None
