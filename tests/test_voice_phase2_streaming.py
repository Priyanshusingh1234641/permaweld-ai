"""Master task Part 5 — Voice Phase 2 (streaming + barge-in).

Covers three new pieces, each with its own fake/mocked boundary (never a
real Anthropic or HTTP call, per repo convention):
  A. agent_core/llm/client.py's new `on_text_delta` streaming mode —
     exercised directly against run_chat() with a fake Anthropic client
     whose `.messages.stream()` mimics the real SDK's context-manager +
     `.text_stream` + `.get_final_message()` shape.
  B. agent_core/llm/service.py's `_StreamSplitter` — the pure, no-Claude-
     needed logic that incrementally splits a DISPLAY:/SPEECH:-formatted
     stream into live display-text deltas and (English-only) redacted/
     grouped speech sentences.
  C. agent_core/llm/service.py's `ask_business_question_stream()` and the
     new FastAPI `POST /ai/chat/stream` endpoint — early-exit paths need
     no fake client at all (same boundary the existing
     ask_business_question() tests already use); the one full-path test
     patches `agent_core.llm.client._get_anthropic_client` directly,
     establishing the same precedent test_phase46_controlled_rollout.py
     already uses for hitting the real FastAPI route via TestClient.
"""
from __future__ import annotations

import importlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from agent_core.llm import client as llm_client
from agent_core.llm.config import LlmConfig
from agent_core.llm.service import _StreamSplitter, ask_business_question_stream


def _config(**overrides) -> LlmConfig:
    base = dict(api_key="fake-key", model="claude-sonnet-5", max_tokens=1000, max_tool_calls=6, timeout_seconds=5.0, max_retries=1)
    base.update(overrides)
    return LlmConfig(**base)


class FakeUsage:
    def __init__(self, input_tokens=10, output_tokens=5):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class FakeBlock:
    def __init__(self, type_, **kw):
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class FakeResponse:
    def __init__(self, stop_reason, content, usage=(10, 5)):
        self.stop_reason = stop_reason
        self.content = content
        self.usage = FakeUsage(*usage)


class FakeStreamContext:
    """Mimics the real Anthropic SDK's `client.messages.stream(...)`
    context manager: `.text_stream` yields chunks in order, and
    `get_final_message()` returns the SAME FakeResponse shape
    `.messages.create()` already returns elsewhere in this codebase's
    tests — so everything downstream of the streaming call in run_chat()
    is exercised identically to the non-streaming path."""

    def __init__(self, chunks: list[str], final_response: FakeResponse):
        self._chunks = chunks
        self._final_response = final_response

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        return iter(self._chunks)

    def get_final_message(self):
        return self._final_response


class ScriptedStreamingFakeClient:
    """Same scripted-response pattern test_phase42's ScriptedFakeClient
    uses, extended with a `.stream()` method. Each scripted item is a
    `(chunks, final_response)` tuple (for a streamed call) or a plain
    FakeResponse/Exception (for a non-streamed `.create()` call, kept for
    parity even though these tests only ever exercise `.stream()`)."""

    def __init__(self, responses: list):
        self._responses = list(responses)
        self.stream_calls: list[dict] = []

    class _Messages:
        def __init__(self, outer):
            self._outer = outer

        def stream(self, **kwargs):
            self._outer.stream_calls.append(kwargs)
            if not self._outer._responses:
                raise AssertionError("ScriptedStreamingFakeClient ran out of scripted responses")
            item = self._outer._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            chunks, final_response = item
            return FakeStreamContext(chunks, final_response)

    @property
    def messages(self):
        return self._Messages(self)


# ===========================================================================
# A. client.py — run_chat(on_text_delta=...)
# ===========================================================================
class TestRunChatStreaming(unittest.TestCase):
    def test_text_deltas_forwarded_in_order_and_final_answer_matches(self):
        final = FakeResponse("end_turn", [FakeBlock("text", text="Revenue is up.")])
        client = ScriptedStreamingFakeClient([(["Reven", "ue is", " up."], final)])
        received: list[str] = []

        result = llm_client.run_chat(
            message="how is revenue", system_prompt="sys", role="md", tool_schemas=[], tool_executors={},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            on_text_delta=received.append,
        )

        self.assertEqual(received, ["Reven", "ue is", " up."])
        self.assertEqual(result.answer, "Revenue is up.")
        self.assertEqual(result.status, "ok")

    def test_streaming_mode_still_executes_tool_calls_then_streams_final_turn(self):
        tool_call = FakeResponse("tool_use", [FakeBlock("tool_use", id="t1", name="get_sales_intelligence", input={})])
        final = FakeResponse("end_turn", [FakeBlock("text", text="Sales look healthy.")])
        client = ScriptedStreamingFakeClient([([], tool_call), (["Sales ", "look healthy."], final)])
        received: list[str] = []

        def executor(args, role, username):
            return {"status": "ok"}

        result = llm_client.run_chat(
            message="how are sales", system_prompt="sys", role="md", tool_schemas=[{"name": "get_sales_intelligence"}],
            tool_executors={"get_sales_intelligence": executor}, is_tool_allowed=lambda n, r: True,
            config=_config(), anthropic_client=client, on_text_delta=received.append,
        )

        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(result.tool_calls[0].status, "executed")
        # The tool-call turn itself streamed zero chunks (empty text_stream)
        # — confirms _stream_and_collect() is called for EVERY turn when
        # on_text_delta is set (see that function's own docstring for why),
        # not just the final one, without that costing anything extra here.
        self.assertEqual(received, ["Sales ", "look healthy."])
        self.assertEqual(result.answer, "Sales look healthy.")

    def test_non_streaming_callers_are_byte_identical_without_on_text_delta(self):
        # Regression guard: a caller that does NOT pass on_text_delta must
        # never hit the new streaming code path at all.
        from tests.test_phase42_claude_reasoning_layer import ScriptedFakeClient

        final = FakeResponse("end_turn", [FakeBlock("text", text="Hello.")])
        client = ScriptedFakeClient([final])
        result = llm_client.run_chat(
            message="hi", system_prompt="sys", role="md", tool_schemas=[], tool_executors={},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(result.answer, "Hello.")


# ===========================================================================
# B. service.py — _StreamSplitter
# ===========================================================================
class TestStreamSplitter(unittest.TestCase):
    def _feed(self, splitter: _StreamSplitter, text: str, chunk_size: int) -> None:
        for i in range(0, len(text), chunk_size):
            splitter.on_delta(text[i : i + chunk_size])

    def test_english_emits_display_deltas_and_redacted_grouped_speech_sentences(self):
        import queue

        q: "queue.Queue" = queue.Queue()
        splitter = _StreamSplitter(voice_language="english", event_queue=q)
        raw = "DISPLAY: Outstanding is 175000 rupees.\nSPEECH: Outstanding is 175000 rupees. Call 9876543210 for details."
        self._feed(splitter, raw, chunk_size=7)  # deliberately split markers/sentences across chunk boundaries

        events = []
        while not q.empty():
            events.append(q.get_nowait())

        display_events = [e for e in events if e["type"] == "display_delta"]
        speech_events = [e for e in events if e["type"] == "speech_sentence"]

        self.assertEqual("".join(e["text"] for e in display_events), " Outstanding is 175000 rupees.")
        self.assertEqual(len(speech_events), 2)
        # Indian-digit grouping applied per sentence as it streams (Master
        # task Part 1 item 1), not only at the very end.
        self.assertIn("1,75,000", speech_events[0]["text"])
        # Sensitive-number redaction (Master task Part 1 item 5) applied
        # per sentence too — the phone number must never reach the queue.
        self.assertNotIn("9876543210", speech_events[1]["text"])
        self.assertIn("see the screen", speech_events[1]["text"])

    def test_hindi_never_emits_speech_sentences_only_display_deltas(self):
        import queue

        q: "queue.Queue" = queue.Queue()
        splitter = _StreamSplitter(voice_language="hindi", event_queue=q)
        raw = "DISPLAY: Outstanding is high.\nSPEECH: आउटस्टैंडिंग ज्यादा है। दोबारा चेक करें।"
        self._feed(splitter, raw, chunk_size=5)

        events = []
        while not q.empty():
            events.append(q.get_nowait())

        self.assertTrue(all(e["type"] == "display_delta" for e in events))
        self.assertEqual("".join(e["text"] for e in events), " Outstanding is high.")

    def test_malformed_response_with_no_display_marker_emits_nothing(self):
        import queue

        q: "queue.Queue" = queue.Queue()
        splitter = _StreamSplitter(voice_language="english", event_queue=q)
        self._feed(splitter, "Just a plain answer with no structured block at all.", chunk_size=6)
        self.assertTrue(q.empty())


# ===========================================================================
# C. service.py — ask_business_question_stream() + the FastAPI endpoint
# ===========================================================================
class TestAskBusinessQuestionStreamEarlyExits(unittest.TestCase):
    """Same boundary the non-streaming ask_business_question()'s own
    early-exit tests already use (test_phase42's TestMissingApiKey) — no
    fake Claude client needed for a path that never reaches run_chat()."""

    def test_empty_message_yields_single_done_event(self):
        events = list(ask_business_question_stream("   ", "md", "priya"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "done")
        self.assertEqual(events[0]["status"], "invalid_request")

    def test_missing_api_key_yields_single_done_event(self):
        with patch("agent_core.llm.service.get_llm_config", return_value=_config(api_key=None)):
            events = list(ask_business_question_stream("How is business?", "md", "priya"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "done")
        self.assertEqual(events[0]["status"], "unavailable")


class TestAskBusinessQuestionStreamFullPath(unittest.TestCase):
    def test_english_turn_streams_display_deltas_speech_sentences_then_done(self):
        final = FakeResponse("end_turn", [FakeBlock("text", text="DISPLAY: Revenue is 175000 rupees.\nSPEECH: Revenue is 175000 rupees.")])
        client = ScriptedStreamingFakeClient([(["DISPLAY: Revenue is 175000 ", "rupees.\nSPEECH: Revenue is ", "175000 rupees."], final)])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), patch(
            "agent_core.llm.client._get_anthropic_client", return_value=client
        ):
            events = list(ask_business_question_stream("What is revenue?", "md", "priya", voice_language="english"))

        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["status"], "ok")
        self.assertIn("1,75,000", events[-1]["speech_text"])
        speech_events = [e for e in events if e["type"] == "speech_sentence"]
        self.assertTrue(len(speech_events) >= 1)
        self.assertIn("1,75,000", speech_events[0]["text"])

    def test_hindi_turn_never_streams_speech_sentences_only_final_done(self):
        final = FakeResponse(
            "end_turn",
            [FakeBlock("text", text="DISPLAY: Outstanding zyada hai.\nSPEECH: आउटस्टैंडिंग ज्यादा है।")],
        )
        client = ScriptedStreamingFakeClient([(["DISPLAY: Outstanding zyada hai.\nSPEECH: आउटस्टैंडिंग ", "ज्यादा है।"], final)])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), patch(
            "agent_core.llm.client._get_anthropic_client", return_value=client
        ):
            events = list(ask_business_question_stream("Outstanding kitna hai?", "md", "priya", voice_language="hindi"))

        self.assertEqual([e["type"] for e in events if e["type"] == "speech_sentence"], [])
        self.assertEqual(events[-1]["type"], "done")
        self.assertIsNotNone(events[-1]["speech_text"])


class TestAiChatStreamEndpoint(unittest.TestCase):
    """Same TestClient-against-the-real-app pattern
    test_phase46_controlled_rollout.py's router tests already use —
    ask_business_question_stream() itself is patched to a canned
    generator so this layer only has to prove the HTTP/SSE wiring (pre-
    flight gates, framing), not re-prove the streaming logic above."""

    def _client(self):
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        main = importlib.import_module("main")
        from fastapi.testclient import TestClient

        return TestClient(main.app), main

    def test_stream_endpoint_emits_sse_frames_for_each_event(self):
        client, _main = self._client()
        from core import config as fastapi_config

        def fake_stream(*args, **kwargs):
            yield {"type": "display_delta", "text": "Hi"}
            yield {"type": "done", "answer": "Hi", "status": "ok", "tool_calls": [], "model": "m", "input_tokens": 1, "output_tokens": 1, "duration_ms": 1.0, "request_id": "r1", "ui_actions": [], "active_context": None, "speech_text": None}

        with patch("agent_core.llm.service.ask_business_question_stream", side_effect=fake_stream):
            resp = client.post(
                "/ai/chat/stream",
                json={"message": "hi", "role": "md", "username": "priya"},
                headers={"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET},
            )

        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.headers["content-type"])
        body = resp.text
        self.assertIn('"type": "display_delta"', body.replace(" ", "") and body)  # tolerate either JSON spacing
        self.assertIn('"display_delta"', body)
        self.assertIn('"done"', body)
        self.assertTrue(body.strip().endswith("}")), "last SSE frame should be valid trailing JSON"

    def test_stream_endpoint_blocks_non_allowlisted_user(self):
        client, _main = self._client()
        from core import config as fastapi_config

        with patch.dict(os.environ, {"AI_CHAT_ROLLOUT_USERS": "alice"}):
            resp = client.post(
                "/ai/chat/stream",
                json={"message": "hi", "role": "md", "username": "mallory"},
                headers={"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET},
            )
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
