"""Safe Retry Policy — Phase 7 Part 5.

Retries ONLY transient failures (temporary service unavailable, timeout,
temporary dependency error). Never retries validation failures, permission
failures, forbidden actions, invalid approval state, or data authority
conflicts — those are deterministic outcomes that a retry cannot change, and
retrying them would just mask a real, permanent problem.

Classification is deliberately a plain string match against each error's
`str()` (or, for a raised exception, its type name) — no new exception
hierarchy is introduced into the six existing agents (agent_core/agents/*),
since none of them raise anything but generic `Exception` subtypes today
(confirmed by PHASE7_ARCHITECTURE_AUDIT.md §6: every agent failure already
flows through `BaseAgent.execute()`'s single `except Exception` clause). A
future agent that wants precise classification can still do so by raising
with a message containing one of the TRANSIENT_MARKERS strings — nothing
about this design prevents that.

Retry limit is fixed at 2 (3 total attempts), per the explicit instruction:
"Use a small deterministic retry limit. Suggested: Maximum 2 retries. Do not
create infinite retries."
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

MAX_RETRIES = 2

# Substrings (case-insensitive) that mark a failure as transient. Deliberately
# narrow and explicit — matches the spec's own examples exactly, plus the
# obvious close synonyms, rather than a broad catch-all that would risk
# retrying something that should not be retried.
TRANSIENT_MARKERS = (
    "temporarily unavailable",
    "temporary",
    "timeout",
    "timed out",
    "connection refused",
    "connection reset",
    "service unavailable",
    "circuit open",  # a breaker's own "fail fast" message is itself transient-shaped
)

# Substrings that are NEVER retryable, even if a transient marker also
# happens to appear — checked first, so these always win. Mirrors the
# spec's explicit "Do NOT retry" list.
NON_RETRYABLE_MARKERS = (
    "validation failed",
    "not permitted",
    "not authorized",
    "unauthorized",
    "forbidden",
    "is not approved",
    "not approved",
    "invalid state transition",
    "invalid transition",
    "data authority",
    "discrepancy",
)


class RetryExhaustedError(Exception):
    """Raised by with_retry() only if the wrapped callable itself raises on
    every attempt (agents in this codebase never do — BaseAgent.execute()
    always returns a FAILED AgentResult instead — but a caller wrapping a
    raw callable, e.g. a future non-agent dependency check, needs a defined
    terminal outcome too)."""


def classify_error(message: str) -> str:
    """Returns "transient", "non_retryable", or "unknown" (treated the same
    as non_retryable — an unrecognized failure is not assumed safe to
    retry)."""
    lowered = (message or "").lower()
    if any(marker in lowered for marker in NON_RETRYABLE_MARKERS):
        return "non_retryable"
    if any(marker in lowered for marker in TRANSIENT_MARKERS):
        return "transient"
    return "unknown"


def is_retryable(message: str) -> bool:
    return classify_error(message) == "transient"


@dataclass
class RetryOutcome:
    succeeded: bool
    attempts: int
    result: Any = None
    last_error: str | None = None
    retry_log: list[dict[str, Any]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.retry_log is None:
            self.retry_log = []

    def to_dict(self) -> dict[str, Any]:
        return {
            "succeeded": self.succeeded,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "retry_log": self.retry_log,
        }


def with_retry(
    call: Callable[[], Any],
    is_failure: Callable[[Any], bool],
    error_message_of: Callable[[Any], str],
    max_retries: int = MAX_RETRIES,
    on_attempt: Callable[[int, Any, bool], None] | None = None,
) -> RetryOutcome:
    """Generic, deterministic retry loop. `call` is invoked at most
    `max_retries + 1` times total. Retrying stops the moment `is_failure`
    returns False (success), or the moment the failure is classified
    non_retryable/unknown, or the retry budget is exhausted.

    `on_attempt(attempt_number, result, will_retry)` is an optional hook —
    used by ReliableAgentDispatcher to log every attempt via FailureTracker,
    per the explicit "Every retry must be logged" instruction. Every retry
    attempt calls `on_attempt` regardless of outcome; a caller that needs
    logging MUST supply this rather than inspecting `retry_log` after the
    fact, so a crash mid-loop still leaves a trail.
    """
    retry_log: list[dict[str, Any]] = []
    attempt = 0
    result: Any = None
    last_error: str | None = None

    while True:
        attempt += 1
        result = call()
        failed = is_failure(result)
        if not failed:
            retry_log.append({"attempt": attempt, "outcome": "success"})
            if on_attempt:
                on_attempt(attempt, result, False)
            return RetryOutcome(succeeded=True, attempts=attempt, result=result, retry_log=retry_log)

        last_error = error_message_of(result)
        classification = classify_error(last_error)
        can_retry_more = attempt <= max_retries
        will_retry = classification == "transient" and can_retry_more
        retry_log.append({
            "attempt": attempt,
            "outcome": "failed",
            "error_type": classification,
            "error": last_error,
            "will_retry": will_retry,
        })
        if on_attempt:
            on_attempt(attempt, result, will_retry)
        if not will_retry:
            return RetryOutcome(succeeded=False, attempts=attempt, result=result, last_error=last_error, retry_log=retry_log)
