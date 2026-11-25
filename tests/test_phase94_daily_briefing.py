"""Phase 94 — JARVIS Daily Business Briefing.

Audit finding: a fully-built, deterministic daily-briefing composition
already exists (fastapi_service/services/daily_summary.py::
build_daily_briefing()/build_recommendation_feed()/
compute_most_recent_sales_day(), already serving the real /daily-summary
REST endpoint — routers/agent_core_test.py::daily_summary() — behind
Command Center and the Recommendations page) but had ZERO path into the
conversational JARVIS tool system before this phase, exactly the same
class of gap Phase 63 found for collection intelligence.

This phase therefore adds exactly ONE new tool, get_daily_briefing
(agent_core/llm/tools.py's schema/RBAC; executor
fastapi_service/routers/ai_chat.py::_tool_get_daily_briefing), a thin
wrapper calling the SAME functions that endpoint already calls — no new
calculation, no second briefing engine — plus system-prompt guidance
structuring the answer into the 8 required sections. Tests below mock
at the SAME boundary (routers.agent_core_test._dispatch,
services.daily_summary.*) test_phase83a_jarvis_coverage.py already
established for the sibling get_recommendations/get_collection_intelligence
tools, since build_daily_briefing() itself is already extensively tested
for anti-fabrication in tests/test_smart_phase1_daily_summary.py (not
re-tested here).

No test here makes a real Anthropic API call, and no test modifies any
operational data file.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

from agent_core.llm import tools as llm_tools
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt


def _empty_agent_result():
    return {"status": "OBSERVED", "data": {}, "findings": [], "recommendations": []}


# ===========================================================================
# A. get_daily_briefing tool registration — schema, RBAC, dispatch wiring.
# ===========================================================================
class TestDailyBriefingToolRegistration(unittest.TestCase):
    def test_tool_is_registered_in_the_schema_and_requires_no_arguments(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_daily_briefing")
        self.assertEqual(schema["input_schema"]["properties"], {})

    def test_tool_has_an_rbac_entry_md_only(self):
        self.assertEqual(llm_tools.TOOL_ROLE_REQUIREMENTS["get_daily_briefing"], ("md",))

    def test_tool_name_contains_no_forbidden_write_verb(self):
        forbidden = ("execute", "approve", "reject", "send", "write", "modify", "update", "delete", "merge", "resolve")
        for word in forbidden:
            self.assertNotIn(word, "get_daily_briefing")

    def test_tool_name_starts_with_get_matching_every_read_only_convention(self):
        self.assertTrue("get_daily_briefing".startswith("get_"))

    def test_executor_lives_in_ai_chat_py_not_agent_core_tools_layering(self):
        # Mirrors get_recommendations/get_collection_intelligence: needs
        # services.daily_summary, a fastapi_service-layer-only dependency.
        self.assertNotIn("get_daily_briefing", llm_tools.AGENT_CORE_TOOL_EXECUTORS)

    def test_is_tool_allowed_matches_the_rbac_entry(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_daily_briefing", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.subTest(role=role):
                self.assertFalse(llm_tools.is_tool_allowed("get_daily_briefing", role))


# ===========================================================================
# B. _tool_get_daily_briefing — mocked at the same boundary
# test_phase83a_jarvis_coverage.py already established for its siblings.
# ===========================================================================
class TestDailyBriefingExecutor(unittest.TestCase):
    def _fake_briefing(self):
        return {
            "generated_by": "deterministic template composition (not an LLM call)",
            "sections": {
                "sales": ["Today's sales: Rs 50,000 across 3 transaction(s)."],
                "outstanding": ["Total outstanding (authoritative): Rs 1,20,000 across 2 overdue account(s)."],
                "stock": ["10 products tracked; 2 low stock, 0 out of stock."],
                "risks": ["No high-severity findings today."],
                "actions": ["Review ABC Engineers"],
            },
        }

    def test_md_role_returns_the_composed_briefing_unchanged(self):
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")

        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["briefing"]["sections"]["sales"], ["Today's sales: Rs 50,000 across 3 transaction(s)."])
        self.assertIn("generated_at", result)

    def test_non_md_role_is_unauthorized_and_never_dispatches_anything(self):
        with patch("routers.agent_core_test._dispatch") as mock_dispatch:
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")
        mock_dispatch.assert_not_called()
        self.assertNotIn("ui_action", result)

    def test_attaches_open_command_center_ui_action_matching_business_intelligence(self):
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_COMMAND_CENTER", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_recommendation_feed_is_bounded_to_ten(self):
        big_feed = [{"recommendation": f"item {i}", "why": "x", "source": "x", "data_quality": "real", "severity": "low", "related_page": "/"} for i in range(25)]
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=big_feed), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(len(result["recommendation_feed"]), 10)

    def test_automation_status_is_minimized_to_two_fields_never_the_full_internal_payload(self):
        full_status = {
            "system_status": "HEALTHY",
            "kill_switch": {"active": False},
            "checked_at": "2026-10-12T00:00:00Z",
            "active_workflows": [{"secret": "internal-detail"}],
            "circuit_breakers": {"internal": "detail"},
            "component_health": {"internal": "detail"},
        }
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value=full_status):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(set(result["automation_status"].keys()), {"system_status", "kill_switch"})
        self.assertNotIn("active_workflows", result["automation_status"])
        self.assertNotIn("circuit_breakers", result["automation_status"])

    # --- missing / stale data (test list #3) ---
    def test_missing_data_from_every_agent_still_returns_an_honest_briefing_never_crashes(self):
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            # Let the REAL build_daily_briefing() run against empty inputs —
            # exercises the exact anti-fabrication path
            # test_smart_phase1_daily_summary.py already locks in.
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        joined = " ".join(result["briefing"]["sections"]["sales"])
        self.assertIn("DATA NOT AVAILABLE", joined)

    def test_a_stale_stock_freshness_warning_is_passed_through_honestly(self):
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value="Stock value snapshot is 5 days old."), \
             patch("agent_core.operations.automation_status.get_automation_status", return_value={"system_status": "HEALTHY", "kill_switch": {"active": False}}):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(result["stock_value_sqlite_freshness_warning"], "Stock value snapshot is 5 days old.")

    # --- tool failure / partial briefing behavior (test list #11) ---
    def test_a_dispatch_exception_returns_not_available_never_crashes_the_conversation(self):
        with patch("routers.agent_core_test._dispatch", side_effect=RuntimeError("boom")):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertIn("reason", result)

    def test_an_automation_status_exception_still_returns_the_rest_of_the_briefing(self):
        with patch("routers.agent_core_test._dispatch", return_value=_empty_agent_result()), \
             patch("services.daily_summary.build_daily_briefing", return_value=self._fake_briefing()), \
             patch("services.daily_summary.build_recommendation_feed", return_value=[]), \
             patch("services.daily_summary.compute_most_recent_sales_day", return_value={"status": "DATA_NOT_AVAILABLE"}), \
             patch("agent_core.agents._shared_inventory_data.stock_sqlite_freshness_warning", return_value=None), \
             patch("agent_core.operations.automation_status.get_automation_status", side_effect=RuntimeError("boom")):
            from routers.ai_chat import _tool_get_daily_briefing

            result = _tool_get_daily_briefing({}, "md")
        self.assertEqual(result["status"], "OBSERVED")  # the briefing itself still comes through
        self.assertEqual(result["automation_status"]["system_status"], "DATA_NOT_AVAILABLE")


# ===========================================================================
# C. System-prompt guidance — the 8-section structure, data-accuracy
# rules, duplicate suppression, task-progress scope, voice compatibility.
# ===========================================================================
class TestDailyBriefingSystemPromptGuidance(unittest.TestCase):
    def test_prompt_names_the_trigger_and_the_tool(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("daily business briefing", lowered)
        self.assertIn("get_daily_briefing", BASE_SYSTEM_PROMPT)

    def test_prompt_names_all_eight_required_sections(self):
        for label in (
            "executive summary", "sales and business performance", "receivables and collections",
            "inventory", "forecasts and risks", "pending tasks", "data freshness and limitations",
            "recommended next steps",
        ):
            with self.subTest(label=label):
                self.assertIn(label, BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_stating_reporting_and_comparison_periods_when_available(self):
        self.assertIn("state the reporting period and comparison period for a figure whenever the tool actually provided one", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_comparing_incompatible_periods_or_datasets(self):
        self.assertIn("never compare two periods or datasets the tool itself did not pair together", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_inventing_a_zero_for_missing_data(self):
        self.assertIn("never invent a zero when a figure is genuinely missing", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_disclosing_heuristic_forecast_uncertainty(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("with its own stated confidence and limitations disclosed plainly, never presented as certain", lowered)

    def test_prompt_forbids_duplicate_findings_across_sections(self):
        self.assertIn("do not repeat the same finding in more than one section", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_scopes_task_progress_to_conversation_never_company_wide(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("clearly labeled as your own in-conversation tracking, never presented as the company's complete task register", lowered)

    def test_prompt_forbids_claiming_full_business_coverage_with_partial_data(self):
        self.assertIn("never imply the briefing covers the whole business when a source was unavailable", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_instructs_a_short_spoken_form_for_voice(self):
        self.assertIn("for a quick spoken briefing, lead with the executive summary", BASE_SYSTEM_PROMPT.lower())

    def test_recommended_next_steps_are_informational_never_automatic(self):
        self.assertIn("framed as information for the user's own decision, never as an action you have taken or will take automatically", BASE_SYSTEM_PROMPT.lower())

    def test_guidance_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("get_daily_briefing", prompt)

    def test_existing_phase_90_91_92_93_paragraphs_are_untouched_regression(self):
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("get_business_intelligence", BASE_SYSTEM_PROMPT)
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)


# ===========================================================================
# D. Safety regression — RBAC, confirmation, Kill Switch unaffected.
# ===========================================================================
class TestSafetyUnaffectedByDailyBriefing(unittest.TestCase):
    def test_a_desk_role_is_denied_the_new_tool(self):
        self.assertFalse(llm_tools.is_tool_allowed("get_daily_briefing", "desk3"))

    def test_control_automation_confirmation_flow_is_unaffected(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")

    def test_kill_switch_still_blocks_run_now(self):
        import tempfile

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


if __name__ == "__main__":
    unittest.main()
