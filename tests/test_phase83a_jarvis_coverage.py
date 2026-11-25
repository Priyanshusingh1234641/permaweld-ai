"""Phase 83A — JARVIS Action Coverage + Critical Action Fixes.

Backend coverage for the Phase 83 audit's Part B/C/D findings, using the
EXISTING Action Registry (agent_core/llm/actions.py) and Tool Registry
(agent_core/llm/tools.py / fastapi_service/routers/ai_chat.py) — no second
orchestration system, no new validation mechanism.

Covers:
  A. 6 new action types registered correctly (5 flat OPEN_* backfills +
     GENERATE_STOCK_REPORT_PDF), mirroring test_phase75_action_navigation.py's
     own structure for the 4 flat types it added.
  B. RBAC unchanged for every tool this phase touches.
  C. Each of the 9 backfilled/new tools attaches exactly the right
     ui_action (or, for get_financial_summary, deliberately none).
  D. generate_stock_report_pdf — the new tool itself, reusing the
     EXISTING GET /api/reports/stock endpoint (utils/pdf_generator.py::
     PermaweldPDFGenerator.generate_stock_report, already md-only,
     already live) — never a second PDF generator.
  E. Client-level re-validation still drops a hand-tampered action of
     each new type, exactly as it already does for the original ones.

No real business-data file is required by this file — every tool here is
mocked at its own already-existing data-fetch boundary (the same
boundaries test_phase75_action_navigation.py / test_phase79 already
mock), except the two ai_chat.py tools (get_recommendations,
get_collection_intelligence), which follow test_phase63_unified_
assistant.py's own precedent for those exact tools.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402
from agent_core.llm.actions import (  # noqa: E402
    ACTION_PARAM_SCHEMA,
    ACTION_RISK_LEVELS,
    build_ui_action,
    is_valid_ui_action,
)

FLAT_BACKFILLED_TYPES = ("OPEN_RECOMMENDATIONS", "OPEN_COMMAND_CENTER", "OPEN_TALLY", "OPEN_FORECASTING", "OPEN_AI_MEMORY")
ALL_NEW_TYPES = FLAT_BACKFILLED_TYPES + ("GENERATE_STOCK_REPORT_PDF",)


# ---------------------------------------------------------------------------
# A. Action Registry — the 6 new types
# ---------------------------------------------------------------------------
class TestNewActionTypesRegistered(unittest.TestCase):
    def test_five_flat_types_take_no_parameters(self):
        for action_type in FLAT_BACKFILLED_TYPES:
            with self.subTest(action_type=action_type):
                self.assertIn(action_type, ACTION_PARAM_SCHEMA)
                self.assertEqual(ACTION_PARAM_SCHEMA[action_type], frozenset())

    def test_stock_report_pdf_requires_exactly_download_url(self):
        self.assertEqual(ACTION_PARAM_SCHEMA["GENERATE_STOCK_REPORT_PDF"], frozenset({"download_url"}))

    def test_all_six_are_read_only(self):
        for action_type in ALL_NEW_TYPES:
            self.assertEqual(ACTION_RISK_LEVELS[action_type], "READ_ONLY")

    def test_build_ui_action_succeeds_for_each(self):
        for action_type in FLAT_BACKFILLED_TYPES:
            with self.subTest(action_type=action_type):
                self.assertEqual(build_ui_action(action_type, {}), {"type": action_type, "parameters": {}, "risk_level": "READ_ONLY"})
        action = build_ui_action("GENERATE_STOCK_REPORT_PDF", {"download_url": "/api/reports/stock"})
        self.assertEqual(action, {"type": "GENERATE_STOCK_REPORT_PDF", "parameters": {"download_url": "/api/reports/stock"}, "risk_level": "READ_ONLY"})

    def test_build_ui_action_rejects_unexpected_parameters(self):
        for action_type in FLAT_BACKFILLED_TYPES:
            with self.subTest(action_type=action_type):
                self.assertIsNone(build_ui_action(action_type, {"unexpected": "value"}))
        self.assertIsNone(build_ui_action("GENERATE_STOCK_REPORT_PDF", {}))  # missing required download_url
        self.assertIsNone(build_ui_action("GENERATE_STOCK_REPORT_PDF", {"download_url": "x", "extra": 1}))

    def test_is_valid_ui_action_rejects_a_claimed_write_risk_level(self):
        for action_type in ALL_NEW_TYPES:
            params = {} if action_type in FLAT_BACKFILLED_TYPES else {"download_url": "/api/reports/stock"}
            with self.subTest(action_type=action_type):
                self.assertFalse(is_valid_ui_action({"type": action_type, "parameters": params, "risk_level": "WRITE"}))


# ---------------------------------------------------------------------------
# B. RBAC — unchanged for every tool this phase touches; the new tool gets
# the same gate as the existing PDF trio (reports.routes.ts is md-only).
# ---------------------------------------------------------------------------
class TestRbacUnchanged(unittest.TestCase):
    def test_forecast_still_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_forecast", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_forecast", role), role)

    def test_conversation_memory_and_preferences_still_every_role(self):
        for tool in ("get_conversation_memory", "get_preferences"):
            for role in ("md", "desk1", "desk2", "desk3", "desk4"):
                self.assertTrue(llm_tools.is_tool_allowed(tool, role), (tool, role))

    def test_business_intelligence_still_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_business_intelligence", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_business_intelligence", role), role)

    def test_business_performance_still_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_business_performance", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_business_performance", role), role)

    def test_tally_intelligence_still_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_tally_intelligence", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_tally_intelligence", role), role)

    def test_financial_summary_still_md_desk3_only_and_unchanged(self):
        for role in ("md", "desk3"):
            self.assertTrue(llm_tools.is_tool_allowed("get_financial_summary", role), role)
        for role in ("desk1", "desk2", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_financial_summary", role), role)

    def test_new_stock_report_pdf_tool_is_md_only_matching_the_existing_pdf_trio(self):
        self.assertTrue(llm_tools.is_tool_allowed("generate_stock_report_pdf", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("generate_stock_report_pdf", role), role)
        # Matches generate_customer_history_pdf/generate_sales_report_pdf exactly.
        self.assertEqual(
            llm_tools.TOOL_ROLE_REQUIREMENTS["generate_stock_report_pdf"],
            llm_tools.TOOL_ROLE_REQUIREMENTS["generate_sales_report_pdf"],
        )

    def test_new_tool_lives_in_agent_core_not_duplicated_in_ai_chat(self):
        # generate_stock_report_pdf needed no fastapi_service import (the
        # download_url is a static string), so — unlike get_recommendations/
        # get_collection_intelligence — it correctly lives entirely in
        # agent_core/llm/tools.py, not split across a second executor map.
        self.assertIn("generate_stock_report_pdf", llm_tools.AGENT_CORE_TOOL_EXECUTORS)


# ---------------------------------------------------------------------------
# C. Each tool attaches exactly the right ui_action
# ---------------------------------------------------------------------------
class TestToolsAttachTheCorrectUiAction(unittest.TestCase):
    def test_forecast_attaches_open_forecasting(self):
        fake = {"status": "OBSERVED", "summary": "ok", "findings": [], "recommendations": [], "data": {}}
        with patch("agent_core.llm.tools._dispatch_agent", return_value=fake):
            result = llm_tools.tool_get_forecast({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_FORECASTING", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_forecast_unauthorized_never_attaches_a_ui_action(self):
        with patch("agent_core.llm.tools._dispatch_agent", return_value={"status": "UNAUTHORIZED", "reason": "nope"}):
            result = llm_tools.tool_get_forecast({}, "desk1")
        self.assertNotIn("ui_action", result)

    def test_conversation_memory_attaches_open_ai_memory(self):
        class FakeStore:
            def get_recent(self, username, limit=5):
                return []

        with patch("agent_core.memory.conversation_memory_store.get_conversation_memory_store", return_value=FakeStore()):
            result = llm_tools.tool_get_conversation_memory({}, "md", username="alice")
        self.assertEqual(result["ui_action"], {"type": "OPEN_AI_MEMORY", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_conversation_memory_without_username_never_attaches_a_ui_action(self):
        result = llm_tools.tool_get_conversation_memory({}, "md", username="")
        self.assertNotIn("ui_action", result)

    def test_preferences_attaches_open_ai_memory(self):
        class FakeStore:
            def get_all(self, username):
                return {"confirmed": [], "inferred": []}

        with patch("agent_core.memory.preferences_store.get_preferences_store", return_value=FakeStore()):
            result = llm_tools.tool_get_preferences({}, "md", username="alice")
        self.assertEqual(result["ui_action"], {"type": "OPEN_AI_MEMORY", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_preferences_and_conversation_memory_share_the_same_action_type(self):
        # Both point at the same real page (/ai-memory) — one shared type,
        # not two, per the Phase 83A brief's "do not create duplicate
        # action types for semantically identical navigation" rule.
        class FakeConvStore:
            def get_recent(self, username, limit=5):
                return []

        class FakePrefStore:
            def get_all(self, username):
                return {"confirmed": [], "inferred": []}

        with patch("agent_core.memory.conversation_memory_store.get_conversation_memory_store", return_value=FakeConvStore()):
            r1 = llm_tools.tool_get_conversation_memory({}, "md", username="alice")
        with patch("agent_core.memory.preferences_store.get_preferences_store", return_value=FakePrefStore()):
            r2 = llm_tools.tool_get_preferences({}, "md", username="alice")
        self.assertEqual(r1["ui_action"]["type"], r2["ui_action"]["type"])

    def test_business_intelligence_attaches_open_command_center(self):
        fake = {"status": "OBSERVED", "total_insights": 0, "counts_by_category": {}, "counts_by_severity": {}, "tally_status": "ok", "identity_summary": {}, "what_needs_attention": []}
        with patch("agent_core.business_intelligence.service.management_business_intelligence", return_value=fake):
            result = llm_tools.tool_get_business_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_COMMAND_CENTER", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_business_intelligence_unauthorized_never_attaches_a_ui_action(self):
        from agent_core.business_intelligence.service import UnauthorizedBusinessIntelligenceError

        with patch("agent_core.business_intelligence.service.management_business_intelligence", side_effect=UnauthorizedBusinessIntelligenceError("nope")):
            result = llm_tools.tool_get_business_intelligence({}, "desk1")
        self.assertNotIn("ui_action", result)

    def test_business_performance_attaches_open_sales_reusing_existing_type(self):
        fake_comparison = {"status": "OBSERVED", "revenue_comparison": {}, "compared_years": [2025, 2026], "freshness_warning": None}
        fake_drivers = {"status": "OBSERVED", "top_customer_drivers": [], "top_product_drivers": [], "correlation_disclaimer": "x"}
        with patch("agent_core.business_performance.period_comparison.compute_sales_period_comparison", return_value=fake_comparison), \
             patch("agent_core.business_performance.driver_analysis.compute_sales_drivers", return_value=fake_drivers):
            result = llm_tools.tool_get_business_performance({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_SALES", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_business_performance_unauthorized_never_attaches_a_ui_action(self):
        from agent_core.business_performance.period_comparison import UnauthorizedPeriodComparisonError

        with patch("agent_core.business_performance.period_comparison.compute_sales_period_comparison", side_effect=UnauthorizedPeriodComparisonError("nope")):
            result = llm_tools.tool_get_business_performance({}, "desk3")
        self.assertNotIn("ui_action", result)

    def test_tally_intelligence_attaches_open_tally(self):
        with patch("agent_core.tally_intelligence.agent.answer_tally_question", return_value={"status": "OBSERVED", "answer": "ok"}):
            result = llm_tools.tool_get_tally_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_TALLY", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_tally_intelligence_never_touches_tally_connect_or_sync(self):
        # Safety guard: this tool must only ever offer the read-only
        # display page, never the write/sync pages.
        with patch("agent_core.tally_intelligence.agent.answer_tally_question", return_value={"status": "OBSERVED"}):
            result = llm_tools.tool_get_tally_intelligence({}, "md")
        self.assertNotEqual(result["ui_action"]["type"], "OPEN_TALLY_CONNECT")
        self.assertNotIn("tally-connect", str(result))
        self.assertNotIn("tally-sync", str(result))

    def test_financial_summary_never_attaches_a_ui_action(self):
        # Deliberately answer-only — spans 5 pages' worth of data, no ONE
        # of which honestly represents "the financial summary" as a whole.
        fake_dashboard = {"pl": {}, "wc": {}, "gst": {}, "salary": {}, "outstanding": {}, "od_settings": {}, "health_score": 1, "health_status": "x", "generated_at": "x"}
        with patch("smart_accounts.get_complete_dashboard", return_value=fake_dashboard):
            from routers.ai_chat import _tool_get_financial_summary

            result = _tool_get_financial_summary({}, "md")
        self.assertNotIn("ui_action", result)

    def test_recommendations_attaches_open_recommendations(self):
        fake_feed = [{"recommendation": "Follow up", "why": "overdue", "source": "OutstandingAgent", "severity": "high", "data_quality": "REAL", "related_page": "/outstanding"}]
        with patch("routers.agent_core_test._dispatch", return_value={"status": "OBSERVED"}), \
             patch("services.daily_summary.build_recommendation_feed", return_value=fake_feed):
            from routers.ai_chat import _tool_get_recommendations

            result = _tool_get_recommendations({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_RECOMMENDATIONS", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_recommendations_unauthorized_for_non_md_never_attaches_a_ui_action(self):
        from routers.ai_chat import _tool_get_recommendations

        result = _tool_get_recommendations({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")
        self.assertNotIn("ui_action", result)

    def test_collection_intelligence_business_wide_call_attaches_open_outstanding(self):
        # Reuses the EXISTING OPEN_OUTSTANDING type already used by
        # get_outstanding_intelligence — not a second type for the same page.
        from routers.ai_chat import _tool_get_collection_intelligence

        result = _tool_get_collection_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_OUTSTANDING", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_collection_intelligence_unauthorized_never_attaches_a_ui_action(self):
        from routers.ai_chat import _tool_get_collection_intelligence

        result = _tool_get_collection_intelligence({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")
        self.assertNotIn("ui_action", result)


# ---------------------------------------------------------------------------
# D. generate_stock_report_pdf — the new tool itself
# ---------------------------------------------------------------------------
class TestGenerateStockReportPdf(unittest.TestCase):
    def test_returns_the_existing_reports_stock_endpoint_never_a_new_generator(self):
        result = llm_tools.tool_generate_stock_report_pdf({}, "md")
        self.assertEqual(result["status"], "PDF_READY")
        self.assertEqual(result["download_url"], "/api/reports/stock")

    def test_attaches_a_valid_generate_stock_report_pdf_action(self):
        result = llm_tools.tool_generate_stock_report_pdf({}, "md")
        self.assertEqual(result["ui_action"], {"type": "GENERATE_STOCK_REPORT_PDF", "parameters": {"download_url": "/api/reports/stock"}, "risk_level": "READ_ONLY"})
        self.assertTrue(is_valid_ui_action(result["ui_action"]))

    def test_schema_is_advertised_and_takes_no_arguments(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "generate_stock_report_pdf")
        self.assertEqual(schema["input_schema"]["properties"], {})

    def test_never_calls_a_second_pdf_generator(self):
        import inspect

        source = inspect.getsource(llm_tools.tool_generate_stock_report_pdf)
        self.assertNotIn("reportlab", source)
        self.assertNotIn("SimpleDocTemplate", source)


# ---------------------------------------------------------------------------
# E. Client-level re-validation drops a tampered action of each new type
# ---------------------------------------------------------------------------
class TestClientLevelRevalidation(unittest.TestCase):
    def test_a_hand_tampered_flat_action_with_an_injected_parameter_is_dropped(self):
        for action_type in FLAT_BACKFILLED_TYPES:
            tampered = {"type": action_type, "parameters": {"redirect_url": "https://evil.example"}, "risk_level": "READ_ONLY"}
            with self.subTest(action_type=action_type):
                self.assertFalse(is_valid_ui_action(tampered))

    def test_a_hand_tampered_stock_report_pdf_with_an_external_url_is_still_schema_valid_but_url_is_never_claude_supplied(self):
        # is_valid_ui_action only checks SHAPE (same contract as every
        # other PDF action) — the actual download_url value is always
        # server-constructed inside tool_generate_stock_report_pdf, never
        # taken from Claude's free text, so this is a shape check only.
        tampered = {"type": "GENERATE_STOCK_REPORT_PDF", "parameters": {"download_url": "https://evil.example"}, "risk_level": "READ_ONLY"}
        self.assertTrue(is_valid_ui_action(tampered))  # shape is valid
        # But the only value this tool itself ever produces is the real one:
        real = llm_tools.tool_generate_stock_report_pdf({}, "md")
        self.assertTrue(real["download_url"].startswith("/api/reports/"))


if __name__ == "__main__":
    unittest.main()
