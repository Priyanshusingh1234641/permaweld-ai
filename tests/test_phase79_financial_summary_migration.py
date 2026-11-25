"""Phase 79 — Migrate /ca-chat's financial-summary capability into the
main /api/ai/chat tool-calling path, ahead of /ca-chat's retirement.

get_financial_summary reuses smart_accounts.py::get_complete_dashboard()
directly — the EXACT SAME function ask_ca_agent() (the /ca-chat
implementation) and the dedicated /pl, /gst, /salary, /working-capital
REST endpoints already call. Every test here mocks
get_complete_dashboard() itself (never the real business-data files it
reads) to prove: (a) the tool delegates to it exactly once, (b) every
returned figure is identical to what that function provided — no
recalculation, no invented field — and (c) RBAC/error handling match
this codebase's established conventions.

Layering note: the executor (_tool_get_financial_summary) lives in
fastapi_service/routers/ai_chat.py, NOT agent_core/llm/tools.py — the
same reason get_quotation_by_reference/get_recommendations live there.
Confirmed necessary by tools.py's own pre-existing
test_tools_module_never_imports_raw_data_access_libraries guard (Phase
42), which treats a direct "smart_accounts" import inside tools.py the
same as raw sqlite3/pandas/openpyxl access — only the schema and role
gate (TOOL_ROLE_REQUIREMENTS) live in tools.py.

NO test in this file touches real business data, Tally, or performs any
write. Follows the exact import/sys.path convention
tests/test_phase71_quotation_invoice_tools.py already established for
reaching routers.ai_chat from a top-level test.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402

FAKE_DASHBOARD = {
    "pl": {"total_revenue": 1000000.0, "gross_profit": 450000.0, "gp_margin": 45.0, "ebitda": 300000.0, "ebitda_margin": 30.0, "net_profit": 225000.0, "np_margin": 22.5, "collection_pct": 80.0},
    "wc": {"stock_value": 200000.0, "receivables": 500000.0, "payables_est": 200000.0, "net_working_capital": 500000.0, "od_limit": 2500000.0, "od_free": 2000000.0, "dso_days": 180.0, "cash_conversion_cycle": 150.0},
    "gst": {"cgst": 9000.0, "sgst": 9000.0, "igst": 18000.0, "total_gst": 36000.0, "effective_rate": 18.0},
    "salary": {"emp_count": 12, "monthly_salary": 300000.0, "monthly_total_ctc": 345000.0, "total_annual_ctc": 4140000.0, "salary_pct_revenue": 4.14},
    "outstanding": {"total_outstanding": 500000.0, "od_limit": 2500000.0, "od_pct": 20.0, "od_free": 2000000.0, "critical_amount": 50000.0, "top_outstanding": [{"client": "ABC Engineers", "amount": 100000.0}], "aging": {"0-30": 300000.0}},
    "od_settings": {"od_limit": 2500000.0, "bank": "SBI", "rate": 12.5},
    "health_score": 85,
    "health_status": "Excellent 🟢",
    "generated_at": "07-Oct-2026 18:00",
}


# ---------------------------------------------------------------------------
# A. Tool registration
# ---------------------------------------------------------------------------
class TestToolRegistration(unittest.TestCase):
    def test_tool_is_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        self.assertIn("get_financial_summary", names)

    def test_executor_lives_in_ai_chat_not_tools_py(self):
        # Layering guard: the executor must NOT be in tools.py's own
        # dispatch dict (it would violate that file's own
        # test_tools_module_never_imports_raw_data_access_libraries rule
        # the moment it imported smart_accounts) — it must be importable
        # from routers.ai_chat instead, same as get_quotation_by_reference.
        self.assertNotIn("get_financial_summary", llm_tools.AGENT_CORE_TOOL_EXECUTORS)
        from routers.ai_chat import _tool_get_financial_summary

        self.assertTrue(callable(_tool_get_financial_summary))

    def test_registered_in_the_real_extra_tool_executors_wiring(self):
        import inspect

        import routers.ai_chat as ai_chat_module

        source = inspect.getsource(ai_chat_module)
        self.assertIn('"get_financial_summary": _tool_get_financial_summary', source)

    def test_schema_takes_no_required_arguments_business_wide(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_financial_summary")
        self.assertEqual(schema["input_schema"]["properties"], {})

    def test_schema_description_mentions_every_ca_chat_domain(self):
        # Proxy for "the main tool-calling loop can select it naturally" —
        # Claude selects tools based on their description text.
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_financial_summary")
        description = schema["description"].lower()
        for keyword in ("p&l", "gst", "salary", "working capital", "od"):
            self.assertIn(keyword, description, keyword)

    def test_tools_module_still_passes_its_own_raw_data_access_guard(self):
        # Direct regression guard for the exact failure this phase caused
        # and fixed: tools.py must never mention smart_accounts again.
        import inspect

        source = inspect.getsource(llm_tools)
        self.assertNotIn("smart_accounts", source)


# ---------------------------------------------------------------------------
# B. RBAC — matches Phase 78's own finding (requireRole("md","desk3"))
# ---------------------------------------------------------------------------
class TestRbac(unittest.TestCase):
    def test_md_and_desk3_are_allowed(self):
        for role in ("md", "desk3"):
            self.assertTrue(llm_tools.is_tool_allowed("get_financial_summary", role), role)

    def test_desk1_desk2_desk4_are_not_allowed(self):
        for role in ("desk1", "desk2", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_financial_summary", role), role)

    def test_unknown_role_is_not_allowed(self):
        self.assertFalse(llm_tools.is_tool_allowed("get_financial_summary", "not_a_real_role"))


# ---------------------------------------------------------------------------
# C. Valid execution + exact source delegation (no duplicate calculation)
# ---------------------------------------------------------------------------
class TestValidExecutionAndSourceDelegation(unittest.TestCase):
    def test_calls_get_complete_dashboard_exactly_once(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)) as mock_dash:
            _tool_get_financial_summary({}, "md")
        mock_dash.assert_called_once_with()

    def test_every_section_is_passed_through_byte_identical_never_recalculated(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)):
            result = _tool_get_financial_summary({}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["pl"], FAKE_DASHBOARD["pl"])
        self.assertEqual(result["working_capital"], FAKE_DASHBOARD["wc"])
        self.assertEqual(result["gst"], FAKE_DASHBOARD["gst"])
        self.assertEqual(result["salary"], FAKE_DASHBOARD["salary"])
        self.assertEqual(result["outstanding"], FAKE_DASHBOARD["outstanding"])
        self.assertEqual(result["od_settings"], FAKE_DASHBOARD["od_settings"])
        self.assertEqual(result["health_score"], FAKE_DASHBOARD["health_score"])
        self.assertEqual(result["health_status"], FAKE_DASHBOARD["health_status"])

    def test_generated_at_freshness_field_passed_through_honestly(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)):
            result = _tool_get_financial_summary({}, "md")
        self.assertEqual(result["generated_at"], "07-Oct-2026 18:00")

    def test_no_field_is_invented_beyond_what_the_source_returned(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)):
            result = _tool_get_financial_summary({}, "md")
        # Every value in the result must trace back to FAKE_DASHBOARD —
        # nothing computed independently by the tool itself.
        expected_keys = {"status", "generated_at", "health_score", "health_status", "pl", "working_capital", "gst", "salary", "outstanding", "od_settings"}
        self.assertEqual(set(result.keys()), expected_keys)

    def test_desk3_can_also_call_it_successfully(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)):
            result = _tool_get_financial_summary({}, "desk3")
        self.assertEqual(result["status"], "OBSERVED")


# ---------------------------------------------------------------------------
# D. Empty/unavailable source data + typed error handling
# ---------------------------------------------------------------------------
class TestHonestUnavailability(unittest.TestCase):
    def test_exception_from_the_source_never_crashes_reports_not_available(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", side_effect=RuntimeError("source broken")):
            result = _tool_get_financial_summary({}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertIn("reason", result)

    def test_malformed_non_dict_source_result_reports_not_available_not_a_crash(self):
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=None):
            result = _tool_get_financial_summary({}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")

    def test_dashboard_missing_a_section_still_returns_none_for_it_never_fabricated(self):
        from routers.ai_chat import _tool_get_financial_summary

        partial = {k: v for k, v in FAKE_DASHBOARD.items() if k != "salary"}
        with patch("smart_accounts.get_complete_dashboard", return_value=partial):
            result = _tool_get_financial_summary({}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertIsNone(result["salary"])


# ---------------------------------------------------------------------------
# E. Central allowlist gate (defense-in-depth, matches every other tool)
# ---------------------------------------------------------------------------
class TestCentralAllowlistRegressionGuard(unittest.TestCase):
    def test_arbitrary_tool_name_variant_still_rejected(self):
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_financial_summary_unlimited", role))


# ---------------------------------------------------------------------------
# F. JARVIS accuracy-first upgrade — P&L figures must be disclosed as
# modeled estimates (smart_accounts.calculate_pl() derives gross_profit,
# ebitda, net_profit, and their margins from fixed cost-percentage
# assumptions — COGS ~55% of revenue, salaries ~8%, a hardcoded rent
# figure, admin ~2%, tax ~25% of EBITDA — not from an actual expense
# ledger). The real calculation/dashboard pages are deliberately left
# UNCHANGED (out of scope, used by production /pl page); only the tool's
# own description and the system prompt are updated so Claude discloses
# this honestly rather than presenting these specific figures as
# confirmed, ledger-backed actuals. This does NOT add any new field to
# the executor's return value — that would violate this file's own
# test_no_field_is_invented_beyond_what_the_source_returned guard above.
# ---------------------------------------------------------------------------
class TestPLFiguresDisclosedAsModeledEstimates(unittest.TestCase):
    def test_schema_description_no_longer_claims_unqualified_real_for_pl(self):
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_financial_summary")
        description = schema["description"].lower()
        self.assertIn("modeled estimates", description)
        self.assertIn("not amounts drawn from an actual expense ledger", description)
        # Revenue/collections/GST/salary/working-capital/outstanding are
        # still describable as real — only the P&L profit/margin figures
        # carry the caveat.
        self.assertIn("computed from real transaction records", description)

    def test_schema_still_mentions_every_ca_chat_domain(self):
        # Regression guard: the disclosure must not crowd out the
        # existing domain keywords Claude's tool selection relies on.
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_financial_summary")
        description = schema["description"].lower()
        for keyword in ("p&l", "gst", "salary", "working capital", "od"):
            self.assertIn(keyword, description, keyword)

    def test_system_prompt_instructs_claude_to_disclose_pl_estimate_basis(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("get_financial_summary", lowered)
        self.assertIn("modeled estimates based on fixed cost-percentage assumptions", lowered)
        self.assertIn("never as confirmed actuals drawn from an expense ledger", lowered)

    def test_system_prompt_does_not_extend_the_caveat_to_the_real_sections(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn(
            "revenue, collections, gst, salary, working capital, and outstanding/od figures from the same tool "
            "are not affected by this",
            lowered,
        )

    def test_executor_return_shape_is_completely_unchanged(self):
        # The fix is description/prompt-only — re-run the existing
        # byte-identical-passthrough guard to prove the executor itself
        # was not touched.
        from routers.ai_chat import _tool_get_financial_summary

        with patch("smart_accounts.get_complete_dashboard", return_value=dict(FAKE_DASHBOARD)):
            result = _tool_get_financial_summary({}, "md")
        expected_keys = {"status", "generated_at", "health_score", "health_status", "pl", "working_capital", "gst", "salary", "outstanding", "od_settings"}
        self.assertEqual(set(result.keys()), expected_keys)
        self.assertEqual(result["pl"], FAKE_DASHBOARD["pl"])


if __name__ == "__main__":
    unittest.main()
