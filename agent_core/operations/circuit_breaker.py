"""Lightweight, local, deterministic circuit breaker — Phase 7 Part 6.

One breaker per (component, key) pair — in this codebase the key is always
an agent_id, since "repeated agent failures" is the spec's own example and
the agent is the unit MultiAgentOrchestrator dispatches. In-memory only,
same documented-limitation precedent as every other Phase 5/6/7 in-memory
store (event dedup, approval engine, failure tracker): resets on restart,
not shared across worker processes. That is an acceptable, explicitly
accepted tradeoff for "avoid repeated failing calls within this running
process" — the same scope EventDeduplicator already claims for itself.

States (exactly the 3 suggested, no more):
    CLOSED     — normal operation, calls go through.
    OPEN       — `failure_threshold` consecutive failures were just observed;
                 calls are short-circuited (never reach the agent) until
                 `recovery_timeout_seconds` has elapsed.
    HALF_OPEN  — the cooldown elapsed; exactly one trial call is allowed
                 through. Success -> CLOSED (failure count reset). Failure ->
                 back to OPEN (cooldown timer reset).

`clock` is injectable (defaults to time.time) purely so tests can advance
time deterministically instead of sleeping for real — no other behavior
depends on it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

DEFAULT_FAILURE_THRESHOLD = 3
DEFAULT_RECOVERY_TIMEOUT_SECONDS = 30.0


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Raised (well-typed, never a bare Exception) when a call is refused
    because the circuit is OPEN. Callers in this codebase catch this and
    convert it into a FAILED AgentResult — see reliable_dispatcher.py — it
    never propagates out to an API caller unhandled."""


@dataclass
class _BreakerState:
    state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0
    opened_at: float | None = None
    half_open_trial_in_flight: bool = False


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        failure_threshold: int = DEFAULT_FAILURE_THRESHOLD,
        recovery_timeout_seconds: float = DEFAULT_RECOVERY_TIMEOUT_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.name = name
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._clock = clock
        self._s = _BreakerState()

    @property
    def state(self) -> CircuitState:
        self._maybe_transition_to_half_open()
        return self._s.state

    def _maybe_transition_to_half_open(self) -> None:
        if self._s.state == CircuitState.OPEN and self._s.opened_at is not None:
            if self._clock() - self._s.opened_at >= self._recovery_timeout_seconds:
                self._s.state = CircuitState.HALF_OPEN
                self._s.half_open_trial_in_flight = False

    def allow_request(self) -> bool:
        """True if a call may proceed right now. Does not itself record
        anything — the caller must call record_success()/record_failure()
        after the attempt."""
        current = self.state  # applies the OPEN -> HALF_OPEN transition if due
        if current == CircuitState.CLOSED:
            return True
        if current == CircuitState.HALF_OPEN:
            if self._s.half_open_trial_in_flight:
                return False  # only exactly one trial call at a time
            self._s.half_open_trial_in_flight = True
            return True
        return False  # OPEN, cooldown not yet elapsed

    def record_success(self) -> None:
        self._s.state = CircuitState.CLOSED
        self._s.consecutive_failures = 0
        self._s.opened_at = None
        self._s.half_open_trial_in_flight = False

    def record_failure(self) -> None:
        if self._s.state == CircuitState.HALF_OPEN:
            # The trial call failed — back to OPEN, cooldown restarts.
            self._s.state = CircuitState.OPEN
            self._s.opened_at = self._clock()
            self._s.half_open_trial_in_flight = False
            return
        self._s.consecutive_failures += 1
        if self._s.consecutive_failures >= self._failure_threshold:
            self._s.state = CircuitState.OPEN
            self._s.opened_at = self._clock()

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._s = _BreakerState()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state.value,
            "consecutive_failures": self._s.consecutive_failures,
            "failure_threshold": self._failure_threshold,
            "recovery_timeout_seconds": self._recovery_timeout_seconds,
        }


class CircuitBreakerRegistry:
    """Process-wide registry, one CircuitBreaker per key (agent_id)."""

    def __init__(
        self,
        failure_threshold: int = DEFAULT_FAILURE_THRESHOLD,
        recovery_timeout_seconds: float = DEFAULT_RECOVERY_TIMEOUT_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._breakers: dict[str, CircuitBreaker] = {}
        self._failure_threshold = failure_threshold
        self._recovery_timeout_seconds = recovery_timeout_seconds
        self._clock = clock

    def get(self, key: str) -> CircuitBreaker:
        breaker = self._breakers.get(key)
        if breaker is None:
            breaker = CircuitBreaker(
                key,
                failure_threshold=self._failure_threshold,
                recovery_timeout_seconds=self._recovery_timeout_seconds,
                clock=self._clock,
            )
            self._breakers[key] = breaker
        return breaker

    def all_states(self) -> dict[str, dict[str, Any]]:
        return {key: breaker.to_dict() for key, breaker in self._breakers.items()}

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._breakers.clear()


_REGISTRY: CircuitBreakerRegistry | None = None


def get_circuit_breaker_registry() -> CircuitBreakerRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = CircuitBreakerRegistry()
    return _REGISTRY
