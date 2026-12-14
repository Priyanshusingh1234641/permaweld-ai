"""Sarvam AI text-to-speech client — Voice Phase 3 (master task Part 6).

Isolated the same way agent_core/llm/client.py isolates the Anthropic SDK:
all Sarvam-specific HTTP/auth/response-shape knowledge lives in this one
module. The FastAPI router (fastapi_service/routers/voice_tts.py) only
ever calls synthesize_speech() and handles SarvamUnavailableError — it
never builds a Sarvam request itself.

Facts below are as verified live against Sarvam's current official docs
in reference/GENERATIVE_VOICE_PLAN.md §4b (2026-11-01) — cited inline
rather than re-verified here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_MODEL = "bulbul:v4-flash"
# Plan §4b: non-streaming endpoint's own char cap for this model.
MAX_CHARS_PER_REQUEST = 2500
# MASTER TASK v2, item 9 — the TRUE Sarvam /stream endpoint's own char cap
# (plan §4b: "1-3500 chars"), wider than the non-streaming endpoint's 2500
# but irrelevant in practice here: the caller (voice_tts.py) already
# sentence-splits before calling either function, and a single sentence
# is always far under either limit.
MAX_CHARS_PER_STREAM_REQUEST = 3500
# Plan §4b: `opus` is broken for the non-streaming endpoint (returns a
# validation error) — `wav` is always safe and needs no extra client-side
# decoding beyond what every browser's <audio>/Audio() already supports.
OUTPUT_AUDIO_CODEC = "wav"
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
# MASTER TASK v2, item 9 — plan §4b: the streaming endpoint returns a raw
# binary audio stream (not JSON), and unlike the non-streaming endpoint,
# `opus`/`mp3`/etc all actually work here. mp3 chosen per the task's own
# explicit instruction (smaller payload than wav, and MediaSource
# Extensions support 'audio/mpeg' in Chrome/Edge without extra
# demuxing work on the frontend).
SARVAM_TTS_STREAM_URL = "https://api.sarvam.ai/text-to-speech/stream"
STREAM_OUTPUT_AUDIO_CODEC = "mp3"


@dataclass
class SarvamConfig:
    api_key: str | None
    model: str = DEFAULT_MODEL
    timeout_seconds: float = 15.0


def get_sarvam_config() -> SarvamConfig:
    return SarvamConfig(api_key=os.getenv("SARVAM_API_KEY") or None)


# Out-of-credits is NOT a rate limit, and telling them apart is the whole
# point of this block. Verified against docs.sarvam.ai/api/getting-started/
# errors-troubleshooting (2026-12-14): "402 is a wallet problem, 429 is a
# 'not now' problem" — a 402 must never be retried, because retrying will
# not help; a 429 usually clears on its own.
#
# The catch is that ONE 429 code is also a wallet problem:
# `seat_budget_exhausted_error` ("a seat used its spend budget for the
# period") needs a top-up exactly like a 402 does. So the HTTP status
# alone cannot classify this — the error CODE in the body decides, and
# the status is only the fallback when no code is readable.
#
# Before this, every 429 read as "rate_limited" and a 402 read as a
# generic "error". Voice would go quiet and keep reporting a condition
# that sounds temporary, forever.
SARVAM_ERROR_URL = "https://docs.sarvam.ai/api/getting-started/errors-troubleshooting"

#: Error codes that mean "the money ran out" — a human must top up.
WALLET_ERROR_CODES = frozenset({
    "insufficient_quota_error",   # 402: organisation credit balance is empty
    "seat_budget_exhausted_error",  # 429: this seat's spend budget for the period
})

REASON_OUT_OF_CREDITS = "out_of_credits"
REASON_RATE_LIMITED = "rate_limited"


def _error_code(response: "object") -> str | None:
    """The `error.code` string from a Sarvam error body, or None.

    Never raises and never lets a streaming response's unread body stop
    us: an error we cannot parse simply falls back to classifying by HTTP
    status, which is strictly better than crashing inside a failure path.
    """
    try:
        read = getattr(response, "read", None)
        if callable(read):
            # A streamed response has no body loaded yet; httpx raises
            # ResponseNotRead on .json() until this is called.
            try:
                read()
            except Exception:  # noqa: BLE001
                pass
        body = response.json()  # type: ignore[attr-defined]
        error = body.get("error")
        if isinstance(error, dict):
            code = error.get("code")
            return str(code) if code else None
        # Some gateways flatten it to a top-level "code".
        code = body.get("code")
        return str(code) if code else None
    except Exception:  # noqa: BLE001
        return None


def classify_http_failure(status_code: int, response: "object") -> tuple[str, str]:
    """(reason, message) for a non-200 Sarvam response.

    Shared by the streaming and non-streaming paths so the two can never
    classify the same failure differently — the bug this function
    replaces was exactly that kind of drift.
    """
    code = _error_code(response)
    if code in WALLET_ERROR_CODES or status_code == 402:
        detail = f" ({code})" if code else ""
        return (
            REASON_OUT_OF_CREDITS,
            f"Sarvam credits are exhausted{detail} — HTTP {status_code}. "
            f"Top up at Settings -> Billing; retrying will not help. See {SARVAM_ERROR_URL}",
        )
    if status_code == 429:
        detail = f" ({code})" if code else ""
        return REASON_RATE_LIMITED, f"Sarvam rate limit exceeded{detail}"
    return "error", f"Sarvam returned HTTP {status_code}" + (f" ({code})" if code else "")


class SarvamUnavailableError(Exception):
    """Raised for every failure mode synthesize_speech() can hit — missing
    key, HTTP error, timeout, malformed response. `reason` is one of
    "no_key" | "rate_limited" | "out_of_credits" | "error", matching the
    typed `{unavailable: true, reason: ...}` shape voice_tts.py returns to
    the frontend (plan §4b) — the router never has to re-classify a raw
    exception, it just reads this attribute."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def synthesize_speech(
    text: str,
    language_code: str,
    speaker: str | None = None,
    pace: float | None = None,
    config: SarvamConfig | None = None,
    http_client: "object | None" = None,
) -> str:
    """Returns the synthesized audio as a base64-encoded WAV string —
    deliberately NOT decoded to raw bytes here: Sarvam's own non-streaming
    response already carries it base64-encoded (plan §4b's verified
    response shape), and the frontend plays it via a `data:audio/wav;
    base64,...` URI, so passing the string straight through avoids a
    pointless decode-then-reencode round trip in either this module or
    the router.

    `http_client` — an injectable httpx.Client-like object (real SDK or a
    test double exposing the same `.post(url, json=..., headers=...,
    timeout=...)` -> response interface), mirroring agent_core/llm/
    client.py's own `anthropic_client=` injection point for exactly the
    same reason: tests never make a real network call.

    Raises SarvamUnavailableError for every failure mode — never returns
    None or an empty string on failure, so a caller cannot mistake a
    failure for silence."""
    config = config or get_sarvam_config()
    if not config.api_key:
        raise SarvamUnavailableError("no_key", "SARVAM_API_KEY is not configured")

    text = (text or "").strip()
    if not text:
        raise SarvamUnavailableError("error", "No text to synthesize")
    # Plan §4b — non-streaming char cap. Truncating silently would change
    # what gets spoken without telling anyone; refusing is the honest
    # choice, consistent with every other "a limit was hit" path in this
    # codebase returning a typed, informative failure rather than
    # guessing on the caller's behalf. The caller (voice_tts.py) already
    # sentence-splits before calling this (Voice Phase 2's _StreamSplitter
    # sentences are always far under 2500 chars in practice), so hitting
    # this in production would itself be a sign of a single enormous
    # sentence, worth surfacing rather than hiding.
    if len(text) > MAX_CHARS_PER_REQUEST:
        raise SarvamUnavailableError("error", f"Text exceeds the {MAX_CHARS_PER_REQUEST}-char non-streaming limit")

    import httpx

    client = http_client or httpx
    payload: dict[str, object] = {
        "text": text,
        "target_language_code": language_code,
        "model": config.model,
        "output_audio_codec": OUTPUT_AUDIO_CODEC,
    }
    if speaker:
        payload["speaker"] = speaker
    if pace is not None:
        payload["pace"] = pace

    try:
        response = client.post(
            SARVAM_TTS_URL,
            json=payload,
            headers={"api-subscription-key": config.api_key},
            timeout=config.timeout_seconds,
        )
    except Exception as exc:  # noqa: BLE001 — any transport failure (timeout, connection error) degrades to the same typed "error"
        raise SarvamUnavailableError("error", f"Sarvam request failed: {type(exc).__name__}") from exc

    if response.status_code != 200:
        raise SarvamUnavailableError(*classify_http_failure(response.status_code, response))

    try:
        data = response.json()
        audios = data["audios"]
        if not audios:
            raise SarvamUnavailableError("error", "Sarvam returned no audio")
        return audios[0]
    except SarvamUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001 — malformed/unexpected response shape
        raise SarvamUnavailableError("error", f"Sarvam response was not in the expected shape: {type(exc).__name__}") from exc


def synthesize_speech_stream(
    text: str,
    language_code: str,
    speaker: str | None = None,
    pace: float | None = None,
    config: SarvamConfig | None = None,
    http_client: "object | None" = None,
):
    """MASTER TASK v2, item 9 — the TRUE Sarvam streaming endpoint
    (plan §4b's own deferred "future optimization," now built): returns
    an ITERATOR of raw mp3 bytes as Sarvam sends them, instead of
    base64-encoded WAV all at once. The connection is opened and the
    response status validated SYNCHRONOUSLY before this function returns
    — every pre-flight failure (missing key, bad request, rate limited,
    a transport error) raises SarvamUnavailableError here, before the
    caller (voice_tts.py) has committed to a 200 StreamingResponse, so a
    failure never corrupts an in-progress audio stream the frontend is
    already playing from.

    `http_client` — same injectable httpx.Client-like object
    synthesize_speech() above accepts, except this one needs a real
    `.stream(method, url, ...)` context-manager method (httpx's own, or a
    test double providing the same `__enter__`/`__exit__`/`iter_bytes()`
    interface) rather than plain `.post()`, since the whole point here is
    reading the response body incrementally rather than all at once.
    """
    config = config or get_sarvam_config()
    if not config.api_key:
        raise SarvamUnavailableError("no_key", "SARVAM_API_KEY is not configured")

    text = (text or "").strip()
    if not text:
        raise SarvamUnavailableError("error", "No text to synthesize")
    if len(text) > MAX_CHARS_PER_STREAM_REQUEST:
        raise SarvamUnavailableError("error", f"Text exceeds the {MAX_CHARS_PER_STREAM_REQUEST}-char streaming limit")

    import httpx

    client = http_client or httpx
    payload: dict[str, object] = {
        "text": text,
        "target_language_code": language_code,
        "model": config.model,
        "output_audio_codec": STREAM_OUTPUT_AUDIO_CODEC,
    }
    if speaker:
        payload["speaker"] = speaker
    if pace is not None:
        payload["pace"] = pace

    try:
        stream_ctx = client.stream(
            "POST",
            SARVAM_TTS_STREAM_URL,
            json=payload,
            headers={"api-subscription-key": config.api_key},
            timeout=config.timeout_seconds,
        )
        response = stream_ctx.__enter__()
    except Exception as exc:  # noqa: BLE001 — any transport failure opening the connection
        raise SarvamUnavailableError("error", f"Sarvam stream request failed: {type(exc).__name__}") from exc

    if response.status_code != 200:
        # Classify BEFORE closing the stream: the error body has to be
        # read off the open response to see its code.
        failure = classify_http_failure(response.status_code, response)
        stream_ctx.__exit__(None, None, None)
        raise SarvamUnavailableError(*failure)

    def iterate_chunks():
        # The context manager is closed here, once the caller (FastAPI's
        # StreamingResponse) has fully consumed or abandoned this
        # generator — never left open past this function's own return,
        # matching every other real HTTP client resource in this codebase
        # being explicitly closed rather than relying on GC.
        try:
            for chunk in response.iter_bytes():
                yield chunk
        finally:
            stream_ctx.__exit__(None, None, None)

    return iterate_chunks()
