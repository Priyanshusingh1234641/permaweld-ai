"""Payables, P&L and the month-vs-last-month tile in the 7 PM report.

Hermetic: every live source (bills_current, smart_accounts) is stubbed;
no Tally, no network, no store, no PDF written to a real path.

Owner request, 2026-12-13: the report covered receivables in detail and
carried neither what the business OWES nor whether it is PROFITABLE, and
the "sales this month vs same days last month" tile showed both figures
without the comparison.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (REPO_ROOT, REPO_ROOT / "fastapi_service"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from agent_core.daily_reporting.pdf_report import NOT_AVAILABLE, _vs_last_month  # noqa: E402
from agent_core.daily_reporting.report_engine_v2 import (  # noqa: E402
    compute_payables_section,
    compute_pnl_section,
)

# Live-measured 2026-12-13.
SUNDRY_CREDITORS = 1_791_403.84
BILL_WISE_PAYABLE = 6_495_946.58
NET_PROFIT = 3_797_879.02


class FakeSnapshot:
    def __init__(self, available=True, total=BILL_WISE_PAYABLE, bill_count=120, party_count=55, parties=None):
        self.available = available
        self.total = total
        self.bill_count = bill_count
        self.party_count = party_count
        self._parties = parties if parties is not None else [
            {"party": f"SUPPLIER {i}", "total_outstanding": 1000.0 * (9 - i), "bill_count": i, "max_overdue_days": 10 * i}
            for i in range(1, 9)
        ]

    def by_party(self):
        return self._parties


def _patch_payables(headline, snapshot):
    return patch.multiple(
        "agent_core.tally_history.bills_current",
        headline_for=lambda _e: headline,
        current_payables=lambda: snapshot,
        snapshot_is_exact=lambda _e: True,
    )


class PayablesSectionTests(unittest.TestCase):
    def test_the_headline_is_tallys_sundry_creditors_group_balance(self):
        headline = {"available": True, "amount": SUNDRY_CREDITORS,
                    "source_label": "Tally Balance Sheet ledger balance", "synced_at": "2026-12-13T05:00:00+00:00"}
        with _patch_payables(headline, FakeSnapshot()):
            section = compute_payables_section()
        self.assertEqual(section["total"], SUNDRY_CREDITORS)
        self.assertEqual(section["total_source"], "Tally Balance Sheet ledger balance")
        self.assertEqual(section["data_as_of"], "2026-12-13T05:00:00+00:00")

    def test_the_bill_wise_total_is_reported_alongside_not_instead(self):
        """The two disagree materially on this data (Rs 17.9 L group vs
        Rs 65.0 L bill-wise). Hiding either would be the bug."""
        headline = {"available": True, "amount": SUNDRY_CREDITORS, "source_label": "x", "synced_at": None}
        with _patch_payables(headline, FakeSnapshot()):
            section = compute_payables_section()
        self.assertEqual(section["bill_wise_total"], BILL_WISE_PAYABLE)
        self.assertNotEqual(section["bill_wise_total"], section["total"])
        self.assertIn("need not agree", section["top_suppliers_basis"])

    def test_exactly_five_top_suppliers_largest_first(self):
        headline = {"available": True, "amount": SUNDRY_CREDITORS, "source_label": "x", "synced_at": None}
        with _patch_payables(headline, FakeSnapshot()):
            section = compute_payables_section()
        self.assertEqual(len(section["top_suppliers"]), 5)
        amounts = [s["amount"] for s in section["top_suppliers"]]
        self.assertEqual(amounts, sorted(amounts, reverse=True))
        self.assertEqual(section["top_suppliers"][0]["name"], "SUPPLIER 1")

    def test_an_unavailable_headline_is_NOT_AVAILABLE_never_zero(self):
        """A missing figure reported as 0 would read as "we owe nothing"."""
        headline = {"available": False, "amount": None, "source_label": "x", "synced_at": None, "reason": "never synced"}
        with _patch_payables(headline, FakeSnapshot(available=False, total=None)):
            section = compute_payables_section()
        self.assertEqual(section["total"], NOT_AVAILABLE)
        self.assertEqual(section["bill_wise_total"], NOT_AVAILABLE)
        self.assertEqual(section["top_suppliers"], [])

    def test_no_open_bills_is_distinct_from_unavailable(self):
        headline = {"available": True, "amount": 0.0, "source_label": "x", "synced_at": None}
        with _patch_payables(headline, FakeSnapshot(total=0.0, bill_count=0, party_count=0, parties=[])):
            section = compute_payables_section()
        self.assertEqual(section["total"], 0.0)
        self.assertEqual(section["bill_wise_total"], 0.0)
        self.assertEqual(section["top_suppliers"], [])

    def test_a_raising_source_does_not_crash_the_report(self):
        def boom(_e=None):
            raise RuntimeError("tally down")

        with patch("agent_core.tally_history.bills_current.headline_for", boom):
            section = compute_payables_section()
        self.assertEqual(section["total"], NOT_AVAILABLE)
        self.assertIn("tally down", section["exception"])


class PnlSectionTests(unittest.TestCase):
    def test_it_reads_the_same_source_as_the_pnl_page(self):
        pl = {"net_profit": NET_PROFIT, "total_revenue": 71_341_062.49,
              "gross_profit": 32_651_919.12, "np_margin": 5.32, "data_source": "tally"}
        with patch("smart_accounts.calculate_pl", return_value=pl):
            section = compute_pnl_section()
        self.assertEqual(section["net_profit"], NET_PROFIT)
        self.assertEqual(section["revenue"], 71_341_062.49)
        self.assertTrue(section["is_real_tally_data"])

    def test_a_heuristic_fallback_is_flagged_as_not_real(self):
        """Observed live 2026-12-12: calculate_pl() returned a plausible
        -Rs 1,80,000 from `heuristic_estimate` while Tally was down. The
        figure looked real and meant nothing."""
        pl = {"net_profit": -180_000.0, "data_source": "heuristic_estimate", "billing_revenue": 0}
        with patch("smart_accounts.calculate_pl", return_value=pl):
            section = compute_pnl_section()
        self.assertEqual(section["net_profit"], -180_000.0)
        self.assertEqual(section["data_source"], "heuristic_estimate")
        self.assertFalse(section["is_real_tally_data"], "a heuristic estimate must never pass as Tally data")

    def test_an_empty_result_is_not_available_not_zero_profit(self):
        with patch("smart_accounts.calculate_pl", return_value={}):
            section = compute_pnl_section()
        self.assertEqual(section["net_profit"], NOT_AVAILABLE)
        self.assertFalse(section["is_real_tally_data"])

    def test_a_raising_source_does_not_crash_the_report(self):
        with patch("smart_accounts.calculate_pl", side_effect=RuntimeError("boom")):
            section = compute_pnl_section()
        self.assertEqual(section["net_profit"], NOT_AVAILABLE)
        self.assertIn("boom", section["exception"])


class MonthVsLastMonthTileTests(unittest.TestCase):
    def test_a_real_decline_shows_a_negative_percentage(self):
        """Live 2026-12-13: Rs 12,56,124.81 this month against
        Rs 25,25,108.59 over the same days last month."""
        out = _vs_last_month({
            "sales_month_to_date": {"total": 1_256_124.81},
            "sales_same_days_last_month": {"total": 2_525_108.59},
        })
        self.assertIn("-50%", out)
        self.assertIn("#C62828", out, "a decline must be red")

    def test_growth_shows_a_signed_positive_percentage(self):
        out = _vs_last_month({
            "sales_month_to_date": {"total": 200.0},
            "sales_same_days_last_month": {"total": 100.0},
        })
        self.assertIn("+100%", out)
        self.assertIn("#2E7D32", out, "growth must be green")

    def test_no_last_month_figure_yields_no_comparison_at_all(self):
        """Never a fabricated 0% against an unknown base."""
        self.assertEqual(_vs_last_month({
            "sales_month_to_date": {"total": 200.0},
            "sales_same_days_last_month": {"total": NOT_AVAILABLE},
        }), "")

    def test_a_zero_base_shows_the_real_figure_but_no_percentage(self):
        """Last month genuinely being zero is a real fact worth showing;
        the percentage is what has to be withheld, because dividing by it
        would crash the whole report render."""
        out = _vs_last_month({
            "sales_month_to_date": {"total": 200.0},
            "sales_same_days_last_month": {"total": 0.0},
        })
        self.assertIn("vs", out)
        self.assertNotIn("%", out)

    def test_an_unavailable_this_month_still_shows_last_month(self):
        out = _vs_last_month({
            "sales_month_to_date": {"total": NOT_AVAILABLE},
            "sales_same_days_last_month": {"total": 100.0},
        })
        self.assertIn("vs", out)
        self.assertNotIn("%", out)


class ReportWiringTests(unittest.TestCase):
    def test_compute_report_v2_exposes_both_new_sections(self):
        """Guards the wiring: a section computed but never attached would
        silently never render."""
        import inspect

        from agent_core.daily_reporting import report_engine_v2 as eng

        source = inspect.getsource(eng.compute_report_v2)
        self.assertIn("compute_payables_section()", source)
        self.assertIn("compute_pnl_section()", source)
        self.assertIn('"payables": payables', source)
        self.assertIn('"pnl": pnl', source)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
