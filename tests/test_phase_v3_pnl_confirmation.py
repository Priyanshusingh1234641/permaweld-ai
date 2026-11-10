"""MASTER TASK v3, Item 7 (2026-11-10) — P&L provisional -> final switch.

reference/pnl_confirmation.json is the one owner-editable setting (a
config file, never code). A period confirmed there makes
smart_accounts._real_pl_from_tally() report "status": "ACCOUNTANT_
CONFIRMED" for THAT period only — every other period, confirmed or not,
is computed independently and stays "PROVISIONAL" by default. Covers
the config accessor, the smart_accounts.py integration (both the
explicit `year` arg and the default current-fiscal-year-to-date path),
and FinancialAgent's own caveat text for the confirmed case.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.config.pnl_confirmation as pnlc  # noqa: E402
import smart_accounts as sa  # noqa: E402
import tally_mcp  # noqa: E402


class _FixtureFile(unittest.TestCase):
    """Base class: points pnlc._PNL_CONFIRMATION_PATH at a throwaway
    file for the duration of each test — never the real
    reference/pnl_confirmation.json, so this suite is unaffected by
    whatever the owner has actually confirmed."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._fixture_path = Path(self._tmpdir.name) / "pnl_confirmation.json"
        self._patcher = patch.object(pnlc, "_PNL_CONFIRMATION_PATH", self._fixture_path)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()
        self._tmpdir.cleanup()

    def _write(self, confirmations):
        self._fixture_path.write_text(json.dumps({"confirmations": confirmations}), encoding="utf-8")


class TestGetPnlConfirmation(_FixtureFile):
    def test_missing_file_is_not_confirmed_never_raises(self):
        self.assertIsNone(pnlc.get_pnl_confirmation("2025-26"))
        self.assertFalse(pnlc.is_period_confirmed("2025-26"))

    def test_empty_confirmations_list_is_not_confirmed(self):
        self._write([])
        self.assertIsNone(pnlc.get_pnl_confirmation("2025-26"))

    def test_matching_period_and_status_is_confirmed(self):
        self._write([{"period": "2025-26", "pnl_status": "accountant_confirmed", "confirmed_by": "CA Sharma", "confirmed_on": "2026-11-10"}])
        result = pnlc.get_pnl_confirmation("2025-26")
        self.assertIsNotNone(result)
        self.assertEqual(result["confirmed_by"], "CA Sharma")
        self.assertTrue(pnlc.is_period_confirmed("2025-26"))

    def test_other_periods_are_unaffected_by_one_confirmed_period(self):
        """The core Item 7 requirement: a confirmation is per-period,
        never global."""
        self._write([{"period": "2025-26", "pnl_status": "accountant_confirmed"}])
        self.assertIsNone(pnlc.get_pnl_confirmation("2026-27"))
        self.assertIsNone(pnlc.get_pnl_confirmation("2024-25"))

    def test_wrong_status_value_is_not_confirmed(self):
        """Only the literal "accountant_confirmed" string counts — a
        typo or a different status (e.g. "pending") must never be
        treated as a confirmation."""
        self._write([{"period": "2025-26", "pnl_status": "pending"}])
        self.assertIsNone(pnlc.get_pnl_confirmation("2025-26"))

    def test_malformed_json_degrades_to_not_confirmed_never_raises(self):
        self._fixture_path.write_text("{not valid json", encoding="utf-8")
        self.assertIsNone(pnlc.get_pnl_confirmation("2025-26"))


def _tally_pl_result():
    return {
        "status": "success", "sales": 88028460.29, "cost_of_sales": -46941201.21,
        "gross_profit": 41087259.08, "indirect_income": 2828393.36,
        "indirect_expenses": -40791266.30, "tax_expenses": 0.0,
        "net_profit": 3124386.14, "categories": [],
    }


class TestRealPlFromTallyConfirmationSwitch(_FixtureFile):
    def test_explicit_year_confirmed_reports_accountant_confirmed(self):
        self._write([{"period": "2025-26", "pnl_status": "accountant_confirmed", "confirmed_by": "CA Sharma", "confirmed_on": "2026-11-10"}])
        with patch("tally_mcp.get_profit_loss", return_value=_tally_pl_result()), \
             patch.object(sa, "_stock_movement_note", return_value=None):
            result = sa._real_pl_from_tally(year="2025-26")

        self.assertEqual(result["status"], "ACCOUNTANT_CONFIRMED")
        self.assertEqual(result["period"], "2025-26")
        self.assertEqual(result["pnl_confirmation"]["confirmed_by"], "CA Sharma")

    def test_explicit_year_not_confirmed_stays_provisional(self):
        self._write([])
        with patch("tally_mcp.get_profit_loss", return_value=_tally_pl_result()), \
             patch.object(sa, "_stock_movement_note", return_value=None):
            result = sa._real_pl_from_tally(year="2025-26")

        self.assertEqual(result["status"], "PROVISIONAL")
        self.assertIsNone(result["pnl_confirmation"])

    def test_confirming_one_year_never_confirms_a_different_year(self):
        self._write([{"period": "2025-26", "pnl_status": "accountant_confirmed"}])
        with patch("tally_mcp.get_profit_loss", return_value=_tally_pl_result()), \
             patch.object(sa, "_stock_movement_note", return_value=None):
            confirmed_year = sa._real_pl_from_tally(year="2025-26")
            other_year = sa._real_pl_from_tally(year="2026-27")

        self.assertEqual(confirmed_year["status"], "ACCOUNTANT_CONFIRMED")
        self.assertEqual(other_year["status"], "PROVISIONAL")

    def test_default_current_fiscal_year_to_date_period_label_and_confirmation(self):
        """No explicit `year` -> the current-FY-to-date path; its own
        period label must still be computed correctly (April-March,
        same convention _fiscal_year_bounds() uses) and checked against
        the confirmation file. Computes today's real FY label rather
        than freezing a date — _real_pl_from_tally() imports `date`
        locally, so there is nothing module-level to patch."""
        today = date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        current_fy_label = f"{fy_start_year}-{str(fy_start_year + 1)[-2:]}"

        self._write([{"period": current_fy_label, "pnl_status": "accountant_confirmed", "confirmed_by": "CA Sharma", "confirmed_on": "2026-11-10"}])
        with patch("tally_mcp.get_profit_loss", return_value=_tally_pl_result()), \
             patch.object(sa, "_stock_movement_note", return_value=None):
            result = sa._real_pl_from_tally()

        self.assertEqual(result["period"], current_fy_label)
        self.assertEqual(result["status"], "ACCOUNTANT_CONFIRMED")


class TestFinancialAgentConfirmedCaveat(unittest.TestCase):
    """Direct unit tests against _estimated_capability() — never needs
    real Tally data or the real confirmation file."""

    def test_confirmed_period_gets_a_final_not_provisional_caveat(self):
        from agent_core.agents.financial_agent import FinancialAgent

        pl = {
            "status": "ACCOUNTANT_CONFIRMED", "period": "2025-26",
            "pnl_confirmation": {"confirmed_by": "CA Sharma", "confirmed_on": "2026-11-10"},
            "gross_profit": 1000.0, "ebitda": 900.0, "ebitda_margin": 10.0,
            "net_profit": 500.0, "np_margin": 5.0, "stock_movement_note": None,
        }
        result = FinancialAgent._estimated_capability("profit_analysis", pl)
        self.assertEqual(result["data_quality"], "real")
        self.assertIn("CA Sharma", result["caveat"])
        self.assertIn("2025-26", result["caveat"])
        self.assertNotIn("PROVISIONAL", result["caveat"])

    def test_provisional_period_keeps_the_existing_caveat(self):
        from agent_core.agents.financial_agent import FinancialAgent

        pl = {
            "status": "PROVISIONAL", "period": "2026-27", "pnl_confirmation": None,
            "gross_profit": 1000.0, "ebitda": 900.0, "ebitda_margin": 10.0,
            "net_profit": 500.0, "np_margin": 5.0, "stock_movement_note": None,
        }
        result = FinancialAgent._estimated_capability("profit_analysis", pl)
        self.assertEqual(result["data_quality"], "provisional")
        self.assertIn("PROVISIONAL", result["caveat"])

    def test_estimated_fallback_path_is_unaffected(self):
        from agent_core.agents.financial_agent import FinancialAgent

        pl = {
            "status": "ESTIMATED_FALLBACK",
            "gross_profit": 1000.0, "ebitda": 900.0, "ebitda_margin": 10.0,
            "net_profit": 500.0, "np_margin": 5.0,
        }
        result = FinancialAgent._estimated_capability("profit_analysis", pl)
        self.assertEqual(result["data_quality"], "estimated")
        self.assertIn("ESTIMATED", result["caveat"])


if __name__ == "__main__":
    unittest.main()
