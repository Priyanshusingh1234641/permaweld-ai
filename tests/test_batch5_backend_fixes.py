"""Regression tests for two backend fixes made during Batch 5 of the
next-app migration (BATCH5_COMPLETION_REPORT.md):

1. `quarter_validation.py::get_quarter_validation_report()` filtered
   "current quarter" sales by quarter LABEL only (e.g. "Q2"), ignoring the
   year column. Since `data/permaweld.db`'s `sales` table contains only
   FY2022-23 rows, this silently matched 2022's Q2 figures and presented
   them as 2026's "current quarter" revenue/orders — same numbers, wrong
   year, no error, no warning. Fixed by requiring both quarter AND year to
   match; an actually-absent current quarter now correctly returns 0
   rather than a stale, mislabeled figure.

2. `agents/orchestrator.py::get_dollar_trend()` computed a genuine
   live/fallback status via `get_live_usd_inr()` but dropped it before
   returning — no caller could tell a real exchangerate-api.com quote
   from the hardcoded 96.13 emergency fallback. Added `rate_status`/
   `rate_source` as additive fields only; no existing field or
   calculation changed.

Both read-only against real data files — never writes to
data/permaweld.db or calls the live FX API in a way that could fail the
test suite when offline (mocked where needed).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DB_PATH = REPO_ROOT / "data" / "permaweld.db"


@unittest.skipUnless(DB_PATH.exists(), "permaweld.db not present in this environment")
class TestQuarterValidationYearFix(unittest.TestCase):
    def test_current_quarter_never_matches_a_different_year(self):
        """The core regression: a quarter-only match used to return
        whichever year happened to have that quarter label first."""
        import pandas as pd
        from quarter_validation import get_current_quarter, get_quarter_validation_report

        report = get_quarter_validation_report()
        q = get_current_quarter()

        # Any "current" row counted toward current_revenue/current_orders
        # must actually belong to the real current year.
        qtr_sales = pd.DataFrame(report["quarterly_data"])
        if not qtr_sales.empty:
            matching_wrong_year = qtr_sales[
                (qtr_sales["quarter"] == q["quarter"]) & (qtr_sales["year"].astype(str) != str(q["year"]))
            ]
            if not matching_wrong_year.empty:
                # A same-quarter-different-year row exists in the data —
                # exactly the scenario this bug mishandled. Confirm it was
                # NOT what padded current_revenue/current_orders.
                wrong_year_total = float(matching_wrong_year["revenue"].sum())
                self.assertNotEqual(report["current_revenue"], wrong_year_total)

    def test_no_current_year_data_yields_zero_not_a_stale_figure(self):
        """Documents the known current state of this environment's data
        (sales table capped at FY2022-23, confirmed live this session):
        current_revenue/current_orders should honestly be 0, not a
        recycled prior-year number."""
        import sqlite3

        from quarter_validation import get_current_quarter, get_quarter_validation_report

        q = get_current_quarter()
        conn = sqlite3.connect(str(DB_PATH))
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT COUNT(*) FROM sales WHERE substr(date,1,4) = ?",
                (str(q["year"]),),
            )
            real_current_year_rows = cur.fetchone()[0]
        finally:
            conn.close()

        report = get_quarter_validation_report()
        if real_current_year_rows == 0:
            self.assertEqual(report["current_revenue"], 0)
            self.assertEqual(report["current_orders"], 0)

    def test_response_shape_unchanged(self):
        from quarter_validation import get_quarter_validation_report

        report = get_quarter_validation_report()
        for key in ("quarter", "period", "quarterly_data", "top_customers", "customer_movement", "current_revenue", "current_orders"):
            self.assertIn(key, report)


class TestDollarTrendStatusFix(unittest.TestCase):
    def test_live_quote_surfaces_status_and_source(self):
        with patch("agents.orchestrator.get_live_usd_inr", return_value={"rate": 90.0, "date": "2026-09-04", "status": "live", "source": "exchangerate-api"}):
            from agents.orchestrator import get_dollar_trend

            result = get_dollar_trend()
            self.assertEqual(result["rate_status"], "live")
            self.assertEqual(result["rate_source"], "exchangerate-api")
            self.assertEqual(result["current_rate"], 90.0)

    def test_fallback_quote_is_labeled_as_such_not_silently_live(self):
        with patch("agents.orchestrator.get_live_usd_inr", return_value={"rate": 96.13, "date": "2026-09-04", "status": "cached"}):
            from agents.orchestrator import get_dollar_trend

            result = get_dollar_trend()
            self.assertEqual(result["rate_status"], "cached")
            self.assertNotEqual(result["rate_status"], "live")

    def test_existing_fields_unchanged(self):
        with patch("agents.orchestrator.get_live_usd_inr", return_value={"rate": 90.0, "date": "2026-09-04", "status": "live", "source": "exchangerate-api"}):
            from agents.orchestrator import get_dollar_trend

            result = get_dollar_trend()
            for key in ("current_rate", "change_1_year", "change_1_month", "trend", "alert", "recommendation"):
                self.assertIn(key, result)


if __name__ == "__main__":
    unittest.main()
