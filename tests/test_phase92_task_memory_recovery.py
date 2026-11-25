"""Phase 92 — JARVIS Task Memory & Recovery.

Covers the three pieces this phase adds, all reusing EXISTING
infrastructure (no new engine, no new store, no new persistence):

1. TaskStep/TaskProgress on the SAME Phase 83B ConversationContext
   (agent_core/llm/conversation_context.py) — same (username,
   conversation_id) scoping, TTL, and capacity limits as
   active_customer/active_document already use.
2. The new record_task_progress tool (agent_core/llm/tools.py) — pure
   bookkeeping, attaches a "_context_update" exactly like every other
   context-writing tool already does; no new popping mechanism in
   agent_core/llm/client.py.
3. run_chat()'s new, mechanical, function-local retry-limit (Phase 91's
   sibling mechanism) — an identical FAILING call is refused after
   MAX_IDENTICAL_TOOL_FAILURES attempts, never consuming the tool-call
   budget, and is entirely independent of (never conflicts with) Phase
   91's success-dedup cache.

No test here makes a real Anthropic API call — run_chat() tests use the
SAME ScriptedFakeClient test double every earlier phase's tests already
use.
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

from core import config  # noqa: F401 — loads .env (ANTHROPIC_API_KEY) as a side effect; without
# this, ask_business_question() short-circuits to "unavailable" before ever calling the
# (patched) run_chat() — same fix test_phase90_screen_aware_jarvis.py already needed.

import unittest

from agent_core.llm import client as llm_client
from agent_core.llm import tools as llm_tools
from agent_core.llm.client import ChatResult, ToolCallRecord
from agent_core.llm.conversation_context import (
    MAX_TASK_STEPS,
    ConversationContextStore,
    TaskProgress,
    TaskStep,
)
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt

from tests.test_phase42_claude_reasoning_layer import ScriptedFakeClient, _config, _text_response, _tool_use_response


def _conv_id() -> str:
    return f"test_{uuid.uuid4().hex}"


# ===========================================================================
# A. TaskStep/TaskProgress on ConversationContextStore — pure, no mocking.
# Covers test list items #1 (step tracking), #7 (isolation), #8 (missing/
# expired context).
# ===========================================================================
class TestTaskProgressStore(unittest.TestCase):
    def setUp(self):
        self.store = ConversationContextStore()
        self.username = "alice"
        self.conv_id = _conv_id()

    def _apply(self, goal="Chase overdue outstanding for ABC and XYZ", steps=None, needs_clarification=None):
        update = {"task_progress": {"goal": goal, "steps": steps or [], "needs_clarification": needs_clarification}}
        self.store.apply_update(self.username, self.conv_id, update)
        return self.store.get(self.username, self.conv_id)

    def test_a_valid_update_with_mixed_step_statuses_is_stored_correctly(self):
        ctx = self._apply(steps=[
            {"description": "Look up ABC's outstanding", "status": "completed"},
            {"description": "Look up XYZ's outstanding", "status": "pending"},
            {"description": "Record ABC's payment", "status": "blocked", "note": "waiting on amount"},
            {"description": "Email XYZ's reminder", "status": "failed", "note": "no email tool available"},
        ])
        statuses = [s.status for s in ctx.task_progress.steps]
        self.assertEqual(statuses, ["completed", "pending", "blocked", "failed"])
        self.assertEqual(ctx.task_progress.steps[2].note, "waiting on amount")

    def test_a_step_with_an_invalid_status_discards_the_whole_update_never_partially_applies(self):
        self._apply(steps=[{"description": "A real step", "status": "completed"}])
        # A second, malformed update (bad status) must leave the FIRST
        # valid task_progress completely untouched — never half-applied.
        self.store.apply_update(self.username, self.conv_id, {"task_progress": {"goal": "A new broken goal", "steps": [{"description": "x", "status": "not-a-real-status"}]}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertEqual(ctx.task_progress.goal, "Chase overdue outstanding for ABC and XYZ")
        self.assertEqual(len(ctx.task_progress.steps), 1)

    def test_a_step_missing_a_description_discards_the_whole_update(self):
        self._apply()
        self.store.apply_update(self.username, self.conv_id, {"task_progress": {"goal": "Broken", "steps": [{"status": "pending"}]}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertEqual(ctx.task_progress.goal, "Chase overdue outstanding for ABC and XYZ")

    def test_an_update_with_no_goal_at_all_is_silently_ignored(self):
        self.store.apply_update(self.username, self.conv_id, {"task_progress": {"steps": []}})
        ctx = self.store.get(self.username, self.conv_id)
        # Mirrors active_customer/active_document's own "an update with no
        # valid value for this field leaves it untouched" convention — a
        # context entry may still exist (any update creates one), but
        # task_progress itself was never set.
        self.assertIsNone(ctx.task_progress)

    def test_a_later_update_replaces_the_task_wholesale_never_merges(self):
        self._apply(goal="Task A", steps=[{"description": "step 1", "status": "completed"}, {"description": "step 2", "status": "pending"}])
        ctx = self._apply(goal="Task B", steps=[{"description": "only step", "status": "pending"}])
        self.assertEqual(ctx.task_progress.goal, "Task B")
        self.assertEqual(len(ctx.task_progress.steps), 1)

    def test_needs_clarification_is_stored_and_can_be_cleared_on_a_later_update(self):
        ctx = self._apply(needs_clarification="Which invoice amount?")
        self.assertEqual(ctx.task_progress.needs_clarification, "Which invoice amount?")
        ctx2 = self._apply(needs_clarification=None)
        self.assertIsNone(ctx2.task_progress.needs_clarification)

    def test_text_fields_are_truncated_never_stored_unbounded(self):
        ctx = self._apply(goal="x" * 10000, steps=[{"description": "y" * 10000, "status": "pending", "note": "z" * 10000}])
        self.assertLessEqual(len(ctx.task_progress.goal), 300)
        self.assertLessEqual(len(ctx.task_progress.steps[0].description), 300)
        self.assertLessEqual(len(ctx.task_progress.steps[0].note), 300)

    def test_more_than_the_max_steps_is_truncated_never_unbounded(self):
        many_steps = [{"description": f"step {i}", "status": "pending"} for i in range(MAX_TASK_STEPS + 10)]
        ctx = self._apply(steps=many_steps)
        self.assertEqual(len(ctx.task_progress.steps), MAX_TASK_STEPS)

    def test_task_progress_is_included_in_the_snapshot(self):
        ctx = self._apply()
        snap = ctx.snapshot()
        self.assertIn("task_progress", snap)
        self.assertEqual(snap["task_progress"]["goal"], "Chase overdue outstanding for ABC and XYZ")

    def test_snapshot_task_progress_is_none_when_nothing_was_ever_recorded(self):
        self.store.apply_update(self.username, self.conv_id, {"active_view": "outstanding"})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertIsNone(ctx.snapshot()["task_progress"])

    # --- isolation (test list #7) ---
    def test_two_different_usernames_never_share_task_progress(self):
        shared_conv_id = _conv_id()
        self.store.apply_update("alice", shared_conv_id, {"task_progress": {"goal": "Alice's task", "steps": []}})
        self.store.apply_update("bob", shared_conv_id, {"task_progress": {"goal": "Bob's task", "steps": []}})
        alice_ctx = self.store.get("alice", shared_conv_id)
        bob_ctx = self.store.get("bob", shared_conv_id)
        self.assertEqual(alice_ctx.task_progress.goal, "Alice's task")
        self.assertEqual(bob_ctx.task_progress.goal, "Bob's task")

    def test_two_different_conversations_for_the_same_user_never_share_task_progress(self):
        self.store.apply_update(self.username, "conv-A", {"task_progress": {"goal": "Task A", "steps": []}})
        ctx_b = self.store.get(self.username, "conv-B")
        self.assertIsNone(ctx_b)

    # --- missing/expired context (test list #8) ---
    def test_missing_conversation_id_returns_none_gracefully(self):
        self.assertIsNone(self.store.get(self.username, None))

    def test_task_progress_expires_with_the_rest_of_the_context_after_its_ttl(self):
        import agent_core.llm.conversation_context as cc

        self._apply()
        key = self.store._key(self.username, self.conv_id)
        self.store._contexts[key].touched_at -= cc.CONTEXT_TTL_SECONDS + 1
        self.assertIsNone(self.store.get(self.username, self.conv_id))


# ===========================================================================
# B. tool_record_task_progress — pure, no mocking except RBAC lookups.
# ===========================================================================
class TestRecordTaskProgressTool(unittest.TestCase):
    def test_a_well_formed_call_is_recorded_and_attaches_a_context_update(self):
        result = llm_tools.tool_record_task_progress(
            {"goal": "Chase ABC's overdue outstanding", "steps": [{"description": "Look up outstanding", "status": "completed"}]},
            "md",
        )
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual(result["_context_update"]["task_progress"]["goal"], "Chase ABC's overdue outstanding")

    def test_missing_goal_is_rejected_as_invalid(self):
        result = llm_tools.tool_record_task_progress({"steps": []}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")
        self.assertNotIn("_context_update", result)

    def test_an_empty_goal_string_is_rejected(self):
        result = llm_tools.tool_record_task_progress({"goal": "   "}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_a_step_with_an_invalid_status_is_rejected(self):
        result = llm_tools.tool_record_task_progress({"goal": "x", "steps": [{"description": "a step", "status": "done"}]}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")
        self.assertNotIn("_context_update", result)

    def test_steps_must_be_a_list(self):
        result = llm_tools.tool_record_task_progress({"goal": "x", "steps": "not-a-list"}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_never_attaches_a_ui_action_pure_bookkeeping_only(self):
        result = llm_tools.tool_record_task_progress({"goal": "x", "steps": []}, "md")
        self.assertNotIn("ui_action", result)

    def test_this_tool_never_itself_verifies_truth_it_only_records_what_it_is_told(self):
        # Documents the trust boundary explicitly (test list #5 — "no false
        # completion claims"): this tool has no way to check whether a
        # step marked "completed" really happened — that guarantee lives
        # entirely in system_prompt.py's instruction, never here.
        result = llm_tools.tool_record_task_progress({"goal": "x", "steps": [{"description": "a step nobody actually did", "status": "completed"}]}, "md")
        self.assertEqual(result["status"], "RECORDED")  # recorded as told, not independently verified

    def test_rbac_allows_every_authenticated_role_pure_bookkeeping_no_business_data(self):
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            with self.subTest(role=role):
                self.assertTrue(llm_tools.is_tool_allowed("record_task_progress", role))

    def test_tool_name_contains_no_forbidden_write_verb(self):
        # Regression guard for the exact Phase 43 collision this phase's
        # own naming had to avoid (see test_phase43_llm_evaluation_security.py).
        forbidden = ("execute", "approve", "reject", "send", "write", "modify", "update", "delete", "merge", "resolve")
        for word in forbidden:
            self.assertNotIn(word, "record_task_progress")

    def test_schema_is_registered_and_requires_goal(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "record_task_progress")
        self.assertEqual(schema["input_schema"]["required"], ["goal"])

    def test_registered_in_the_executor_dispatch_table(self):
        self.assertIs(llm_tools.AGENT_CORE_TOOL_EXECUTORS["record_task_progress"], llm_tools.tool_record_task_progress)


# ===========================================================================
# C. System-prompt guidance — pure string checks.
# ===========================================================================
class TestTaskMemorySystemPromptGuidance(unittest.TestCase):
    def test_prompt_instructs_using_record_task_progress_as_steps_change(self):
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)

    def test_prompt_forbids_claiming_the_overall_task_is_done_while_a_step_is_pending_or_blocked(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never tell the user the overall task is finished while any step you have recorded is still pending or blocked", lowered)

    def test_prompt_instructs_preserving_earlier_progress_after_a_failure(self):
        self.assertIn("keep everything you already completed successfully", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("a later failure never erases or invalidates an earlier real result", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_distinguishes_transient_failures_from_definitive_answers(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never retry a call that already gave you a clear, definitive answer", lowered)

    def test_prompt_explains_the_retry_limit_reached_signal(self):
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("stop retrying that exact call immediately", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_blind_retry_of_an_uncertain_consequential_action(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never automatically retry a consequential (write-capable) action when you are not sure whether it already took effect", lowered)
        self.assertIn("first check with an existing read-only tool whether it actually happened", lowered)

    def test_task_progress_note_surfaces_the_stored_goal_and_steps(self):
        snapshot = {
            "active_customer": None,
            "active_document": None,
            "active_view": None,
            "task_progress": {"goal": "Chase ABC's overdue outstanding", "steps": [{"description": "Look up outstanding", "status": "completed", "note": None}], "needs_clarification": None},
        }
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertIn("Chase ABC's overdue outstanding", prompt)
        self.assertIn("COMPLETED", prompt)
        self.assertIn("Look up outstanding", prompt)

    def test_task_progress_note_surfaces_needs_clarification(self):
        snapshot = {"active_customer": None, "active_document": None, "active_view": None, "task_progress": {"goal": "x", "steps": [], "needs_clarification": "Which invoice amount?"}}
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertIn("Which invoice amount?", prompt)

    def test_task_progress_note_is_absent_when_nothing_was_recorded(self):
        snapshot = {"active_customer": None, "active_document": None, "active_view": None, "task_progress": None}
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertNotIn("previously recorded this task", prompt)

    def test_task_progress_note_is_absent_with_no_snapshot_at_all(self):
        prompt = build_system_prompt("md")
        self.assertNotIn("previously recorded this task", prompt)

    def test_task_progress_note_states_it_is_never_itself_authorization(self):
        snapshot = {"active_customer": None, "active_document": None, "active_view": None, "task_progress": {"goal": "x", "steps": [], "needs_clarification": None}}
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertIn("never itself authorization for", prompt)
        self.assertIn("every consequential (write-capable) step still requires its own explicit confirmation", prompt)

    def test_task_progress_note_instructs_asking_when_the_new_message_does_not_clearly_continue(self):
        snapshot = {"active_customer": None, "active_document": None, "active_view": None, "task_progress": {"goal": "x", "steps": [], "needs_clarification": None}}
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertIn("ask which task they mean rather than assuming", prompt)

    def test_task_progress_note_coexists_with_the_phase83b_active_customer_note(self):
        snapshot = {
            "active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc", "confidence": "VERIFIED", "source": "get_customer_360"},
            "active_document": None,
            "active_view": None,
            "task_progress": {"goal": "Chase ABC's outstanding", "steps": [], "needs_clarification": None},
        }
        prompt = build_system_prompt("md", context_snapshot=snapshot)
        self.assertIn("ABC Engineers", prompt)
        self.assertIn("cid_abc", prompt)
        self.assertIn("Chase ABC's outstanding", prompt)

    def test_task_progress_note_present_for_both_text_and_voice_channels(self):
        snapshot = {"active_customer": None, "active_document": None, "active_view": None, "task_progress": {"goal": "x", "steps": [], "needs_clarification": None}}
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel, context_snapshot=snapshot)
            self.assertIn("previously recorded this task", prompt)


# ===========================================================================
# D. run_chat()'s Phase 92 retry-limit mechanism.
# ===========================================================================
class TestRetryLimit(unittest.TestCase):
    def test_an_identical_failing_call_is_refused_after_the_limit(self):
        responses = [
            _tool_use_response("flaky_tool", tool_id="t1", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t2", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t3", args={"x": 1}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        attempts = {"n": 0}

        def always_fails(args, role, username):
            attempts["n"] += 1
            raise RuntimeError("boom")

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"flaky_tool": always_fails},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(attempts["n"], 2)  # the executor only genuinely ran twice
        self.assertEqual([t.status for t in result.tool_calls], ["error", "error", "retry_limit_reached"])

    def test_a_retry_limited_call_does_not_consume_the_tool_call_budget(self):
        responses = (
            [_tool_use_response("flaky_tool", tool_id=f"t{i}", args={"x": 1}) for i in range(5)]
            + [_text_response("Done.")]
        )
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"flaky_tool": lambda a, r, u: (_ for _ in ()).throw(RuntimeError("boom"))},
            is_tool_allowed=lambda n, r: True, config=_config(max_tool_calls=2), anthropic_client=client,
        )
        # Only the first 2 genuine attempts consumed the budget of 2; the
        # 3 later identical retries were all refused for free, so the
        # loop still reaches a real final answer rather than "limited".
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.answer, "Done.")

    def test_a_different_argument_resets_the_failure_count_never_shares_it(self):
        responses = [
            _tool_use_response("flaky_tool", tool_id="t1", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t2", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t3", args={"x": 2}),  # different args — a fresh call
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        attempts = {"n": 0}

        def always_fails(args, role, username):
            attempts["n"] += 1
            raise RuntimeError("boom")

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"flaky_tool": always_fails},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(attempts["n"], 3)  # x=1 ran twice, x=2 ran once more — never refused
        self.assertEqual([t.status for t in result.tool_calls], ["error", "error", "error"])

    def test_a_later_success_with_the_same_args_clears_the_failure_tally(self):
        responses = [
            _tool_use_response("flaky_tool", tool_id="t1", args={"x": 1}),
            _tool_use_response("flaky_tool", tool_id="t2", args={"x": 1}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        attempts = {"n": 0}

        def fails_once_then_succeeds(args, role, username):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("boom")
            return {"status": "OBSERVED"}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"flaky_tool": fails_once_then_succeeds},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual([t.status for t in result.tool_calls], ["error", "executed"])

    def test_the_retry_limit_mechanism_is_independent_of_the_phase91_success_cache(self):
        # A failing call is never cached by Phase 91 (status != "DONE"
        # logic doesn't even run on an exception) and a cached SUCCESS is
        # never subject to the Phase 92 failure counter — the two
        # mechanisms never collide for the same (tool_name, args) key.
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"x": 1}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"x": 1}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t3", args={"x": 1}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls = {"n": 0}

        def executor(args, role, username):
            calls["n"] += 1
            return {"status": "OBSERVED"}

        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(calls["n"], 1)  # real execution happened once, then cached twice
        self.assertEqual([t.status for t in result.tool_calls], ["executed", "cached", "cached"])


# ===========================================================================
# E. End-to-end: ask_business_question() orchestration with task_progress
# (run_chat() patched directly — same convention test_phase83b/90/91 use).
# Covers test list items #2 (preserve progress after failure), #6 (reuse
# context across turns), #11 (ambiguous follow-up guidance via prompt),
# #12 (accurate reporting is purely a prompt/text concern, nothing new
# returned to the frontend beyond the existing active_context shape).
# ===========================================================================
class TestAskBusinessQuestionTaskProgressOrchestration(unittest.TestCase):
    def setUp(self):
        import agent_core.llm.conversation_context as cc

        self._original_store = cc._store
        self.addCleanup(setattr, cc, "_store", self._original_store)
        cc._store = ConversationContextStore()
        self.username = "alice"
        self.conv_id = _conv_id()

    def _fake_ok_chat_result(self, context_updates=None, tool_calls=None):
        return ChatResult(
            answer="Here is the answer.",
            status="ok",
            tool_calls=tool_calls or [ToolCallRecord(tool_name="some_tool", status="executed", duration_ms=1.0)],
            model="claude-sonnet-5",
            context_updates=context_updates or [],
        )

    def test_a_recorded_task_progress_is_surfaced_into_a_later_turns_system_prompt(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(
            self.username, self.conv_id,
            {"task_progress": {"goal": "Chase ABC's and XYZ's outstanding", "steps": [{"description": "Check ABC", "status": "completed"}, {"description": "Check XYZ", "status": "pending"}], "needs_clarification": None}},
        )
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("continue with the next one", "md", self.username, conversation_id=self.conv_id)
        sent_prompt = mock_run.call_args.kwargs["system_prompt"]
        self.assertIn("Chase ABC's and XYZ's outstanding", sent_prompt)
        self.assertIn("Check XYZ", sent_prompt)

    def test_no_task_progress_note_when_nothing_was_recorded_yet(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        self.assertNotIn("previously recorded this task", mock_run.call_args.kwargs["system_prompt"])

    def test_a_tool_calls_task_progress_context_update_is_applied_after_the_turn(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        update = {"task_progress": {"goal": "Chase ABC's outstanding", "steps": [{"description": "Check ABC", "status": "completed"}], "needs_clarification": None}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[update])):
            result = ask_business_question("Chase ABC's outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.task_progress.goal, "Chase ABC's outstanding")
        self.assertEqual(result["active_context"]["task_progress"]["goal"], "Chase ABC's outstanding")

    def test_a_turn_with_a_tool_failure_never_erases_previously_recorded_task_progress(self):
        # Simulates: task_progress was recorded earlier; a LATER turn's
        # run_chat() produces no context_updates at all (e.g. because the
        # only tool call this turn failed) — the earlier, valid
        # task_progress must survive untouched (test list #2).
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(
            self.username, self.conv_id,
            {"task_progress": {"goal": "Chase ABC's outstanding", "steps": [{"description": "Check ABC", "status": "completed"}], "needs_clarification": None}},
        )
        failing_result = ChatResult(
            answer="That step failed.", status="ok",
            tool_calls=[ToolCallRecord(tool_name="some_tool", status="error", duration_ms=1.0)],
            model="claude-sonnet-5", context_updates=[],
        )
        with patch("agent_core.llm.service.run_chat", return_value=failing_result):
            ask_business_question("Now record the payment.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.task_progress.goal, "Chase ABC's outstanding")
        self.assertEqual(ctx.task_progress.steps[0].status, "completed")

    def test_rbac_is_unaffected_by_task_progress_presence(self):
        from agent_core.llm.tools import is_tool_allowed

        self.assertFalse(is_tool_allowed("get_business_intelligence", "desk1"))
        self.assertTrue(is_tool_allowed("get_business_intelligence", "md"))

    def test_no_conversation_id_means_task_progress_is_never_applied_or_returned(self):
        from agent_core.llm.service import ask_business_question

        update = {"task_progress": {"goal": "x", "steps": [], "needs_clarification": None}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[update])):
            result = ask_business_question("x", "md", self.username, conversation_id=None)
        self.assertIsNone(result["active_context"])


if __name__ == "__main__":
    unittest.main()
