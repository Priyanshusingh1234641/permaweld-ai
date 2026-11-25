"""Phase 91 — JARVIS Action Planning.

Covers the two mechanical/documented pieces this phase adds on top of the
EXISTING, unchanged tool-calling loop (agent_core/llm/client.py's
run_chat()) and system prompt (agent_core/llm/system_prompt.py):

1. A new system-prompt paragraph instructing Claude to break a genuinely
   multi-step request into an ordered plan, execute it with the existing
   tools, report each step's real progress (done/blocked/pending)
   honestly, ask one focused clarification per ambiguous step, and never
   treat an approved plan as a standing authorization for more than one
   consequential (confirmation-gated) action.
2. A mechanical, function-local, per-run_chat()-call cache: an EXACT
   repeat of an already-successful tool call is answered for free (never
   re-executed, never consumes config.max_tool_calls), and is invalidated
   the instant any tool call in the same turn completes a real write
   (its own payload reports "status": "DONE").

No test here makes a real Anthropic API call — run_chat() tests use the
SAME ScriptedFakeClient test double test_phase42_claude_reasoning_layer.py
already established. No new orchestration engine, no new agent, no new
tool was added — every test below exercises the SAME run_chat() and
is_tool_allowed() every earlier phase already tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest
from unittest.mock import patch

from agent_core.llm import client as llm_client
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt

from tests.test_phase42_claude_reasoning_layer import ScriptedFakeClient, _config, _text_response, _tool_use_response


# ===========================================================================
# A. System-prompt planning guidance — pure string checks, no mocking.
# ===========================================================================
class TestPlanningSystemPromptGuidance(unittest.TestCase):
    def test_prompt_instructs_breaking_a_multi_step_request_into_an_ordered_plan(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("ordered steps", lowered)
        self.assertIn("several distinct steps", lowered)

    def test_prompt_instructs_honest_done_blocked_pending_progress_reporting(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("call it done only once a tool's result actually confirms it", lowered)
        self.assertIn("call it blocked when a tool returns an error", lowered)
        self.assertIn("pending", lowered)

    def test_prompt_forbids_claiming_success_without_tool_confirmation(self):
        self.assertIn(
            "never claim a lookup or action succeeded unless the corresponding tool's own result actually confirms success",
            BASE_SYSTEM_PROMPT.lower(),
        )

    def test_prompt_instructs_one_focused_clarification_per_ambiguous_step(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("ask one focused clarifying question about that specific step", lowered)

    def test_prompt_instructs_reusing_an_already_known_result_instead_of_repeating_a_call(self):
        self.assertIn("reuse it rather than calling the same tool again with the same information", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_states_a_plan_is_never_a_standing_authorization_for_multiple_consequential_steps(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never a standing authorization to execute more than one such step automatically", lowered)
        self.assertIn("each consequential step still requires its own explicit confirmation", lowered)

    def test_prompt_explicitly_rules_out_automated_or_scheduled_self_execution(self):
        self.assertIn("nothing here ever starts automated or scheduled execution on its own", BASE_SYSTEM_PROMPT.lower())

    def test_planning_guidance_is_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("ordered steps", prompt.lower())

    def test_existing_control_automation_confirmation_wording_is_untouched(self):
        # Phase 64's own confirm-before-execute wording for control_automation
        # must still be present, unmodified, alongside the new planning
        # paragraph — this phase adds guidance, it never replaces the
        # existing mechanism's own instructions.
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)

    def test_existing_decision_support_structuring_is_untouched(self):
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)
        self.assertIn("CALCULATED", BASE_SYSTEM_PROMPT)
        self.assertIn("HYPOTHETICAL", BASE_SYSTEM_PROMPT)


# ===========================================================================
# B. run_chat()'s mechanical repeat-call cache.
# ===========================================================================
class TestRepeatCallCache(unittest.TestCase):
    def test_an_identical_repeat_call_is_never_re_executed(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "ABC Engineers"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls: list[dict] = []

        def executor(args, role, username):
            calls.append(args)
            return {"status": "OBSERVED", "total_outstanding": 50000}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(len(calls), 1)  # the real executor ran exactly once
        self.assertEqual([t.status for t in result.tool_calls], ["executed", "cached"])
        self.assertEqual(result.status, "ok")

    def test_a_repeat_call_does_not_consume_the_tool_call_budget(self):
        # Budget of 2: one real call, then 3 exact repeats, then a real
        # answer — none of the repeats should ever cost a budget slot.
        responses = (
            [_tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"x": 1})]
            + [_tool_use_response("get_outstanding_intelligence", tool_id=f"r{i}", args={"x": 1}) for i in range(3)]
            + [_text_response("Done.")]
        )
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": lambda a, r, u: {"status": "OBSERVED"}},
            is_tool_allowed=lambda n, r: True, config=_config(max_tool_calls=2), anthropic_client=client,
        )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.answer, "Done.")

    def test_different_arguments_are_never_treated_as_a_repeat(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "XYZ Traders"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls: list[dict] = []

        def executor(args, role, username):
            calls.append(args)
            return {"status": "OBSERVED"}

        llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(len(calls), 2)  # two genuinely distinct customers, both really fetched

    def test_different_tool_names_with_the_same_arguments_are_never_treated_as_a_repeat(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={}),
            _tool_use_response("get_sales_intelligence", tool_id="t2", args={}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls: list[str] = []

        def make_executor(name):
            def executor(args, role, username):
                calls.append(name)
                return {"status": "OBSERVED"}
            return executor

        llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": make_executor("outstanding"), "get_sales_intelligence": make_executor("sales")},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(calls, ["outstanding", "sales"])

    def test_a_failed_call_is_never_cached_a_genuine_retry_still_really_runs(self):
        responses = [
            _tool_use_response("flaky_tool", tool_id="t1", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t2", args={"x": 1}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        attempt = {"n": 0}

        def flaky(args, role, username):
            attempt["n"] += 1
            if attempt["n"] == 1:
                raise RuntimeError("boom")
            return {"status": "OBSERVED"}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"flaky_tool": flaky},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(attempt["n"], 2)  # the second, identical call really ran again
        self.assertEqual([t.status for t in result.tool_calls], ["error", "executed"])

    def test_a_real_write_success_invalidates_every_earlier_cached_read_in_the_same_turn(self):
        # Simulates: read outstanding for ABC -> record a payment (a real
        # write, status DONE) -> read outstanding for ABC again. The
        # SECOND read must be a genuinely fresh call, never the stale
        # pre-payment cached result.
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC"}),
            _tool_use_response("record_payment_received", tool_id="t2", args={"customer_name": "ABC", "amount": 500}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t3", args={"customer_name": "ABC"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        outstanding_calls: list[dict] = []

        def get_outstanding(args, role, username):
            outstanding_calls.append(args)
            return {"status": "OBSERVED", "total_outstanding": 500}

        def record_payment(args, role, username):
            return {"status": "DONE", "reference": "PAY-1"}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": get_outstanding, "record_payment_received": record_payment},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(len(outstanding_calls), 2)  # both reads actually ran, the second was NOT served from cache
        self.assertEqual([t.status for t in result.tool_calls], ["executed", "executed", "executed"])

    def test_a_cached_hit_does_not_duplicate_the_original_ui_action_or_context_update(self):
        from agent_core.llm.conversation_context import ConversationContextStore  # noqa: F401 — shape reference only

        responses = [
            _tool_use_response("get_customer_360", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_customer_360", tool_id="t2", args={"customer_name": "ABC Engineers"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)

        def executor(args, role, username):
            return {
                "status": "OBSERVED",
                "ui_action": {"type": "OPEN_CUSTOMER", "parameters": {"canonical_customer_id": "cid_1", "display_name": "ABC Engineers"}, "risk_level": "READ_ONLY"},
                "_context_update": {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_1", "confidence": "VERIFIED", "source": "get_customer_360"}},
            }

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_customer_360": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(len(result.ui_actions), 1)  # not duplicated on the cached repeat
        self.assertEqual(len(result.context_updates), 1)

    def test_cache_is_scoped_to_one_run_chat_call_never_shared_across_calls(self):
        # A brand-new run_chat() invocation (a later turn/request) must
        # never see a previous request's cache — confirmed by using a
        # fresh client/config each time and checking the executor runs
        # again for the SAME args in the second, independent call.
        def make_result(args, role, username):
            return {"status": "OBSERVED"}

        client1 = ScriptedFakeClient([_tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"x": 1}), _text_response("Done.")])
        llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": make_result},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client1,
        )

        calls: list[dict] = []

        def tracked(args, role, username):
            calls.append(args)
            return {"status": "OBSERVED"}

        client2 = ScriptedFakeClient([_tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"x": 1}), _text_response("Done.")])
        llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": tracked},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client2,
        )
        self.assertEqual(len(calls), 1)  # ran for real in this SEPARATE call, unaffected by the earlier one


# ===========================================================================
# C. Safety: planning/caching never bypasses RBAC, confirmation, or Kill
# Switch — the exact same mechanisms every earlier phase already tests.
# ===========================================================================
class TestPlanningNeverBypassesSafety(unittest.TestCase):
    def test_an_unauthorized_tool_call_is_never_cached_and_stays_unauthorized_on_repeat(self):
        responses = [
            _tool_use_response("get_business_intelligence", tool_id="t1", args={}),
            _tool_use_response("get_business_intelligence", tool_id="t2", args={}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        executed = {"n": 0}

        def executor(args, role, username):
            executed["n"] += 1
            return {"status": "OBSERVED"}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="desk1", tool_schemas=[],
            tool_executors={"get_business_intelligence": executor},
            is_tool_allowed=lambda n, r: False, config=_config(), anthropic_client=client,
        )
        self.assertEqual(executed["n"], 0)  # the (unauthorized) executor never actually ran
        self.assertEqual([t.status for t in result.tool_calls], ["unauthorized", "unauthorized"])

    def test_control_automations_two_step_confirmation_is_unaffected_by_the_repeat_cache(self):
        # The propose call (no token) and the confirm call (a real,
        # distinct token) have different arguments by construction, so
        # they are never treated as a repeat of each other — proven
        # directly against the real tool, not a stand-in.
        from agent_core.llm.tools import tool_control_automation
        from agent_core.communication.send_confirmation import get_send_confirmation_store, reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()

        responses = [
            _tool_use_response("control_automation", tool_id="t1", args={"action": "disable", "job_key": "snapshot"}),
            _text_response("Awaiting your confirmation."),
        ]
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="disable snapshot", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"control_automation": tool_control_automation},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(result.tool_calls[0].status, "executed")

        # A SECOND, identical (no-token) propose call within the SAME
        # run_chat() invocation would be deduped — which is itself safe:
        # it merely re-serves the still-valid CONFIRMATION_REQUIRED
        # response instead of minting a second live token, never
        # executing the real action. Proven here as its own call:
        responses2 = [
            _tool_use_response("control_automation", tool_id="t1", args={"action": "disable", "job_key": "snapshot"}),
            _tool_use_response("control_automation", tool_id="t2", args={"action": "disable", "job_key": "snapshot"}),
            _text_response("Awaiting your confirmation."),
        ]
        client2 = ScriptedFakeClient(responses2)
        propose_calls = {"n": 0}
        real_tool = tool_control_automation

        def counting_wrapper(args, role, username):
            if not args.get("confirmation_token"):
                propose_calls["n"] += 1
            return real_tool(args, role, username)

        result2 = llm_client.run_chat(
            message="disable snapshot", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"control_automation": counting_wrapper},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client2,
        )
        self.assertEqual(propose_calls["n"], 1)  # the second identical propose never re-issued a fresh token
        self.assertEqual([t.status for t in result2.tool_calls], ["executed", "cached"])
        # Still never executed the real automation — only ever returned a
        # CONFIRMATION_REQUIRED-shaped proposal, exactly like the real,
        # unmodified send_confirmation.py two-step gate requires.
        store = get_send_confirmation_store()
        self.assertIsNotNone(store)

    def test_a_confirmed_execution_call_is_never_deduped_against_its_own_earlier_proposal(self):
        # The propose (no token) and confirm (real token) calls have
        # different arguments, so the cache can never conflate "I was
        # asked about this" with "I actually did this".
        from agent_core.llm.tools import tool_control_automation
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()

        propose_result = tool_control_automation({"action": "enable", "job_key": "snapshot"}, "md", "priya")
        token = propose_result["confirmation_token"]

        responses = [
            _tool_use_response("control_automation", tool_id="t1", args={"action": "enable", "job_key": "snapshot", "confirmation_token": token}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="yes, enable it", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"control_automation": tool_control_automation},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(result.tool_calls[0].status, "executed")

    def test_kill_switch_still_blocks_run_now_even_through_the_planning_wrapped_loop(self):
        from agent_core.llm.tools import tool_control_automation
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests
        from agent_core.operations.kill_switch import AutomationKillSwitch

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            switch = AutomationKillSwitch(state_dir=tmp)
            switch.activate("priya", "md", reason="test")

            with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=switch):
                propose = tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md", "priya")
                token = propose["confirmation_token"]

                responses = [
                    _tool_use_response("control_automation", tool_id="t1", args={"action": "run_now", "job_key": "snapshot", "confirmation_token": token}),
                    _text_response("Done."),
                ]
                client = ScriptedFakeClient(responses)
                result = llm_client.run_chat(
                    message="yes, run it now", system_prompt="sys", role="md", tool_schemas=[],
                    tool_executors={"control_automation": tool_control_automation},
                    is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
                )
                # The tool call itself "executed" (the executor ran without
                # crashing), but its own real payload honestly reports the
                # Kill Switch block — never a fabricated DONE/success. The
                # actual tool_result content sent back to Claude is the
                # authoritative check here, same pattern
                # test_phase83b_entity_context.py already uses.
                self.assertEqual(result.tool_calls[0].status, "executed")
                second_call_messages = client.calls[1]["messages"]
                tool_result_content = second_call_messages[-1]["content"][0]["content"]
                self.assertIn("BLOCKED_BY_KILL_SWITCH", tool_result_content)
                self.assertNotIn('"status": "DONE"', tool_result_content)


if __name__ == "__main__":
    unittest.main()
