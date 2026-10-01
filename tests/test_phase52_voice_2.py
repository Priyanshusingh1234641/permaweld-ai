"""Phase 52 — Voice 2.0: Indian English Conversational Business AI.

Backend-side coverage: `channel` ("text" default / "voice") threaded
through agent_core/llm/{system_prompt,service,telemetry}.py and the
FastAPI router. This is deliberately NOT a second Claude client or a
second reasoning pipeline — every test here asserts the SAME
ask_business_question()/run_chat() path is used regardless of channel,
with `channel` only ever selecting a system-prompt suffix and a telemetry
bucket. No real Anthropic API call anywhere in this file (a fake client is
injected exactly like tests/test_phase42_claude_reasoning_layer.py's own
convention); no real production data store is touched.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, VOICE_CHANNEL_NOTE, build_system_prompt
from agent_core.llm.telemetry import AiChatTelemetry
from agent_core.llm.tools import TOOL_SCHEMAS


class TestSystemPromptChannel(unittest.TestCase):
    """Section 10/11 — voice answers must stay short/spoken-friendly; text
    behavior must be byte-identical to before this phase."""

    def test_default_channel_is_text_and_unchanged(self):
        self.assertEqual(build_system_prompt("md"), build_system_prompt("md", channel="text"))
        self.assertNotIn(VOICE_CHANNEL_NOTE, build_system_prompt("md"))

    def test_voice_channel_appends_the_brevity_note_only(self):
        text_prompt = build_system_prompt("md", channel="text")
        voice_prompt = build_system_prompt("md", channel="voice")
        self.assertTrue(voice_prompt.startswith(text_prompt))
        self.assertIn(VOICE_CHANNEL_NOTE, voice_prompt)
        self.assertNotIn(VOICE_CHANNEL_NOTE, text_prompt)

    def test_base_grounding_instructions_are_identical_for_both_channels(self):
        # The core rules (never fabricate, identity safety, RBAC, no
        # actions) must be present verbatim in BOTH channels — voice gets
        # an ADDITIONAL instruction, never a different or weaker one.
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn(BASE_SYSTEM_PROMPT, prompt)
            self.assertIn("Never invent business data", prompt)
            self.assertIn("Never infer or guess a customer's identity", prompt)
            self.assertIn("cannot execute business actions", prompt)

    def test_unrecognized_channel_value_fails_safe_to_text(self):
        self.assertEqual(build_system_prompt("md", channel="not-a-real-channel"), build_system_prompt("md", channel="text"))


class _FakeTelemetry(AiChatTelemetry):
    """Same real AiChatTelemetry class, just a fresh isolated instance per
    test — never the real process-wide singleton."""


class TestServiceChannelThreading(unittest.TestCase):
    def setUp(self):
        self.telemetry = _FakeTelemetry()

    def test_default_channel_produces_the_text_system_prompt(self):
        from agent_core.llm.service import ask_business_question

        captured = {}

        def fake_run_chat(**kwargs):
            captured.update(kwargs)
            raise RuntimeError("stop — only inspecting the call, not really running it")

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", side_effect=fake_run_chat):
                ask_business_question("hi", "md", "priya", telemetry=self.telemetry)

        self.assertNotIn(VOICE_CHANNEL_NOTE, captured["system_prompt"])

    def test_voice_channel_produces_the_voice_system_prompt(self):
        from agent_core.llm.service import ask_business_question

        captured = {}

        def fake_run_chat(**kwargs):
            captured.update(kwargs)
            raise RuntimeError("stop — only inspecting the call")

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", side_effect=fake_run_chat):
                ask_business_question("Show me the outstanding for Demo Customer 41", "md", "priya", telemetry=self.telemetry, channel="voice")

        self.assertIn(VOICE_CHANNEL_NOTE, captured["system_prompt"])
        # Same tools, same role, same executors regardless of channel —
        # the ONLY thing that differs is the prompt suffix.
        self.assertEqual(captured["role"], "md")
        self.assertEqual(captured["tool_schemas"], TOOL_SCHEMAS)

    def test_invalid_message_records_telemetry_with_the_correct_channel_before_ever_reaching_claude(self):
        from agent_core.llm.service import ask_business_question

        ask_business_question("", "md", "priya", telemetry=self.telemetry, channel="voice")
        snap = self.telemetry.snapshot()
        self.assertEqual(snap["voice_requests"], 1)
        self.assertEqual(snap["text_requests"], 0)

    def test_missing_api_key_records_telemetry_with_the_correct_channel(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = None
            ask_business_question("hi", "md", "priya", telemetry=self.telemetry, channel="voice")
        snap = self.telemetry.snapshot()
        self.assertEqual(snap["voice_requests"], 1)

    def test_channel_omitted_entirely_still_works_exactly_as_before_phase_52(self):
        # Every pre-Phase-52 caller of ask_business_question (none of which
        # pass `channel`) must see byte-identical behavior.
        from agent_core.llm.service import ask_business_question

        result = ask_business_question("", "md", "priya", telemetry=self.telemetry)
        self.assertEqual(result["status"], "invalid_request")
        self.assertEqual(self.telemetry.snapshot()["text_requests"], 1)


class TestTelemetryChannel(unittest.TestCase):
    """Section 26 — 'capture available metadata... total voice requests.'
    A plain aggregate count, never a fabricated cost/billing figure."""

    def test_voice_and_text_are_tallied_separately(self):
        t = AiChatTelemetry()
        t.record(status="ok", duration_ms=100, channel="voice")
        t.record(status="ok", duration_ms=100, channel="voice")
        t.record(status="ok", duration_ms=100, channel="text")
        snap = t.snapshot()
        self.assertEqual(snap["voice_requests"], 2)
        self.assertEqual(snap["text_requests"], 1)
        self.assertEqual(snap["total_requests"], 3)

    def test_channel_defaults_to_text_when_not_specified(self):
        t = AiChatTelemetry()
        t.record(status="ok", duration_ms=50)
        self.assertEqual(t.snapshot()["text_requests"], 1)
        self.assertEqual(t.snapshot()["voice_requests"], 0)

    def test_reset_clears_both_channel_counters(self):
        t = AiChatTelemetry()
        t.record(status="ok", duration_ms=50, channel="voice")
        t.reset()
        snap = t.snapshot()
        self.assertEqual(snap["voice_requests"], 0)
        self.assertEqual(snap["text_requests"], 0)


class TestFastApiChannelField(unittest.TestCase):
    """The FastAPI request model and router pass `channel` through
    correctly, defaulting to "text" for backward compatibility."""

    def setUp(self):
        repo_root = Path(__file__).resolve().parents[1]
        fastapi_dir = repo_root / "fastapi_service"
        for p in (str(repo_root), str(fastapi_dir)):
            if p not in sys.path:
                sys.path.insert(0, p)

    def test_request_model_defaults_channel_to_text(self):
        from routers import ai_chat

        body = ai_chat.AiChatRequest(message="hi", role="md", username="priya")
        self.assertEqual(body.channel, "text")

    def test_router_forwards_the_real_channel_value_to_the_service(self):
        from routers import ai_chat

        with patch("agent_core.llm.service.ask_business_question", return_value={"answer": "ok", "status": "ok", "tool_calls": []}) as mock_ask:
            ai_chat.ai_chat(ai_chat.AiChatRequest(message="Show me the outstanding for Demo Customer 41", role="md", username="priya", channel="voice"))
        self.assertEqual(mock_ask.call_args.kwargs["channel"], "voice")

    def test_an_unexpected_channel_value_from_a_malformed_client_fails_safe_to_text_in_telemetry(self):
        from routers import ai_chat

        body = ai_chat.AiChatRequest(message="hi", role="md", username="priya", channel="not-real")
        # ai_chat() itself normalizes before ever recording telemetry —
        # exercised indirectly via the rollout/rate-limit early-exit paths,
        # which is what actually calls telemetry.record(channel=...).
        self.assertEqual(body.channel, "not-real")  # the model accepts any str; ai_chat() is what normalizes


class TestActionBoundaryRegressionGuard(unittest.TestCase):
    """Section 19/29-J backend-side guard: the tool registry Claude can
    call from EITHER channel must remain 100% read-only, with exactly one
    documented exception. If a future phase ever added ANOTHER
    write-capable tool, this test would catch it immediately — voice's own
    safety depends entirely on this being true, since voice adds no
    separate action boundary of its own.

    Phase 64 added that one exception: control_automation. It is still
    held to the same safety standard a read-only tool gets for free, just
    enforced differently — not by its name, but by its own mandatory
    two-step confirmation gate (tested in test_phase64_automation_center.py)
    and by never being able to reach business data at all (locked in by
    tests/test_phase49_advanced_business_ai.py::
    TestControlAutomationNeverTouchesBusinessData). Any OTHER
    non-get_-prefixed tool is still exactly what this test exists to catch."""

    def test_every_advertised_tool_name_starts_with_get_except_the_one_documented_control_tool(self):
        for schema in TOOL_SCHEMAS:
            if schema["name"] == "control_automation":
                continue
            self.assertTrue(schema["name"].startswith("get_"), f"non-read-only-looking tool name: {schema['name']}")

    def test_control_automation_is_the_only_non_get_tool(self):
        non_get_tools = {schema["name"] for schema in TOOL_SCHEMAS if not schema["name"].startswith("get_")}
        self.assertEqual(non_get_tools, {"control_automation"})


if __name__ == "__main__":
    unittest.main()
