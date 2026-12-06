"""Claude API configuration — Phase 42.

Deliberately independent of config/settings.py's existing ANTHROPIC_API_KEY/
MODEL_NAME/MAX_TOKENS constants (used by utils/ai_helper.py::ask_claude() —
a much simpler single-shot helper already used by several legacy modules,
e.g. financial_ai.py, presentation_maker.py, document_reader.py,
fastapi_service/routers/search.py). This module reads its own environment
variables so this phase's new tool-orchestration layer never depends on, or
risks disturbing, that existing (unrelated) code path.

The API key is read from the environment ONLY, on every call to
get_llm_config() (never cached at import time, never hardcoded, never
logged) — see agent_core/llm/client.py for how it is used and
agent_core/llm/service.py for the "Claude unavailable" fallback when it is
missing.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MODEL = "claude-sonnet-5"
# PermaBot ask-anything, 2026-12-06 — raised from 1500. The required
# answer format (direct answer, a small table, one or two insights, and a
# "How calculated" line) genuinely needs more room than 1500 tokens once
# a table has five or more rows; measured live, a top-5-by-value AND
# by-quantity answer was being written right up against the old ceiling.
DEFAULT_MAX_TOKENS = 2500
# PermaBot ask-anything, 2026-12-06 — raised from 6. A SQL-writing turn
# spends tool calls differently from the old fixed-tool flow: a two-part
# question ("top 5 by value and by quantity") is two queries, a question
# needing the data dictionary is three, and the owner's own requirement 3
# allows up to three attempts at a failing query. Six was enough to
# answer a single-figure question and not much else. Every call this
# budget covers is read-only.
DEFAULT_MAX_TOOL_CALLS = 12
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2


@dataclass(frozen=True)
class LlmConfig:
    api_key: str | None
    model: str
    max_tokens: int
    max_tool_calls: int
    timeout_seconds: float
    max_retries: int


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def get_llm_config() -> LlmConfig:
    """Re-reads the environment every call — cheap, and means a key/limit
    change (e.g. in a restarted process) is always picked up without any
    module-level caching to invalidate."""
    return LlmConfig(
        api_key=os.getenv("ANTHROPIC_API_KEY") or None,
        model=os.getenv("ANTHROPIC_MODEL") or DEFAULT_MODEL,
        max_tokens=_int_env("ANTHROPIC_MAX_TOKENS", DEFAULT_MAX_TOKENS),
        max_tool_calls=_int_env("AI_CHAT_MAX_TOOL_CALLS", DEFAULT_MAX_TOOL_CALLS),
        timeout_seconds=_float_env("AI_CHAT_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS),
        max_retries=_int_env("AI_CHAT_MAX_RETRIES", DEFAULT_MAX_RETRIES),
    )


def get_rollout_allowed_usernames() -> frozenset[str] | None:
    """Phase 46 — the simplest safe controlled-rollout gate (Section 14):
    an optional comma-separated allowlist of usernames permitted to use
    Ask Business AI, via AI_CHAT_ROLLOUT_USERS.

    Unset/empty (the default) means NO restriction — every authenticated,
    correctly-roled user may use it, exactly the Phase 42-45 behavior.
    This makes the rollout gate strictly opt-in: deploying this phase's
    code changes nothing until an operator sets the env var, and clearing
    it later returns to unrestricted access with no further code change.

    Deliberately NOT a new user-management system, a database table, or a
    feature-flag service — a plain env var, re-read on every call (same
    no-caching convention as get_llm_config()) so a rollout-stage change
    (Stage 1 -> Stage 2 -> full) takes effect on the next request after an
    operator edits .env and restarts, with nothing else to deploy.
    """
    raw = os.getenv("AI_CHAT_ROLLOUT_USERS", "")
    if not raw.strip():
        return None
    return frozenset(u.strip() for u in raw.split(",") if u.strip())
