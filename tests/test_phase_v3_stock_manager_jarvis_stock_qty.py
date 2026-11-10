"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: "stock qty
everywhere ... JARVIS ... = latest Excel report" — the JARVIS/Data
Analyst AI's stock_qty metric tool (agent_core/stock_manager_reports/
stock_qty_metric.py, wired into agent_core/llm/tools.py's
tool_query_metric()).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_manager_reports.stock_qty_metric import stock_qty_from_latest_report


def _report(items):
    return {"report_date": "2026-11-09", "items": items}


class StockQtyFromLatestReportTests(unittest.TestCase):
    def test_none_dimension_sums_physical_items_only(self):
        report = _report([
            {"current_qty": 10.0, "is_service_item": False},
            {"current_qty": 5.0, "is_service_item": False},
            {"current_qty": 999.0, "is_service_item": True},  # excluded
        ])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = stock_qty_from_latest_report("none", {})
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 15.0)
        self.assertEqual(result["rows"], [{"total": 15.0}])
        self.assertEqual(result["data_as_of"], "2026-11-09")
        self.assertEqual(result["data_as_of_basis"], "stock_manager_report")

    def test_product_group_dimension_breaks_down_by_business_unit(self):
        report = _report([
            {"current_qty": 10.0, "is_service_item": False, "business_unit": "OMEGA"},
            {"current_qty": 5.0, "is_service_item": False, "business_unit": "OMEGA"},
            {"current_qty": 20.0, "is_service_item": False, "business_unit": "TLV"},
        ])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = stock_qty_from_latest_report("product_group", {})
        rows_by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertEqual(rows_by_group["OMEGA"], 15.0)
        self.assertEqual(rows_by_group["TLV"], 20.0)
        self.assertEqual(result["rows"][0]["product_group"], "TLV")  # sorted desc by value

    def test_missing_business_unit_falls_back_to_unclassified(self):
        report = _report([{"current_qty": 1.0, "is_service_item": False, "business_unit": None}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = stock_qty_from_latest_report("product_group", {})
        self.assertEqual(result["rows"][0]["product_group"], "Unclassified")

    def test_no_report_ever_received_returns_none_never_an_error(self):
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            self.assertIsNone(stock_qty_from_latest_report("none", {}))

    def test_unsupported_dimension_returns_none_to_fall_through(self):
        report = _report([{"current_qty": 1.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            self.assertIsNone(stock_qty_from_latest_report("state", {}))
            self.assertIsNone(stock_qty_from_latest_report("customer", {}))

    def test_a_filter_returns_none_to_fall_through(self):
        report = _report([{"current_qty": 1.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            self.assertIsNone(stock_qty_from_latest_report("none", {"product_group": "OMEGA"}))

    def test_caveat_clarifies_the_source_is_the_stock_manager_report(self):
        report = _report([{"current_qty": 1.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = stock_qty_from_latest_report("none", {})
        self.assertIn("stock manager's latest daily Excel report", result["caveat"])


class ToolQueryMetricRedirectTests(unittest.TestCase):
    """tool_query_metric() (agent_core/llm/tools.py) must redirect
    stock_qty to the stock manager report, and must NOT redirect any
    other metric, dimension/filter it can't serve, or a date-ranged
    call (stock_qty has no date column to filter by anyway)."""

    def test_stock_qty_redirects_when_a_report_exists(self):
        from agent_core.llm.tools import tool_query_metric

        report = _report([{"current_qty": 42.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store, \
             patch("agent_core.analytics_store.query_metric.query_metric") as mock_qm:
            mock_store.return_value.get_latest_report.return_value = report
            result = tool_query_metric({"metric": "stock_qty", "dimension": "none"}, role="md")
        self.assertEqual(result["total"], 42.0)
        self.assertEqual(result["data_as_of_basis"], "stock_manager_report")
        mock_qm.assert_not_called()

    def test_stock_qty_falls_through_to_tally_when_no_report_exists(self):
        from agent_core.llm.tools import tool_query_metric

        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store, \
             patch("agent_core.analytics_store.query_metric.query_metric", return_value={"status": "success", "metric": "stock_qty"}) as mock_qm:
            mock_store.return_value.get_latest_report.return_value = None
            result = tool_query_metric({"metric": "stock_qty", "dimension": "none"}, role="md")
        mock_qm.assert_called_once()
        self.assertEqual(result["status"], "success")

    def test_a_different_metric_is_never_redirected(self):
        from agent_core.llm.tools import tool_query_metric

        with patch("agent_core.analytics_store.query_metric.query_metric", return_value={"status": "success", "metric": "sales_amount"}) as mock_qm:
            tool_query_metric({"metric": "sales_amount", "dimension": "none"}, role="md")
        mock_qm.assert_called_once()

    def test_stock_qty_with_a_date_range_is_never_redirected(self):
        from agent_core.llm.tools import tool_query_metric

        with patch("agent_core.stock_manager_reports.stock_qty_metric.stock_qty_from_latest_report") as mock_redirect, \
             patch("agent_core.analytics_store.query_metric.query_metric", return_value={"status": "error", "message": "no date column"}) as mock_qm:
            tool_query_metric({"metric": "stock_qty", "dimension": "none", "from_date": "2026-04-01", "to_date": "2026-04-30"}, role="md")
        mock_redirect.assert_not_called()
        mock_qm.assert_called_once()


if __name__ == "__main__":
    unittest.main()
