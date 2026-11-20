"""Unify-the-assistant, Step 2 — six new read-only domain tools closing
real "ask anything" gaps: dispatch (where/when/LR), tenders + GeM leads,
visits/follow-ups, data accuracy, pending approvals, and alerts.

get_dispatch_info, get_tender_status, get_visit_schedule, and
get_data_accuracy_report live in agent_core/llm/tools.py (same layer as
get_purchase_history/get_tally_intelligence). get_pending_approvals and
get_alerts live in fastapi_service/routers/ai_chat.py, the same layering
reason get_recommendations/get_collection_intelligence/
get_financial_summary already do — their real data sources
(services.unified_approvals_service, routers.alerts) are
fastapi_service-layer modules agent_core/llm/tools.py is not allowed to
import (tools.py's own test_tools_module_never_imports_raw_data_access_
libraries guard, Phase 42).

Every test here mocks the underlying data function itself (never real
Tally, never a real Excel/JSON file) — proving each tool delegates to
the SAME existing source its mirrored page/endpoint already uses, never
a second computation.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402


# ---------------------------------------------------------------------------
# A. Tool registration / layering
# ---------------------------------------------------------------------------
class TestToolRegistration(unittest.TestCase):
    def test_all_six_tools_are_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        for name in ("get_dispatch_info", "get_tender_status", "get_visit_schedule", "get_data_accuracy_report", "get_pending_approvals", "get_alerts"):
            self.assertIn(name, names, name)

    def test_the_four_agent_core_tools_are_in_the_local_executor_dict(self):
        for name in ("get_dispatch_info", "get_tender_status", "get_visit_schedule", "get_data_accuracy_report"):
            self.assertIn(name, llm_tools.AGENT_CORE_TOOL_EXECUTORS, name)

    def test_the_two_fastapi_layer_tools_are_not_in_tools_py_own_executor_dict(self):
        for name in ("get_pending_approvals", "get_alerts"):
            self.assertNotIn(name, llm_tools.AGENT_CORE_TOOL_EXECUTORS, name)

    def test_the_two_fastapi_layer_tools_are_importable_from_ai_chat_and_wired_in(self):
        import inspect
        import routers.ai_chat as ai_chat_module
        from routers.ai_chat import _tool_get_alerts, _tool_get_pending_approvals

        self.assertTrue(callable(_tool_get_pending_approvals))
        self.assertTrue(callable(_tool_get_alerts))
        source = inspect.getsource(ai_chat_module)
        self.assertIn('"get_pending_approvals": _tool_get_pending_approvals', source)
        self.assertIn('"get_alerts": _tool_get_alerts', source)

    def test_tools_module_still_passes_its_own_raw_data_access_guard(self):
        import inspect

        source = inspect.getsource(llm_tools)
        for forbidden in ("sqlite3", "openpyxl", "smart_accounts"):
            self.assertNotIn(forbidden, source)


# ---------------------------------------------------------------------------
# B. RBAC
# ---------------------------------------------------------------------------
class TestRbac(unittest.TestCase):
    def test_get_dispatch_info_md_and_desk4_only(self):
        for role in ("md", "desk4"):
            self.assertTrue(llm_tools.is_tool_allowed("get_dispatch_info", role), role)
        for role in ("desk1", "desk2", "desk3"):
            self.assertFalse(llm_tools.is_tool_allowed("get_dispatch_info", role), role)

    def test_get_tender_status_md_and_desk2_only(self):
        for role in ("md", "desk2"):
            self.assertTrue(llm_tools.is_tool_allowed("get_tender_status", role), role)
        for role in ("desk1", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_tender_status", role), role)

    def test_get_visit_schedule_md_and_desk1_only(self):
        for role in ("md", "desk1"):
            self.assertTrue(llm_tools.is_tool_allowed("get_visit_schedule", role), role)
        for role in ("desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_visit_schedule", role), role)

    def test_get_data_accuracy_report_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_data_accuracy_report", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_data_accuracy_report", role), role)

    def test_get_pending_approvals_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_pending_approvals", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_pending_approvals", role), role)

    def test_get_alerts_every_real_role(self):
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            self.assertTrue(llm_tools.is_tool_allowed("get_alerts", role), role)
        self.assertFalse(llm_tools.is_tool_allowed("get_alerts", "not_a_real_role"))


# ---------------------------------------------------------------------------
# C. get_dispatch_info — mirrors utils.stock_loader.get_dispatch_df()
# ---------------------------------------------------------------------------
class TestGetDispatchInfo(unittest.TestCase):
    def _df(self):
        return pd.DataFrame([
            {"customer": "ABC Engineers", "product": "Widget A", "qty": 10, "delivery_place": "Pune", "inv_date": "2026-11-01", "inv_no": "INV1", "courier": "Blue Dart", "dkt_no": "LR123", "dkt_date": "2026-11-02", "delivery_date": "2026-11-05", "remarks": ""},
            {"customer": "XYZ Traders", "product": "Widget B", "qty": 5, "delivery_place": "Mumbai", "inv_date": "2026-11-03", "inv_no": "INV2", "courier": "DTDC", "dkt_no": "LR456", "dkt_date": "2026-11-04", "delivery_date": "", "remarks": ""},
        ])

    def test_filters_by_customer_and_returns_where_when_lr(self):
        with patch.object(llm_tools, "tool_get_dispatch_info", wraps=llm_tools.tool_get_dispatch_info):
            with patch("utils.stock_loader.get_dispatch_df", return_value=self._df()):
                result = llm_tools.tool_get_dispatch_info({"customer_name": "ABC"}, "desk4")

        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["count"], 1)
        record = result["records"][0]
        self.assertEqual(record["delivery_place"], "Pune")
        self.assertEqual(record["lr_or_docket_no"], "LR123")
        self.assertIn("2026-11-05", record["delivery_date"])

    def test_no_match_is_honest_not_available(self):
        with patch("utils.stock_loader.get_dispatch_df", return_value=self._df()):
            result = llm_tools.tool_get_dispatch_info({"customer_name": "Nonexistent Corp"}, "md")
        self.assertEqual(result["status"], "NOT_FOUND")

    def test_empty_dispatch_data_is_honest_not_available(self):
        with patch("utils.stock_loader.get_dispatch_df", return_value=pd.DataFrame()):
            result = llm_tools.tool_get_dispatch_info({}, "md")
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")


# ---------------------------------------------------------------------------
# D. get_tender_status — mirrors utils.tender_loader.get_tender_summary()
#    and agent_core.gem_tender_extension.tender_lead_store
# ---------------------------------------------------------------------------
class TestGetTenderStatus(unittest.TestCase):
    def test_combines_tender_summary_and_gem_leads(self):
        fake_summary = {"total_tenders": 20, "total_value": 5000000.0, "po_received": 6, "top_client": "ABC Ltd", "win_rate": 30.0}
        fake_leads = [
            {"lead_id": "1", "offer_no": "GEM1", "client_name": "Gov Dept A", "items_summary": "Steam traps", "captured_at": "2026-11-01T00:00:00+00:00", "status": "new"},
            {"lead_id": "2", "offer_no": "GEM2", "client_name": "Gov Dept B", "items_summary": "Valves", "captured_at": "2026-10-01T00:00:00+00:00", "status": "reviewed"},
        ]
        store = type("FakeStore", (), {"list_all": lambda self: fake_leads})()
        with patch("utils.tender_loader.get_tender_summary", return_value=fake_summary), \
             patch("agent_core.gem_tender_extension.tender_lead_store.get_gem_tender_lead_store", return_value=store):
            result = llm_tools.tool_get_tender_status({}, "desk2")

        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["tender_summary"], fake_summary)
        self.assertEqual(result["gem_leads_total"], 2)
        self.assertEqual(result["gem_leads_awaiting_review"], 1)
        self.assertEqual(result["gem_leads_awaiting_review_preview"][0]["client_name"], "Gov Dept A")

    def test_fiscal_year_arg_forwarded_to_get_tender_summary(self):
        store = type("FakeStore", (), {"list_all": lambda self: []})()
        with patch("utils.tender_loader.get_tender_summary", return_value={}) as mock_summary, \
             patch("agent_core.gem_tender_extension.tender_lead_store.get_gem_tender_lead_store", return_value=store):
            llm_tools.tool_get_tender_status({"fiscal_year": "2025-26"}, "md")
        mock_summary.assert_called_once_with("2025-26")


# ---------------------------------------------------------------------------
# E. get_visit_schedule — mirrors visit_tracker.load_visits()/get_followups_due()
# ---------------------------------------------------------------------------
class TestGetVisitSchedule(unittest.TestCase):
    def test_customer_name_returns_that_customers_own_visit_history(self):
        df = pd.DataFrame([{"Client Name": "ABC Engineers", "Visit Date": "2026-11-01", "Outcome": "Positive"}])
        with patch("visit_tracker.load_visits", return_value=df), patch("visit_tracker.get_followups_due") as mock_due:
            result = llm_tools.tool_get_visit_schedule({"customer_name": "ABC"}, "desk1")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["mode"], "customer_history")
        mock_due.assert_not_called()

    def test_no_customer_name_returns_followups_due_default_7_days(self):
        due_df = pd.DataFrame([{"Client Name": "XYZ Traders", "Next Follow-up Date": "2026-11-10"}])
        with patch("visit_tracker.load_visits") as mock_load, patch("visit_tracker.get_followups_due", return_value=due_df) as mock_due:
            result = llm_tools.tool_get_visit_schedule({}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["mode"], "followups_due")
        mock_due.assert_called_once_with(days=7)
        mock_load.assert_not_called()

    def test_days_ahead_arg_forwarded(self):
        with patch("visit_tracker.get_followups_due", return_value=pd.DataFrame()) as mock_due:
            llm_tools.tool_get_visit_schedule({"days_ahead": 14}, "md")
        mock_due.assert_called_once_with(days=14)


# ---------------------------------------------------------------------------
# F. get_data_accuracy_report — mirrors agent_core.data_accuracy.service.get_report()
# ---------------------------------------------------------------------------
class TestGetDataAccuracyReport(unittest.TestCase):
    def test_returns_the_real_cached_report_unmodified(self):
        fake_report = {"generated_at": "2026-11-19T00:00:00Z", "findings": [{"category": "sales", "status": "MATCH"}]}
        with patch("agent_core.data_accuracy.service.get_report", return_value=fake_report):
            result = llm_tools.tool_get_data_accuracy_report({}, "md")
        self.assertEqual(result, {"status": "OBSERVED", "report": fake_report})


# ---------------------------------------------------------------------------
# G. get_pending_approvals — mirrors services.unified_approvals_service.list_unified_pending()
# ---------------------------------------------------------------------------
class TestGetPendingApprovals(unittest.TestCase):
    def test_returns_the_real_unified_pending_list(self):
        from routers.ai_chat import _tool_get_pending_approvals

        fake_result = {"pending": [{"source_type": "rfq", "item_id": "1"}], "total_pending": 1, "counts_by_source": {"rfq": 1}, "source_errors": {}}
        with patch("services.unified_approvals_service.list_unified_pending", return_value=fake_result) as mock_list:
            result = _tool_get_pending_approvals({}, "md", "priya")
        mock_list.assert_called_once_with("md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["total_pending"], 1)

    def test_permission_error_is_reported_honestly_not_crashed(self):
        from routers.ai_chat import _tool_get_pending_approvals

        with patch("services.unified_approvals_service.list_unified_pending", side_effect=PermissionError("md only")):
            result = _tool_get_pending_approvals({}, "desk1", "someone")
        self.assertEqual(result["status"], "UNAUTHORIZED")


# ---------------------------------------------------------------------------
# H. get_alerts — mirrors routers.alerts._compute_alerts() + legacy_alert_access
# ---------------------------------------------------------------------------
class TestGetAlerts(unittest.TestCase):
    def test_returns_the_same_role_filtered_shape_the_real_alerts_page_gets(self):
        from routers.ai_chat import _tool_get_alerts

        fake_data = {"groups": {"outstanding": [{"priority": "CRITICAL", "message": "x"}], "stock": [], "billing": [], "tender": []}, "critical_count": 1, "high_count": 0, "total_count": 1}
        with patch("routers.alerts._compute_alerts", return_value=fake_data), \
             patch("services.cache.get_or_set", side_effect=lambda key, ttl, loader: (loader(), False)):
            result = _tool_get_alerts({}, "desk4", "stockmgr")

        # desk4 is never allowed the outstanding group (LEGACY_GROUP_ROLES) —
        # confirms the real per-role filter ran, not a raw passthrough.
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["groups"]["outstanding"], [])
        self.assertEqual(result["critical_count"], 0)


if __name__ == "__main__":
    unittest.main()
