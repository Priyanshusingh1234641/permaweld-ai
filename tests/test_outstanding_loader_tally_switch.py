"""MASTER TASK v3 — Collections Agent audit, 2026-11-10.

utils/outstanding_loader.py::load_outstanding() is a SEPARATE, duplicate
module from smart_accounts.load_outstanding() (see
tests/test_phase_v3_outstanding_loader_switch.py for that one) — same
archived Excel file, different output shape (a dict of two sheets,
`total_outstanding` column rather than `pending_amount`). Real consumers:
fastapi_service/routers/client.py (client profile page), predictions.py
(/predictions cash-flow forecast) — both were silently reading two empty
DataFrames forever. get_outstanding_summary() additionally turned that
into a FABRICATED ZERO, worse than empty.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import utils.outstanding_loader as ol


def setUpModule():
    ol.reset_cache()


def tearDownModule():
    ol.reset_cache()


class TestLoadOutstandingDispatch(unittest.TestCase):
    def setUp(self):
        ol.reset_cache()

    def tearDown(self):
        ol.reset_cache()

    def test_tally_data_present_is_used_regardless_of_data_source_env(self):
        tally_df = pd.DataFrame([{"client_name": "JSW", "total_outstanding": 1000.0}])
        with patch.object(ol, "_load_sheet1_from_tally", return_value=tally_df), \
             patch.object(ol, "_load_from_excel") as mock_excel:
            result = ol.load_outstanding()
        self.assertTrue(result["sheet1"].equals(tally_df))
        self.assertTrue(result["sheet2"].empty)
        mock_excel.assert_not_called()

    def test_tally_empty_and_tally_only_mode_returns_empty_not_excel(self):
        with patch.object(ol, "_load_sheet1_from_tally", return_value=pd.DataFrame()), \
             patch("utils.data_source_mode.is_tally_only", return_value=True), \
             patch.object(ol, "_load_from_excel") as mock_excel:
            result = ol.load_outstanding()
        self.assertTrue(result["sheet1"].empty)
        self.assertTrue(result["sheet2"].empty)
        mock_excel.assert_not_called()

    def test_tally_empty_and_explicit_data_source_excel_falls_back(self):
        excel_result = {"sheet1": pd.DataFrame([{"client_name": "Legacy Co"}]), "sheet2": pd.DataFrame()}
        with patch.object(ol, "_load_sheet1_from_tally", return_value=pd.DataFrame()), \
             patch("utils.data_source_mode.is_tally_only", return_value=False), \
             patch.object(ol, "_load_from_excel", return_value=excel_result):
            result = ol.load_outstanding()
        self.assertTrue(result["sheet1"].equals(excel_result["sheet1"]))

    def test_result_is_cached(self):
        tally_df = pd.DataFrame([{"client_name": "JSW", "total_outstanding": 1000.0}])
        with patch.object(ol, "_load_sheet1_from_tally", return_value=tally_df) as mock_tally:
            ol.load_outstanding()
            ol.load_outstanding()
        mock_tally.assert_called_once()


class TestLoadSheet1FromTally(unittest.TestCase):
    def test_real_rollup_rows_pass_through_with_the_sheet1_shape(self):
        rollup_rows = [{
            "canonical_customer_id": "cust_1", "client_name": "Demo Customer 32",
            "identity_resolved": True, "total_outstanding": 3972084.0, "bill_count": 3,
            "days_0_30": 0.0, "days_30_60": 0.0, "days_60_90": 3972084.0,
            "days_90_180": 0.0, "days_180_360": 0.0, "days_360_plus": 0.0,
            "aging_category": "Low (60-90 days)",
        }]
        with patch("agent_core.tally_history.outstanding_rollup.build_outstanding_rollup_from_store", return_value=rollup_rows):
            df = ol._load_sheet1_from_tally()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["client_name"], "Demo Customer 32")
        self.assertEqual(df.iloc[0]["total_outstanding"], 3972084.0)

    def test_no_real_bills_returns_empty_not_an_error(self):
        with patch("agent_core.tally_history.outstanding_rollup.build_outstanding_rollup_from_store", return_value=[]):
            df = ol._load_sheet1_from_tally()
        self.assertTrue(df.empty)


class TestGetOutstandingSummary(unittest.TestCase):
    def setUp(self):
        ol.reset_cache()

    def tearDown(self):
        ol.reset_cache()

    def test_no_data_reports_not_available_never_a_fabricated_zero(self):
        with patch.object(ol, "load_outstanding", return_value={"sheet1": pd.DataFrame(), "sheet2": pd.DataFrame()}):
            summary = ol.get_outstanding_summary()
        self.assertEqual(summary["status"], "DATA_NOT_AVAILABLE")
        self.assertIsNone(summary["total_outstanding"])
        self.assertIsNone(summary["critical_clients"])

    def test_real_data_computes_a_real_summary(self):
        df = pd.DataFrame([
            {"client_name": "A", "total_outstanding": 1000.0, "aging_category": "Critical (>360 days)"},
            {"client_name": "B", "total_outstanding": 2000.0, "aging_category": "Normal (<60 days)"},
        ])
        with patch.object(ol, "load_outstanding", return_value={"sheet1": df, "sheet2": pd.DataFrame()}):
            summary = ol.get_outstanding_summary()
        self.assertEqual(summary["total_outstanding"], 3000.0)
        self.assertEqual(summary["critical_clients"], 1)
        self.assertEqual(summary["total_clients"], 2)


if __name__ == "__main__":
    unittest.main()
