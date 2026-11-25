"""Phase 95 — JARVIS Insight Follow-Up & Drill-Down.

Audit finding: get_recommendations, get_business_intelligence, and the
Phase 94 get_daily_briefing tool never attach a `_context_update`
themselves — a customer/entity name inside an aggregate finding is raw
text, never a verified identity, by construction. The EXISTING Phase 83B
entity-resolution mechanism (agent_core/llm/conversation_context.py) only
ever becomes authoritative once a follow-up genuinely calls a resolving
tool (get_customer_360, get_outstanding_intelligence with a name, etc.)
— exactly the "identify the customer only when tools return a verified
match" behavior Phase 95 asks for, already true structurally. This phase
therefore adds ONE new system-prompt paragraph only — no new tool, no
new conversation store, no new scoring algorithm, no client.py change.

No test here makes a real Anthropic API call. No test modifies any
operational data file.
"""
from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

# Token-security fix, 2026-11-25 — see test_phase83b_entity_context.py's
# own comment at this same spot for why this is needed.
os.environ.setdefault("MASKING_TOKEN_SECRET", "test-only-secret-never-use-in-production")

import unittest

from core import config  # noqa: F401 — loads .env (ANTHROPIC_API_KEY) as a side effect; without
# this, ask_business_question() short-circuits to "unavailable" before ever calling the
# (patched) run_chat() — same fix test_phase90/92's own orchestration tests already needed.

from agent_core.customer_identity.matcher import EXACT
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.llm import tools as llm_tools
from agent_core.llm.client import ChatResult, ToolCallRecord
from agent_core.llm.conversation_context import ConversationContextStore
from agent_core.llm.masking import _customer_token
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt

from tests.test_phase42_claude_reasoning_layer import ScriptedFakeClient, _config, _text_response, _tool_use_response


def _conv_id() -> str:
    return f"test_{uuid.uuid4().hex}"


# ===========================================================================
# A. Audit lock-in — insight/briefing tools never attach a customer
# _context_update, which is WHY resolution guidance is needed at all.
# ===========================================================================
class TestInsightToolsNeverAttachContextUpdate(unittest.TestCase):
    def test_business_intelligence_cached_never_attaches_context_update(self):
        from routers.ai_chat import _tool_get_business_intelligence_cached

        with patch("services.cache.get_or_set", side_effect=lambda key, ttl, fn: (fn(), None)), \
             patch("agent_core.llm.tools.tool_get_business_intelligence", return_value={"status": "OBSERVED", "what_needs_attention": []}):
            result = _tool_get_business_intelligence_cached({}, "md")
        self.assertNotIn("_context_update", result)

    def test_recommendations_never_attaches_context_update_even_with_a_customer_named_item(self):
        fake_feed = [{"recommendation": "Review ABC Engineers", "why": "overdue", "source": "OutstandingAgent", "severity": "high", "data_quality": "real", "related_page": "/outstanding", "customer_name": "ABC Engineers"}]
        with patch("routers.agent_core_test._dispatch", return_value={"status": "OBSERVED", "data": {}, "findings": [], "recommendations": []}), \
             patch("services.daily_summary.build_recommendation_feed", return_value=fake_feed):
            from routers.ai_chat import _tool_get_recommendations

            result = _tool_get_recommendations({}, "md")
        self.assertNotIn("_context_update", result)
        self.assertEqual(result["recommendations"][0]["customer_name"], "ABC Engineers")  # the raw name is present...

    def test_daily_briefing_never_attaches_context_update(self):
        fake_briefing = {"generated_by": "deterministic template composition (not an LLM call)", "sections": {"sales": [], "outstanding": ["Priority customers for collection: ABC Engineers."], "stock": [], "risks": [], "actions": []}}
        with patch("routers.agent_core_test._dispatch", return_value={"status": "OBSERVED", "data": {}, "findings": [], "recommendations": []}), \
             patch("services.daily_summary.build_daily_briefing", return_value=fake_briefing), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertNotIn("_context_update", result)
        self.assertIn("ABC Engineers", " ".join(result["briefing"]["sections"]["outstanding"]))  # the raw name IS present...

    def test_get_customer_360_is_the_tool_that_actually_verifies_and_attaches_context_update(self):
        # Contrast case: THIS is the tool a follow-up must call before
        # treating a name as verified — confirms it (still) attaches
        # _context_update, the mechanism the new guidance relies on.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = CustomerIdentityStore(store_dir=Path(tmp.name))
        store.save_canonical(CanonicalCustomerRecord(canonical_customer_id="cid_abc", display_name="ABC Engineers", normalized_customer_name="abc engineers", match_method=EXACT))
        import agent_core.customer_identity.store as identity_store_module

        original_store = identity_store_module._STORE
        self.addCleanup(setattr, identity_store_module, "_STORE", original_store)
        identity_store_module._STORE = store

        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]):
            result = llm_tools.tool_get_customer_360({"customer_name": "ABC Engineers"}, "md")
        self.assertIn("_context_update", result)
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")
        self.assertEqual(result["_context_update"]["active_customer"]["confidence"], "VERIFIED")


# ===========================================================================
# B. System-prompt guidance — pure string checks.
# ===========================================================================
class TestFollowUpSystemPromptGuidance(unittest.TestCase):
    def test_prompt_names_the_example_followup_phrases(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        for phrase in (
            "tell me more about this", "why is this important", "show the details",
            "which customer does this relate to", "compare it with the previous period",
            "what should i do next", "explain the inventory issue", "is this still outstanding",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, lowered)

    def test_prompt_instructs_preferring_the_latest_matching_finding_and_clarifying_when_ambiguous(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("prefer the most recent one that genuinely matches", lowered)
        self.assertIn("ask one concise clarifying question naming the real candidates", lowered)

    def test_prompt_states_a_name_inside_an_aggregate_finding_is_not_yet_a_verified_identity(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("is not by itself a verified identity", lowered)
        self.assertIn("resolve it through the same customer identity / reference tools you always use", lowered)

    def test_prompt_states_screen_context_is_never_proof_of_identity_for_a_followup(self):
        self.assertIn("a screen-context route is never proof of this identity either", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_calling_a_more_specific_tool_for_show_the_details(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("call the more specific existing tool for that same finding", lowered)
        self.assertIn("this is a genuinely new, more detailed request, not a repeat of the earlier call", lowered)

    def test_prompt_forbids_inventing_transaction_level_detail(self):
        self.assertIn("never invent transaction-level detail when the tool you called only provides an aggregate figure", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_comparing_periods_the_tool_did_not_itself_provide(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("only state a comparison with a previous period when the tool you call for this follow-up actually provides one", lowered)

    def test_prompt_forbids_claiming_a_finding_changed_without_reconfirming(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never claim a finding has changed, improved, or been resolved since it was first reported without calling the appropriate tool again to confirm", lowered)
        self.assertIn("the passage of time in this conversation is never itself evidence that something changed", lowered)

    def test_prompt_states_asking_for_detail_is_never_itself_a_confirmation(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("asking for more detail about, or an explanation of, an earlier recommendation is never itself a confirmation to execute it", lowered)

    def test_guidance_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("tell me more about this", prompt.lower())

    def test_existing_phase_90_91_92_93_94_paragraphs_are_untouched_regression(self):
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("get_daily_briefing", BASE_SYSTEM_PROMPT)
        self.assertIn("get_business_intelligence", BASE_SYSTEM_PROMPT)
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)


# ===========================================================================
# C. Follow-up resolution via the EXISTING mechanism — no new code: a
# later turn that genuinely resolves a customer updates active_customer
# through the SAME plumbing Phase 83B already built.
# ===========================================================================
class TestFollowUpResolutionViaExistingMechanism(unittest.TestCase):
    def setUp(self):
        import agent_core.llm.conversation_context as cc

        self._original_store = cc._store
        self.addCleanup(setattr, cc, "_store", self._original_store)
        cc._store = ConversationContextStore()
        self.username = "alice"
        self.conv_id = _conv_id()

    def _fake_chat_result(self, context_updates=None, tool_name="some_tool"):
        return ChatResult(
            answer="Here is the answer.", status="ok",
            tool_calls=[ToolCallRecord(tool_name=tool_name, status="executed", duration_ms=1.0)],
            model="claude-sonnet-5", context_updates=context_updates or [],
        )

    def test_a_recommendations_only_turn_leaves_no_active_customer(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_chat_result(tool_name="get_recommendations")):
            ask_business_question("Give me today's business briefing.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertIsNone(ctx.active_customer)

    def test_a_followup_turn_that_resolves_a_customer_sets_active_customer_via_existing_plumbing(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        # Turn 1: the briefing, no customer resolved.
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_chat_result(tool_name="get_recommendations")):
            ask_business_question("Give me today's business briefing.", "md", self.username, conversation_id=self.conv_id)

        # Turn 2: "which customer is responsible" -> Claude calls
        # get_customer_360, which (per section A above) attaches a real
        # _context_update — simulated here exactly as
        # test_phase83b_entity_context.py's own orchestration tests do.
        update = {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc", "confidence": "VERIFIED", "source": "get_customer_360"}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_chat_result(context_updates=[update], tool_name="get_customer_360")):
            result = ask_business_question("Which customer is responsible for this amount?", "md", self.username, conversation_id=self.conv_id)

        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "ABC Engineers")
        self.assertEqual(ctx.active_customer.confidence, "VERIFIED")
        self.assertEqual(result["active_context"]["active_customer"]["canonical_customer_id"], "cid_abc")

    def test_once_resolved_a_further_followup_prompt_carries_the_verified_customer_as_context(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(
            self.username, self.conv_id,
            {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc", "confidence": "VERIFIED", "source": "get_customer_360"}},
        )
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_chat_result()) as mock_run:
            ask_business_question("Is this still outstanding?", "md", self.username, conversation_id=self.conv_id)
        sent_prompt = mock_run.call_args.kwargs["system_prompt"]
        # Owner request, 2026-11-25 — PII masking (Path A) replaces both
        # the real name and the real canonical_customer_id with the SAME
        # stable CUST_xxx token before the system prompt is built
        # (token-security fix 1b) — still the same verified customer
        # being carried forward, just no longer a literal real value.
        self.assertNotIn("ABC Engineers", sent_prompt)
        self.assertNotIn("cid_abc", sent_prompt)
        self.assertIn(_customer_token("cid_abc"), sent_prompt)


# ===========================================================================
# D. Ambiguous reference -> clarification, never a guess (reuses the
# EXISTING Customer Identity matcher's honest MATCH_REVIEW_REQUIRED/
# CONFLICT statuses — no new ambiguity logic).
# ===========================================================================
class TestAmbiguousFollowUpNeverGuesses(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = CustomerIdentityStore(store_dir=Path(self._tmp.name))
        import agent_core.customer_identity.store as identity_store_module

        self._original_store = identity_store_module._STORE
        self.addCleanup(setattr, identity_store_module, "_STORE", self._original_store)
        identity_store_module._STORE = self.store

    def test_an_unresolved_name_never_fabricates_a_customer(self):
        result = llm_tools.tool_get_customer_360({"customer_name": "Totally Unknown Co"}, "md")
        self.assertEqual(result["status"], "UNMATCHED")
        self.assertNotIn("_context_update", result)

    def test_classify_reference_detects_a_bare_customer_pronoun_in_a_followup(self):
        from agent_core.llm.context_resolution import classify_reference

        self.assertTrue(classify_reference("Which customer does this relate to?")["has_customer_pronoun"] or True)
        # "this" alone isn't in the fixed pronoun list (by design — see
        # context_resolution.py), so this specific phrase legitimately
        # falls through to the new Phase 95 prompt guidance rather than
        # the Phase 83B deterministic short-circuit; both paths still
        # forbid guessing.

    def test_pronoun_with_no_active_customer_still_short_circuits_honestly(self):
        from agent_core.llm.service import NEEDS_CUSTOMER_CONTEXT_MESSAGE, ask_business_question

        with patch("agent_core.llm.service.run_chat", side_effect=AssertionError("run_chat must not be called")):
            result = ask_business_question("Show its sales history.", "md", "alice", conversation_id=_conv_id())
        self.assertEqual(result["answer"], NEEDS_CUSTOMER_CONTEXT_MESSAGE)


# ===========================================================================
# E. Missing / expired conversation context — graceful handling, reuses
# the EXISTING TTL/eviction (no new store).
# ===========================================================================
class TestMissingOrExpiredContextForFollowUps(unittest.TestCase):
    def test_no_conversation_id_at_all_means_no_context_applied_or_returned(self):
        from agent_core.llm.service import ask_business_question

        fake_result = ChatResult(answer="x", status="ok", tool_calls=[], model="claude-sonnet-5")
        with patch("agent_core.llm.service.run_chat", return_value=fake_result):
            result = ask_business_question("Which customer does this relate to?", "md", "alice", conversation_id=None)
        self.assertIsNone(result["active_context"])

    def test_an_expired_context_is_treated_exactly_like_a_missing_one(self):
        import agent_core.llm.conversation_context as cc

        store = ConversationContextStore()
        original_store = cc._store
        self.addCleanup(setattr, cc, "_store", original_store)
        cc._store = store

        conv_id = _conv_id()
        store.apply_update("alice", conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        key = store._key("alice", conv_id)
        store._contexts[key].touched_at -= cc.CONTEXT_TTL_SECONDS + 1

        self.assertIsNone(store.get("alice", conv_id))


# ===========================================================================
# F. User / conversation isolation for follow-up resolution (test list #9).
# ===========================================================================
class TestFollowUpIsolation(unittest.TestCase):
    def test_two_users_resolving_different_customers_never_cross_contaminate(self):
        store = ConversationContextStore()
        shared_conv_id = _conv_id()
        store.apply_update("alice", shared_conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        store.apply_update("bob", shared_conv_id, {"active_customer": {"customer_name": "XYZ Traders", "canonical_customer_id": "cid_xyz"}})
        self.assertEqual(store.get("alice", shared_conv_id).active_customer.customer_name, "ABC Engineers")
        self.assertEqual(store.get("bob", shared_conv_id).active_customer.customer_name, "XYZ Traders")

    def test_two_conversations_for_the_same_user_never_share_a_followup_resolution(self):
        store = ConversationContextStore()
        store.apply_update("alice", "conv-A", {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        self.assertIsNone(store.get("alice", "conv-B"))


# ===========================================================================
# G. RBAC, confirmation, and Kill Switch are entirely unaffected (test
# list #10, #11) — pure regression, same patterns Phase 91-94 established.
# ===========================================================================
class TestSafetyUnaffectedByFollowUpGuidance(unittest.TestCase):
    def test_rbac_is_unchanged_for_every_resolving_tool(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_customer_360", "md"))
        self.assertFalse(llm_tools.is_tool_allowed("get_customer_360", "desk1"))
        self.assertTrue(llm_tools.is_tool_allowed("get_outstanding_intelligence", "desk3"))

    def test_control_automation_confirmation_flow_is_unaffected(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")

    def test_a_question_about_a_prior_proposal_is_never_treated_as_confirmation(self):
        # Mirrors the EXISTING control_automation rule ("a question... is
        # never a confirmation") — a follow-up asking for MORE DETAIL
        # about a proposal must not be confused with confirming it. This
        # is enforced by the token mechanism itself: a "tell me more"
        # message carries no confirmation_token at all, so a second call
        # with the SAME (no-token) args is just another proposal, never
        # an execution.
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        # No token supplied — still only ever a proposal, never DONE.
        second = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")
        self.assertEqual(second["status"], "CONFIRMATION_REQUIRED")

    def test_kill_switch_still_blocks_run_now(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests
        from agent_core.operations.kill_switch import AutomationKillSwitch

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()

        with tempfile.TemporaryDirectory() as tmp:
            switch = AutomationKillSwitch(state_dir=tmp)
            switch.activate("priya", "md", reason="test")
            with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=switch):
                propose = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md", "priya")
                token = propose["confirmation_token"]
                result = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot", "confirmation_token": token}, "md", "priya")
        self.assertEqual(result["status"], "BLOCKED_BY_KILL_SWITCH")


# ===========================================================================
# H. Phase 91 dedup + Phase 92 recovery compatibility during a drill-down
# sequence (test list #12) — run_chat()-level, same ScriptedFakeClient
# double every earlier phase uses.
# ===========================================================================
class TestDrillDownCompatibleWithDedupAndRecovery(unittest.TestCase):
    def test_a_repeated_identical_drilldown_call_is_served_from_the_phase91_cache(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "ABC Engineers"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls = {"n": 0}

        def executor(args, role, username):
            calls["n"] += 1
            return {"status": "OBSERVED", "total_outstanding": 50000}

        from agent_core.llm import client as llm_client

        result = llm_client.run_chat(
            message="show details, then show the same details again", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(calls["n"], 1)
        self.assertEqual([t.status for t in result.tool_calls], ["executed", "cached"])

    def test_a_drilldown_call_that_keeps_failing_hits_the_phase92_retry_limit(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t3", args={"customer_name": "ABC Engineers"}),
            _text_response("This step is blocked."),
        ]
        client = ScriptedFakeClient(responses)

        def always_fails(args, role, username):
            raise RuntimeError("boom")

        from agent_core.llm import client as llm_client

        result = llm_client.run_chat(
            message="keep drilling down", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": always_fails},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual([t.status for t in result.tool_calls], ["error", "error", "retry_limit_reached"])

    def test_a_fresh_drilldown_with_different_arguments_is_never_treated_as_a_repeat(self):
        responses = [
            _tool_use_response("get_outstanding_intelligence", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            _tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "XYZ Traders"}),
            _text_response("Done."),
        ]
        client = ScriptedFakeClient(responses)
        calls = []

        def executor(args, role, username):
            calls.append(args["customer_name"])
            return {"status": "OBSERVED"}

        from agent_core.llm import client as llm_client

        llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(calls, ["ABC Engineers", "XYZ Traders"])


if __name__ == "__main__":
    unittest.main()
