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
from dataclasses import dataclass, replace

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

# PermaBot analyst mode, 2026-12-13 — the larger budget an ANALYSIS
# question (why/how/compare/trend/improve — see
# agent_core/llm/analysis_mode.py) is allowed, and ONLY an analysis
# question. The owner asked for a proposed number; this is how 24 was
# arrived at, counting the real queries the required method needs:
#
#   1  the like-for-like period comparison (the facts, stated first)
#   3  the breakdown of the change — by customer, by product group, by month
#   2  lost/new customers (two cohort queries over the same two periods)
#   3  related signals — overdue of the affected customers, pending
#      quotations, stock position of the top products
#   1  the data-freshness / latest-voucher date every answer must carry
#   = 10 genuinely needed queries for one full analysis
#
# Doubled to 20 for the owner's own "up to three attempts at a failing
# query" rule (a real analysis turn does hit a column-name correction or
# two), plus 4 for the chart calls a charted answer makes. Every one of
# these is read-only: the write-capable tools are gated by role and by
# channel exactly as before, and nothing about this budget touches that.
DEFAULT_ANALYSIS_MAX_TOOL_CALLS = 24

# The per-API-call timeout for an analysis turn. The 30s default
# (DEFAULT_TIMEOUT_SECONDS) is right for a lookup, whose answer is a
# figure and a sentence, and WRONG for an analysis turn, whose final call
# generates a summary, a table, the reasons and 3-5 suggestions.
#
# Found in live verification, 2026-12-13, not by a test: "Why did sales
# drop compared to last year, and how can we increase it?" failed with
# the honest ai_timeout result after 141s of retries, while a narrower
# analysis question in the same run succeeded in 77s. Generating ~4,000
# output tokens simply does not fit in 30 seconds.
ANALYSIS_TIMEOUT_SECONDS = 90.0

# The wall-clock ceiling on one analysis turn, measured across the WHOLE
# tool-calling loop (see client.py's deadline check). Without it, 24 tool
# calls each allowed a 90s API timeout is a request that could in
# principle hold a browser connection open for half an hour.
#
# 180s is set from the real measurements in that same live run: the
# successful analysis turns took 28.8s (3 tool calls) and 77.4s (6 tool
# calls, 4,447 output tokens). 180 is a little over twice the slowest
# real success, which leaves genuine headroom for a harder question
# without letting a pathological one run unbounded. It is deliberately
# longer than the owner's first instinct would be for a chat reply — an
# analysis question is not a lookup, and the honest choice is to let it
# finish rather than to truncate the analysis into a guess.
DEFAULT_ANALYSIS_DEADLINE_SECONDS = 180.0


@dataclass(frozen=True)
class LlmConfig:
    api_key: str | None
    model: str
    max_tokens: int
    max_tool_calls: int
    timeout_seconds: float
    max_retries: int
    # PermaBot analyst mode, 2026-12-13. These are only ever consulted by
    # for_analysis() below, which a caller must explicitly opt into — a
    # caller that never calls it behaves byte-identically to every
    # pre-analyst-mode caller regardless of these values.
    analysis_max_tool_calls: int = DEFAULT_ANALYSIS_MAX_TOOL_CALLS
    analysis_deadline_seconds: float = DEFAULT_ANALYSIS_DEADLINE_SECONDS

    def for_analysis(self) -> "LlmConfig":
        """The same config with the analysis tool-call budget applied.
        Returns a COPY — the shared config object is frozen and is never
        mutated, so one analysis turn can never widen a later lookup
        turn's budget. max_tokens is raised too: the required analysis
        answer (summary, key-numbers table, reasons, 3-5 suggestions) is
        genuinely longer than a single-figure answer, and a truncated
        suggestion list is worse than none."""
        return replace(
            self,
            max_tool_calls=max(self.max_tool_calls, self.analysis_max_tool_calls),
            max_tokens=max(self.max_tokens, ANALYSIS_MAX_TOKENS),
            timeout_seconds=max(self.timeout_seconds, ANALYSIS_TIMEOUT_SECONDS),
        )


# Measured: a full analysis answer with a 6-row table and five suggestions
# runs to about 1,400 output tokens in English and about 1,900 in Hinglish
# (Devanagari costs more tokens per word). 4000 leaves real headroom
# without allowing a runaway essay.
ANALYSIS_MAX_TOKENS = 4000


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
        analysis_max_tool_calls=_int_env("AI_CHAT_ANALYSIS_MAX_TOOL_CALLS", DEFAULT_ANALYSIS_MAX_TOOL_CALLS),
        analysis_deadline_seconds=_float_env("AI_CHAT_ANALYSIS_DEADLINE_SECONDS", DEFAULT_ANALYSIS_DEADLINE_SECONDS),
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
