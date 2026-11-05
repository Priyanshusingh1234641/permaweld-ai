"""Owner decision (2026-11-05) — STEP 3. Tally's own P&L "Closing Stock"
line was confirmed live NOT to respect the requested period end date (it
returns the same value regardless of SVTODATE), making "Opening Stock" ==
"Closing Stock" in the FY2026-27 YTD P&L and silently zeroing the real
stock-movement contribution to Cost of Sales. smart_accounts.py::
_stock_movement_note() computes the one reliably-date-scoped figure
available (the plain "Stock Summary" report) as a SEPARATE, explicitly
labeled "for accountant review" annotation — never folded into net_profit.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import smart_accounts as sa
import tally_mcp


def _stock_result(value, status="success"):
    return {"status": status, "total_value": value}


class TestStockMovementNote(unittest.TestCase):
    def test_stock_drawn_down_reports_positive_overstatement_note(self):
        with patch.object(tally_mcp, "get_stock_summary_total_value", side_effect=[
            _stock_result(18129429.20),  # opening (prior FY end)
            _stock_result(5433694.46),   # closing (period end)
        ]):
            note = sa._stock_movement_note("2026-04-01", "2026-11-05")

        self.assertIsNotNone(note)
        self.assertEqual(note["opening_stock_value"], 18129429.20)
        self.assertEqual(note["closing_stock_value"], 5433694.46)
        self.assertAlmostEqual(note["stock_value_change"], -12695734.74, delta=0.01)
        self.assertIn("overstated", note["note"])
        self.assertIn("FOR ACCOUNTANT REVIEW", note["label"])

    def test_stock_built_up_reports_rose_note_not_overstatement(self):
        with patch.object(tally_mcp, "get_stock_summary_total_value", side_effect=[
            _stock_result(1000000.0),
            _stock_result(1500000.0),
        ]):
            note = sa._stock_movement_note("2026-04-01", "2026-11-05")

        self.assertIsNotNone(note)
        self.assertEqual(note["stock_value_change"], 500000.0)
        self.assertIn("rose", note["note"])
        self.assertNotIn("overstated", note["note"])

    def test_opening_date_resolves_to_correct_prior_fiscal_year_start(self):
        captured = []

        def fake_fetch(from_date, to_date):
            captured.append((from_date, to_date))
            return _stock_result(0.0)

        with patch.object(tally_mcp, "get_stock_summary_total_value", side_effect=fake_fetch):
            sa._stock_movement_note("2026-04-01", "2026-11-05")

        # Opening call: prior FY (2025-04-01 to 2026-03-31, the day before period_start).
        self.assertEqual(captured[0], ("2025-04-01", "2026-03-31"))
        # Closing call: exactly the period this P&L itself is reporting on.
        self.assertEqual(captured[1], ("2026-04-01", "2026-11-05"))

    def test_returns_none_when_opening_fetch_unavailable(self):
        with patch.object(tally_mcp, "get_stock_summary_total_value", side_effect=[
            _stock_result(None, status="unavailable"),
            _stock_result(5433694.46),
        ]):
            note = sa._stock_movement_note("2026-04-01", "2026-11-05")
        self.assertIsNone(note)

    def test_returns_none_when_closing_fetch_errors(self):
        with patch.object(tally_mcp, "get_stock_summary_total_value", side_effect=[
            _stock_result(18129429.20),
            _stock_result(None, status="error"),
        ]):
            note = sa._stock_movement_note("2026-04-01", "2026-11-05")
        self.assertIsNone(note)

    def test_real_pl_from_tally_includes_the_note_as_a_separate_field(self):
        pl_result = {
            "status": "success", "sales": 58710712.99, "cost_of_sales": -18426696.99,
            "gross_profit": 39484016.00, "indirect_income": 251643.43,
            "indirect_expenses": -14273521.71, "tax_expenses": 0.0,
            "net_profit": 25462137.72, "categories": [],
        }
        with patch("tally_mcp.get_profit_loss", return_value=pl_result), \
             patch.object(sa, "_stock_movement_note", return_value={"label": "FOR ACCOUNTANT REVIEW", "stock_value_change": -12695734.74}):
            result = sa._real_pl_from_tally()

        self.assertEqual(result["status"], "PROVISIONAL")
        self.assertEqual(result["net_profit"], 25462137.72)  # unaffected by the note
        self.assertEqual(result["stock_movement_note"]["stock_value_change"], -12695734.74)


if __name__ == "__main__":
    unittest.main()
