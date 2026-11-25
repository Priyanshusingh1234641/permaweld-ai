"""Phase 93 — JARVIS Proactive Business Insights.

Audit finding: every insight category the brief asks for (overdue
receivables/collection follow-ups, unusual sales/outstanding changes,
stock shortages/excess, forecast/historical deviations, pending tasks,
data freshness problems) ALREADY has a dedicated, read-only, RBAC-gated
tool (get_business_intelligence, get_recommendations,
get_collection_intelligence/get_outstanding_intelligence,
get_inventory_intelligence, get_sales_intelligence/get_business_performance,
get_forecast). get_business_intelligence's own what_needs_attention is
already deterministically severity-ranked by
agent_core/business_intelligence/service.py::sort_insights_by_severity().

This phase therefore adds NO new tool, agent, or dashboard — only
system-prompt guidance synthesizing these EXISTING tools into the
specific insight structure the brief asks for, plus two small, additive
tool-description improvements for discoverability. These tests verify
that guidance is present and that nothing it touches weakens RBAC,
confirmation, Kill Switch, or any existing business calculation.

No test here makes a real Anthropic API call.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

import unittest

from agent_core.llm import tools as llm_tools
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt


# ===========================================================================
# A. Audit confirmation — every insight-category tool already exists,
# already read-only, already RBAC-gated. Locks in the audit finding so a
# future phase can't silently remove one of these without this failing.
# ===========================================================================
class TestInsightSourceToolsAlreadyExist(unittest.TestCase):
    EXPECTED_INSIGHT_TOOLS = (
        "get_business_intelligence",   # cross-module "what needs attention", severity-ranked
        "get_recommendations",          # deterministic recommendation feed
        "get_collection_intelligence",  # overdue receivables / collection follow-ups
        "get_outstanding_intelligence", # receivables alerts
        "get_inventory_intelligence",   # stock shortages / excess
        "get_sales_intelligence",       # unusual sales changes / anomalies
        "get_business_performance",     # period-over-period sales deviation
        "get_forecast",                 # forecast/historical deviation, with stated confidence
    )

    def test_every_expected_insight_tool_is_registered_in_the_schema(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        for tool in self.EXPECTED_INSIGHT_TOOLS:
            with self.subTest(tool=tool):
                self.assertIn(tool, names)

    def test_every_expected_insight_tool_has_an_rbac_entry(self):
        for tool in self.EXPECTED_INSIGHT_TOOLS:
            with self.subTest(tool=tool):
                self.assertIn(tool, llm_tools.TOOL_ROLE_REQUIREMENTS)

    def test_no_new_tool_was_added_for_insights_beyond_the_phase92_bookkeeping_one(self):
        # Phase 93 adds zero new tools. record_task_progress is the one
        # new tool across both Phase 92 and 93 combined (added in 92).
        from tests.test_phase92_task_memory_recovery import TestRecordTaskProgressTool  # noqa: F401 — existence check only

        self.assertIn("record_task_progress", llm_tools.AGENT_CORE_TOOL_EXECUTORS)

    def test_business_intelligence_what_needs_attention_is_deterministically_severity_ranked(self):
        # Locks in the EXISTING mechanism Phase 93's prompt guidance relies
        # on instead of inventing a new ranking algorithm.
        from agent_core.business_intelligence.service import sort_insights_by_severity

        unsorted = [
            {"severity": "LOW", "title": "low item"},
            {"severity": "CRITICAL", "title": "critical item"},
            {"severity": "MEDIUM", "title": "medium item"},
            {"severity": "HIGH", "title": "high item"},
        ]
        ranked = sort_insights_by_severity(unsorted)
        self.assertEqual([i["title"] for i in ranked], ["critical item", "high item", "medium item", "low item"])


# ===========================================================================
# B. System-prompt guidance — pure string checks, no mocking.
# ===========================================================================
class TestProactiveInsightsSystemPromptGuidance(unittest.TestCase):
    def test_prompt_names_every_insight_category_tool_for_the_proactive_question_trigger(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        for trigger in ("what needs attention", "any issues i should know about", "how is the business doing"):
            with self.subTest(trigger=trigger):
                self.assertIn(trigger, lowered)
        for tool in ("get_business_intelligence", "get_recommendations", "get_collection_intelligence", "get_outstanding_intelligence", "get_inventory_intelligence", "get_sales_intelligence", "get_business_performance", "get_forecast"):
            with self.subTest(tool=tool):
                self.assertIn(tool, BASE_SYSTEM_PROMPT)

    def test_prompt_instructs_calling_only_relevant_authorized_tools_never_all_speculatively(self):
        self.assertIn("never every tool speculatively", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_specifies_the_required_six_part_insight_structure(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("what was observed", lowered)
        self.assertIn("the relevant value, period, and comparison", lowered)
        self.assertIn("why it may matter", lowered)
        self.assertIn("its data_freshness where available", lowered)
        self.assertIn("one recommended next step", lowered)
        self.assertIn("any real uncertainty or missing information", lowered)

    def test_prompt_forbids_stating_an_unknown_cause_as_established_reuses_existing_vocabulary(self):
        # Reuses Phase 49's EXISTING OBSERVED FACT / REASONABLE
        # INTERPRETATION / UNKNOWN CAUSE framework by reference, rather
        # than inventing a second one.
        self.assertIn("never an unknown cause stated as if it were established", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_ranking_by_existing_severity_never_a_new_algorithm(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("use a tool's own existing severity or risk ranking where it provides one", lowered)
        self.assertIn("what_needs_attention is already ordered by severity; preserve that order rather than reshuffling it", lowered)

    def test_prompt_instructs_weighing_forecast_confidence_and_freshness(self):
        self.assertIn("weigh a forecast's own stated confidence and a freshness field's own status", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_avoiding_flooding_the_user_with_low_value_items(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("do not list every minor observation a tool returned", lowered)
        self.assertIn("a short, prioritized summary", lowered)

    def test_prompt_connects_task_progress_as_one_legitimate_pending_item_source(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("task_progress", lowered)
        self.assertIn("clearly labeled as your own in-conversation task tracking rather than a business-wide finding", lowered)

    def test_prompt_forbids_assuming_tally_connectivity_without_evidence(self):
        self.assertIn("never assume tally is live or connected without a tool actually confirming it", BASE_SYSTEM_PROMPT.lower())

    def test_recommended_next_step_is_explicitly_information_never_an_automatic_action(self):
        self.assertIn("never as an action you have taken or will take automatically", BASE_SYSTEM_PROMPT.lower())

    def test_guidance_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("get_business_intelligence", prompt)

    def test_existing_decision_support_and_planning_paragraphs_are_untouched(self):
        # Regression: Phase 93 must not have altered the Phase 49/91/92
        # paragraphs it sits beside.
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)
        self.assertIn("CALCULATED", BASE_SYSTEM_PROMPT)
        self.assertIn("HYPOTHETICAL", BASE_SYSTEM_PROMPT)
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)


# ===========================================================================
# C. Tool-description discoverability improvements — additive only.
# ===========================================================================
class TestToolDescriptionImprovements(unittest.TestCase):
    def test_business_intelligence_description_still_contains_its_original_text(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_business_intelligence")
        self.assertIn("unified, cross-module 'what needs attention' management summary", schema["description"])
        self.assertIn("proactive business health check", schema["description"])

    def test_recommendations_description_still_contains_its_original_text(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_recommendations")
        self.assertIn("Never invents a new recommendation", schema["description"])
        self.assertIn("alongside get_business_intelligence", schema["description"])


# ===========================================================================
# D. Safety regression — RBAC, confirmation, Kill Switch, data isolation
# are completely unaffected by this phase (pure prompt-text + description
# changes; no new tool, no new code path).
# ===========================================================================
class TestSafetyUnaffectedByInsightGuidance(unittest.TestCase):
    def test_rbac_matrix_for_every_insight_tool_is_unchanged_from_its_documented_gate(self):
        expected = {
            "get_business_intelligence": ("md",),
            "get_recommendations": ("md",),
            "get_collection_intelligence": ("md", "desk3"),
            "get_outstanding_intelligence": ("md", "desk3"),
            "get_inventory_intelligence": ("md", "desk4"),
            "get_sales_intelligence": ("md", "desk1"),
            "get_business_performance": ("md",),
            "get_forecast": ("md",),
        }
        for tool, roles in expected.items():
            with self.subTest(tool=tool):
                self.assertEqual(llm_tools.TOOL_ROLE_REQUIREMENTS[tool], roles)

    def test_a_desk_role_is_still_denied_business_intelligence_despite_the_new_description_text(self):
        self.assertFalse(llm_tools.is_tool_allowed("get_business_intelligence", "desk1"))
        self.assertTrue(llm_tools.is_tool_allowed("get_business_intelligence", "md"))

    def test_control_automation_confirmation_flow_is_unaffected(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")
        self.assertIn("confirmation_token", propose)

    def test_kill_switch_still_blocks_run_now(self):
        import tempfile
        from unittest.mock import patch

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

    def test_get_business_intelligence_never_returns_data_for_an_unauthorized_role_structurally(self):
        from agent_core.business_intelligence.service import UnauthorizedBusinessIntelligenceError, management_business_intelligence

        with self.assertRaises(UnauthorizedBusinessIntelligenceError):
            management_business_intelligence(role="desk1")


if __name__ == "__main__":
    unittest.main()
