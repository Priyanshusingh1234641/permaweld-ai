"""Claude API client + bounded tool-calling loop — Phase 42.

Provider-specific code is isolated to this one module (Requirement 2 — "so
another LLM provider could theoretically be added later"): everything else
in agent_core/llm/ (tools.py, system_prompt.py, service.py) only deals in
plain dicts/strings, never an Anthropic SDK type.

Architecture (Requirement Q — Claude must NEVER receive unrestricted
database access): Claude only ever sees (a) the system prompt, (b) the
user's message, and (c) JSON-serialized tool_result content this module
builds from a trusted tool executor's return value. It never receives a
database handle, a file path, or any other capability.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from agent_core.llm.actions import is_valid_ui_action
from agent_core.llm.charts import is_valid_chart_spec, unmask_chart_spec, validate_chart_spec

#: Tools that return no business data and only restate figures a data
#: tool already produced in the same turn. Text Claude writes alongside
#: one of these is finished answer prose, not pre-tool narration — see
#: `carried_answer_text` in run_chat(). Keep this set minimal: adding a
#: tool that DOES fetch data would let an ungrounded figure, written
#: before the data arrived, reach the user.
PRESENTATION_ONLY_TOOLS = frozenset({"render_chart"})
from agent_core.llm.provenance import build_provenance, collect_signal, is_valid_provenance
from agent_core.llm.config import LlmConfig, get_llm_config
from agent_core.llm.masking import MaskingSession, StreamingUnmasker, get_masked_payload_debug_log, mask_tool_result_or_withhold

# Exceptions worth one bounded retry — transient/server-side. Anything else
# (bad request, auth failure, an unexpected error) fails immediately to the
# safe "unavailable" fallback, never retried.
_RETRYABLE_EXCEPTION_NAMES = ("APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError")

# Phase 92 — JARVIS Task Memory & Recovery, Safe Recovery. An IDENTICAL
# tool call (same tool_name, same arguments) that fails this many times
# within ONE run_chat() call is refused deterministically (see the
# RETRY_LIMIT_REACHED branch below) — "the original attempt plus one
# genuine retry," never an unbounded loop, mirroring the existing
# config.max_retries=2 default for the Anthropic API call itself (a
# different, already-existing retry budget this does not change).
MAX_IDENTICAL_TOOL_FAILURES = 2

# PermaBot ask-anything, 2026-12-06 — the system prompt now carries the
# full analytics data dictionary (agent_core/analytics_store/ask_views.py,
# ~3,800 tokens on top of the existing ~7,700), and the SQL-writing flow
# makes several API calls per question (write a query, read the rows,
# sometimes fix and re-run). Sending an 11k-token system prompt
# unmodified on every one of those calls is pure waste: it is byte-
# identical across them all. Marking it cacheable means the second and
# later calls of a turn — and every later turn in the same conversation
# within the cache lifetime — read it from Anthropic's cache instead of
# re-processing it.
#
# Applied as a structured system block rather than a plain string, which
# is the only shape that accepts cache_control. Degrades safely: if the
# installed SDK rejects the block shape or the cache_control field for
# any reason, _system_param() falls back to the plain string this module
# always sent, so a caching problem can never make the assistant
# unavailable.
_PROMPT_CACHE_MIN_CHARS = 4000


def _system_param(system_prompt: str, cacheable: bool = True) -> Any:
    if not cacheable or len(system_prompt) < _PROMPT_CACHE_MIN_CHARS:
        return system_prompt
    return [{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}]


class ClaudeUnavailableError(Exception):
    """Raised whenever Claude cannot be reached or used at all — missing
    API key, connection failure after retries, auth failure, or any other
    unrecoverable API error. Callers (agent_core/llm/service.py) catch this
    and return the safe "AI assistant is temporarily unavailable" result —
    this must NEVER propagate as an unhandled exception (Requirement 23)."""


@dataclass
class ToolCallRecord:
    tool_name: str
    status: str  # "executed" | "unauthorized" | "unknown_tool" | "error" | "cached" (Phase 91) | "retry_limit_reached" (Phase 92)
    duration_ms: float

    def to_dict(self) -> dict[str, Any]:
        return {"tool_name": self.tool_name, "status": self.status, "duration_ms": round(self.duration_ms, 1)}


@dataclass
class ChatResult:
    answer: str
    status: str  # "ok" | "limited"
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    model: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_ms: float = 0.0
    request_id: str = ""
    # Phase 72 — typed, allowlisted UI action hints (see agent_core/llm/
    # actions.py's own docstring for the full chain of trust). Always
    # already-validated by the time it reaches here — populated only by
    # the loop below, via is_valid_ui_action(), never set directly from a
    # tool's raw payload.
    ui_actions: list[dict[str, Any]] = field(default_factory=list)
    # PermaBot analyst mode, 2026-12-13 — validated chart specs a tool
    # attached to its own payload (agent_core/llm/charts.py). Popped out
    # of the payload the same way ui_action already is (so Claude never
    # re-reads its own spec as content), independently re-validated here
    # before being attached, and unmasked for display at the same
    # boundary the answer text is. Empty for every turn that drew no
    # chart, which is most of them.
    charts: list[dict[str, Any]] = field(default_factory=list)
    # Phase 83B — structured conversation-context updates a tool attached
    # to its own payload (agent_core/llm/conversation_context.py). Popped
    # out the exact same way ui_action already is — never sent to Claude,
    # never returned to the frontend (see to_dict() below, which
    # deliberately omits this field) — this is internal, server-side-only
    # state for agent_core/llm/service.py to apply AFTER the loop
    # finishes. Only ever present when a tool call actually succeeded and
    # resolved something; a failed/ambiguous resolution never attaches one.
    context_updates: list[dict[str, Any]] = field(default_factory=list)
    # PermaBot upgrade Phase 1, 2026-12-14 — "every answer shows source +
    # data up to <date>", computed in code from the real tool payloads
    # (agent_core/llm/provenance.py) rather than left to the prompt. None
    # for a turn that called no tool at all: there is no data behind such
    # an answer, so it carries no source claim. Unlike ui_action/charts
    # nothing is popped from the payload to build this — see that
    # module's docstring.
    provenance: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "status": self.status,
            "tool_calls": [t.to_dict() for t in self.tool_calls],
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "duration_ms": round(self.duration_ms, 1),
            "request_id": self.request_id,
            "ui_actions": self.ui_actions,
            "charts": self.charts,
            "provenance": self.provenance,
        }


def _get_anthropic_client(config: LlmConfig):
    import anthropic

    # This module's own bounded retry loop (below) replaces the SDK's
    # built-in retry so retry behavior is explicit and testable.
    return anthropic.Anthropic(api_key=config.api_key, timeout=config.timeout_seconds, max_retries=0)


def _call_with_retry(fn: Callable[[], Any], max_retries: int) -> Any:
    import anthropic

    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — classified below, never left unhandled
            retryable = type(exc).__name__ in _RETRYABLE_EXCEPTION_NAMES
            if not retryable or attempt >= max_retries:
                if isinstance(exc, anthropic.APIError) or type(exc).__name__ in _RETRYABLE_EXCEPTION_NAMES:
                    raise ClaudeUnavailableError(f"Claude API error: {type(exc).__name__}") from exc
                raise ClaudeUnavailableError("Claude API call failed") from exc
            attempt += 1
            time.sleep(min(2 ** attempt * 0.5, 4.0))


def _tool_result_block(tool_use_id: str, payload: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": json.dumps(payload, default=str)}
    if is_error:
        block["is_error"] = True
    return block


def _stream_and_collect(
    client: Any,
    config: LlmConfig,
    system_prompt: str,
    tool_schemas: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    on_text_delta: Callable[[str], None],
) -> Any:
    """Voice Phase 2 (streaming) — the streamed equivalent of a single
    `client.messages.create()` call. Returns the SAME shape `.create()`
    does (an object with `.content`/`.stop_reason`/`.usage`), via the
    Anthropic SDK's `stream.get_final_message()`, so every line of
    run_chat()'s loop below this call is completely unchanged whether
    streaming is on or not.

    Deliberately streams EVERY turn (not only the final, tool-call-free
    one) when `on_text_delta` is provided, forwarding text deltas live as
    they arrive. The plan's own wording ("only for the final text-
    generation turn") is an idealization: which turn is final is only
    knowable AFTER a turn completes (Claude decides whether to call a
    tool), so there is no way to decide in advance to skip streaming an
    intermediate turn. In practice this is a non-issue: under this
    system prompt's existing brevity/no-filler instructions, a tool-use
    turn essentially never carries leading prose, so there is nothing to
    suppress — documented here as a deliberate scope decision rather than
    a silent approximation."""
    text_parts: list[str] = []
    with client.messages.stream(
        model=config.model,
        max_tokens=config.max_tokens,
        system=_system_param(system_prompt),
        tools=tool_schemas,
        messages=messages,
    ) as stream:
        for delta in stream.text_stream:
            if delta:
                text_parts.append(delta)
                on_text_delta(delta)
        return stream.get_final_message()


def run_chat(
    message: str,
    system_prompt: str,
    role: str,
    tool_schemas: list[dict[str, Any]],
    tool_executors: dict[str, Callable[[dict[str, Any], str, str], dict[str, Any]]],
    is_tool_allowed: Callable[[str, str], bool],
    config: LlmConfig | None = None,
    anthropic_client: Any = None,
    history: list[dict[str, str]] | None = None,
    username: str = "",
    on_text_delta: Callable[[str], None] | None = None,
    masking_session: MaskingSession | None = None,
    channel: str = "text",
    deadline_seconds: float | None = None,
) -> ChatResult:
    """The controlled tool-calling loop (Requirement 9). Never runs more
    than config.max_tool_calls tool executions total across the whole
    conversation; if Claude keeps requesting tools past that, the loop
    stops and returns a safe, honest "limited" response rather than looping
    forever or guessing an answer.

    `history` (new) — prior turns of THIS conversation, each a plain
    {"role": "user"|"assistant", "content": str} dict, oldest first.
    Prepended verbatim before the new user message so Claude can resolve
    a follow-up question's customer/date/period context from what was
    actually said earlier in this session — never a second reasoning
    pass, never a different tool/RBAC path. Truncation/size bounds are
    the CALLER's responsibility (agent_core/llm/service.py), not this
    module's — run_chat() stays a thin mechanical wrapper over the
    Anthropic messages format, same as the rest of this file.

    `username` (Phase 64) — forwarded to every tool executor alongside
    `role`, resolved server-side from the same verified JWT
    ask_business_question()'s own caller already has — never trusted from
    anything Claude itself says. Every pre-existing read-only tool simply
    ignores it; it exists so a WRITE-capable tool (the one Phase 64 adds,
    agent_core/llm/tools.py's control_automation) can record a real,
    specific `updated_by` in its own audit trail rather than a generic
    placeholder — the same real username every other write path in this
    codebase (Kill Switch, Approval Engine, config stores) already
    records.

    Phase 91 — within THIS SINGLE run_chat() call (never across requests,
    never persisted), an identical tool call (same tool_name and the
    exact same arguments) that already produced a successful result is
    never re-executed a second time: the earlier result is returned again
    for free, and that repeat does not consume any of config.max_tool_calls
    — Claude planning out several steps and later re-confirming one of
    them should not run out of budget doing work it already has the
    answer to. This is a plain, function-local dict — not a new store, not
    a new engine, and it never changes WHICH tool is called, WHAT
    arguments reach it, or WHAT it returns on the real (first) call; it
    only skips repeating already-done work. The moment any tool call in
    this same turn completes a real write (its own payload reports
    `"status": "DONE"` — the one value every write-capable tool in this
    codebase uses on real success, e.g. control_automation,
    record_payment_received), every cached result is discarded, so a
    later read in the same turn can never return now-stale data from
    before that write.

    Phase 92 — a SEPARATE, equally function-local counter bounds
    retries of a FAILING call: an identical call (same tool_name, same
    arguments) that raises MAX_IDENTICAL_TOOL_FAILURES times in this one
    run_chat() call is refused on any further identical attempt with a
    deterministic RETRY_LIMIT_REACHED result, rather than letting Claude
    keep re-attempting one broken step and burning the shared
    config.max_tool_calls budget doing it. This is mutually exclusive
    with the Phase 91 success cache above by construction — a given
    (tool_name, args) key only ever enters ONE of the two: a successful
    call is cached and never fails again on repeat; a failing call is
    never cached, so a genuine identical retry really re-executes (up to
    this new limit) rather than silently replaying a stale success.

    Voice Phase 2 — `on_text_delta`, new, optional. When provided, every
    API call in this loop streams instead of using a single `.create()`
    call, invoking `on_text_delta(chunk)` once per text delta as Claude
    generates it — see `_stream_and_collect()`'s own docstring for what
    "every call" (not just the final one) means in practice. `None`
    (the default) is byte-identical to this function's pre-streaming
    behavior: every existing caller is unaffected.

    Owner request, 2026-11-25 (masking Finding 2 fix) — `channel`
    ("text"/"voice") is forwarded to the admin debug log
    (agent_core/llm/masking.py's MaskedPayloadDebugLog), recorded once
    per iteration of the loop below — i.e. once per REAL API call,
    including every tool-result-bearing follow-up turn, not just the
    first. Previously only recorded once, before this function was even
    called (agent_core/llm/service.py), which missed every turn that
    called a tool — the admin view could not actually show "the masked
    payload exactly as sent" for those. Only recorded when
    masking_session is not None (nothing masked, nothing to show)."""
    config = config or get_llm_config()
    if not config.api_key:
        raise ClaudeUnavailableError("ANTHROPIC_API_KEY is not configured")

    client = anthropic_client or _get_anthropic_client(config)
    request_id = str(uuid.uuid4())
    started = time.monotonic()

    messages: list[dict[str, Any]] = [*(history or []), {"role": "user", "content": message}]
    tool_calls: list[ToolCallRecord] = []
    ui_actions: list[dict[str, Any]] = []
    # PermaBot, 2026-12-14 — text Claude wrote in the SAME round as a
    # presentation-only tool call.
    #
    # The answer below is built from the FINAL response's text blocks
    # only. That is right for a data tool: whatever Claude says before
    # calling get_contribution is narration ("let me check the quarter"),
    # written before it has the figures, and must never reach the user.
    #
    # render_chart is different in kind — tools.py: it "reads no data
    # source", it only restates rows a data tool already returned in this
    # same turn. So by the time Claude calls it, the answer is written,
    # and the natural shape is one round carrying [the whole answer +
    # render_chart] followed by a round carrying nothing but the "How
    # calculated" trailer.
    #
    # Measured on the real pipeline: of the MD's twenty questions, the
    # only two that produced a chart ("...with a chart", "compare
    # contribution of July, August and September") came back as a correct
    # chart plus a bare trailer, with the entire table and explanation
    # discarded. Carrying that text forward is the fix.
    carried_answer_text: list[str] = []
    charts: list[dict[str, Any]] = []
    provenance_signals: list[dict[str, Any]] = []
    context_updates: list[dict[str, Any]] = []
    total_input_tokens = 0
    total_output_tokens = 0
    tool_call_budget = config.max_tool_calls
    # Phase 91 — see this function's own docstring. Keyed by (tool_name,
    # canonical JSON of its arguments); cleared entirely the moment a real
    # write succeeds (see below).
    cached_results: dict[tuple[str, str], dict[str, Any]] = {}
    # Counts only real executor invocations toward the budget (unknown/
    # unauthorized/executed/error) — a cache hit below never increments
    # this, which is the whole point: it must never shrink the real
    # budget available for new work.
    budget_consumed = 0
    # Phase 92 — see this function's own docstring. Same key shape as
    # cached_results above; only ever incremented on a genuine executor
    # exception (status "error"), never on UNAUTHORIZED/NOT_AVAILABLE/any
    # other clean, informative status a tool itself chooses to return.
    failure_counts: dict[tuple[str, str], int] = {}

    # Owner request, 2026-11-25 — PII masking for the streaming path.
    # Wraps the caller's own on_text_delta: live deltas are unmasked
    # (tolerating a token split across several delta chunks — see
    # StreamingUnmasker's own docstring) before reaching the real
    # callback, so a listener/reader never sees a raw token. Flushed
    # after each turn's own stream completes (below), not only at the
    # very end — a partial token should never carry over an assumption
    # about the NEXT turn's unrelated text.
    streaming_unmasker = StreamingUnmasker(masking_session, on_text_delta) if (masking_session is not None and on_text_delta is not None) else None
    effective_on_text_delta = streaming_unmasker.feed if streaming_unmasker is not None else on_text_delta

    while True:
        # PermaBot analyst mode, 2026-12-13 — the wall-clock ceiling an
        # ANALYSIS turn runs under (agent_core/llm/config.py's
        # analysis_deadline_seconds; None for every ordinary turn, which
        # therefore behaves byte-identically to before this existed).
        # Checked HERE, before spending another API call, rather than
        # mid-tool: a tool already running is cheap and read-only, while
        # the next model call is the expensive thing worth not starting.
        # Reuses the existing "limited" status and its own honest message
        # rather than inventing a new failure mode — from the user's side
        # "I ran out of room on this question" is the same situation
        # whether the budget that ran out was calls or seconds.
        if deadline_seconds is not None and (time.monotonic() - started) >= deadline_seconds:
            return ChatResult(
                answer=(
                    "This analysis is taking longer than the time allowed for one question. "
                    "Please ask it again with a narrower scope — a single period, or a single "
                    "customer or product group — and I'll go deeper on that."
                ),
                status="limited",
                tool_calls=tool_calls,
                model=config.model,
                input_tokens=total_input_tokens or None,
                output_tokens=total_output_tokens or None,
                duration_ms=(time.monotonic() - started) * 1000,
                request_id=request_id,
                ui_actions=ui_actions,
                charts=charts,
                context_updates=context_updates,
                provenance=_finalize_provenance(provenance_signals),
            )

        if masking_session is not None:
            try:
                get_masked_payload_debug_log().record(system_prompt, messages, channel)
            except Exception:  # noqa: BLE001 — debug logging must never break a real chat turn
                pass

        if effective_on_text_delta is not None:
            response = _call_with_retry(
                lambda: _stream_and_collect(client, config, system_prompt, tool_schemas, messages, effective_on_text_delta),
                max_retries=config.max_retries,
            )
            if streaming_unmasker is not None:
                streaming_unmasker.flush()
        else:
            response = _call_with_retry(
                lambda: client.messages.create(
                    model=config.model,
                    max_tokens=config.max_tokens,
                    system=_system_param(system_prompt),
                    tools=tool_schemas,
                    messages=messages,
                ),
                max_retries=config.max_retries,
            )

        usage = getattr(response, "usage", None)
        if usage is not None:
            total_input_tokens += getattr(usage, "input_tokens", 0) or 0
            total_output_tokens += getattr(usage, "output_tokens", 0) or 0

        content_blocks = list(getattr(response, "content", None) or [])
        tool_use_blocks = [b for b in content_blocks if getattr(b, "type", None) == "tool_use"]

        if getattr(response, "stop_reason", None) != "tool_use" or not tool_use_blocks:
            answer = "".join(getattr(b, "text", "") for b in content_blocks if getattr(b, "type", None) == "text").strip()
            if carried_answer_text:
                # The carried text came FIRST in the conversation, so it
                # goes first here; the final round is then the trailer
                # that followed it. Skip a final round that merely
                # repeats what was already carried.
                tail = answer if answer and answer not in carried_answer_text else ""
                answer = "\n\n".join([*carried_answer_text, tail]).strip()
            if not answer:
                answer = "The assistant did not return a text answer for this question."
            elif masking_session is not None:
                # The SDK's own final reconstructed message (used here
                # whether or not streaming was on) still carries whatever
                # tokens Claude wrote — unmask it the same way the live
                # streamed deltas already were.
                answer = masking_session.unmask_text(answer) or answer
            return ChatResult(
                answer=answer,
                status="ok",
                tool_calls=tool_calls,
                model=config.model,
                input_tokens=total_input_tokens or None,
                output_tokens=total_output_tokens or None,
                duration_ms=(time.monotonic() - started) * 1000,
                request_id=request_id,
                ui_actions=ui_actions,
                charts=charts,
                context_updates=context_updates,
                provenance=_finalize_provenance(provenance_signals),
            )

        # Carry forward prose written alongside a presentation-only tool
        # call. Deliberately NOT done for a round that calls any data
        # tool: text written before a figure arrives is narration, and
        # worse, any number in it would be ungrounded.
        if tool_use_blocks and all(
            getattr(b, "name", "") in PRESENTATION_ONLY_TOOLS for b in tool_use_blocks
        ):
            round_text = "".join(
                getattr(b, "text", "") for b in content_blocks if getattr(b, "type", None) == "text"
            ).strip()
            if round_text:
                carried_answer_text.append(round_text)

        # Append the assistant turn (with its tool_use blocks) before we can
        # append the follow-up tool_result turn — required by the API.
        messages.append({"role": "assistant", "content": content_blocks})

        result_blocks: list[dict[str, Any]] = []
        limit_hit_this_turn = False
        for block in tool_use_blocks:
            tool_name = getattr(block, "name", "")
            tool_args = getattr(block, "input", None) or {}
            tool_use_id = getattr(block, "id", "")

            # Owner request, 2026-11-25 — PII masking. If the system
            # prompt's own "active customer" context note was masked
            # (agent_core/llm/service.py), Claude was told to copy that
            # token verbatim into a tool argument (e.g.
            # customer_name="CUST_4F2A1B") rather than guess the real
            # name — unmask it HERE, before anything downstream (the
            # cache key, is_tool_allowed, the real executor) ever sees
            # it, so the real tool call still resolves correctly against
            # the real identity store.
            if masking_session is not None:
                tool_args = masking_session.unmask_value(tool_args)

            # Phase 91 — an exact repeat of an already-successful call in
            # this same run_chat() invocation. Checked BEFORE the budget
            # gate below (deliberately — a free repeat must never consume
            # or be blocked by the real budget) and before the RBAC/
            # unknown-tool checks (safe by construction: a cache entry can
            # only exist here if that exact role already passed both
            # checks earlier in this same call, and role never changes
            # mid-call).
            cache_key = (tool_name, json.dumps(tool_args, sort_keys=True, default=str))
            if cache_key in cached_results:
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="cached", duration_ms=0.0))
                repeated_payload = dict(cached_results[cache_key])
                repeated_payload["repeated_call_note"] = (
                    "This is the exact same result already retrieved earlier in this same conversation turn — "
                    "no new data was fetched. Do not call this tool again with these same arguments; reuse this result."
                )
                result_blocks.append(_tool_result_block(tool_use_id, repeated_payload))
                continue

            # Phase 92 — this EXACT call has already failed
            # MAX_IDENTICAL_TOOL_FAILURES times in this same turn.
            # Refused deterministically, same as the cache-hit and
            # budget-limit short-circuits above/below: never consumes
            # budget_consumed (it is not a real attempt), checked before
            # the budget gate so it can never be masked by "limited"
            # instead of the more specific, actionable signal.
            if failure_counts.get(cache_key, 0) >= MAX_IDENTICAL_TOOL_FAILURES:
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="retry_limit_reached", duration_ms=0.0))
                result_blocks.append(_tool_result_block(tool_use_id, {
                    "status": "RETRY_LIMIT_REACHED",
                    "reason": (
                        "This exact call has already failed twice in this conversation turn. Stop retrying it "
                        "automatically — tell the user plainly that this step is blocked and ask how they want "
                        "to proceed, or continue with a different step if one exists."
                    ),
                }, is_error=True))
                continue

            if budget_consumed >= tool_call_budget:
                limit_hit_this_turn = True
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "TOOL_CALL_LIMIT_REACHED", "reason": "Maximum number of tool calls for this request was reached."}, is_error=True))
                continue
            budget_consumed += 1

            call_started = time.monotonic()
            if tool_name not in tool_executors:
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="unknown_tool", duration_ms=(time.monotonic() - call_started) * 1000))
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "UNKNOWN_TOOL", "reason": f"'{tool_name}' is not an available tool."}, is_error=True))
                continue

            if not is_tool_allowed(tool_name, role):
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="unauthorized", duration_ms=(time.monotonic() - call_started) * 1000))
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "UNAUTHORIZED", "reason": f"Role '{role}' is not authorized to use '{tool_name}'."}, is_error=True))
                continue

            try:
                payload = tool_executors[tool_name](tool_args, role, username)
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="executed", duration_ms=(time.monotonic() - call_started) * 1000))
                # PermaBot upgrade Phase 1 — observe this tool's declared
                # source and as-of date. Read-only and BEFORE any pop or
                # masking below, so provenance sees exactly what the tool
                # returned and cannot alter what Claude is then sent.
                provenance_signals.append(collect_signal(tool_name, payload))
                # Phase 72 — a tool MAY attach one "ui_action" hint to its own
                # payload (agent_core/llm/actions.py). Popped out here (never
                # sent to Claude — it's a structural UI signal, not business
                # content for the model to read or repeat) and independently
                # re-validated before being surfaced; an invalid/malformed
                # value is silently dropped, never passed through.
                if isinstance(payload, dict):
                    candidate = payload.pop("ui_action", None)
                    if candidate is not None and is_valid_ui_action(candidate):
                        ui_actions.append(candidate)
                    # PermaBot analyst mode, 2026-12-13 — a tool MAY attach
                    # one validated chart spec to its own payload
                    # (agent_core/llm/charts.py). Popped BEFORE the
                    # masking step below, exactly like ui_action above,
                    # because a spec is a structural UI signal rather
                    # than business content for Claude to read back — and
                    # re-validated here as the second independent gate, so
                    # a malformed spec is dropped rather than reaching the
                    # browser. Unmasked for display at this same point,
                    # the one-way boundary the answer text also crosses.
                    chart_candidate = payload.pop("_chart_spec", None)
                    if chart_candidate is not None and is_valid_chart_spec(chart_candidate):
                        chart = validate_chart_spec(chart_candidate)
                        if masking_session is not None:
                            chart = unmask_chart_spec(chart, masking_session)
                        charts.append(chart)
                    # Phase 83B — same pop-before-send pattern as ui_action
                    # above: an internal, never-sent-to-Claude structural
                    # hint a tool MAY attach to its own successful result,
                    # for agent_core/llm/service.py to apply to the
                    # structured conversation context AFTER this loop
                    # returns. Only a dict is ever accepted; anything else
                    # is silently dropped, never passed through.
                    context_update = payload.pop("_context_update", None)
                    if isinstance(context_update, dict):
                        context_updates.append(context_update)
                    # Owner request, 2026-11-25 — PII masking, applied at
                    # this ONE generic choke point rather than inside
                    # each of the ~29 individual tool executors: every
                    # real tool result (sales/outstanding/customer
                    # identity/visit/dispatch data, ...) is masked here,
                    # BEFORE it is cached for a same-turn repeat AND
                    # before it is ever sent to Claude — so a cache-hit
                    # replay later in this turn automatically reuses the
                    # already-masked copy, never re-sends raw data.
                    # Fail-safe: a masking failure on ONE tool result
                    # withholds only THAT result (never the whole turn —
                    # see mask_tool_result_or_withhold()'s own docstring).
                    if masking_session is not None and isinstance(payload, dict):
                        payload = mask_tool_result_or_withhold(payload, masking_session)
                    # Phase 91 — see this function's own docstring. A real
                    # write succeeding invalidates every cached read from
                    # earlier in this turn (never trust a read from before
                    # a state change); otherwise this exact call's result
                    # becomes available for a free repeat later in this
                    # same turn.
                    if payload.get("status") == "DONE":
                        cached_results.clear()
                    else:
                        cached_results[cache_key] = dict(payload)
                # Phase 92 — a real success for this exact call clears any
                # earlier failure tally it had (mostly relevant for an
                # idempotent read retried with identical args after a
                # transient failure then succeeding) — a prior failure
                # should never keep counting against a now-working call.
                failure_counts.pop(cache_key, None)
                result_blocks.append(_tool_result_block(tool_use_id, payload))
            except Exception as exc:  # noqa: BLE001 — a tool bug must never crash the conversation
                failure_counts[cache_key] = failure_counts.get(cache_key, 0) + 1
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="error", duration_ms=(time.monotonic() - call_started) * 1000))
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "ERROR", "reason": "This tool could not complete the request."}, is_error=True))

        # Required by the Anthropic API: a "tool_use" assistant turn must be
        # immediately followed by a "user" turn carrying the matching
        # tool_result block(s) — unconditional, whether or not the budget
        # was hit this turn (the limit-hit case below still needs its own
        # result_blocks, e.g. the TOOL_CALL_LIMIT_REACHED block appended
        # above, sent back before the loop ends).
        messages.append({"role": "user", "content": result_blocks})

        if limit_hit_this_turn:
            return ChatResult(
                answer="I've reached the maximum number of lookups allowed for a single question. Please ask a more specific question, or ask again to continue.",
                status="limited",
                tool_calls=tool_calls,
                model=config.model,
                input_tokens=total_input_tokens or None,
                output_tokens=total_output_tokens or None,
                duration_ms=(time.monotonic() - started) * 1000,
                request_id=request_id,
                ui_actions=ui_actions,
                charts=charts,
                context_updates=context_updates,
                provenance=_finalize_provenance(provenance_signals),
            )


def _finalize_provenance(signals: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build and re-validate the turn's provenance block. The second gate
    (is_valid_provenance) mirrors the one ui_action already has: a block
    that fails it is dropped rather than shown. Provenance is descriptive
    metadata — it must never be able to fail a real chat turn — so any
    unexpected error degrades to None, which the UI renders as "source
    not recorded", not as a broken answer.
    """
    try:
        block = build_provenance(signals)
    except Exception:  # noqa: BLE001 — see docstring
        return None
    if block is None or not is_valid_provenance(block):
        return None
    return block


def regenerate_speech_text(
    display_text: str,
    voice_language: str,
    config: LlmConfig | None = None,
    anthropic_client: Any = None,
) -> str | None:
    """Master task Part 1 item 1 — the one-shot "regenerate once" retry
    when agent_core/llm/system_prompt.py's
    speech_text_matches_language_rule() finds Claude's SPEECH field broke
    the deterministic script rule for the requested voice_language (e.g.
    Romanized Hindi instead of genuine Devanagari). Deliberately NOT a
    second pass through run_chat(): no tools, no system prompt, no
    conversation history — just "rewrite this exact text for a Hindi/
    Hinglish text-to-speech engine," the cheapest possible call that can
    fix a script problem. Returns None on any failure (missing key, API
    error) — callers must already treat None as "fall back to
    display_text", the same safe degradation parse_voice_response() uses
    for a missing SPEECH block in the first place; this must never raise.
    """
    config = config or get_llm_config()
    if not config.api_key:
        return None
    try:
        client = anthropic_client or _get_anthropic_client(config)
        instruction = (
            "Rewrite the following text so it can be read aloud correctly by a Hindi text-to-speech engine. "
            "Write every Hindi word in genuine Devanagari script (never Romanized/Hinglish spelling), keep any "
            "English words or business terms (like 'outstanding', 'invoice', 'quotation') in Latin script exactly "
            "as they are, and change nothing else about the meaning or the numbers. Reply with ONLY the rewritten "
            f"text, nothing else.\n\nText:\n{display_text}"
        )
        response = _call_with_retry(
            lambda: client.messages.create(
                model=config.model,
                max_tokens=config.max_tokens,
                messages=[{"role": "user", "content": instruction}],
            ),
            max_retries=0,
        )
        content_blocks = list(getattr(response, "content", None) or [])
        text = "".join(getattr(b, "text", "") for b in content_blocks if getattr(b, "type", None) == "text").strip()
        return text or None
    except Exception:  # noqa: BLE001 — this is a best-effort retry, never allowed to crash the turn
        return None

        messages.append({"role": "user", "content": result_blocks})
