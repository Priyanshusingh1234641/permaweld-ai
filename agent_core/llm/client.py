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
from agent_core.llm.config import LlmConfig, get_llm_config

# Exceptions worth one bounded retry — transient/server-side. Anything else
# (bad request, auth failure, an unexpected error) fails immediately to the
# safe "unavailable" fallback, never retried.
_RETRYABLE_EXCEPTION_NAMES = ("APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError")


class ClaudeUnavailableError(Exception):
    """Raised whenever Claude cannot be reached or used at all — missing
    API key, connection failure after retries, auth failure, or any other
    unrecoverable API error. Callers (agent_core/llm/service.py) catch this
    and return the safe "AI assistant is temporarily unavailable" result —
    this must NEVER propagate as an unhandled exception (Requirement 23)."""


@dataclass
class ToolCallRecord:
    tool_name: str
    status: str  # "executed" | "unauthorized" | "unknown_tool" | "error"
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
    records."""
    config = config or get_llm_config()
    if not config.api_key:
        raise ClaudeUnavailableError("ANTHROPIC_API_KEY is not configured")

    client = anthropic_client or _get_anthropic_client(config)
    request_id = str(uuid.uuid4())
    started = time.monotonic()

    messages: list[dict[str, Any]] = [*(history or []), {"role": "user", "content": message}]
    tool_calls: list[ToolCallRecord] = []
    ui_actions: list[dict[str, Any]] = []
    total_input_tokens = 0
    total_output_tokens = 0
    tool_call_budget = config.max_tool_calls

    while True:
        response = _call_with_retry(
            lambda: client.messages.create(
                model=config.model,
                max_tokens=config.max_tokens,
                system=system_prompt,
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
            if not answer:
                answer = "The assistant did not return a text answer for this question."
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
            )

        # Append the assistant turn (with its tool_use blocks) before we can
        # append the follow-up tool_result turn — required by the API.
        messages.append({"role": "assistant", "content": content_blocks})

        result_blocks: list[dict[str, Any]] = []
        limit_hit_this_turn = False
        for block in tool_use_blocks:
            tool_name = getattr(block, "name", "")
            tool_args = getattr(block, "input", None) or {}
            tool_use_id = getattr(block, "id", "")

            if len(tool_calls) >= tool_call_budget:
                limit_hit_this_turn = True
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "TOOL_CALL_LIMIT_REACHED", "reason": "Maximum number of tool calls for this request was reached."}, is_error=True))
                continue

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
                result_blocks.append(_tool_result_block(tool_use_id, payload))
            except Exception as exc:  # noqa: BLE001 — a tool bug must never crash the conversation
                tool_calls.append(ToolCallRecord(tool_name=tool_name, status="error", duration_ms=(time.monotonic() - call_started) * 1000))
                result_blocks.append(_tool_result_block(tool_use_id, {"status": "ERROR", "reason": "This tool could not complete the request."}, is_error=True))

        if limit_hit_this_turn:
            messages.append({"role": "user", "content": result_blocks})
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
            )

        messages.append({"role": "user", "content": result_blocks})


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
