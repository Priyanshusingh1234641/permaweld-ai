"""The after-a-restore runbook script's own decision logic.

Hermetic by construction: every function exercised here is one of the
pure ones at the top of `scripts/after_tally_restore.py` — no Tally, no
HTTP, no store, no services, no writes. The live phases are deliberately
NOT tested here; what matters is that the comparison verdicts, the
identity gate and the fiscal-date arithmetic cannot quietly report a
mismatch as a match.

Reference figures are the real, live-measured ones from
`reference/TALLY_TRUTH_2026-12-09.md`, so the tolerances are exercised
against production magnitudes rather than invented round numbers.
"""
from __future__ import annotations

import sys
import unittest
import unittest.mock
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from after_tally_restore import (  # noqa: E402
    KNOWN_GAP_TOLERANCE,
    MATCH,
    MISMATCH,
    UNAVAILABLE,
    WITHIN_KNOWN_GAP,
    Comparison,
    compare_amounts,
    compare_exact,
    compare_parties,
    compare_row,
    fiscal_year_bounds,
    fiscal_year_of,
    identity_verdict,
    month_bounds,
    overall_verdict,
    render_comparison_table,
)

# Live-measured, 2026-12-09, "Permaweld Private Limited 2026-27".
SUNDRY_DEBTORS = 13_887_990.71
BILLWISE_PENDING = 13_947_851.11
SUNDRY_CREDITORS = 1_706_449.04
STOCK_ALL_GROUPS = 16_369_471.23
TALLY_FY_SALES = 86_055_075.06
APP_FY_SALES = 86_012_595.0


class FiscalDateTests(unittest.TestCase):
    def test_two_digit_fiscal_year(self):
        self.assertEqual(fiscal_year_bounds("2026-27"), ("20260401", "20270331"))

    def test_four_digit_fiscal_year(self):
        self.assertEqual(fiscal_year_bounds("2026-2027"), ("20260401", "20270331"))

    def test_century_rollover(self):
        self.assertEqual(fiscal_year_bounds("2099-00"), ("20990401", "21000331"))

    def test_a_non_consecutive_span_is_rejected(self):
        with self.assertRaises(ValueError):
            fiscal_year_bounds("2026-28")

    def test_garbage_is_rejected_rather_than_guessed(self):
        for bad in ("2026", "FY2026-27x", "", "twenty-six"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fiscal_year_bounds(bad)

    def test_fiscal_year_of_uses_the_april_boundary(self):
        self.assertEqual(fiscal_year_of(date(2026, 12, 12)), "2026-27")
        self.assertEqual(fiscal_year_of(date(2026, 4, 1)), "2026-27")
        self.assertEqual(fiscal_year_of(date(2026, 3, 31)), "2025-26")
        self.assertEqual(fiscal_year_of(date(2027, 1, 1)), "2026-27")

    def test_month_bounds_is_month_to_date_not_the_whole_month(self):
        self.assertEqual(month_bounds(date(2026, 12, 12)), ("20261201", "20261212"))


class CompareAmountTests(unittest.TestCase):
    def test_identical_figures_match(self):
        verdict, diff, rel = compare_amounts(SUNDRY_DEBTORS, SUNDRY_DEBTORS)
        self.assertEqual(verdict, MATCH)
        self.assertEqual(diff, 0.0)
        self.assertEqual(rel, 0.0)

    def test_the_real_59860_outstanding_gap_is_a_mismatch_at_money_tolerance(self):
        """Bill-wise vs ledger balance differ by Rs 59,860.40 — 0.43%.
        That is a real, explained reconciling item, and it must NOT come
        back as a match at the default tolerance."""
        verdict, diff, rel = compare_amounts(BILLWISE_PENDING, SUNDRY_DEBTORS)
        self.assertEqual(verdict, MISMATCH)
        self.assertAlmostEqual(diff, 59_860.40, places=2)
        self.assertAlmostEqual(rel, 0.00431, places=5)

    def test_a_paisa_of_float_noise_still_matches(self):
        verdict, _, _ = compare_amounts(SUNDRY_DEBTORS + 0.01, SUNDRY_DEBTORS)
        self.assertEqual(verdict, MATCH)

    def test_a_missing_figure_is_unavailable_not_a_zero_match(self):
        """The failure this guards: reporting a blank app figure as
        matching a real Tally zero, or vice versa."""
        self.assertEqual(compare_amounts(None, 0.0)[0], UNAVAILABLE)
        self.assertEqual(compare_amounts(0.0, None)[0], UNAVAILABLE)
        self.assertEqual(compare_amounts(None, None)[0], UNAVAILABLE)

    def test_zero_on_the_tally_side_demands_an_exact_zero(self):
        self.assertEqual(compare_amounts(0.0, 0.0)[0], MATCH)
        self.assertEqual(compare_amounts(0.01, 0.0)[0], MISMATCH)
        self.assertIsNone(compare_amounts(0.0, 0.0)[2])

    def test_sign_errors_are_caught(self):
        """The 2026-12-09 stock sign bug class: same magnitude, wrong
        sign, must never read as a match."""
        verdict, _, _ = compare_amounts(-STOCK_ALL_GROUPS, STOCK_ALL_GROUPS)
        self.assertEqual(verdict, MISMATCH)


class CompareRowTests(unittest.TestCase):
    def test_the_005_percent_sales_gap_is_reported_as_a_known_gap_not_a_match(self):
        """The analytics store tracks Tally's Sales Register to 0.05%.
        That is a distinct, visible verdict — never folded into MATCH."""
        row = compare_row("Sales FY 2026-27", APP_FY_SALES, TALLY_FY_SALES, known_gap=True)
        self.assertEqual(row.verdict, WITHIN_KNOWN_GAP)
        self.assertLess(row.rel, KNOWN_GAP_TOLERANCE)

    def test_a_known_gap_flag_does_not_excuse_a_large_divergence(self):
        """The real -27% /api/sales/overview outlier must still fail even
        with the looser band."""
        row = compare_row("Sales FY 2026-27", 63_146_511.42, TALLY_FY_SALES, known_gap=True)
        self.assertEqual(row.verdict, MISMATCH)

    def test_without_the_flag_the_same_gap_is_a_plain_mismatch(self):
        row = compare_row("Sales FY 2026-27", APP_FY_SALES, TALLY_FY_SALES)
        self.assertEqual(row.verdict, MISMATCH)

    def test_payables_at_the_pre_fix_value_fails(self):
        """Payables were 81% overstated before the 2026-12-09 fix."""
        row = compare_row("Total payables", 3_092_575.53, SUNDRY_CREDITORS)
        self.assertEqual(row.verdict, MISMATCH)

    def test_payables_at_the_fixed_value_matches(self):
        row = compare_row("Total payables", SUNDRY_CREDITORS, SUNDRY_CREDITORS)
        self.assertEqual(row.verdict, MATCH)

    def test_exact_comparison_for_counts_and_dates(self):
        self.assertEqual(compare_exact("Open bills", 91, 91).verdict, MATCH)
        self.assertEqual(compare_exact("Open bills", 90, 91).verdict, MISMATCH)
        self.assertEqual(compare_exact("Last voucher", "2026-12-07", "2026-12-07").verdict, MATCH)
        self.assertEqual(compare_exact("Last voucher", "2026-12-02", "2026-12-07").verdict, MISMATCH)
        self.assertEqual(compare_exact("Last voucher", None, "2026-12-07").verdict, UNAVAILABLE)


class ComparePartyTests(unittest.TestCase):
    def test_every_customer_matching_reports_all_match(self):
        app = {"APPGCL": 1_831_926.0, "ACME ENGINEERING": 250_000.0}
        tally = {"APPGCL": 1_831_926.0, "ACME ENGINEERING": 250_000.0}
        result = compare_parties(app, tally)
        self.assertTrue(result["all_match"])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["total"], 2)

    def test_a_differing_amount_is_reported_per_party(self):
        result = compare_parties({"APPGCL": 1_800_000.0}, {"APPGCL": 1_831_926.0})
        self.assertFalse(result["all_match"])
        self.assertEqual(len(result["mismatched"]), 1)
        self.assertEqual(result["mismatched"][0]["party"], "APPGCL")

    def test_a_party_only_the_app_has_is_reported_not_dropped(self):
        """A phantom customer the app invented must surface, and must not
        be compared against an invented zero."""
        result = compare_parties({"GHOST LTD": 5_000.0}, {})
        self.assertFalse(result["all_match"])
        self.assertEqual(len(result["app_only"]), 1)
        self.assertEqual(result["app_only"][0]["tally"], None)
        self.assertEqual(result["app_only"][0]["verdict"], UNAVAILABLE)

    def test_a_party_only_tally_has_is_reported(self):
        """The 2026-12-09 failure mode in reverse: a real customer the
        app is missing entirely."""
        result = compare_parties({}, {"REAL CUSTOMER": 9_999.0})
        self.assertFalse(result["all_match"])
        self.assertEqual(len(result["tally_only"]), 1)
        self.assertEqual(result["tally_only"][0]["app"], None)

    def test_party_names_match_across_case_and_whitespace_only(self):
        result = compare_parties({"appgcl  ltd": 100.0}, {"APPGCL LTD": 100.0})
        self.assertTrue(result["all_match"])
        self.assertEqual(result["total"], 1)

    def test_the_displayed_name_is_tallys_spelling(self):
        result = compare_parties({"appgcl  ltd": 100.0}, {"APPGCL LTD": 100.0})
        self.assertEqual(result["total"], 1)
        # No mismatches to inspect, so re-check through a differing amount.
        result2 = compare_parties({"appgcl  ltd": 1.0}, {"APPGCL LTD": 100.0})
        self.assertEqual(result2["mismatched"][0]["party"], "APPGCL LTD")

    def test_two_empty_sides_trivially_match(self):
        result = compare_parties({}, {})
        self.assertTrue(result["all_match"])
        self.assertEqual(result["total"], 0)


class IdentityGateTests(unittest.TestCase):
    def test_the_real_2026_12_09_restore_passes(self):
        """Tally's UI said `... 2026-27 (Schedule Backup)` while its data
        interface answered the clean name — the suffix is a UI label only
        and must not fail the gate."""
        ok, problems = identity_verdict(
            wire_name="Permaweld Private Limited 2026-27",
            configured_default="Permaweld Private Limited 2026-27",
            canonical_of_wire="Permaweld Private Limited 2026-27",
            companies_loaded=1,
        )
        self.assertTrue(ok)
        self.assertEqual(problems, [])

    def test_a_different_company_is_blocked(self):
        ok, problems = identity_verdict(
            wire_name="Permaweld Private Limited 2025-2026",
            configured_default="Permaweld Private Limited 2026-27",
            canonical_of_wire="Permaweld Private Limited 2025-2026",
            companies_loaded=1,
        )
        self.assertFalse(ok)
        self.assertIn("not the configured default", problems[0])

    def test_unknown_company_is_blocked(self):
        """Tally transiently answers the literal 'Unknown Company'; the
        gate must never sync from an unverified source."""
        ok, problems = identity_verdict(
            wire_name="Unknown Company",
            configured_default="Permaweld Private Limited 2026-27",
            canonical_of_wire="Unknown Company",
            companies_loaded=1,
        )
        self.assertFalse(ok)
        self.assertIn("did not report a company name", problems[0])

    def test_no_name_at_all_is_blocked(self):
        ok, problems = identity_verdict(None, "Permaweld Private Limited 2026-27", "", 1)
        self.assertFalse(ok)
        self.assertTrue(problems)

    def test_two_companies_loaded_is_blocked(self):
        ok, problems = identity_verdict(
            wire_name="Permaweld Private Limited 2026-27",
            configured_default="Permaweld Private Limited 2026-27",
            canonical_of_wire="Permaweld Private Limited 2026-27",
            companies_loaded=2,
        )
        self.assertFalse(ok)
        self.assertIn("2 companies are loaded", problems[0])

    def test_an_undeterminable_company_count_does_not_block_on_its_own(self):
        """None means "could not determine", which is reported but is not
        itself evidence that more than one company is loaded."""
        ok, problems = identity_verdict(
            wire_name="Permaweld Private Limited 2026-27",
            configured_default="Permaweld Private Limited 2026-27",
            canonical_of_wire="Permaweld Private Limited 2026-27",
            companies_loaded=None,
        )
        self.assertTrue(ok)
        self.assertEqual(problems, [])

    def test_both_problems_are_reported_together(self):
        ok, problems = identity_verdict("Other Co", "Permaweld Private Limited 2026-27", "Other Co", 3)
        self.assertFalse(ok)
        self.assertEqual(len(problems), 2)


class OverallVerdictTests(unittest.TestCase):
    def test_all_matching_is_a_match(self):
        rows = [Comparison("a", 1, 1, MATCH), Comparison("b", 2, 2, MATCH)]
        self.assertEqual(overall_verdict(rows), MATCH)

    def test_one_mismatch_dominates_everything(self):
        rows = [
            Comparison("a", 1, 1, MATCH),
            Comparison("b", 2, 3, MISMATCH),
            Comparison("c", None, None, UNAVAILABLE),
        ]
        self.assertEqual(overall_verdict(rows), MISMATCH)

    def test_an_unavailable_figure_beats_a_known_gap(self):
        """A figure that could not be read is a worse answer than one that
        differs by a known, explained amount — it must not be hidden
        behind the softer verdict."""
        rows = [Comparison("a", 1, 1, MATCH), Comparison("b", None, 1, UNAVAILABLE),
                Comparison("c", 1, 1, WITHIN_KNOWN_GAP)]
        self.assertEqual(overall_verdict(rows), UNAVAILABLE)

    def test_only_known_gaps_remaining(self):
        rows = [Comparison("a", 1, 1, MATCH), Comparison("b", 1, 1, WITHIN_KNOWN_GAP)]
        self.assertEqual(overall_verdict(rows), WITHIN_KNOWN_GAP)

    def test_an_empty_table_is_not_silently_a_pass(self):
        """Nothing compared is vacuously MATCH here, which is why the
        caller must never render an empty table — asserted so a future
        change to this helper is a deliberate one."""
        self.assertEqual(overall_verdict([]), MATCH)


class RenderTests(unittest.TestCase):
    def test_the_table_is_the_verification_doc_s_own_shape(self):
        table = render_comparison_table([
            compare_row("Outstanding headline", SUNDRY_DEBTORS, SUNDRY_DEBTORS),
            compare_exact("Open bills", 91, 91),
        ])
        lines = table.splitlines()
        self.assertEqual(lines[0], "| Figure | App | Tally | Match |")
        self.assertEqual(lines[1], "|---|---:|---:|:--:|")
        self.assertIn("13,887,990.71", lines[2])
        self.assertIn("✅", lines[2])
        self.assertIn("| 91 | 91 |", lines[3])

    def test_a_missing_figure_renders_as_a_dash_not_a_zero(self):
        table = render_comparison_table([compare_row("Stock value", None, STOCK_ALL_GROUPS)])
        self.assertIn("| — |", table)
        self.assertNotIn("0.00 |", table.splitlines()[2].split("|")[2])

    def test_a_mismatch_is_marked_visibly(self):
        table = render_comparison_table([compare_row("Payables", 3_092_575.53, SUNDRY_CREDITORS)])
        self.assertIn("❌", table)

    def test_a_note_is_rendered_with_the_figure(self):
        table = render_comparison_table([
            compare_row("Sales FY", APP_FY_SALES, TALLY_FY_SALES, known_gap=True, note="v_sales_vouchers"),
        ])
        self.assertIn("v_sales_vouchers", table)
        self.assertIn("⚠", table)


class SafePrintTests(unittest.TestCase):
    """A real failure, 2026-12-12: the console here is cp1252, so the
    ✅/❌/⚠ marks raised UnicodeEncodeError and turned a clean 110/110 run
    into a stack trace AFTER the report had already been written."""

    def test_an_unencodable_character_does_not_raise(self):
        import io

        from after_tally_restore import _safe_print

        class Cp1252Stdout(io.StringIO):
            encoding = "cp1252"

            def write(self, text):  # noqa: D102
                text.encode("cp1252")  # raises exactly as the real console does
                return super().write(text)

        stream = Cp1252Stdout()
        with unittest.mock.patch("sys.stdout", stream):
            _safe_print("all passed ✅")
        self.assertIn("all passed", stream.getvalue())

    def test_an_encodable_message_is_printed_verbatim(self):
        import io

        stream = io.StringIO()
        from after_tally_restore import _safe_print

        with unittest.mock.patch("sys.stdout", stream):
            _safe_print("plain ascii")
        self.assertEqual(stream.getvalue().strip(), "plain ascii")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
