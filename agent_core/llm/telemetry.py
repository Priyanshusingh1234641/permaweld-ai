"""Lightweight AI-chat operational telemetry — Phase 44.

"A reliable lightweight operational view/log is sufficient" (explicit
instruction) — this is deliberately NOT a dashboard, NOT a time-series
store, and NOT persisted to disk: a single in-memory aggregate counter,
reset on process restart (the same acceptable in-memory-only tradeoff
agent_core.approval.approval_engine's bare ApprovalEngine() and
agent_core.operations.rate_limiter's RateLimiterRegistry already make for
comparable operational state).

Only aggregate counts/durations/statuses are ever recorded — never a
prompt, a tool argument, a tool result, or any business data. This mirrors
exactly the fields agent_core.llm.client.ChatResult already exposes
per-request (Phase 42) and Phase 43's "no secret/business-data logging"
finding — nothing new is captured here that wasn't already computed, this
module only aggregates it.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

_STATUS_UNAVAILABLE = "unavailable"
_STATUS_LIMITED = "limited"
_STATUS_OK = "ok"
# Phase 46 — Section 8 explicitly asks operational monitoring to capture
# "rate-limit events" and "authorization failures", neither of which the
# Phase 44 status set could represent: both happen in the FastAPI router
# BEFORE agent_core.llm.service.ask_business_question() is ever called
# (the rate limiter check and, new this phase, the rollout-allowlist
# check both short-circuit with an HTTP error first), so a real
# ChatResult never exists for them. The router calls .record() directly
# with one of these two statuses for exactly those two rejection paths.
_STATUS_RATE_LIMITED = "rate_limited"
_STATUS_ROLLOUT_RESTRICTED = "rollout_restricted"


@dataclass
class _Aggregate:
    total_requests: int = 0
    successful_requests: int = 0  # status == "ok"
    limited_requests: int = 0  # status == "limited" (hit MAX_TOOL_CALLS)
    unavailable_requests: int = 0  # status == "unavailable" (Claude/API down)
    invalid_requests: int = 0  # status == "invalid_request" (e.g. empty message)
    rate_limited_requests: int = 0  # status == "rate_limited" (Phase 46 — the ai_chat rate limiter rejected the request before Claude was ever called)
    rollout_restricted_requests: int = 0  # status == "rollout_restricted" (Phase 46 — Section 14 controlled-rollout allowlist rejected the request)
    total_duration_ms: float = 0.0
    total_tool_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_request_at: str | None = None
    # Phase 52 Section 26 — "capture available metadata... total voice
    # requests." A plain count by channel, same aggregate-only philosophy
    # as every other field here (no message, no answer, no cost invented).
    voice_requests: int = 0
    text_requests: int = 0
    # Owner requirement 6, 2026-12-06 — "never 'Could not reach the AI
    # assistant' without a reason — show a clear category (AI timeout /
    # data unavailable / rate limit), log it, offer Retry." This is the
    # "log it" half: a count per category (the same closed set
    # agent_core/llm/service.py's ERROR_CATEGORIES defines and the panel
    # shows), so a recurring failure mode is visible in the operational
    # view instead of being flattened into one "unavailable" total.
    # Aggregate counts only, same as every other field here — never a
    # message, a question, or any business data.
    failures_by_category: dict[str, int] = field(default_factory=dict)
    last_failure_category: str | None = None
    last_failure_at: str | None = None


class AiChatTelemetry:
    """Thread-safe — FastAPI/uvicorn may serve requests from multiple
    worker threads within one process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._agg = _Aggregate()

    def record(
        self,
        status: str,
        duration_ms: float | None,
        tool_call_count: int = 0,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        channel: str = "text",
        error_category: str | None = None,
    ) -> None:
        """`error_category` (owner requirement 6, 2026-12-06) — optional,
        one of agent_core/llm/service.py's ERROR_CATEGORIES keys. Purely
        additive: every pre-existing caller omits it and is tallied
        exactly as before."""
        with self._lock:
            self._agg.total_requests += 1
            self._agg.last_request_at = datetime.now(timezone.utc).isoformat()
            if error_category:
                self._agg.failures_by_category[error_category] = self._agg.failures_by_category.get(error_category, 0) + 1
                self._agg.last_failure_category = error_category
                self._agg.last_failure_at = self._agg.last_request_at
            if channel == "voice":
                self._agg.voice_requests += 1
            else:
                self._agg.text_requests += 1
            if status == _STATUS_OK:
                self._agg.successful_requests += 1
            elif status == _STATUS_LIMITED:
                self._agg.limited_requests += 1
            elif status == _STATUS_UNAVAILABLE:
                self._agg.unavailable_requests += 1
            elif status == _STATUS_RATE_LIMITED:
                self._agg.rate_limited_requests += 1
            elif status == _STATUS_ROLLOUT_RESTRICTED:
                self._agg.rollout_restricted_requests += 1
            else:
                self._agg.invalid_requests += 1
            if duration_ms:
                self._agg.total_duration_ms += duration_ms
            self._agg.total_tool_calls += tool_call_count
            if input_tokens:
                self._agg.total_input_tokens += input_tokens
            if output_tokens:
                self._agg.total_output_tokens += output_tokens

    def snapshot(self) -> dict:
        with self._lock:
            agg = self._agg
            total = agg.total_requests
            avg_duration_ms = (agg.total_duration_ms / total) if total else None
            avg_tool_calls = (agg.total_tool_calls / total) if total else None
            return {
                "total_requests": total,
                "successful_requests": agg.successful_requests,
                "limited_requests": agg.limited_requests,
                "unavailable_requests": agg.unavailable_requests,
                "invalid_requests": agg.invalid_requests,
                "rate_limited_requests": agg.rate_limited_requests,
                "rollout_restricted_requests": agg.rollout_restricted_requests,
                "avg_duration_ms": round(avg_duration_ms, 1) if avg_duration_ms is not None else None,
                "avg_tool_calls_per_request": round(avg_tool_calls, 2) if avg_tool_calls is not None else None,
                "total_input_tokens": agg.total_input_tokens or None,
                "total_output_tokens": agg.total_output_tokens or None,
                "voice_requests": agg.voice_requests,
                "text_requests": agg.text_requests,
                "failures_by_category": dict(agg.failures_by_category),
                "last_failure_category": agg.last_failure_category,
                "last_failure_at": agg.last_failure_at,
                "started_at": agg.started_at,
                "last_request_at": agg.last_request_at,
            }

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        with self._lock:
            self._agg = _Aggregate()


_TELEMETRY: AiChatTelemetry | None = None


def get_ai_chat_telemetry() -> AiChatTelemetry:
    global _TELEMETRY
    if _TELEMETRY is None:
        _TELEMETRY = AiChatTelemetry()
    return _TELEMETRY
