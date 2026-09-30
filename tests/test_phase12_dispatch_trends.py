"""Phase 12, Part 4 — Dispatch Consumption Trends regression tests.

Uses synthetic in-memory dispatch dataframes (never the real Dispatch Log)
for the deterministic classification logic, so these tests do not depend on
what real dispatch data happens to exist in this environment. A separate
real-data smoke test is skipped if the real stock files are absent.

Run with:
    python -m unittest tests.test_phase12_dispatch_trends -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

STOCK_DIR = REPO_ROOT / "data" / "stock"


def _real_stock_available() -> bool:
    return STOCK_DIR.exists() and any(STOCK_DIR.glob("*.xlsx"))


def _make_df(rows):
    import pandas as pd

    df = pd.DataFrame(rows)
    df["inv_date"] = pd.to_datetime(df["inv_date"])
    return df


class TestDispatchConsumptionTrends(unittest.TestCase):
    def test_empty_dispatch_log_is_honestly_unavailable(self):
        import pandas as pd

        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        with patch("utils.stock_loader.get_dispatch_df", return_value=pd.DataFrame()):
            result = build_dispatch_consumption_trends()
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_product_below_min_events_is_data_not_available_not_guessed(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        df = _make_df(
            [
                {"inv_date": "2026-04-01", "product": "Lonely Product", "qty": 10},
                {"inv_date": "2026-05-01", "product": "Lonely Product", "qty": 10},
            ]
        )
        with patch("utils.stock_loader.get_dispatch_df", return_value=df):
            result = build_dispatch_consumption_trends()
        product = next(p for p in result["products"] if p["product"] == "Lonely Product")
        self.assertEqual(product["status"], "DATA_NOT_AVAILABLE")
        self.assertNotIn("trend", product)

    def test_clear_increase_is_classified_increasing(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        df = _make_df(
            [
                {"inv_date": "2026-04-01", "product": "Rising Product", "qty": 10},
                {"inv_date": "2026-04-15", "product": "Rising Product", "qty": 10},
                {"inv_date": "2026-06-01", "product": "Rising Product", "qty": 50},
                {"inv_date": "2026-06-20", "product": "Rising Product", "qty": 50},
            ]
        )
        with patch("utils.stock_loader.get_dispatch_df", return_value=df):
            result = build_dispatch_consumption_trends()
        product = next(p for p in result["products"] if p["product"] == "Rising Product")
        self.assertEqual(product["trend"], "INCREASING")
        self.assertEqual(product["data_quality"], "real")

    def test_clear_decrease_is_classified_decreasing(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        df = _make_df(
            [
                {"inv_date": "2026-04-01", "product": "Fading Product", "qty": 50},
                {"inv_date": "2026-04-15", "product": "Fading Product", "qty": 50},
                {"inv_date": "2026-06-01", "product": "Fading Product", "qty": 5},
                {"inv_date": "2026-06-20", "product": "Fading Product", "qty": 5},
            ]
        )
        with patch("utils.stock_loader.get_dispatch_df", return_value=df):
            result = build_dispatch_consumption_trends()
        product = next(p for p in result["products"] if p["product"] == "Fading Product")
        self.assertEqual(product["trend"], "DECREASING")

    def test_roughly_equal_halves_are_steady_not_forced_into_a_direction(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        df = _make_df(
            [
                {"inv_date": "2026-04-01", "product": "Steady Product", "qty": 20},
                {"inv_date": "2026-04-15", "product": "Steady Product", "qty": 20},
                {"inv_date": "2026-06-01", "product": "Steady Product", "qty": 22},
                {"inv_date": "2026-06-20", "product": "Steady Product", "qty": 18},
            ]
        )
        with patch("utils.stock_loader.get_dispatch_df", return_value=df):
            result = build_dispatch_consumption_trends()
        product = next(p for p in result["products"] if p["product"] == "Steady Product")
        self.assertEqual(product["trend"], "STEADY")

    def test_weekly_totals_sum_to_the_real_total_quantity(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        df = _make_df(
            [
                {"inv_date": "2026-04-01", "product": "A", "qty": 10},
                {"inv_date": "2026-04-08", "product": "B", "qty": 20},
                {"inv_date": "2026-04-15", "product": "A", "qty": 30},
            ]
        )
        with patch("utils.stock_loader.get_dispatch_df", return_value=df):
            result = build_dispatch_consumption_trends()
        self.assertEqual(sum(w["total_qty"] for w in result["weekly_totals"]), 60.0)

    def test_never_imports_from_import_planning(self):
        """Guard against accidentally importing/reusing import_planning.py's
        stock-VALUE-based velocity_score, which does not represent dispatch
        consumption — a distinct concept this module must never conflate.
        Checks the module's actual imports, not prose (its own docstring
        explains this exclusion in words, which would otherwise false-positive
        a naive substring search)."""
        import ast
        import inspect

        from agent_core.stock_intelligence import dispatch_trends

        tree = ast.parse(inspect.getsource(dispatch_trends))
        imported_modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.add(node.module)
        self.assertFalse(any("import_planning" in m for m in imported_modules))

    @unittest.skipUnless(_real_stock_available(), "real stock data not present in this environment")
    def test_real_data_smoke(self):
        from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

        result = build_dispatch_consumption_trends()
        self.assertIn(result.get("status"), (None, "DATA_NOT_AVAILABLE"))
        if result.get("status") != "DATA_NOT_AVAILABLE":
            self.assertIn("coverage_note", result)
            self.assertIsInstance(result["weekly_totals"], list)
            self.assertIsInstance(result["products"], list)


if __name__ == "__main__":
    unittest.main()
