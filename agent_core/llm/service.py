"""Top-level Claude business-question entrypoint — Phase 42/44.

The one function fastapi_service/routers/ai_chat.py calls. Combines the
config, system prompt, tool allowlist, and the pure agent_core tool
executors from tools.py, then delegates to client.run_chat() for the
actual bounded tool-calling loop.

Failure behavior (Requirement 23): ANY reason Claude cannot answer —
missing API key, a connection failure, an unexpected error — resolves to
a plain, honest "unavailable" result here. This function never raises;
the core application (and every existing deterministic service) keeps
working regardless of Claude's availability.

Phase 44 — every exit path records one aggregate telemetry entry
(agent_core.llm.telemetry) before returning: status, duration, tool-call
count, and token usage only — never the message, the answer, or any tool
payload (see telemetry.py's own docstring for why).
"""
from __future__ import annotations

from typing import Any, Callable

from agent_core.llm.client import ChatResult, ClaudeUnavailableError, run_chat
from agent_core.llm.config import get_llm_config
from agent_core.llm.system_prompt import build_system_prompt
from agent_core.llm.telemetry import AiChatTelemetry, get_ai_chat_telemetry
from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_SCHEMAS, is_tool_allowed

UNAVAILABLE_MESSAGE = "AI assistant is temporarily unavailable. Existing business intelligence remains available."


def _unavailable_result(reason: str) -> dict[str, Any]:
    return {
        "answer": UNAVAILABLE_MESSAGE,
        "status": "unavailable",
        "tool_calls": [],
        "model": None,
        "input_tokens": None,
        "output_tokens": None,
        "duration_ms": None,
        "request_id": None,
        "reason": reason,
    }


def ask_business_question(
    message: str,
    role: str,
    username: str,
    extra_tool_executors: dict[str, Callable[[dict[str, Any], str], dict[str, Any]]] | None = None,
    telemetry: AiChatTelemetry | None = None,
    channel: str = "text",
) -> dict[str, Any]:
    """Phase 52 — `channel` ("text" or "voice") is the ONLY new surface
    this phase adds here. It is not a second Claude client or a second
    reasoning pipeline: same config, same tools, same RBAC, same grounding
    — it only selects whether build_system_prompt() appends the
    voice-brevity note (system_prompt.py) and which telemetry bucket the
    request is tallied into (telemetry.py). Any other value is treated as
    "text" (fails safe, never crashes on an unexpected caller)."""
    telemetry = telemetry or get_ai_chat_telemetry()
    channel = channel if channel == "voice" else "text"

    if not message or not message.strip():
        result = {**_unavailable_result("empty message"), "status": "invalid_request", "answer": "Please enter a question."}
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result

    config = get_llm_config()
    if not config.api_key:
        result = _unavailable_result("ANTHROPIC_API_KEY not configured")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result

    executors = dict(AGENT_CORE_TOOL_EXECUTORS)
    if extra_tool_executors:
        executors.update(extra_tool_executors)

    try:
        chat_result: ChatResult = run_chat(
            message=message.strip(),
            system_prompt=build_system_prompt(role, channel=channel),
            role=role,
            tool_schemas=TOOL_SCHEMAS,
            tool_executors=executors,
            is_tool_allowed=is_tool_allowed,
            config=config,
        )
    except ClaudeUnavailableError as exc:
        result = _unavailable_result(str(exc))
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result
    except Exception as exc:  # noqa: BLE001 — final safety net; must never crash the caller
        result = _unavailable_result(f"unexpected error: {type(exc).__name__}")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result

    telemetry.record(
        status=chat_result.status,
        duration_ms=chat_result.duration_ms,
        tool_call_count=len(chat_result.tool_calls),
        input_tokens=chat_result.input_tokens,
        output_tokens=chat_result.output_tokens,
        channel=channel,
    )
    return chat_result.to_dict()
