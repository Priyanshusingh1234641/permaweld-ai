"""Sarvam text-to-speech endpoint — Voice Phase 3 (master task Part 6).

Thin router, same philosophy as ai_chat.py's own docstring: the real
Sarvam HTTP/auth/response-shape logic lives in
agent_core/integrations/sarvam_tts_client.py, and this endpoint can
NEVER 500 just because an external TTS vendor is unavailable or
misbehaves — every failure mode (no key, rate limited, HTTP error,
malformed response, daily cap hit) degrades to a 200 response with
`{"unavailable": true, "reason": ...}` so the frontend can fall back to
browser TTS without needing exception-handling for this endpoint at all
(reference/GENERATIVE_VOICE_PLAN.md §4b's own design: "FastAPI doesn't
need to know about browser voices" — the frontend decides the fallback).

Any authenticated role may call this (matching ai_chat.py's own gate) —
TTS is not business-data-sensitive the way a tool call is; role/username
are still taken from the verified-JWT-derived request body, never
trusted from the text being spoken.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter()


class VoiceTtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    role: str
    username: str
    # "en-IN" | "hi-IN" — already resolved by the frontend before this
    # request is sent, same "no auto-detect reaches the backend" pattern
    # agent_core/llm/system_prompt.py's voice_language already follows.
    language_code: str = Field(default="en-IN", max_length=10)
    # A real Sarvam speaker id (plan §4b's own candidate table), optional
    # — Sarvam's own default speaker is used when omitted.
    speaker: str | None = Field(default=None, max_length=50)
    # Plan §4b: 0.5-2.0 for bulbul:v4-flash. Bounded loosely here purely
    # to reject a malformed request outright; Sarvam's own API is the
    # real authority on the valid range.
    pace: float | None = Field(default=None, ge=0.1, le=5.0)


def _note_tts_outcome(reason: str | None) -> None:
    """Tell the credit monitor what just happened.

    A LOCAL state write only — never an email, never a network call.
    Keeping SMTP out of a speech request is the whole point: a voice turn
    must not wait on a mail server, and an out-of-credits condition lasts
    until a human tops up, so sending from here would try on every single
    call. health_monitor.py does the delivering on its 5-minute poll.

    Wrapped: a monitoring write must never be the thing that breaks a TTS
    response that otherwise worked.
    """
    try:
        from agent_core.integrations.sarvam_credit_monitor import get_sarvam_credit_monitor

        monitor = get_sarvam_credit_monitor()
        if reason is None:
            monitor.note_recovery()
        else:
            monitor.note_failure(reason)
    except Exception:  # noqa: BLE001
        pass


def _unavailable(reason: str) -> dict[str, Any]:
    return {"unavailable": True, "reason": reason, "audio_base64": None, "content_type": None}


# MASTER TASK v2, item 11 — "make Sarvam the default engine when
# SARVAM_API_KEY is set." The frontend needs to know THAT a key is
# configured before it can default to it, but must never learn the key
# itself — this returns only a boolean, never the key or any part of it.
@router.get("/status")
@router.get("/status/")
def status() -> dict[str, Any]:
    from agent_core.integrations.sarvam_tts_client import get_sarvam_config

    return {"available": bool(get_sarvam_config().api_key)}


# The dashboard banner reads this. Owner request, 2026-12-14 — voice
# must not stop silently, so the state is readable without waiting for
# the next 5-minute email poll.
#
# No role gate, matching /status above: this returns a credit STATE and
# a rupee estimate of our own spend, never a key, never a customer or
# supplier name, and never any spoken text. It is the same class of
# operational fact the existing /status boolean already exposes to every
# authenticated caller.
@router.get("/credits")
@router.get("/credits/")
def credits() -> dict[str, Any]:
    """Never 500s — the banner must degrade to "unknown", not break the
    dashboard, if the credit store is unreadable."""
    try:
        from agent_core.integrations.sarvam_credit_monitor import get_sarvam_credit_monitor

        snapshot = get_sarvam_credit_monitor().snapshot()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "unknown",
            "headline": "Sarvam credit state could not be read",
            "note": f"The credit monitor is unavailable ({type(exc).__name__}). Voice itself may still be working.",
            "estimate": {"tracked": False},
        }
    # `should_alert` is an emailer concern, not the banner's — drop it so
    # a UI read can never be mistaken for having delivered an alert.
    snapshot.pop("should_alert", None)
    return snapshot


@router.post("")
@router.post("/")
def synthesize(body: VoiceTtsRequest) -> dict[str, Any]:
    from agent_core.integrations.sarvam_telemetry import get_sarvam_telemetry
    from agent_core.integrations.sarvam_tts_client import SarvamUnavailableError, get_sarvam_config, synthesize_speech
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    limit_check = get_rate_limiter_registry().check("voice_tts", body.username)
    if not limit_check.allowed:
        return _unavailable("rate_limited")

    sarvam_config = get_sarvam_config()
    if not sarvam_config.api_key:
        # Plan §4b — "missing key → silent fallback (no key configured
        # yet, no need to alarm)." Same reason code either way; the
        # frontend's own notice logic (plan §4b) only surfaces a visible
        # message for the OTHER failure reasons, not this one.
        return _unavailable("no_key")

    import os

    daily_limit = int(os.getenv("TTS_DAILY_CHAR_LIMIT", "50000") or "50000")
    telemetry = get_sarvam_telemetry()
    if telemetry.would_exceed(len(body.text), daily_limit):
        return _unavailable("daily_cap")

    try:
        audio_base64 = synthesize_speech(
            body.text,
            language_code=body.language_code,
            speaker=body.speaker,
            pace=body.pace,
            config=sarvam_config,
        )
    except SarvamUnavailableError as exc:
        _note_tts_outcome(exc.reason)
        return _unavailable(exc.reason)
    except Exception:  # noqa: BLE001 — final safety net; must never crash the caller
        return _unavailable("error")

    _note_tts_outcome(None)
    telemetry.record(len(body.text))
    return {"unavailable": False, "reason": None, "audio_base64": audio_base64, "content_type": "audio/wav"}


# MASTER TASK v2, item 9 — the TRUE Sarvam streaming endpoint, additive
# alongside POST /voice/tts above (which stays completely untouched —
# the existing REST+base64 path remains the automatic fallback if
# MediaSource Extensions aren't supported, or measure worse, in a given
# browser; see next-app/hooks/use-speech-synthesis.ts). Same request
# shape, same rate-limit/no-key/daily-cap pre-flight checks, same
# `{"unavailable": true, "reason": ...}` degrade shape on any pre-flight
# failure (still a 200 JSON response then, never a broken audio stream) —
# only the success path differs: real mp3 bytes relayed to the caller as
# Sarvam sends them, instead of one base64-encoded WAV string.
@router.post("/stream")
def synthesize_stream(body: VoiceTtsRequest):
    from agent_core.integrations.sarvam_telemetry import get_sarvam_telemetry
    from agent_core.integrations.sarvam_tts_client import SarvamUnavailableError, get_sarvam_config, synthesize_speech_stream
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    limit_check = get_rate_limiter_registry().check("voice_tts", body.username)
    if not limit_check.allowed:
        return JSONResponse(_unavailable("rate_limited"))

    sarvam_config = get_sarvam_config()
    if not sarvam_config.api_key:
        return JSONResponse(_unavailable("no_key"))

    import os

    daily_limit = int(os.getenv("TTS_DAILY_CHAR_LIMIT", "50000") or "50000")
    telemetry = get_sarvam_telemetry()
    if telemetry.would_exceed(len(body.text), daily_limit):
        return JSONResponse(_unavailable("daily_cap"))

    try:
        chunks = synthesize_speech_stream(
            body.text,
            language_code=body.language_code,
            speaker=body.speaker,
            pace=body.pace,
            config=sarvam_config,
        )
    except SarvamUnavailableError as exc:
        _note_tts_outcome(exc.reason)
        return JSONResponse(_unavailable(exc.reason))
    except Exception:  # noqa: BLE001 — final safety net; must never crash the caller
        return JSONResponse(_unavailable("error"))

    # The connection is already open and Sarvam already returned a real
    # 200 at this point (synthesize_speech_stream() validates that
    # synchronously before returning) — every char counted here was
    # genuinely sent to Sarvam, same telemetry contract the non-streaming
    # route already follows.
    _note_tts_outcome(None)
    telemetry.record(len(body.text))
    return StreamingResponse(chunks, media_type="audio/mpeg")
