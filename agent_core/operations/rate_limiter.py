"""Deterministic in-process rate limiting — Phase 7 Part 8.

Per PHASE7_ARCHITECTURE_AUDIT.md §7, `server/src/index.ts` already applies a
global, IP-level `express-rate-limit` (120 req/min) to the entire `/api`
prefix — this module deliberately does NOT duplicate that. What's missing is
anything scoped to a specific *automation action* (triggering a workflow,
submitting an event, executing an approved action) regardless of which IP
it came from — the scenario the spec calls "event storms," "repeated
automation triggers," and "approval execution flooding." No Redis: a plain
fixed-window counter per (limiter_name, key), same in-memory-with-documented-
limitations shape as agent_core/automation/event_deduplication.py.

LIMITATIONS (documented, not hidden — same standing rule every prior
in-memory store in this codebase follows):
  - Resets on every process restart.
  - Not shared across worker processes if this service is ever scaled
    horizontally (identical caveat to EventDeduplicator and
    agent_core/services/cache.py before it).
  - Fixed-window, not sliding-window or token-bucket: a burst straddling a
    window boundary can momentarily allow up to ~2x the nominal rate. This
    is an accepted, explicitly-noted tradeoff for a dependency-free,
    single-file implementation — sufficient to blunt an event storm or a
    flooding script, not a precision SLA guarantee.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    window_seconds: float
    retry_after_seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "limit": self.limit,
            "remaining": self.remaining,
            "window_seconds": self.window_seconds,
            "retry_after_seconds": self.retry_after_seconds,
        }


class RateLimiter:
    """One fixed-window counter per key, e.g. key = role, or
    f"{source}:{domain_event_type}" — the caller decides the key's shape."""

    def __init__(self, name: str, max_calls: int, window_seconds: float, clock: Callable[[], float] = time.time) -> None:
        self.name = name
        self._max_calls = max_calls
        self._window_seconds = window_seconds
        self._clock = clock
        self._windows: dict[str, tuple[float, int]] = {}  # key -> (window_start, count)

    def check(self, key: str) -> RateLimitResult:
        """Checks AND records one call under `key` if allowed (atomic
        check-and-increment — a caller must not increment separately, or a
        race between "check" and "record" could allow one extra call)."""
        now = self._clock()
        window_start, count = self._windows.get(key, (now, 0))
        if now - window_start >= self._window_seconds:
            window_start, count = now, 0

        if count >= self._max_calls:
            retry_after = max(0.0, self._window_seconds - (now - window_start))
            return RateLimitResult(
                allowed=False, limit=self._max_calls, remaining=0,
                window_seconds=self._window_seconds, retry_after_seconds=retry_after,
            )

        self._windows[key] = (window_start, count + 1)
        return RateLimitResult(
            allowed=True, limit=self._max_calls, remaining=self._max_calls - (count + 1),
            window_seconds=self._window_seconds,
        )

    def current_rate(self, key: str) -> int:
        now = self._clock()
        window_start, count = self._windows.get(key, (now, 0))
        if now - window_start >= self._window_seconds:
            return 0
        return count

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._windows.clear()


# Named defaults for the three automation surfaces the spec calls out.
# Deliberately generous — this is a safety net against a runaway script or a
# genuine storm, not a throttle on normal single-operator usage (the same
# design intent as express-rate-limit's own 120/min global default).
DEFAULT_LIMITERS = {
    "event_ingestion": RateLimiter("event_ingestion", max_calls=30, window_seconds=60.0),
    "workflow_trigger": RateLimiter("workflow_trigger", max_calls=15, window_seconds=60.0),
    "approval_execution": RateLimiter("approval_execution", max_calls=20, window_seconds=60.0),
    # Phase 41 — found missing via end-to-end API-boundary testing:
    # fastapi_service/routers/action_center.py's execute() endpoint has
    # called get_rate_limiter_registry().check("action_center_execution", ...)
    # since Phase 38, but nothing ever registered this name, so every real
    # POST /api/action-center/{id}/execute call raised an unhandled
    # KeyError (500) — never caught before because every prior phase's
    # tests called agent_core.action_center.service.execute_action()
    # directly, bypassing the router. Same generous limit as
    # approval_execution (the same kind of manual, MD-only, safety-net
    # throttle), not a new policy.
    "action_center_execution": RateLimiter("action_center_execution", max_calls=20, window_seconds=60.0),
    # Phase 43 — found missing via the Phase 43 API rate-limiting audit:
    # POST /api/ai/chat (Phase 42) had no dedicated rate limiter, relying
    # only on Express's generic global 120/min-across-all-routes limiter.
    # Unlike a typical CRUD call, a single chat request can trigger up to
    # AI_CHAT_MAX_TOOL_CALLS+1 real Claude API calls (a metered external
    # service), so it deserves its own, tighter, per-user budget — same
    # generous-safety-net design intent as the other named limiters here,
    # not a new policy.
    "ai_chat": RateLimiter("ai_chat", max_calls=15, window_seconds=60.0),
    # Voice Phase 3 (master task Part 6) — a single streamed voice answer
    # can call this once per spoken SENTENCE (Voice Phase 2's
    # _StreamSplitter), not once per turn like ai_chat above, so this
    # needs real headroom above ai_chat's own 15/min rather than reusing
    # it — a generous safety net against a runaway client, same design
    # intent as every other limiter here, not a tight per-sentence quota.
    "voice_tts": RateLimiter("voice_tts", max_calls=60, window_seconds=60.0),
}


class RateLimiterRegistry:
    def __init__(self, limiters: dict[str, RateLimiter] | None = None) -> None:
        self._limiters = limiters if limiters is not None else dict(DEFAULT_LIMITERS)

    def get(self, name: str) -> RateLimiter:
        limiter = self._limiters.get(name)
        if limiter is None:
            raise KeyError(f"No rate limiter registered under {name!r}")
        return limiter

    def check(self, name: str, key: str) -> RateLimitResult:
        return self.get(name).check(key)

    def snapshot(self) -> dict[str, Any]:
        return {
            name: {"limit": limiter._max_calls, "window_seconds": limiter._window_seconds}
            for name, limiter in self._limiters.items()
        }

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        for limiter in self._limiters.values():
            limiter.reset()


_REGISTRY: RateLimiterRegistry | None = None


def get_rate_limiter_registry() -> RateLimiterRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = RateLimiterRegistry()
    return _REGISTRY
