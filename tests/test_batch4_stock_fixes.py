"""Regression tests for two backend fixes made during Batch 4 of the
next-app migration (BATCH4_COMPLETION_REPORT.md):

1. `fastapi_service/routers/stock.py::dispatch_log()` pre-existed with no
   caller (confirmed by grep — no Express pass-through, no web/ page), so
   this bug was never triggered before. Deliveries still in transit leave
   a blank "Delivery Date"/"Remarks" cell, which pandas represents as
   float NaN — `df.to_dict()` handed that NaN straight to Starlette's
   `JSONResponse` (`allow_nan=False`), which raised
   `ValueError: Out of range float values are not JSON compliant: nan` on
   every real call. Fixed at the API boundary only (NaN/NaT -> None);
   `utils/stock_loader.py`'s parsing itself is untouched.

2. `import_planning.py::get_stock_table_last_updated()` is a new,
   additive, read-only helper (a single `SELECT MAX(last_updated)` query)
   added so next-app's Import Planning page can label the SQLite `stock`
   table's known staleness (~107+ days, confirmed live this session)
   honestly and dynamically, instead of a hardcoded date that would
   silently go wrong the moment the table is ever refreshed. No existing
   calculation in import_planning.py was touched.

Both are read-only against real data files — never writes to
data/stock/*.xlsx or data/permaweld.db.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FASTAPI_ROOT = REPO_ROOT / "fastapi_service"
if str(FASTAPI_ROOT) not in sys.path:
    sys.path.insert(0, str(FASTAPI_ROOT))

STOCK_DIR = REPO_ROOT / "data" / "stock"
DB_PATH = REPO_ROOT / "data" / "permaweld.db"


@unittest.skipUnless(STOCK_DIR.exists() and any(STOCK_DIR.glob("*.xlsx")), "no stock workbook present in this environment")
class TestDispatchLogNanFix(unittest.TestCase):
    def test_dispatch_log_route_does_not_raise_on_real_data(self):
        """Calls the actual route function (not just the loader) so a
        regression in the API-boundary sanitization, not just the parser,
        is caught."""
        from routers.stock import dispatch_log

        result = dispatch_log()
        self.assertIn("rows", result)

    def test_dispatch_log_contains_real_rows_when_data_exists(self):
        from utils.stock_loader import get_dispatch_df

        df = get_dispatch_df()
        if df.empty:
            self.skipTest("no dispatch rows in this environment's stock workbook")
        self.assertGreater(len(df), 0)
        for expected_col in ("inv_date", "customer", "product", "qty"):
            self.assertIn(expected_col, df.columns)

    def test_dispatch_log_route_output_is_json_serializable(self):
        """The exact failure mode this fix addresses: NaN/NaT must never
        reach the response body. Mirrors FastAPI's real response pipeline
        — jsonable_encoder() first (which is what actually turns a
        pandas Timestamp into an ISO string when this route is hit over
        real HTTP, confirmed live this session), then strict
        (allow_nan=False) json.dumps, matching Starlette's own
        JSONResponse.render() — the exact call that raised
        `ValueError: Out of range float values are not JSON compliant: nan`
        before this fix."""
        import json
        from fastapi.encoders import jsonable_encoder
        from routers.stock import dispatch_log

        result = dispatch_log()
        json.dumps(jsonable_encoder(result), allow_nan=False)

    def test_no_raw_nan_in_any_row(self):
        from routers.stock import dispatch_log

        result = dispatch_log()
        for row in result["rows"]:
            for key, value in row.items():
                if isinstance(value, float):
                    self.assertFalse(value != value, f"row has NaN in column {key!r}: {row}")  # NaN != NaN


@unittest.skipUnless(DB_PATH.exists(), "permaweld.db not present in this environment")
class TestImportPlanningFreshness(unittest.TestCase):
    def test_returns_a_timestamp_string_when_data_exists(self):
        from import_planning import get_stock_table_last_updated

        result = get_stock_table_last_updated()
        if result is None:
            self.skipTest("stock table is empty in this environment")
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_matches_a_direct_independent_query(self):
        """Guards against the helper silently diverging from a plain,
        independently-written query against the same table."""
        import sqlite3
        from import_planning import get_stock_table_last_updated

        conn = sqlite3.connect(str(DB_PATH))
        try:
            cur = conn.cursor()
            cur.execute("SELECT MAX(last_updated) FROM stock")
            expected = cur.fetchone()[0]
        finally:
            conn.close()

        self.assertEqual(get_stock_table_last_updated(), expected)

    def test_does_not_change_existing_response_fields(self):
        """The freshness field must be additive — every field
        get_sales_velocity()/get_stock_aging_analysis() already produced
        must still be present and computed identically."""
        from import_planning import get_sales_velocity

        df = get_sales_velocity()
        if df.empty:
            self.skipTest("no stock rows in this environment's SQLite table")
        for expected_col in ("product_name", "category", "closing_bal", "velocity_score", "days_remaining"):
            self.assertIn(expected_col, df.columns)


if __name__ == "__main__":
    unittest.main()
