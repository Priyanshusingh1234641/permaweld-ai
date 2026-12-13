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

import queue
import re
import threading
from typing import Any, Callable, Iterator

from agent_core.llm.client import ChatResult, ClaudeUnavailableError, regenerate_speech_text, run_chat
from agent_core.llm.analysis_mode import classify_analysis_question
from agent_core.llm.config import get_llm_config
from agent_core.llm.context_resolution import classify_reference
from agent_core.llm.conversation_context import ACTION_TYPE_TO_VIEW, get_conversation_context_store
from agent_core.llm.masking import (
    MaskingSession,
    assert_fully_masked,
    assert_no_known_sensitive_name,
    collect_known_sensitive_names,
    get_masking_session_store,
    is_masking_enabled,
    load_known_person_names,
)
from agent_core.llm.system_prompt import (
    apply_indian_number_grouping,
    build_system_prompt,
    parse_voice_response,
    redact_sensitive_numbers_for_speech,
    speech_text_matches_language_rule,
    strip_unspeakable_markup,
)
from agent_core.llm.telemetry import AiChatTelemetry, get_ai_chat_telemetry
from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, is_tool_allowed, tool_schemas_for_channel

# Owner request, 2026-11-25 — tells Claude that a token like CUST_4F2A1B /
# PERSON_003 / EMAIL_001 is an opaque placeholder it must copy through
# EXACTLY, never guess at or "fill in" with a plausible-looking name.
# Appended to the system prompt only when masking actually produced at
# least one token for THIS turn (an untouched system prompt for a turn
# with nothing to mask stays byte-identical to the pre-masking behavior).
MASKING_SYSTEM_PROMPT_NOTE = (
    "\n\nSome text in this conversation (your own message, the conversation history, or a tool result) may "
    "contain placeholder tokens shaped like CUST_4F2A1B, PERSON_003, EMAIL_001, PHONE_001, GSTIN_001, PAN_001, "
    "IFSC_001, or BANKACCT_001. Each one stands in for a real name, email, phone number, or ID that has been "
    "masked before reaching you. Treat every such token as an OPAQUE, OBLIGATORY placeholder: copy it through "
    "into your tool calls and your answer EXACTLY as given, character for character. Never guess, invent, or "
    "describe what a token might stand for, and never alter its spelling or casing."
    # Owner requirement 4, 2026-12-06 — "Masking must not break answers:
    # the final answer shown to the user must contain real names (unmask
    # after the model replies). No 'id', 'verified match', tokens or
    # internal wording ever shown."
    #
    # The mechanism for the first half already existed and works (every
    # token in the answer is substituted back to its real value in
    # agent_core/llm/client.py before the answer leaves run_chat()). The
    # second half was the real live failure: with the token looking like
    # an opaque id, the model would REMARK on it — the diagnosis found
    # answers containing "identity token X se masked hai" and "it is an
    # opaque identifier in place of a group name, I'm showing it exactly
    # as the tool reported it", and in two cases the model refused to
    # answer at all because a token "appeared to be a customer id it
    # could not verify". Telling it plainly that each token IS the
    # entity's name, and will render as that name, removes the reason to
    # comment on it or to doubt it.
    "\n\nA token is simply HOW THAT ENTITY'S NAME IS WRITTEN for you on this turn. It is already resolved and "
    "already correct: it refers to one specific real customer, supplier or person, and it is replaced with that "
    "real name before the user reads your answer. So use a token exactly where you would use a name — in a "
    "sentence, in a table cell, in a ranking — and nowhere else. "
    "Never mention masking, tokens, placeholders, identifiers, ids, or verification in your answer; never say a "
    "token 'appears to be' an id, or that you are showing it as the tool returned it; never apologise for it, "
    "explain it, or ask the user to confirm or supply the real name behind it; and never refuse or hedge an "
    "answer because a value arrived as a token — a token is not an unverified guess and not missing data. "
    "If a question contains a token, read it as the name of that entity and answer the question about them."
)

# Kept as the generic fallback wording. Since owner requirement 6
# (2026-12-06), _unavailable_result() builds a category-specific message
# instead of using this for every failure — see ERROR_CATEGORIES below.
UNAVAILABLE_MESSAGE = "AI assistant is temporarily unavailable. Existing business intelligence remains available."
# Phase 83B Section 16 — a deterministic, zero-Claude-call clarification
# for the one case structured context genuinely cannot resolve: a
# customer-referring pronoun with NO active customer anywhere in this
# conversation yet. Deliberately a fixed string (reliable, not a model
# guess) rather than letting Claude attempt — and possibly mis-handle — a
# tool call with no real customer to resolve.
NEEDS_CUSTOMER_CONTEXT_MESSAGE = "Sir, I need the customer name first — could you tell me which customer you mean?"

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


# Owner requirement 6, 2026-12-06 — "never 'Could not reach the AI
# assistant' without a reason — show a clear category (AI timeout / data
# unavailable / rate limit), log it, offer Retry."
#
# `reason` was already carried on every unavailable result, but it is a
# developer string ("Claude API error: APITimeoutError") that the
# frontend never showed, so the user only ever saw one flat sentence. The
# category below is the stable, UI-facing classification, derived from
# that same reason in ONE place so the backend and the panel can never
# disagree about what went wrong. `retryable` says whether trying the
# same question again could plausibly work — a timeout or a rate limit
# can, a missing API key cannot.
ERROR_CATEGORIES: dict[str, dict[str, Any]] = {
    "ai_timeout": {
        "label": "AI timeout",
        "detail": "The AI assistant took too long to respond. Your data is fine — this was a slow or interrupted connection to the AI service.",
        "retryable": True,
    },
    "rate_limit": {
        "label": "Rate limit",
        "detail": "The AI service is temporarily rate-limited. Please wait a few seconds and try again.",
        "retryable": True,
    },
    "ai_unavailable": {
        "label": "AI service unavailable",
        "detail": "The AI service could not be reached just now. Every dashboard, report and figure in Permaweld is unaffected.",
        "retryable": True,
    },
    "not_configured": {
        "label": "AI not configured",
        "detail": "The AI assistant is not configured on this server, so it cannot answer questions. This needs an administrator, not a retry.",
        "retryable": False,
    },
    "data_unavailable": {
        "label": "Data unavailable",
        "detail": "The business data this question needs could not be read. The AI service itself is fine.",
        "retryable": True,
    },
    "blocked": {
        "label": "Blocked before sending",
        "detail": "This question was blocked by a safety check before anything left the server. Nothing was sent and nothing was changed.",
        "retryable": False,
    },
    "invalid_request": {
        "label": "Invalid request",
        "detail": "The question could not be read. Please rephrase and try again.",
        "retryable": True,
    },
    "internal_error": {
        "label": "Internal error",
        "detail": "Something went wrong inside the assistant. This has been logged.",
        "retryable": True,
    },
}


def classify_failure_reason(reason: str) -> str:
    """Maps an internal reason string to one of ERROR_CATEGORIES. Order
    matters: the most specific match wins, and the default is
    "ai_unavailable" (honest — something about reaching the AI failed)
    rather than "internal_error", which would wrongly blame our own
    code for what is usually a network or provider issue."""
    text = (reason or "").lower()
    if "not configured" in text or "api_key" in text:
        return "not_configured"
    if "timeout" in text:
        return "ai_timeout"
    if "ratelimit" in text or "rate limit" in text or "429" in text:
        return "rate_limit"
    if "masking failed" in text or "blocked before sending" in text:
        return "blocked"
    if "analytics store" in text or "filenotfound" in text or "data unavailable" in text:
        return "data_unavailable"
    if "empty message" in text:
        return "invalid_request"
    if "unexpected error" in text:
        return "internal_error"
    return "ai_unavailable"


def _unavailable_result(reason: str) -> dict[str, Any]:
    category = classify_failure_reason(reason)
    info = ERROR_CATEGORIES[category]
    return {
        # Owner requirement 6 — the answer itself now states the category
        # and what it means, so even a client that ignores the structured
        # fields below shows the user something better than one flat
        # sentence.
        "answer": f"{info['label']} — {info['detail']}",
        "status": "unavailable",
        "tool_calls": [],
        "model": None,
        "input_tokens": None,
        "output_tokens": None,
        "duration_ms": None,
        "request_id": None,
        "reason": reason,
        "error_category": category,
        "error_label": info["label"],
        "error_detail": info["detail"],
        "retryable": info["retryable"],
        # Phase 72 — present on every response shape so the frontend type
        # never needs an optional/undefined check for this field.
        "ui_actions": [],
        # PermaBot analyst mode, 2026-12-13 — same reasoning as ui_actions
        # above. A failed turn drew no chart, by construction.
        "charts": [],
        # Phase 83B — same reasoning as ui_actions above.
        "active_context": None,
        # Generative JARVIS Voice — same reasoning as ui_actions above;
        # None here means "nothing to speak beyond answer" (frontend
        # already treats a missing/None speech_text as "speak answer").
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


def _finalize_voice_speech(display_text_raw: str, voice_language: str | None, config) -> tuple[str, str | None]:
    """Shared by ask_business_question() and the Voice Phase 2 streaming
    entrypoint (ask_business_question_stream(), below) — exactly the same
    deterministic finishing pipeline for a COMPLETE Claude answer, so the
    two entrypoints can never silently drift on this correctness-critical
    logic. Returns (display_text, speech_text) — speech_text is None
    whenever nothing should be spoken beyond display_text (English turns,
    a malformed DISPLAY/SPEECH block, or a failed regeneration retry).

    Master task Part 1 item 1 — deterministic language-rule enforcement.
    English needs no script transformation at all, so Claude's SPEECH
    field is skipped entirely and display_text is used directly (zero
    risk of Claude drifting into Devanagari on an "english" turn). For
    Hindi/Hinglish, a speech_text that fails the deterministic script
    check gets exactly one regeneration attempt
    (agent_core/llm/client.py's regenerate_speech_text()); if that still
    fails, fall back to display_text, per the master task's own "if
    speech_text breaks the rule, regenerate once, else speak
    display_text" instruction.

    Master task Part 1 items 1 & 5 — Indian-style number grouping and
    sensitive-data redaction are applied in CODE, never left to Claude's
    own formatting, on whichever text will actually be spoken. Order
    matters and is deliberate: redaction runs FIRST, while a phone/GSTIN/
    PAN number is still in its original contiguous-digit shape (the
    pattern redact_sensitive_numbers_for_speech's own regexes expect);
    grouping runs SECOND, on whatever survived redaction. Found via Voice
    Phase 2's own streaming tests (tests/test_voice_phase2_streaming.py)
    while testing a sentence containing both a long amount and a phone
    number: grouping-then-redact (the original order) inserted commas
    into the phone number first, which then no longer matched the
    bare-10-digit redaction pattern — a real, pre-existing leak of a
    sensitive number past the Part 1 redaction guarantee for any
    sentence combining a 5+ digit number with a 10-digit number. Fixed
    here rather than left in place, same as Part 1 itself fixing the
    run_chat() tool_result bug it found during its own verification."""
    display_text, speech_text = parse_voice_response(display_text_raw)

    # PermaBot analyst mode, 2026-12-13 — the English branch below USED to
    # discard Claude's SPEECH half entirely and speak display_text, which
    # was safe and simpler while both halves said the same thing in 2-3
    # sentences (see the docstring above: "English needs no script
    # transformation at all"). It is no longer safe. The owner's
    # 2026-12-13 instruction splits the two halves: DISPLAY now carries
    # the COMPLETE answer, markdown table and all, while SPEECH is a 2-4
    # sentence spoken summary (system_prompt.py's VOICE_CHANNEL_NOTE). On
    # an English turn, speaking display_text would now read a pipe table
    # and a "How calculated" line aloud.
    #
    # So English now keeps Claude's SPEECH half too — but it is still
    # SCRIPT-CHECKED, which is the safety property the old
    # discard-it-entirely branch was really providing ("zero risk of
    # Claude drifting into Devanagari on an english turn"). That check
    # does have an English rule: speech_text_matches_language_rule()
    # returns False for any Devanagari in an "english" turn. So the two
    # paths below differ only in what happens on failure:
    #
    #   english  — discard and fall back to display_text. Never
    #              regenerate: an English turn has never made a second
    #              Claude call here and must not start making one.
    #   hindi/hinglish — one regeneration attempt, then the same
    #              fall back to display_text. Unchanged.
    #
    # A missing or malformed DISPLAY/SPEECH block still falls back to
    # display_text below, exactly as before.
    if speech_text and not speech_text_matches_language_rule(speech_text, voice_language):
        if voice_language == "english":
            speech_text = None
        else:
            regenerated = regenerate_speech_text(display_text, voice_language, config=config)
            speech_text = regenerated if regenerated and speech_text_matches_language_rule(regenerated, voice_language) else None

    # PermaBot analyst mode, 2026-12-13 — strip markdown BEFORE the
    # existing redact-then-group pipeline. Order matters for the same
    # reason the redact/group order does: stripping first means a figure
    # inside a bolded phrase (**Rs 86,391,585**) reaches the redaction
    # and grouping steps as a bare number, in the contiguous-digit shape
    # their own patterns expect. See strip_unspeakable_markup()'s
    # docstring for what live verification found this turn.
    speakable = strip_unspeakable_markup(speech_text if speech_text is not None else display_text)
    speech_text = apply_indian_number_grouping(
        redact_sensitive_numbers_for_speech(speakable, voice_language)
    )
    return display_text, speech_text


def ask_business_question(
    message: str,
    role: str,
    username: str,
    extra_tool_executors: dict[str, Callable[[dict[str, Any], str], dict[str, Any]]] | None = None,
    telemetry: AiChatTelemetry | None = None,
    channel: str = "text",
    history: list[dict[str, Any]] | None = None,
    conversation_id: str | None = None,
    current_screen: str | None = None,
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
    a precise session boundary. Originally used ONLY for the Phase 66
    persistent memory store (_save_turn_to_memory_if_consented, below).

    Phase 83B — `conversation_id` is now ALSO the key for the NEW,
    separate, in-memory structured conversation context
    (agent_core/llm/conversation_context.py) — reusing this SAME existing
    id rather than inventing a second session concept. Entity resolution
    ("its"/"that customer"/"its latest invoice") is looked up and updated
    here, around the unchanged run_chat() call: a pronoun with no active
    customer anywhere in this conversation short-circuits to an honest,
    deterministic clarification BEFORE any Claude call; otherwise, any
    existing resolved customer/document is injected into the system
    prompt as authoritative context, and whatever a tool resolves this
    turn is applied back to the store AFTER run_chat() returns. When
    conversation_id is omitted, context simply never applies — identical
    to every pre-Phase-83B caller's behavior.

    Phase 90 — `current_screen` (new, optional) is a purely informational
    hint about which page the user's browser is currently showing,
    surfaced to Claude ONLY as an additive system-prompt note
    (system_prompt.py's own validation and wording — see its docstring for
    why this can never be mistaken for an instruction or used to infer a
    verified business entity). It is NEVER written into the Phase 83B
    conversation_context store above, never affects context_snapshot, and
    never changes which tools are available or what this role may do —
    those remain entirely governed by `role` and the existing tool
    allowlist, regardless of this value. When omitted, behavior is
    byte-identical to every pre-Phase-90 caller."""
    telemetry = telemetry or get_ai_chat_telemetry()
    channel = channel if channel == "voice" else "text"

    prepared = _prepare_call(message, username, channel, conversation_id, extra_tool_executors, telemetry)
    if isinstance(prepared, dict):
        return prepared
    config, context_store, executors, context_snapshot = prepared

    masked = _apply_input_masking(message.strip(), _sanitize_history(history), context_snapshot, conversation_id, channel, telemetry)
    if isinstance(masked, dict):
        return masked
    masked_message, masked_history, masked_snapshot, masking_session = masked

    # PermaBot analyst mode, 2026-12-13 — classified from the user's OWN
    # words (deterministic, hermetic, no model call: see
    # agent_core/llm/analysis_mode.py). Deliberately classified on the
    # UNMASKED original message, not masked_message: masking replaces
    # customer/person names with tokens, and a token can neither create
    # nor destroy a why/how/compare signal, so the two would classify
    # identically — but reading the real message keeps the classifier's
    # own tests independent of masking being on or off.
    is_analysis, _analysis_signals = classify_analysis_question(message)
    system_prompt = build_system_prompt(
        role,
        channel=channel,
        context_snapshot=masked_snapshot,
        current_screen=current_screen,
        voice_language=voice_language,
        is_analysis=is_analysis,
    )
    if masking_session is not None:
        system_prompt += MASKING_SYSTEM_PROMPT_NOTE

    # The larger tool-call budget and the wall-clock deadline apply to an
    # analysis turn ONLY — a lookup turn keeps exactly the config it had
    # before this existed, with no deadline at all.
    effective_config = config.for_analysis() if is_analysis else config
    deadline_seconds = config.analysis_deadline_seconds if is_analysis else None

    try:
        chat_result: ChatResult = run_chat(
            message=masked_message,
            system_prompt=system_prompt,
            role=role,
            tool_schemas=tool_schemas_for_channel(channel),
            tool_executors=executors,
            is_tool_allowed=is_tool_allowed,
            config=effective_config,
            history=masked_history,
            username=username,
            masking_session=masking_session,
            channel=channel,
            deadline_seconds=deadline_seconds,
        )
    except ClaudeUnavailableError as exc:
        result = _unavailable_result(str(exc))
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        return result
    except Exception as exc:  # noqa: BLE001 — final safety net; must never crash the caller
        result = _unavailable_result(f"unexpected error: {type(exc).__name__}")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        return result

    # Generative JARVIS Voice — plan decision 2. See _finalize_voice_speech()
    # below (shared with the Voice Phase 2 streaming entrypoint) for what
    # this does and why. Parsed BEFORE telemetry/memory/to_dict() below so
    # every downstream consumer (the persistent memory store, the Phase
    # 83B context store, the frontend) only ever sees the clean
    # display_text — the raw "DISPLAY:"/"SPEECH:" markers never leak past
    # this point.
    speech_text: str | None = None
    if channel == "voice" and chat_result.status == "ok":
        chat_result.answer, speech_text = _finalize_voice_speech(chat_result.answer, voice_language, config)

    return _finalize_chat_result(chat_result, channel, username, conversation_id, context_store, speech_text, message, telemetry)


def _prepare_call(
    message: str,
    username: str,
    channel: str,
    conversation_id: str | None,
    extra_tool_executors: dict[str, Callable[..., dict[str, Any]]] | None,
    telemetry: AiChatTelemetry,
):
    """Shared by ask_business_question() and the Voice Phase 2 streaming
    entrypoint — every check that must happen BEFORE a real Claude call
    (empty message, missing API key, the Phase 83B Section 16 customer-
    pronoun short-circuit) plus the executors dict / context snapshot
    both entrypoints need to build their own run_chat() call. Returns
    EITHER a complete, ready-to-return result dict (an early exit — the
    caller must return it as-is and never call run_chat()) OR a
    `(config, context_store, executors, context_snapshot)` tuple to
    proceed with."""
    if not message or not message.strip():
        result = {**_unavailable_result("empty message"), "status": "invalid_request", "answer": "Please enter a question."}
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        return result

    config = get_llm_config()
    if not config.api_key:
        result = _unavailable_result("ANTHROPIC_API_KEY not configured")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        return result

    context_store = get_conversation_context_store()
    existing_context = context_store.get(username, conversation_id)

    # Phase 83B Section 16 — the ONE deterministic, zero-Claude-call
    # failure path: a customer-referring pronoun with no active customer
    # anywhere in this conversation. Reliable by construction (a fixed
    # string), never a model guess at what to ask.
    reference = classify_reference(message)
    if reference["has_customer_pronoun"] and not (existing_context and existing_context.active_customer):
        result = {
            "answer": NEEDS_CUSTOMER_CONTEXT_MESSAGE,
            "status": "ok",
            "tool_calls": [],
            "model": None,
            "input_tokens": None,
            "output_tokens": None,
            "duration_ms": None,
            "request_id": None,
            "ui_actions": [],
            "charts": [],
            "active_context": existing_context.snapshot() if existing_context else None,
            "speech_text": None,
        }
        telemetry.record(status="ok", duration_ms=None, channel=channel)
        return result

    executors = dict(AGENT_CORE_TOOL_EXECUTORS)
    if extra_tool_executors:
        executors.update(extra_tool_executors)

    context_snapshot = existing_context.snapshot() if existing_context else None
    return config, context_store, executors, context_snapshot


def _mask_context_snapshot(
    context_snapshot: dict[str, Any] | None,
    session: MaskingSession,
    store: Any,
    known_person_names: set[str],
) -> dict[str, Any] | None:
    """Masks the real-name/real-id fields _build_system_prompt_context_
    note (system_prompt.py) would otherwise embed in plain text:
    active_customer/active_document's customer_name (masked via the
    ALREADY-resolved canonical_customer_id when present — a precise,
    single-token replacement, never fuzzy matching, since there is
    nothing to detect; fuzzy mask_text() otherwise) and
    active_document.document_reference (fuzzy mask_text()).

    Owner request, 2026-11-25 (token-security fix 1b) —
    canonical_customer_id is ALSO masked now (previously sent to Claude
    in the clear): it is itself derived from the real customer name
    (agent_core/customer_identity/service.py's _new_canonical_id(), an
    unsalted sha256(name)), so leaving it in the clear let a guessed
    name be confirmed against it. Masked to the SAME token
    customer_name gets for that same real customer — client.py's
    run_chat() unmasks a canonical_customer_id-keyed tool argument back
    to the real id locally (MaskingSession.unmask_value()'s key_hint
    branch), so Claude copying this token through into a later tool
    call still resolves correctly."""
    if not context_snapshot:
        return context_snapshot
    masked = dict(context_snapshot)

    active_customer = masked.get("active_customer")
    if isinstance(active_customer, dict) and active_customer.get("customer_name") and active_customer.get("canonical_customer_id"):
        masked_customer = dict(active_customer)
        token = session.token_for_known_customer(active_customer["canonical_customer_id"], active_customer["customer_name"])
        masked_customer["customer_name"] = token
        masked_customer["canonical_customer_id"] = token
        masked["active_customer"] = masked_customer

    active_document = masked.get("active_document")
    if isinstance(active_document, dict):
        masked_document = dict(active_document)
        if masked_document.get("customer_name") and masked_document.get("canonical_customer_id"):
            token = session.token_for_known_customer(masked_document["canonical_customer_id"], masked_document["customer_name"])
            masked_document["customer_name"] = token
            masked_document["canonical_customer_id"] = token
        else:
            if masked_document.get("customer_name"):
                masked_document["customer_name"] = session.mask_text(masked_document["customer_name"], store=store, known_person_names=known_person_names)
            if masked_document.get("canonical_customer_id"):
                masked_document["canonical_customer_id"] = session.mask_canonical_customer_id(masked_document["canonical_customer_id"])
        if masked_document.get("document_reference"):
            masked_document["document_reference"] = session.mask_text(masked_document["document_reference"], store=store, known_person_names=known_person_names)
        masked["active_document"] = masked_document

    return masked


def _apply_input_masking(
    message: str,
    history: list[dict[str, str]],
    context_snapshot: dict[str, Any] | None,
    conversation_id: str | None,
    channel: str,
    telemetry: AiChatTelemetry,
) -> tuple[str, list[dict[str, str]], dict[str, Any] | None, MaskingSession | None] | dict[str, Any]:
    """Owner request, 2026-11-25 — PII masking for the chat/voice
    assistant (Path A). Masks the user's message, the already-sanitized
    history, and the system-prompt context note's two real-name fields,
    all through ONE MaskingSession so the SAME real customer/supplier/
    person gets the SAME token in every turn of this conversation
    (get_or_create keyed by conversation_id; an EPHEMERAL, never-reused
    session when no conversation_id was given — masking still applies,
    it just is not carried across turns, matching every other
    conversation_id-optional feature's own behavior in this module).

    Returns (masked_message, masked_history, masked_context_snapshot,
    session) to proceed with. Returns a COMPLETE early-exit result dict
    instead if masking itself fails for ANY of these three inputs — the
    WHOLE turn is blocked (never a partial/best-effort send), per the
    owner's own fail-safe rule for this tier; contrast with
    mask_tool_result_or_withhold() (agent_core/llm/masking.py), which
    withholds only ONE tool result and lets the turn continue. When
    masking is disabled (MASKING_ENABLED=false), returns the inputs
    completely unchanged and session=None — byte-identical to this
    module's pre-masking behavior."""
    if not is_masking_enabled():
        return message, history, context_snapshot, None

    try:
        session = get_masking_session_store().get_or_create(conversation_id) if conversation_id else MaskingSession()

        from agent_core.customer_identity.store import get_customer_identity_store

        store = get_customer_identity_store()
        known_person_names = load_known_person_names()

        masked_message = session.mask_text(message, store=store, known_person_names=known_person_names)
        masked_history = [
            {**turn, "content": session.mask_text(turn["content"], store=store, known_person_names=known_person_names)}
            for turn in history
        ]
        masked_snapshot = _mask_context_snapshot(context_snapshot, session, store, known_person_names)

        known_names = collect_known_sensitive_names(store, known_person_names)
        for text in [masked_message, *(turn["content"] for turn in masked_history)]:
            assert_fully_masked(text, {})
            assert_no_known_sensitive_name(text, known_names)

        return masked_message, masked_history, masked_snapshot, session
    except Exception as exc:  # noqa: BLE001 — a masking failure on the TURN's own inputs blocks the whole turn
        result = _unavailable_result(f"blocked before sending — masking failed: {type(exc).__name__}")
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        return result


def _finalize_chat_result(
    chat_result: ChatResult,
    channel: str,
    username: str,
    conversation_id: str | None,
    context_store,
    speech_text: str | None,
    message: str,
    telemetry: AiChatTelemetry,
) -> dict[str, Any]:
    """Shared tail of ask_business_question() and the Voice Phase 2
    streaming entrypoint — telemetry, memory save, Phase 83B context-
    store bookkeeping, and the final response-dict assembly, identical
    for both entrypoints once each has its own (streamed or
    non-streamed) completed ChatResult + speech_text in hand."""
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

    # Phase 83B — apply whatever this turn's tool call(s) actually
    # resolved to the structured context store, AFTER the real answer is
    # already finalized (same ordering reason as memory-saving above: a
    # context-store problem must never affect the answer itself). Each
    # context_update only ever comes from a tool call that succeeded and
    # resolved something cleanly (Section 6) — a failed/ambiguous
    # resolution never produces one, so valid existing context is never
    # overwritten by one.
    try:
        if conversation_id:
            for update in chat_result.context_updates:
                context_store.apply_update(username, conversation_id, update)
            if chat_result.ui_actions:
                last_action = chat_result.ui_actions[-1]
                view = ACTION_TYPE_TO_VIEW.get(last_action.get("type"))
                if view:
                    context_store.apply_update(username, conversation_id, {"active_view": view, "last_action": {"type": last_action.get("type"), "parameters": last_action.get("parameters")}})
            if chat_result.tool_calls:
                last_tool_call = chat_result.tool_calls[-1]
                context_store.apply_update(username, conversation_id, {"last_tool_result": {"tool_name": last_tool_call.tool_name, "status": last_tool_call.status}})
    except Exception:  # noqa: BLE001 — context bookkeeping must never affect the real answer
        pass

    result = chat_result.to_dict()
    # Owner requirement 6, 2026-12-06 — present (as None) on every
    # response shape, so the frontend never needs an undefined check for
    # these fields; same reasoning as ui_actions/active_context above.
    # PermaBot analyst mode, 2026-12-13 — present (as an empty list) on
    # every response shape, same "the frontend never needs an undefined
    # check" convention ui_actions/active_context already follow. Already
    # populated for a real answered turn by ChatResult.to_dict().
    result.setdefault("charts", [])
    result.setdefault("error_category", None)
    result.setdefault("error_label", None)
    result.setdefault("error_detail", None)
    result.setdefault("retryable", None)
    # Phase 83B Section 19 — a minimal, already-safe snapshot (IDs/
    # references only, see ConversationContext.snapshot()) for an
    # optional frontend "Context: X" indicator. None when there is
    # nothing active, or no conversation_id was supplied at all.
    final_context = context_store.get(username, conversation_id) if conversation_id else None
    result["active_context"] = final_context.snapshot() if final_context else None
    # Generative JARVIS Voice — see the parse_voice_response() call above;
    # already None for every text-channel/non-"ok" path.
    result["speech_text"] = speech_text
    return result


# ===========================================================================
# Voice Phase 2 — streaming
# ===========================================================================
# Sentence boundary characters the live SPEECH stream is split on — Latin
# ., !, ? plus the Hindi danda (।), matching §5 of
# reference/GENERATIVE_VOICE_PLAN.md exactly (the frontend's own future
# sentence-splitting, for the non-streamed/whole-utterance languages
# below, should use the same set).
_SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?।]")


class _StreamSplitter:
    """Voice Phase 2 — incrementally splits the raw DISPLAY:/SPEECH:
    formatted stream (system_prompt.py's VOICE_CHANNEL_NOTE format) into
    live display-text deltas (every language) and, for English only,
    ready-to-speak sentence events, applying the SAME deterministic
    number-grouping/redaction pipeline _finalize_voice_speech() applies,
    per sentence as each one completes — never waiting for the whole
    answer.

    Hindi/Hinglish speech is deliberately NOT split here: the one-shot
    script-rule regeneration (speech_text_matches_language_rule() /
    regenerate_speech_text()) needs the COMPLETE speech_text before it
    can tell whether Claude's Devanagari output needs a retry, and that
    retry — if needed — replaces the text entirely, so nothing from the
    original can safely be spoken ahead of it. Those two languages keep
    today's whole-utterance behavior: only the final "done" event (see
    ask_business_question_stream()) carries their speech_text. English
    needs no such gate — speech_text_matches_language_rule() has no
    English rule to apply, so there is never a regeneration that could
    invalidate an already-spoken sentence — making it the one case where
    speaking the stream live is also safe.

    PermaBot analyst mode, 2026-12-13 — WHAT this splits is unchanged (it
    has always read forward from the SPEECH: marker, never from
    DISPLAY:), but WHEN the first sentence arrives has changed, and
    honestly so. DISPLAY now carries the complete answer rather than 2-3
    sentences, so the SPEECH: marker — and therefore the first spoken
    sentence — arrives only after the whole display answer has been
    generated. On a long analysis turn that is several seconds of no
    audio after the immediate client-side acknowledgement. It is a
    deliberate trade for the owner's own requirement ("speak a short
    spoken summary while the full answer + chart shows on screen"): the
    user is not waiting on a blank screen, because the display_delta
    events above stream the real answer in live the whole time. Emitting
    SPEECH before DISPLAY would restore the old audio latency, but the
    block order is load-bearing for parse_voice_response() and its tests,
    so it is left alone rather than changed under this task. A malformed
    answer that never produces a DISPLAY:/SPEECH: block at all (same
    tolerant case parse_voice_response() already handles) simply never
    emits any live event — no crash, just no streaming benefit for that
    one turn; the final "done" event still carries the correct,
    fallback-parsed result."""

    def __init__(self, voice_language: str | None, event_queue: "queue.Queue[dict[str, Any]]"):
        self._voice_language = voice_language
        self._queue = event_queue
        self._buffer = ""
        self._display_start: int | None = None
        self._display_emitted_to: int | None = None
        self._speech_start: int | None = None
        self._speech_emitted_to: int | None = None

    def on_delta(self, chunk: str) -> None:
        if not chunk:
            return
        self._buffer += chunk

        if self._display_start is None:
            idx = self._buffer.find("DISPLAY:")
            if idx == -1:
                return
            self._display_start = idx + len("DISPLAY:")
            self._display_emitted_to = self._display_start

        if self._speech_start is None:
            marker = "\nSPEECH:"
            idx = self._buffer.find(marker, self._display_start)
            if idx == -1:
                # The marker hasn't arrived yet — but the buffer's OWN
                # trailing characters might be the start of it, split
                # across this chunk and a future one (e.g. this chunk
                # ends "...rupees.\nSPE", the next begins "ECH: ..."). Flush
                # everything except the last len(marker)-1 characters,
                # which are held back until a future delta either
                # completes the marker there or proves they were real
                # display text after all (next call's wider search then
                # correctly includes them). Without this holdback, a
                # chunk-boundary-split marker could leak its own
                # fragment ("\nSPE") into the live display text.
                safe_end = max(self._display_emitted_to, len(self._buffer) - (len(marker) - 1))
                new_text = self._buffer[self._display_emitted_to : safe_end]
                if new_text:
                    self._display_emitted_to = safe_end
                    self._queue.put({"type": "display_delta", "text": new_text})
                return
            new_text = self._buffer[self._display_emitted_to:idx]
            if new_text:
                self._queue.put({"type": "display_delta", "text": new_text})
            self._speech_start = idx + len("\nSPEECH:")
            self._speech_emitted_to = self._speech_start

        if self._voice_language == "english":
            self._flush_speech_sentences()

    def _flush_speech_sentences(self) -> None:
        while True:
            pending = self._buffer[self._speech_emitted_to:]
            match = _SENTENCE_BOUNDARY_PATTERN.search(pending)
            if not match:
                break
            end = match.end()
            sentence = pending[:end].strip()
            self._speech_emitted_to += end
            if sentence:
                # Redact BEFORE grouping — see _finalize_voice_speech()'s
                # own comment for why the order matters (grouping first
                # can insert commas into a phone/account number, which
                # then no longer matches the redaction patterns' bare-
                # digit shape).
                # PermaBot analyst mode, 2026-12-13 — the same markdown
                # strip _finalize_voice_speech() applies, so a sentence
                # spoken LIVE can never differ from the same sentence
                # spoken from the final speech_text. A sentence that is
                # nothing but table markup strips to empty and is
                # skipped rather than queued as silence.
                speakable = strip_unspeakable_markup(sentence)
                cleaned = apply_indian_number_grouping(redact_sensitive_numbers_for_speech(speakable, self._voice_language))
                if cleaned.strip():
                    self._queue.put({"type": "speech_sentence", "text": cleaned})


def ask_business_question_stream(
    message: str,
    role: str,
    username: str,
    extra_tool_executors: dict[str, Callable[..., dict[str, Any]]] | None = None,
    telemetry: AiChatTelemetry | None = None,
    history: list[dict[str, Any]] | None = None,
    conversation_id: str | None = None,
    current_screen: str | None = None,
    voice_language: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Voice Phase 2 — streaming variant of ask_business_question().
    VOICE ONLY (channel is hardcoded "voice" — there is no text-channel
    caller for this; §5 of the plan keeps the existing, already-tested
    `/ai/chat` endpoint completely untouched for text). Reuses
    _prepare_call()/_finalize_voice_speech()/_finalize_chat_result() so
    this can never silently diverge from ask_business_question() on any
    of the pre- or post-call logic — the only real difference is HOW the
    answer is produced and delivered (streamed vs. one shot).

    Yields a sequence of small JSON-able event dicts, always ending with
    exactly one "done" event (even on an early short-circuit, an error,
    or a malformed Claude response — this function never raises):
      {"type": "display_delta", "text": "..."}   — live DISPLAY text,
          every language, as Claude generates it.
      {"type": "speech_sentence", "text": "..."} — one redacted/grouped
          sentence ready to speak NOW. English voice turns only — see
          _StreamSplitter's own docstring for why Hindi/Hinglish cannot
          stream this safely.
      {"type": "done", **result}                 — exactly the SAME
          dict shape ask_business_question() returns (including the
          final, fully-validated speech_text for every language) —
          always the last event, exactly once.

    Bridges run_chat()'s synchronous on_text_delta callback to this
    generator via a background thread + a thread-safe queue (the
    standard pattern for turning a callback-driven call into a live
    generator): the Anthropic stream is consumed in the thread, each
    live event is put on the queue the instant that _StreamSplitter
    produces it, and this generator's main loop yields them as they
    arrive — real incremental delivery, not a buffer-then-replay."""
    telemetry = telemetry or get_ai_chat_telemetry()
    channel = "voice"

    prepared = _prepare_call(message, username, channel, conversation_id, extra_tool_executors, telemetry)
    if isinstance(prepared, dict):
        yield {"type": "done", **prepared}
        return
    config, context_store, executors, context_snapshot = prepared

    masked = _apply_input_masking(message.strip(), _sanitize_history(history), context_snapshot, conversation_id, channel, telemetry)
    if isinstance(masked, dict):
        yield {"type": "done", **masked}
        return
    masked_message, masked_history, masked_snapshot, masking_session = masked

    # PermaBot analyst mode, 2026-12-13 — the SAME classification, the
    # SAME widened budget, and the SAME prompt section as the non-
    # streaming entrypoint above. Owner instruction, 2026-12-13: "Voice
    # must use the SAME pipeline and answer as text" — a spoken
    # "why did sales drop" must get the analyst treatment, not a shorter
    # version of it, so this must never be left out of the voice path.
    is_analysis, _analysis_signals = classify_analysis_question(message)
    system_prompt = build_system_prompt(
        role,
        channel=channel,
        context_snapshot=masked_snapshot,
        current_screen=current_screen,
        voice_language=voice_language,
        is_analysis=is_analysis,
    )
    if masking_session is not None:
        system_prompt += MASKING_SYSTEM_PROMPT_NOTE

    effective_config = config.for_analysis() if is_analysis else config
    deadline_seconds = config.analysis_deadline_seconds if is_analysis else None

    event_queue: "queue.Queue[tuple[str, Any] | dict[str, Any]]" = queue.Queue()
    splitter = _StreamSplitter(voice_language=voice_language, event_queue=event_queue)

    def _run() -> None:
        try:
            chat_result = run_chat(
                message=masked_message,
                system_prompt=system_prompt,
                role=role,
                tool_schemas=tool_schemas_for_channel(channel),
                tool_executors=executors,
                is_tool_allowed=is_tool_allowed,
                config=effective_config,
                history=masked_history,
                username=username,
                on_text_delta=splitter.on_delta,
                masking_session=masking_session,
                channel=channel,
                deadline_seconds=deadline_seconds,
            )
            event_queue.put(("__result__", chat_result))
        except ClaudeUnavailableError as exc:
            event_queue.put(("__error__", str(exc)))
        except Exception as exc:  # noqa: BLE001 — final safety net; must never crash the stream
            event_queue.put(("__error__", f"unexpected error: {type(exc).__name__}"))

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    outcome: tuple[str, Any] | None = None
    while True:
        item = event_queue.get()
        if isinstance(item, tuple):
            outcome = item
            break
        yield item
    thread.join()

    kind, payload = outcome
    if kind == "__error__":
        result = _unavailable_result(payload)
        telemetry.record(status=result["status"], duration_ms=None, channel=channel, error_category=result.get("error_category"))
        yield {"type": "done", **result}
        return

    chat_result: ChatResult = payload
    speech_text: str | None = None
    if chat_result.status == "ok":
        chat_result.answer, speech_text = _finalize_voice_speech(chat_result.answer, voice_language, config)

    result = _finalize_chat_result(chat_result, channel, username, conversation_id, context_store, speech_text, message, telemetry)
    yield {"type": "done", **result}
