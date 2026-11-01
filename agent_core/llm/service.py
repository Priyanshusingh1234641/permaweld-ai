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

from agent_core.llm.client import ChatResult, ClaudeUnavailableError, regenerate_speech_text, run_chat
from agent_core.llm.config import get_llm_config
from agent_core.llm.system_prompt import (
    apply_indian_number_grouping,
    build_system_prompt,
    parse_voice_response,
    redact_sensitive_numbers_for_speech,
    speech_text_matches_language_rule,
)
from agent_core.llm.telemetry import AiChatTelemetry, get_ai_chat_telemetry
from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, is_tool_allowed, tool_schemas_for_channel

UNAVAILABLE_MESSAGE = "AI assistant is temporarily unavailable. Existing business intelligence remains available."

# Phase 63 — multi-turn conversational context. Bounded to the last 10
# messages (5 user/assistant turn pairs) — enough for a real follow-up
# ("and what about last month?") to resolve the customer/date/period the
# previous turn established, without letting an unbounded conversation
# grow token cost/latency without limit. A deterministic cap, never an
# LLM decision.
MAX_HISTORY_MESSAGES = 10


def _sanitize_history(history: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """Defensive, deterministic normalization of caller-supplied prior
    turns (Requirement 23: a malformed caller input must never crash the
    chat endpoint, and must never be sent to the Claude API in a shape
    that endpoint would reject). Drops anything not a well-formed
    {"role": "user"|"assistant", "content": non-empty str} entry, collapses
    consecutive same-role entries (the Claude API requires strict
    alternation) by keeping the later one, trims a trailing "user" entry
    (the caller's new message is always appended as a fresh "user" turn
    right after this), and caps to MAX_HISTORY_MESSAGES, oldest first.
    The worst case for any malformed input is simply "no history was
    used" — never an exception, never a corrupted request to Claude."""
    if not history:
        return []
    cleaned: list[dict[str, str]] = []
    for entry in history:
        if not isinstance(entry, dict):
            continue
        role_value = entry.get("role")
        content_value = entry.get("content")
        if role_value not in ("user", "assistant"):
            continue
        if not isinstance(content_value, str) or not content_value.strip():
            continue
        if cleaned and cleaned[-1]["role"] == role_value:
            cleaned.pop()
        cleaned.append({"role": role_value, "content": content_value.strip()[:4000]})
    cleaned = cleaned[-MAX_HISTORY_MESSAGES:]
    if cleaned and cleaned[-1]["role"] == "user":
        cleaned.pop()
    return cleaned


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
        # Phase 72 — present on every response shape so the frontend type
        # never needs an optional/undefined check for this field.
        "ui_actions": [],
        # Generative JARVIS Voice — present (possibly null) on every
        # response shape, same reasoning as ui_actions above.
        "speech_text": None,
    }


def _save_turn_to_memory_if_consented(username: str, conversation_id: str | None, channel: str, message: str, answer: str) -> None:
    """Phase 66 — the ONE integration point for both text and voice memory
    saving, since both channels already call ask_business_question()
    (Phase 52/63). Consent is checked here AND again inside
    ConversationMemoryStore.append_turn() itself (defense in depth); a
    disabled channel is a silent no-op, never an error, and a failure here
    must never surface to or interrupt the caller's real answer — this
    function is a side effect, not part of answering the question."""
    try:
        from agent_core.memory.consent_store import get_consent_store
        from agent_core.memory.conversation_memory_store import ASSISTANT_ROLE, USER_ROLE, get_conversation_memory_store

        consent = get_consent_store().get(username)
        consented = consent.text_memory_enabled if channel == "text" else consent.voice_history_enabled
        if not consented:
            return
        store = get_conversation_memory_store()
        if conversation_id:
            conv_id = conversation_id
        else:
            from datetime import date

            conv_id = f"{channel}_{username}_{date.today().isoformat()}"
        store.append_turn(username, conv_id, channel, USER_ROLE, message)
        store.append_turn(username, conv_id, channel, ASSISTANT_ROLE, answer)
    except Exception:  # noqa: BLE001 — memory saving must never crash or degrade a real answer
        pass


def ask_business_question(
    message: str,
    role: str,
    username: str,
    extra_tool_executors: dict[str, Callable[[dict[str, Any], str], dict[str, Any]]] | None = None,
    telemetry: AiChatTelemetry | None = None,
    channel: str = "text",
    history: list[dict[str, Any]] | None = None,
    conversation_id: str | None = None,
    voice_language: str | None = None,
) -> dict[str, Any]:
    """Phase 52 — `channel` ("text" or "voice") selects whether
    build_system_prompt() appends the voice-brevity note (system_prompt.py)
    and which telemetry bucket the request is tallied into (telemetry.py).
    Any other value is treated as "text" (fails safe, never crashes on an
    unexpected caller). Not a second Claude client or reasoning pipeline
    either way: same config, same tools, same RBAC, same grounding.

    Phase 63 — `history` is the caller's own record of this SAME
    conversation's prior turns (the frontend's already-displayed question/
    answer pairs — no new backend session store). Sanitized and bounded by
    _sanitize_history() before use; never trusted or sent to Claude as-is.
    This is conversational CONTEXT only, never training data and never
    persisted here — distinct from, and not to be confused with, the
    separate approved-examples/dataset concepts in outcomes.py/dataset.py.

    Phase 66 — `conversation_id` (new, optional) is an opaque grouping key
    the caller may supply (e.g. one id per chat-panel mount or one per
    voice session) so a user's later "delete this conversation" request
    can target exactly the right turns; if omitted, turns are grouped by
    (channel, username, calendar day) instead — a reasonable default, not
    a precise session boundary. This id is ONLY ever used for the NEW
    Phase 66 persistent memory store (_save_turn_to_memory_if_consented,
    below) — it has no effect on `history` or on this same call's own
    Claude request.

    Generative JARVIS Voice — `voice_language` ("english"|"hindi"|
    "hinglish", already resolved from "auto" by the frontend) is only
    ever read when channel == "voice" (build_system_prompt() ignores it
    otherwise). When channel == "voice" and the turn completes "ok",
    Claude's answer is parsed for the DISPLAY/SPEECH block
    (system_prompt.py's parse_voice_response()): `answer` becomes the
    clean display_text, and a separate `speech_text` is derived via a
    deterministic, code-level pipeline — never left to Claude's own
    formatting alone (Master task Part 1 item 1: a speech_text that
    breaks the script rule for voice_language is regenerated once, else
    display_text is used; Indian-style number grouping and sensitive-
    data redaction, item 5, are then applied in code to whichever text
    will actually be spoken)."""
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
            system_prompt=build_system_prompt(role, channel=channel, voice_language=voice_language),
            role=role,
            tool_schemas=tool_schemas_for_channel(channel),
            tool_executors=executors,
            is_tool_allowed=is_tool_allowed,
            config=config,
            history=_sanitize_history(history),
            username=username,
        )
    except ClaudeUnavailableError as exc:
        result = _unavailable_result(str(exc))
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result
    except Exception as exc:  # noqa: BLE001 — final safety net; must never crash the caller
        result = _unavailable_result(f"unexpected error: {type(exc).__name__}")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel)
        return result

    # Generative JARVIS Voice — plan decision 2. Parsed BEFORE telemetry/
    # memory/to_dict() below so every downstream consumer (the persistent
    # memory store, the frontend) only ever sees the clean display_text —
    # the raw "DISPLAY:"/"SPEECH:" markers never leak past this point.
    # speech_text stays None on a text-channel turn, on a non-"ok" status,
    # or whenever Claude didn't follow the format (parse_voice_response()'s
    # own tolerant fallback) — every one of those is already the
    # frontend's "speak display_text instead" case.
    speech_text: str | None = None
    if channel == "voice" and chat_result.status == "ok":
        display_text, speech_text = parse_voice_response(chat_result.answer)
        chat_result.answer = display_text

        # Master task Part 1 item 1 — deterministic language-rule
        # enforcement. English needs no script transformation at all, so
        # skip Claude's SPEECH field entirely and work from display_text
        # (zero risk of Claude drifting into Devanagari on an "english"
        # turn). For Hindi/Hinglish, a speech_text that fails the
        # deterministic script check gets exactly one regeneration
        # attempt (agent_core/llm/client.py's regenerate_speech_text());
        # if that still fails, fall back to display_text, per the master
        # task's own "if speech_text breaks the rule, regenerate once,
        # else speak display_text" instruction.
        if voice_language == "english":
            speech_text = None
        elif speech_text and not speech_text_matches_language_rule(speech_text, voice_language):
            regenerated = regenerate_speech_text(display_text, voice_language, config=config)
            speech_text = regenerated if regenerated and speech_text_matches_language_rule(regenerated, voice_language) else None

        # Master task Part 1 items 1 & 5 — Indian-style number grouping
        # and sensitive-data redaction are applied in CODE, never left to
        # Claude's own formatting, on whichever text will actually be
        # spoken (speech_text when it survived the checks above, else
        # display_text).
        speech_text = redact_sensitive_numbers_for_speech(
            apply_indian_number_grouping(speech_text if speech_text is not None else display_text),
            voice_language,
        )

    telemetry.record(
        status=chat_result.status,
        duration_ms=chat_result.duration_ms,
        tool_call_count=len(chat_result.tool_calls),
        input_tokens=chat_result.input_tokens,
        output_tokens=chat_result.output_tokens,
        channel=channel,
    )
    # Phase 66 — only a genuinely answered turn (never an error/unavailable/
    # limited-budget turn) is worth remembering; saving happens AFTER the
    # real answer is already finalized, so a memory-store problem can never
    # affect the answer itself.
    if chat_result.status == "ok":
        _save_turn_to_memory_if_consented(username, conversation_id, channel, message.strip(), chat_result.answer)
    result = chat_result.to_dict()
    # Generative JARVIS Voice — see the parse_voice_response() call above;
    # already None for every text-channel/non-"ok" path.
    result["speech_text"] = speech_text
    return result
