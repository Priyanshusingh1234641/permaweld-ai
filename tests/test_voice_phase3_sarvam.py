"""Master task Part 6 — Voice Phase 3 (Sarvam TTS).

Three layers, each with its own isolated boundary (never a real Sarvam
HTTP call, never the real data/agent_reports/ store):
  A. agent_core/integrations/sarvam_tts_client.py — synthesize_speech(),
     exercised against a fake httpx-like client (same `anthropic_client=`
     injection idea agent_core/llm/client.py's own tests already use).
  B. agent_core/integrations/sarvam_telemetry.py — SarvamTelemetry's
     daily-budget tracking, tmp_path-isolated (same pattern
     test_phase66_ai_memory.py's ConsentStore tests already use).
  C. fastapi_service/routers/voice_tts.py — the real FastAPI route via
     TestClient (same pattern test_phase46_controlled_rollout.py's
     router tests already use), with sarvam_tts_client.synthesize_speech
     patched so no real network call happens at this layer either.
"""
from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from agent_core.integrations.sarvam_telemetry import SarvamTelemetry
from agent_core.integrations.sarvam_tts_client import (
    SarvamConfig,
    SarvamUnavailableError,
    synthesize_speech,
    synthesize_speech_stream,
)


# ===========================================================================
# A. sarvam_tts_client.py
# ===========================================================================
class FakeHttpResponse:
    def __init__(self, status_code: int, json_body: dict | None = None):
        self.status_code = status_code
        self._json_body = json_body or {}

    def json(self):
        return self._json_body


class FakeHttpClient:
    """Mimics httpx's module-level `.post(url, json=..., headers=...,
    timeout=...)` interface — the one method sarvam_tts_client.py calls."""

    def __init__(self, response: FakeHttpResponse | Exception):
        self._response = response
        self.calls: list[dict] = []

    def post(self, url, **kwargs):
        self.calls.append({"url": url, **kwargs})
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


def _config(api_key="fake-sarvam-key") -> SarvamConfig:
    return SarvamConfig(api_key=api_key)


class TestSynthesizeSpeech(unittest.TestCase):
    def test_missing_key_raises_no_key(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(api_key=None))
        self.assertEqual(ctx.exception.reason, "no_key")

    def test_empty_text_raises_error(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("   ", "en-IN", config=_config())
        self.assertEqual(ctx.exception.reason, "error")

    def test_text_over_the_non_streaming_char_limit_raises_error(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("x" * 2501, "en-IN", config=_config())
        self.assertEqual(ctx.exception.reason, "error")

    def test_success_returns_the_base64_audio_string_unmodified(self):
        client = FakeHttpClient(FakeHttpResponse(200, {"request_id": "r1", "audios": ["QUJD"]}))
        result = synthesize_speech("hello there", "en-IN", config=_config(), http_client=client)
        self.assertEqual(result, "QUJD")
        self.assertEqual(client.calls[0]["headers"]["api-subscription-key"], "fake-sarvam-key")
        self.assertEqual(client.calls[0]["json"]["target_language_code"], "en-IN")

    def test_speaker_and_pace_are_forwarded_when_given(self):
        client = FakeHttpClient(FakeHttpResponse(200, {"audios": ["QUJD"]}))
        synthesize_speech("hello", "hi-IN", speaker="kavya_hi_conversational", pace=1.2, config=_config(), http_client=client)
        self.assertEqual(client.calls[0]["json"]["speaker"], "kavya_hi_conversational")
        self.assertEqual(client.calls[0]["json"]["pace"], 1.2)

    def test_429_raises_rate_limited(self):
        client = FakeHttpClient(FakeHttpResponse(429))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "rate_limited")

    def test_other_http_error_raises_error(self):
        client = FakeHttpClient(FakeHttpResponse(500))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")

    def test_malformed_response_shape_raises_error_not_a_crash(self):
        client = FakeHttpClient(FakeHttpResponse(200, {"request_id": "r1"}))  # no "audios" key
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")

    def test_empty_audios_list_raises_error(self):
        client = FakeHttpClient(FakeHttpResponse(200, {"audios": []}))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")

    def test_transport_failure_raises_error_never_propagates_raw_exception(self):
        client = FakeHttpClient(ConnectionError("network down"))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")


# ===========================================================================
# A2. sarvam_tts_client.py — synthesize_speech_stream() (MASTER TASK v2,
# item 9, the TRUE Sarvam streaming endpoint). A separate fake client is
# needed here since the real interface is `.stream(method, url, **kwargs)`
# returning a context manager — httpx's own shape, not `.post()`.
# ===========================================================================
class FakeStreamResponse:
    def __init__(self, status_code: int, chunks: list[bytes] | None = None):
        self.status_code = status_code
        self._chunks = chunks or []
        self.closed = False

    def iter_bytes(self):
        yield from self._chunks

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.closed = True
        return False


class FakeHttpStreamClient:
    """Mimics httpx's module-level `.stream(method, url, json=...,
    headers=..., timeout=...)` interface — the one method
    synthesize_speech_stream() calls."""

    def __init__(self, response: FakeStreamResponse | Exception):
        self._response = response
        self.calls: list[dict] = []

    def stream(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


class TestSynthesizeSpeechStream(unittest.TestCase):
    def test_missing_key_raises_no_key(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("hello", "en-IN", config=_config(api_key=None))
        self.assertEqual(ctx.exception.reason, "no_key")

    def test_empty_text_raises_error(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("   ", "en-IN", config=_config())
        self.assertEqual(ctx.exception.reason, "error")

    def test_text_over_the_streaming_char_limit_raises_error(self):
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("x" * 3501, "en-IN", config=_config())
        self.assertEqual(ctx.exception.reason, "error")

    def test_success_yields_real_chunks_in_order_and_uses_mp3_codec(self):
        client = FakeHttpStreamClient(FakeStreamResponse(200, [b"chunk1", b"chunk2", b"chunk3"]))
        chunks = list(synthesize_speech_stream("hello there", "en-IN", config=_config(), http_client=client))
        self.assertEqual(chunks, [b"chunk1", b"chunk2", b"chunk3"])
        self.assertEqual(client.calls[0]["json"]["output_audio_codec"], "mp3")
        self.assertEqual(client.calls[0]["headers"]["api-subscription-key"], "fake-sarvam-key")

    def test_speaker_and_pace_are_forwarded_when_given(self):
        client = FakeHttpStreamClient(FakeStreamResponse(200, [b"x"]))
        list(synthesize_speech_stream("hello", "hi-IN", speaker="kavya_hi_conversational", pace=1.2, config=_config(), http_client=client))
        self.assertEqual(client.calls[0]["json"]["speaker"], "kavya_hi_conversational")
        self.assertEqual(client.calls[0]["json"]["pace"], 1.2)

    def test_429_raises_rate_limited_before_any_chunk_is_yielded(self):
        client = FakeHttpStreamClient(FakeStreamResponse(429))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "rate_limited")

    def test_other_http_error_raises_error_before_any_chunk_is_yielded(self):
        client = FakeHttpStreamClient(FakeStreamResponse(500))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")

    def test_transport_failure_raises_error_never_propagates_raw_exception(self):
        client = FakeHttpStreamClient(ConnectionError("network down"))
        with self.assertRaises(SarvamUnavailableError) as ctx:
            synthesize_speech_stream("hello", "en-IN", config=_config(), http_client=client)
        self.assertEqual(ctx.exception.reason, "error")

    def test_the_connection_is_raised_synchronously_not_lazily_in_the_generator(self):
        # The whole point of returning an already-validated iterator (see
        # the function's own docstring): a pre-flight failure must raise
        # from the synthesize_speech_stream() call itself, never only
        # once a caller starts iterating — otherwise FastAPI's
        # StreamingResponse would have already committed to a 200.
        client = FakeHttpStreamClient(FakeStreamResponse(500))
        with self.assertRaises(SarvamUnavailableError):
            synthesize_speech_stream("hello", "en-IN", config=_config(), http_client=client)
        # (if this raised lazily, the line above would return a generator
        # object instead of raising, and the test itself would fail to
        # ever assertRaises — this test exists precisely to pin that
        # synchronous-validation contract down.)

    def test_the_underlying_connection_is_closed_once_fully_consumed(self):
        response = FakeStreamResponse(200, [b"a", b"b"])
        client = FakeHttpStreamClient(response)
        chunks = list(synthesize_speech_stream("hello", "en-IN", config=_config(), http_client=client))
        self.assertEqual(chunks, [b"a", b"b"])
        self.assertTrue(response.closed)


# ===========================================================================
# B. sarvam_telemetry.py
# ===========================================================================
class TestSarvamTelemetry(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.telemetry = SarvamTelemetry(store_dir=Path(self._tmp.name))

    def test_zero_usage_initially(self):
        self.assertEqual(self.telemetry.today_characters(), 0)
        self.assertFalse(self.telemetry.would_exceed(100, daily_limit=50000))

    def test_record_accumulates_within_the_same_day(self):
        self.telemetry.record(1000)
        self.telemetry.record(500)
        self.assertEqual(self.telemetry.today_characters(), 1500)

    def test_would_exceed_is_accurate_against_a_real_limit(self):
        self.telemetry.record(49900)
        self.assertFalse(self.telemetry.would_exceed(100, daily_limit=50000))
        self.assertTrue(self.telemetry.would_exceed(101, daily_limit=50000))

    def test_zero_or_negative_characters_is_a_no_op(self):
        self.telemetry.record(0)
        self.telemetry.record(-5)
        self.assertEqual(self.telemetry.today_characters(), 0)

    def test_persists_across_separate_instances_same_store_dir(self):
        self.telemetry.record(2000)
        fresh = SarvamTelemetry(store_dir=Path(self._tmp.name))
        self.assertEqual(fresh.today_characters(), 2000)

    def test_corrupt_store_file_fails_safe_to_zero_not_a_crash(self):
        store_dir = Path(self._tmp.name)
        store_dir.mkdir(parents=True, exist_ok=True)
        (store_dir / "sarvam_tts_usage.json").write_text("{ not valid json", encoding="utf-8")
        broken = SarvamTelemetry(store_dir=store_dir)
        self.assertEqual(broken.today_characters(), 0)
        self.assertFalse(broken.would_exceed(1, daily_limit=50000))


# ===========================================================================
# C. fastapi_service/routers/voice_tts.py (the real endpoint)
# ===========================================================================
class TestVoiceTtsEndpoint(unittest.TestCase):
    def _client(self):
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        main = importlib.import_module("main")
        from fastapi.testclient import TestClient

        from core import config as fastapi_config

        return TestClient(main.app), {"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET}

    def test_missing_key_degrades_to_200_with_no_key_reason(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key=None)):
            resp = client.post("/voice/tts", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "no_key")
        self.assertIsNone(body["audio_base64"])

    def test_successful_synthesis_returns_audio_and_records_telemetry(self):
        client, headers = self._client()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fresh_telemetry = SarvamTelemetry(store_dir=Path(tmp.name))

        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech", return_value="QUJD"
        ), patch("agent_core.integrations.sarvam_telemetry.get_sarvam_telemetry", return_value=fresh_telemetry):
            resp = client.post("/voice/tts", json={"text": "hello there", "role": "md", "username": "priya"}, headers=headers)

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertFalse(body["unavailable"])
        self.assertEqual(body["audio_base64"], "QUJD")
        self.assertEqual(body["content_type"], "audio/wav")
        self.assertEqual(fresh_telemetry.today_characters(), len("hello there"))

    def test_daily_cap_hit_degrades_to_200_without_calling_sarvam(self):
        client, headers = self._client()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        maxed_out_telemetry = SarvamTelemetry(store_dir=Path(tmp.name))
        maxed_out_telemetry.record(49999)

        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_telemetry.get_sarvam_telemetry", return_value=maxed_out_telemetry
        ), patch("agent_core.integrations.sarvam_tts_client.synthesize_speech") as mock_synth, patch.dict(
            "os.environ", {"TTS_DAILY_CHAR_LIMIT": "50000"}
        ):
            resp = client.post("/voice/tts", json={"text": "a fairly long sentence here", "role": "md", "username": "priya"}, headers=headers)

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "daily_cap")
        mock_synth.assert_not_called()

    def test_sarvam_http_error_degrades_to_200_with_error_reason(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech", side_effect=SarvamUnavailableError("error", "boom")
        ):
            resp = client.post("/voice/tts", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "error")

    def test_unexpected_exception_never_crashes_the_endpoint(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech", side_effect=RuntimeError("unexpected")
        ):
            resp = client.post("/voice/tts", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["unavailable"])

    def test_empty_text_is_rejected_by_request_validation(self):
        client, headers = self._client()
        resp = client.post("/voice/tts", json={"text": "", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 422)


# ===========================================================================
# D. fastapi_service/routers/voice_tts.py — POST /voice/tts/stream
# (MASTER TASK v2, item 9). Same TestClient pattern as section C; the one
# real difference under test is the success path returning a real
# audio/mpeg byte stream instead of a JSON body.
# ===========================================================================
class TestVoiceTtsStreamEndpoint(unittest.TestCase):
    def _client(self):
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        main = importlib.import_module("main")
        from fastapi.testclient import TestClient

        from core import config as fastapi_config

        return TestClient(main.app), {"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET}

    def test_missing_key_degrades_to_200_json_with_no_key_reason(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key=None)):
            resp = client.post("/voice/tts/stream", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("application/json", resp.headers["content-type"])
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "no_key")

    def test_successful_stream_returns_real_mp3_bytes_and_records_telemetry(self):
        client, headers = self._client()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fresh_telemetry = SarvamTelemetry(store_dir=Path(tmp.name))

        def fake_stream(*args, **kwargs):
            yield b"mp3-chunk-1"
            yield b"mp3-chunk-2"

        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech_stream", side_effect=fake_stream
        ), patch("agent_core.integrations.sarvam_telemetry.get_sarvam_telemetry", return_value=fresh_telemetry):
            resp = client.post("/voice/tts/stream", json={"text": "hello there", "role": "md", "username": "priya"}, headers=headers)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["content-type"], "audio/mpeg")
        self.assertEqual(resp.content, b"mp3-chunk-1mp3-chunk-2")
        self.assertEqual(fresh_telemetry.today_characters(), len("hello there"))

    def test_daily_cap_hit_degrades_to_200_json_without_calling_sarvam(self):
        client, headers = self._client()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        maxed_out_telemetry = SarvamTelemetry(store_dir=Path(tmp.name))
        maxed_out_telemetry.record(49999)

        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_telemetry.get_sarvam_telemetry", return_value=maxed_out_telemetry
        ), patch("agent_core.integrations.sarvam_tts_client.synthesize_speech_stream") as mock_synth, patch.dict(
            "os.environ", {"TTS_DAILY_CHAR_LIMIT": "50000"}
        ):
            resp = client.post("/voice/tts/stream", json={"text": "a fairly long sentence here", "role": "md", "username": "priya"}, headers=headers)

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "daily_cap")
        mock_synth.assert_not_called()

    def test_sarvam_stream_error_degrades_to_200_json_with_error_reason(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech_stream", side_effect=SarvamUnavailableError("error", "boom")
        ):
            resp = client.post("/voice/tts/stream", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "error")

    def test_unexpected_exception_never_crashes_the_endpoint(self):
        client, headers = self._client()
        with patch("agent_core.integrations.sarvam_tts_client.get_sarvam_config", return_value=SarvamConfig(api_key="fake-key")), patch(
            "agent_core.integrations.sarvam_tts_client.synthesize_speech_stream", side_effect=RuntimeError("unexpected")
        ):
            resp = client.post("/voice/tts/stream", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["unavailable"])

    def test_rate_limited_degrades_to_200_json_without_calling_sarvam(self):
        client, headers = self._client()
        with patch("agent_core.operations.rate_limiter.get_rate_limiter_registry") as mock_registry:
            mock_registry.return_value.check.return_value.allowed = False
            resp = client.post("/voice/tts/stream", json={"text": "hello", "role": "md", "username": "priya"}, headers=headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["unavailable"])
        self.assertEqual(body["reason"], "rate_limited")


if __name__ == "__main__":
    unittest.main()
