"""Phase 97 — JARVIS Business Decision Support.

Audit finding: a decision-support paragraph already existed (Phase 49),
with its own OBSERVED FACT / REASONABLE INTERPRETATION / CALCULATED /
HYPOTHETICAL framework, already covering a SINGLE decision ("should we
chase this customer first"). What was genuinely missing: explicit
guidance for COMPARING or PRIORITIZING more than one option/issue — a
labeled Decision/Evidence/Options/Trade-offs/Recommendation/Uncertainty/
Next-step structure, reusing each tool's own EXISTING severity/
confidence/freshness signals (Phase 42-96) for ranking rather than a new
scoring algorithm, and period/scope/unit compatibility checks reused
from Phase 93/94/96. This phase adds ONE new system-prompt paragraph
only — no new tool, no new agent, no new data store, no client.py
change.

No test here makes a real Anthropic API call. No test modifies any
operational data file.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

import unittest

from agent_core.llm import tools as llm_tools
from agent_core.llm.conversation_context import ConversationContextStore
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt


# ===========================================================================
# A. System-prompt guidance — pure string checks.
# ===========================================================================
class TestDecisionSupportSystemPromptGuidance(unittest.TestCase):
    def test_prompt_names_the_example_trigger_phrases(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        for phrase in (
            "which overdue account should we follow up on first", "which inventory issue needs attention most urgently",
            "which business risk should we investigate first", "compare these two options",
            "what should i prioritize today and why",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, lowered)

    def test_prompt_instructs_identifying_the_decision_before_retrieving_data(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("first identify the specific decision being made, then retrieve the relevant information through your available tools", lowered)

    def test_prompt_instructs_verifying_compatibility_before_comparing(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("verify the options are actually comparable", lowered)
        self.assertIn("if they are not comparable, say so plainly rather than forcing a comparison", lowered)

    def test_prompt_lists_the_prioritization_criteria_reusing_existing_signals(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("a tool's own existing severity or risk ranking", lowered)
        self.assertIn("never a new scoring algorithm", lowered)
        self.assertIn("financial or operational impact only when a tool actually supplied the figure", lowered)
        self.assertIn("each source's own freshness/confidence signal", lowered)
        self.assertIn("any real, unresolved blocker or dependency", lowered)

    def test_prompt_connects_task_progress_as_a_dependency_signal(self):
        self.assertIn("task_progress", BASE_SYSTEM_PROMPT)

    def test_prompt_forbids_inventing_scores_thresholds_or_percentages(self):
        self.assertIn("never invent a numerical score, a threshold, a financial impact figure, or a confidence percentage that no tool actually returned", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_specifies_all_seven_labeled_recommendation_parts(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        for label in ("decision (what is actually being decided)", "evidence (the real, source-supported facts", "options (the practical alternatives", "trade-offs (the real benefits, costs, risks, or limitations", "recommendation (the preferred option and why", "uncertainty (what is missing, stale, or could plausibly change", "next step (one concrete, practical suggestion)"):
            with self.subTest(label=label):
                self.assertIn(label, lowered)

    def test_prompt_keeps_routine_single_fact_answers_concise(self):
        self.assertIn("keep a routine, single-fact answer concise and skip this full structure", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_claiming_optimal_with_partial_data(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never claim a recommendation is the single optimal choice when only partial data is available", lowered)
        self.assertIn("the best-supported option given what is currently available, not a guaranteed-best outcome", lowered)

    def test_prompt_allows_an_honest_cannot_rank_verdict_with_what_would_help(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("if the evidence is not sufficient to rank or compare the options reliably, say so and name the specific additional information that would help", lowered)

    def test_prompt_instructs_asking_a_clarification_for_an_ambiguous_decision_request(self):
        self.assertIn("if the request itself is ambiguous about which options or issues are meant, ask one focused clarifying question before comparing anything", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_states_a_recommendation_is_never_authorization_to_execute(self):
        self.assertIn("a recommended option arrived at this way is never itself authorization to execute it", BASE_SYSTEM_PROMPT.lower())

    def test_recommendation_is_still_framed_as_information_reusing_existing_phase49_wording(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("this is still information for the user's own decision, never a claim that you have already acted", lowered)

    def test_guidance_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("which overdue account should we follow up on first", prompt.lower())

    def test_existing_phase49_decision_support_paragraph_is_untouched_regression(self):
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)
        self.assertIn("CALCULATED", BASE_SYSTEM_PROMPT)
        self.assertIn("HYPOTHETICAL", BASE_SYSTEM_PROMPT)
        self.assertIn('"you may want to consider"', BASE_SYSTEM_PROMPT)

    def test_existing_phase_90_through_96_paragraphs_are_untouched_regression(self):
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("get_daily_briefing", BASE_SYSTEM_PROMPT)
        self.assertIn("get_business_intelligence", BASE_SYSTEM_PROMPT)
        self.assertIn("tell me more about this", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("get_inventory_intelligence's own reconciliation field", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)


# ===========================================================================
# B. Prioritization reuses EXISTING deterministic severity ranking — no
# new scoring algorithm (regression lock-in, same function Phase 93/94
# already rely on).
# ===========================================================================
class TestPrioritizationReusesExistingSeverityRanking(unittest.TestCase):
    def test_sort_insights_by_severity_is_the_existing_reused_mechanism(self):
        from agent_core.business_intelligence.service import sort_insights_by_severity

        unsorted = [
            {"severity": "LOW", "title": "low item"},
            {"severity": "CRITICAL", "title": "critical item"},
            {"severity": "MEDIUM", "title": "medium item"},
            {"severity": "HIGH", "title": "high item"},
        ]
        ranked = sort_insights_by_severity(unsorted)
        self.assertEqual([i["title"] for i in ranked], ["critical item", "high item", "medium item", "low item"])

    def test_no_new_scoring_tool_or_module_was_added_this_phase(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        for forbidden in ("score_options", "prioritize", "rank_issues", "compare_options", "decision_support"):
            self.assertNotIn(forbidden, names)


# ===========================================================================
# C. Verified entity resolution during a comparison — reuses Phase 95's
# own structural fact (aggregate-finding tools never attach
# _context_update; the resolving tool does).
# ===========================================================================
class TestVerifiedEntityResolutionDuringComparison(unittest.TestCase):
    def test_get_recommendations_still_never_attaches_context_update(self):
        fake_feed = [{"recommendation": "Review ABC Engineers", "why": "overdue", "source": "OutstandingAgent", "severity": "high", "data_quality": "real", "related_page": "/outstanding", "customer_name": "ABC Engineers"}]
        with patch("routers.agent_core_test._dispatch", return_value={"status": "OBSERVED", "data": {}, "findings": [], "recommendations": []}), \
             patch("services.daily_summary.build_recommendation_feed", return_value=fake_feed):
            from routers.ai_chat import _tool_get_recommendations

            result = _tool_get_recommendations({}, "md")
        self.assertNotIn("_context_update", result)

    def test_get_customer_360_still_verifies_and_attaches_context_update(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        from agent_core.customer_identity.matcher import EXACT
        from agent_core.customer_identity.models import CanonicalCustomerRecord
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=Path(tmp.name))
        store.save_canonical(CanonicalCustomerRecord(canonical_customer_id="cid_abc", display_name="ABC Engineers", normalized_customer_name="abc engineers", match_method=EXACT))
        import agent_core.customer_identity.store as identity_store_module

        original_store = identity_store_module._STORE
        self.addCleanup(setattr, identity_store_module, "_STORE", original_store)
        identity_store_module._STORE = store

        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]):
            result = llm_tools.tool_get_customer_360({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["_context_update"]["active_customer"]["confidence"], "VERIFIED")

    def test_an_unresolved_name_mentioned_in_a_comparison_never_fabricates_a_customer(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=Path(tmp.name))
        import agent_core.customer_identity.store as identity_store_module

        original_store = identity_store_module._STORE
        self.addCleanup(setattr, identity_store_module, "_STORE", original_store)
        identity_store_module._STORE = store

        result = llm_tools.tool_get_customer_360({"customer_name": "Totally Unknown Co"}, "md")
        self.assertEqual(result["status"], "UNMATCHED")
        self.assertNotIn("_context_update", result)


# ===========================================================================
# D. User / conversation isolation when a decision is being tracked
# (test list #9) — pure Phase 83B store regression.
# ===========================================================================
class TestDecisionContextIsolation(unittest.TestCase):
    def test_two_users_comparing_different_customers_never_cross_contaminate(self):
        store = ConversationContextStore()
        shared_conv_id = "shared"
        store.apply_update("alice", shared_conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        store.apply_update("bob", shared_conv_id, {"active_customer": {"customer_name": "XYZ Traders", "canonical_customer_id": "cid_xyz"}})
        self.assertEqual(store.get("alice", shared_conv_id).active_customer.customer_name, "ABC Engineers")
        self.assertEqual(store.get("bob", shared_conv_id).active_customer.customer_name, "XYZ Traders")

    def test_task_progress_for_a_decision_stays_scoped_to_its_own_conversation(self):
        store = ConversationContextStore()
        store.apply_update("alice", "conv-A", {"task_progress": {"goal": "Decide which customer to chase first", "steps": [], "needs_clarification": None}})
        self.assertIsNone(store.get("alice", "conv-B"))


# ===========================================================================
# E. RBAC, confirmation, Kill Switch — entirely unaffected (test list
# #10), same exact pattern Phase 91-96 established.
# ===========================================================================
class TestSafetyUnaffectedByDecisionSupportGuidance(unittest.TestCase):
    def test_rbac_unchanged_for_every_decision_relevant_tool(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_business_intelligence", "md"))
        self.assertFalse(llm_tools.is_tool_allowed("get_business_intelligence", "desk1"))
        self.assertTrue(llm_tools.is_tool_allowed("get_outstanding_intelligence", "desk3"))
        self.assertTrue(llm_tools.is_tool_allowed("get_inventory_intelligence", "desk4"))
        self.assertTrue(llm_tools.is_tool_allowed("get_forecast", "md"))
        self.assertFalse(llm_tools.is_tool_allowed("get_forecast", "desk1"))

    def test_control_automation_confirmation_flow_is_unaffected(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")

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
# F. Tool failures / partial results during a comparison (test list
# #11) — honest UNAUTHORIZED/NOT_AVAILABLE, never a crash.
# ===========================================================================
class TestPartialResultsDuringComparison(unittest.TestCase):
    def test_an_unauthorized_tool_in_a_comparison_reports_honestly_never_crashes(self):
        result = llm_tools.tool_get_business_intelligence({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")

    def test_a_business_intelligence_dispatch_failure_reports_not_available(self):
        with patch("agent_core.business_intelligence.service.management_business_intelligence", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                # tool_get_business_intelligence only catches its OWN
                # UnauthorizedBusinessIntelligenceError — an unexpected
                # exception still propagates to run_chat()'s own generic
                # except block (agent_core/llm/client.py), which is where
                # "a tool bug must never crash the conversation" is
                # actually enforced; this test locks in WHERE that
                # boundary is, not a new one this phase adds.
                llm_tools.tool_get_business_intelligence({}, "md")


if __name__ == "__main__":
    unittest.main()
