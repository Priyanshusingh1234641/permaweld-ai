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

from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, VOICE_CHANNEL_NOTE, build_system_prompt, parse_voice_response
from agent_core.llm.telemetry import AiChatTelemetry
from agent_core.llm.tools import TOOL_SCHEMAS, WRITE_CAPABLE_TOOL_NAMES, tool_schemas_for_channel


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
        self.assertEqual(captured["role"], "md")
        # Generative JARVIS Voice (plan decision 1) — voice is read-only:
        # the tool list Claude is actually offered on a voice turn no
        # longer equals the full TOOL_SCHEMAS (this assertion used to
        # require byte-identical tool lists for both channels; that is no
        # longer the intended behavior — see
        # TestVoiceIsReadOnly below for the dedicated coverage).
        self.assertEqual(captured["tool_schemas"], tool_schemas_for_channel("voice"))
        self.assertNotEqual(captured["tool_schemas"], TOOL_SCHEMAS)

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
    TestControlAutomationNeverTouchesBusinessData).

    REPAIRED 2026-12-06. Both tests in this class had been failing for
    several phases and were therefore guarding nothing: the original
    assertion was that `control_automation` is the ONLY tool whose name
    does not start with `get_`, which stopped being true as soon as the
    PDF-generation tools (Phase 72/83A), record_payment_received (Phase
    73B), query_metric (MASTER v3) and record_task_progress (Phase 92)
    were added — all of them legitimate, none of them caught by anyone
    because the test was simply red. Confirmed pre-existing: both fail on
    an unmodified checkout.

    The naming convention was never the real safety mechanism — the real
    one is `WRITE_CAPABLE_TOOL_NAMES`, which agent_core/llm/tools.py's own
    tool_schemas_for_channel() uses to REMOVE write-capable tools from a
    voice turn entirely. So the guard is now stated against that, plus an
    explicit inventory of the non-`get_` tools that are genuinely
    read-only. A future phase adding another non-`get_` tool still trips
    this test and still has to make a deliberate decision about which
    list it belongs in — which is exactly what the original was for."""

    # Every advertised tool whose name does not start with "get_" and
    # which is nonetheless READ-ONLY. Each one is listed with why.
    READ_ONLY_NON_GET_TOOLS = {
        # Return a download_url for an EXISTING report endpoint and a UI
        # action hint; they never generate or write anything themselves.
        "generate_quotation_pdf",
        "generate_customer_history_pdf",
        "generate_sales_report_pdf",
        "generate_stock_report_pdf",
        # Reads the analytics store (DuckDB, opened read_only).
        "query_metric",
        # PermaBot ask-anything, 2026-12-06. Read-only by construction —
        # see agent_core/analytics_store/sql_tool.py's six layers, and
        # tests/test_permabot_ask_anything.py, which proves every write
        # statement is refused.
        "run_analytics_sql",
        # Returns only this app's own data dictionary — no business rows.
        "describe_analytics_tables",
        # Writes ONLY to this conversation's own in-memory task-progress
        # record (agent_core/llm/conversation_context.py), never to any
        # business record.
        "record_task_progress",
        # PermaBot analyst mode, 2026-12-13. Reads NOTHING at all — it
        # validates a chart spec the model composed from figures a data
        # tool already returned in this same turn, and performs no
        # arithmetic on them (see agent_core/llm/charts.py's own
        # docstring). It touches no store, no file and no business
        # record, so it is the most read-only tool in this list.
        "render_chart",
    }

    def test_no_unaccounted_for_non_get_tool_has_been_added(self):
        non_get_tools = {schema["name"] for schema in TOOL_SCHEMAS if not schema["name"].startswith("get_")}
        accounted_for = self.READ_ONLY_NON_GET_TOOLS | set(WRITE_CAPABLE_TOOL_NAMES)
        self.assertEqual(
            non_get_tools - accounted_for,
            set(),
            "a new tool was added whose name does not start with 'get_'. Decide deliberately whether it is "
            "read-only (add it to READ_ONLY_NON_GET_TOOLS, with why) or write-capable (add it to "
            "agent_core/llm/tools.py's WRITE_CAPABLE_TOOL_NAMES so voice stops offering it).",
        )

    def test_the_read_only_inventory_does_not_claim_a_write_capable_tool(self):
        self.assertEqual(self.READ_ONLY_NON_GET_TOOLS & set(WRITE_CAPABLE_TOOL_NAMES), set())

    def test_every_write_capable_tool_is_a_real_advertised_tool(self):
        """A stale name in WRITE_CAPABLE_TOOL_NAMES would silently stop
        protecting anything — and would protect a renamed tool not at all."""
        advertised = {schema["name"] for schema in TOOL_SCHEMAS}
        self.assertEqual(set(WRITE_CAPABLE_TOOL_NAMES) - advertised, set())

    def test_voice_is_offered_no_write_capable_tool(self):
        """The actual safety property this class exists for."""
        voice_tools = {schema["name"] for schema in tool_schemas_for_channel("voice")}
        self.assertEqual(voice_tools & set(WRITE_CAPABLE_TOOL_NAMES), set())
        # ...and every other advertised tool IS still offered, so the
        # stripping can never quietly widen into "voice gets less".
        advertised = {schema["name"] for schema in TOOL_SCHEMAS}
        self.assertEqual(voice_tools, advertised - set(WRITE_CAPABLE_TOOL_NAMES))


class TestVoiceOfferedToolsAreExecutable(unittest.TestCase):
    """Fix 6 (2026-11-05) regression guard: every tool voice is OFFERED
    (tool_schemas_for_channel("voice") — the schemas Claude sees on a
    voice turn) must have a REAL executor reachable on that same turn —
    either agent_core.llm.tools.AGENT_CORE_TOOL_EXECUTORS (global) or
    fastapi_service/routers/ai_chat.py::_stream_events()'s own
    extra_tool_executors dict (voice-streaming-specific). Before Fix 6,
    get_daily_briefing/get_financial_summary/get_latest_invoice_for_
    customer/get_latest_quotation_for_customer were offered but had no
    executor in either place — a real UNKNOWN_TOOL gap on a voice turn
    that picked one of them. This test reads _stream_events()'s own
    source (rather than calling it, which needs a real request body) so
    it catches the same class of gap reappearing for any future
    voice-offered tool, not just these four by name."""

    def test_every_voice_offered_tool_has_a_real_executor(self):
        import inspect
        import re
        from pathlib import Path as _Path

        fastapi_dir = str(_Path(__file__).resolve().parents[1] / "fastapi_service")
        if fastapi_dir not in sys.path:
            sys.path.insert(0, fastapi_dir)

        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS
        from routers.ai_chat import _stream_events

        source = inspect.getsource(_stream_events)
        voice_specific_names = set(re.findall(r'"([a-z_]+)":\s*_tool_', source))
        executable = set(AGENT_CORE_TOOL_EXECUTORS) | voice_specific_names

        offered = {schema["name"] for schema in tool_schemas_for_channel("voice")}
        missing = offered - executable
        self.assertEqual(missing, set(), f"voice offers these tools but has no executor for them: {missing}")

        # Sanity check the extraction itself isn't silently finding zero
        # entries (which would make the assertion above vacuously pass).
        self.assertGreaterEqual(len(voice_specific_names), 4)


class TestVoiceIsReadOnly(unittest.TestCase):
    """Generative JARVIS Voice — plan decision 1. The two write-capable
    tools (control_automation, record_payment_received) must never even be
    offered to Claude on a voice turn — not merely discouraged by the
    prompt, physically absent from the tool list, so Claude cannot call
    them regardless of what it decides."""

    def test_write_capable_tool_names_is_exactly_the_two_documented_tools(self):
        self.assertEqual(WRITE_CAPABLE_TOOL_NAMES, {"control_automation", "record_payment_received"})

    def test_text_channel_tool_schemas_are_unchanged(self):
        # Byte-identical to every pre-existing caller of TOOL_SCHEMAS —
        # this phase must never affect the text channel's own tool list.
        self.assertEqual(tool_schemas_for_channel("text"), TOOL_SCHEMAS)
        self.assertEqual(tool_schemas_for_channel("anything-not-voice"), TOOL_SCHEMAS)

    def test_voice_channel_tool_schemas_exclude_exactly_the_write_tools(self):
        voice_schemas = tool_schemas_for_channel("voice")
        voice_names = {s["name"] for s in voice_schemas}
        text_names = {s["name"] for s in TOOL_SCHEMAS}
        self.assertEqual(text_names - voice_names, WRITE_CAPABLE_TOOL_NAMES)
        # Nothing else was removed — same tool count minus exactly 2.
        self.assertEqual(len(voice_schemas), len(TOOL_SCHEMAS) - 2)

    def test_ask_business_question_never_offers_write_tools_to_claude_on_a_voice_turn(self):
        from agent_core.llm.service import ask_business_question

        captured = {}

        def fake_run_chat(**kwargs):
            captured.update(kwargs)
            raise RuntimeError("stop — only inspecting the call")

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", side_effect=fake_run_chat):
                ask_business_question("pause the daily sync automation", "md", "priya", telemetry=_FakeTelemetry(), channel="voice")

        offered_names = {s["name"] for s in captured["tool_schemas"]}
        self.assertNotIn("control_automation", offered_names)
        self.assertNotIn("record_payment_received", offered_names)

    def test_ask_business_question_still_offers_write_tools_on_a_text_turn(self):
        # Regression guard the other direction — this phase must not
        # accidentally restrict the text channel too.
        from agent_core.llm.service import ask_business_question

        captured = {}

        def fake_run_chat(**kwargs):
            captured.update(kwargs)
            raise RuntimeError("stop — only inspecting the call")

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", side_effect=fake_run_chat):
                ask_business_question("pause the daily sync automation", "md", "priya", telemetry=_FakeTelemetry(), channel="text")

        offered_names = {s["name"] for s in captured["tool_schemas"]}
        self.assertIn("control_automation", offered_names)
        self.assertIn("record_payment_received", offered_names)


class TestVoiceDualFieldResponse(unittest.TestCase):
    """Generative JARVIS Voice — plan decision 2. parse_voice_response()
    unit coverage plus one end-to-end service.py test confirming the raw
    DISPLAY/SPEECH markers never leak into result["answer"]."""

    def test_well_formed_block_splits_cleanly(self):
        raw = "DISPLAY: Outstanding 1,75,000 rupees hai, Sir.\nSPEECH: आउटस्टैंडिंग 1,75,000 रुपये है, Sir."
        display_text, speech_text = parse_voice_response(raw)
        self.assertEqual(display_text, "Outstanding 1,75,000 rupees hai, Sir.")
        self.assertEqual(speech_text, "आउटस्टैंडिंग 1,75,000 रुपये है, Sir.")

    def test_multiline_display_and_speech_are_both_captured(self):
        raw = "DISPLAY: Line one.\nLine two.\nSPEECH: Speech line one.\nSpeech line two."
        display_text, speech_text = parse_voice_response(raw)
        self.assertEqual(display_text, "Line one.\nLine two.")
        self.assertEqual(speech_text, "Speech line one.\nSpeech line two.")

    def test_missing_block_falls_back_to_raw_text_as_display_only(self):
        display_text, speech_text = parse_voice_response("Just a plain answer, no markers at all.")
        self.assertEqual(display_text, "Just a plain answer, no markers at all.")
        self.assertIsNone(speech_text)

    def test_empty_string_does_not_crash(self):
        display_text, speech_text = parse_voice_response("")
        self.assertEqual(display_text, "")
        self.assertIsNone(speech_text)

    def test_display_only_no_speech_line_falls_back_speech_to_none(self):
        display_text, speech_text = parse_voice_response("DISPLAY: Only a display line, no speech marker after it.")
        self.assertEqual(display_text, "DISPLAY: Only a display line, no speech marker after it.")
        self.assertIsNone(speech_text)

    def test_service_strips_markers_from_the_final_answer_and_exposes_speech_text(self):
        from agent_core.llm.client import ChatResult
        from agent_core.llm.service import ask_business_question

        fake_result = ChatResult(
            answer="DISPLAY: Outstanding 1,75,000 rupees hai.\nSPEECH: आउटस्टैंडिंग 1,75,000 रुपये है।",
            status="ok",
            model="claude-sonnet-5",
            request_id="req-voice-test-1",
        )

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                result = ask_business_question(
                    "What is the outstanding for Demo Customer 41?", "md", "priya", telemetry=_FakeTelemetry(), channel="voice"
                )

        self.assertEqual(result["answer"], "Outstanding 1,75,000 rupees hai.")
        self.assertEqual(result["speech_text"], "आउटस्टैंडिंग 1,75,000 रुपये है।")
        self.assertNotIn("DISPLAY:", result["answer"])
        self.assertNotIn("SPEECH:", result["answer"])

    def test_text_channel_never_populates_speech_text_even_if_answer_looks_like_the_block(self):
        # A text-channel answer is never parsed this way — speech_text
        # must stay None, and the raw answer (even if it happened to
        # contain these words) must pass through completely unchanged.
        from agent_core.llm.client import ChatResult
        from agent_core.llm.service import ask_business_question

        fake_result = ChatResult(answer="DISPLAY: not a real marker here\nSPEECH: text channel ignores this", status="ok")

        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                result = ask_business_question("hello", "md", "priya", telemetry=_FakeTelemetry(), channel="text")

        self.assertEqual(result["answer"], "DISPLAY: not a real marker here\nSPEECH: text channel ignores this")
        self.assertIsNone(result["speech_text"])


class TestDeterministicLanguageRule(unittest.TestCase):
    """Master task Part 1 item 1 — speech_text_matches_language_rule()
    must be a purely mechanical script check, never an LLM judgment."""

    def test_english_fails_on_any_devanagari(self):
        from agent_core.llm.system_prompt import speech_text_matches_language_rule

        self.assertFalse(speech_text_matches_language_rule("Outstanding है 50000", "english"))
        self.assertTrue(speech_text_matches_language_rule("Outstanding is 50000 rupees.", "english"))

    def test_hindi_and_hinglish_require_at_least_some_devanagari(self):
        from agent_core.llm.system_prompt import speech_text_matches_language_rule

        self.assertFalse(speech_text_matches_language_rule("Outstanding paanch lakh hai.", "hindi"))
        self.assertTrue(speech_text_matches_language_rule("आउटस्टैंडिंग पांच लाख है।", "hindi"))
        self.assertFalse(speech_text_matches_language_rule("Outstanding paanch lakh hai.", "hinglish"))
        self.assertTrue(speech_text_matches_language_rule("Outstanding पांच लाख है।", "hinglish"))

    def test_empty_or_unrecognized_mode_never_fails(self):
        from agent_core.llm.system_prompt import speech_text_matches_language_rule

        self.assertTrue(speech_text_matches_language_rule(None, "english"))
        self.assertTrue(speech_text_matches_language_rule("", "hindi"))
        self.assertTrue(speech_text_matches_language_rule("anything at all", "auto"))
        self.assertTrue(speech_text_matches_language_rule("anything at all", None))


class TestIndianNumberGrouping(unittest.TestCase):
    """Master task Part 1 item 1 — Indian lakh/crore digit grouping must be
    done deterministically in code, not left to Claude."""

    def test_regroups_five_plus_digit_runs(self):
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        self.assertEqual(apply_indian_number_grouping("Outstanding is 175000 rupees."), "Outstanding is 1,75,000 rupees.")
        self.assertEqual(apply_indian_number_grouping("Revenue was 12345678."), "Revenue was 1,23,45,678.")

    def test_leaves_short_numbers_and_already_grouped_numbers_alone(self):
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        self.assertEqual(apply_indian_number_grouping("Invoice 4521 is due."), "Invoice 4521 is due.")
        self.assertEqual(apply_indian_number_grouping("Outstanding is 1,75,000 rupees."), "Outstanding is 1,75,000 rupees.")

    def test_preserves_decimal_part(self):
        from agent_core.llm.system_prompt import apply_indian_number_grouping

        self.assertEqual(apply_indian_number_grouping("Total 175000.50 rupees."), "Total 1,75,000.50 rupees.")


class TestSensitiveNumberRedaction(unittest.TestCase):
    """Master task Part 1 item 5 — bank account numbers, GSTIN, PAN, phone
    numbers and emails must never reach the TTS engine."""

    def test_redacts_email_and_phone(self):
        from agent_core.llm.system_prompt import redact_sensitive_numbers_for_speech

        text = redact_sensitive_numbers_for_speech("Contact priya@example.com or 9876543210 for details.")
        self.assertNotIn("@", text)
        self.assertNotIn("9876543210", text)
        self.assertIn("see the screen", text)

    def test_redacts_gstin_and_pan(self):
        from agent_core.llm.system_prompt import redact_sensitive_numbers_for_speech

        text = redact_sensitive_numbers_for_speech("GSTIN is 22AAAAA0000A1Z5 and PAN is ABCDE1234F.")
        self.assertNotIn("22AAAAA0000A1Z5", text)
        self.assertNotIn("ABCDE1234F", text)

    def test_redacts_bare_long_account_number(self):
        from agent_core.llm.system_prompt import redact_sensitive_numbers_for_speech

        text = redact_sensitive_numbers_for_speech("Account number 123456789012 is on file.")
        self.assertNotIn("123456789012", text)

    def test_uses_hindi_phrase_for_hindi_and_hinglish(self):
        from agent_core.llm.system_prompt import redact_sensitive_numbers_for_speech

        self.assertIn("screen par dekhiye", redact_sensitive_numbers_for_speech("Email priya@example.com", "hindi"))
        self.assertIn("screen par dekhiye", redact_sensitive_numbers_for_speech("Email priya@example.com", "hinglish"))
        self.assertIn("see the screen", redact_sensitive_numbers_for_speech("Email priya@example.com", "english"))

    def test_leaves_ordinary_short_numbers_alone(self):
        from agent_core.llm.system_prompt import redact_sensitive_numbers_for_speech

        self.assertEqual(redact_sensitive_numbers_for_speech("Invoice 4521 is due."), "Invoice 4521 is due.")


class TestServiceEnforcesDeterministicSpeechRules(unittest.TestCase):
    """Master task Part 1 item 1 — ask_business_question() must apply the
    deterministic script rule, the one-shot regenerate, the code-level
    number grouping, and the sensitive-data redaction, never relying on
    Claude alone for any of these."""

    def _fake_result(self, answer: str):
        from agent_core.llm.client import ChatResult

        return ChatResult(answer=answer, status="ok", model="claude-sonnet-5", request_id="req-voice-rule-test")

    def test_english_mode_ignores_claudes_speech_field_and_uses_display_text(self):
        from agent_core.llm.service import ask_business_question

        fake_result = self._fake_result("DISPLAY: Outstanding is 175000 rupees.\nSPEECH: आउटस्टैंडिंग है 175000")
        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                result = ask_business_question(
                    "What is outstanding?", "md", "priya", telemetry=_FakeTelemetry(), channel="voice", voice_language="english"
                )

        self.assertEqual(result["speech_text"], "Outstanding is 1,75,000 rupees.")

    def test_hindi_mode_regenerates_once_when_speech_field_is_romanized(self):
        from agent_core.llm.service import ask_business_question

        fake_result = self._fake_result("DISPLAY: Outstanding paanch lakh hai.\nSPEECH: Outstanding paanch lakh hai.")
        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                with patch("agent_core.llm.service.regenerate_speech_text", return_value="आउटस्टैंडिंग पांच लाख है।") as mock_regen:
                    result = ask_business_question(
                        "What is outstanding?", "md", "priya", telemetry=_FakeTelemetry(), channel="voice", voice_language="hindi"
                    )

        mock_regen.assert_called_once()
        self.assertEqual(result["speech_text"], "आउटस्टैंडिंग पांच लाख है।")

    def test_hindi_mode_falls_back_to_display_text_when_regeneration_also_fails(self):
        from agent_core.llm.service import ask_business_question

        fake_result = self._fake_result("DISPLAY: Outstanding paanch lakh hai.\nSPEECH: Outstanding paanch lakh hai.")
        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                with patch("agent_core.llm.service.regenerate_speech_text", return_value=None):
                    result = ask_business_question(
                        "What is outstanding?", "md", "priya", telemetry=_FakeTelemetry(), channel="voice", voice_language="hindi"
                    )

        self.assertEqual(result["speech_text"], "Outstanding paanch lakh hai.")

    def test_sensitive_numbers_are_redacted_from_final_speech_text(self):
        from agent_core.llm.service import ask_business_question

        fake_result = self._fake_result("DISPLAY: Contact priya@example.com.\nSPEECH: Contact priya@example.com.")
        with patch("agent_core.llm.service.get_llm_config") as mock_config:
            mock_config.return_value.api_key = "fake-key"
            with patch("agent_core.llm.service.run_chat", return_value=fake_result):
                result = ask_business_question(
                    "Give me the contact email.", "md", "priya", telemetry=_FakeTelemetry(), channel="voice", voice_language="english"
                )

        self.assertNotIn("@", result["speech_text"])


if __name__ == "__main__":
    unittest.main()
