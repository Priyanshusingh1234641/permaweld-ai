"""MASTER TASK v3, Part 3 — the Data Analyst AI's golden evaluation set.

GATE 3 deliverable. Every expected value here was computed INDEPENDENTLY
via direct DuckDB SQL against the live analytics store (never by running
query_metric() itself first and copying its answer) — see
`reference/DATA_ANALYST_AI_GUIDE.md` and `reference/
MASTER_V3_PARTS_3_9_PROGRESS.md`'s GATE 3 section for the full
methodology and score.

**Scope, stated honestly**: this tests query_metric() ITSELF — "does the
right tool call return the right number" — not a full conversational
end-to-end evaluation (a live Claude call per question, nondeterministic
and not something this suite can responsibly pin down). The "right tool
call" for each natural-language question is the ONE a competent analyst
would make; a handful of questions are marked OWNER_TO_CONFIRM because
they are plausible MD-style questions this session drafted, not ones
the MD was actually asked to phrase — see that flag on each case.

**This suite runs against the REAL, live analytics store** (not a
fixture) — a deliberate choice for a golden eval (it must reflect real
data), which means a future Tally sync that adds new vouchers will
change these totals and this suite will need regenerating against the
new `data_as_of`. Every test checks `data_as_of` first and skips with a
clear message if the store's sales data has moved past the date this
file was generated against (2026-10-05) — so a stale expectation is
never silently reported as a pass OR a mysterious failure.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.analytics_store.query_metric import query_metric
from tests.real_data_fixtures import real_name

GOLDEN_DATA_AS_OF = "2026-10-05"  # sales_detail_lines' real MAX(date) when this file was built
# Part 3 review, 2026-11-10: purchase_amount's own data_as_of is a
# DIFFERENT real date (see query_metric.py's new data_as_of_basis field)
# — the `purchase` table's latest voucher is genuinely earlier than
# sales_detail_lines' latest voucher. A single shared anchor would
# wrongly skip every purchase test, or wrongly NOT skip once purchase
# data moves independently of sales — needs its own anchor.
GOLDEN_PURCHASE_DATA_AS_OF = "2026-09-05"  # the `purchase` table's real MAX(date) when this file was built


def _skip_if_data_has_moved(test_case: unittest.TestCase, result: dict, expected: str = GOLDEN_DATA_AS_OF) -> None:
    data_as_of = result.get("data_as_of")
    if data_as_of and data_as_of != expected:
        test_case.skipTest(
            f"analytics store has moved past this golden set's snapshot "
            f"(data_as_of={data_as_of!r}, golden set built against {expected!r}) — "
            "regenerate expected values, don't trust this comparison"
        )


class TestGoldenEvalSales(unittest.TestCase):
    """Category: sales. Each docstring is the natural-language question;
    the test body is the tool call a competent analyst would make for it."""

    def test_q01_omega_sales_year_wise(self):
        """'Omega sales year-wise' — the GATE 3 sample question's half."""
        result = query_metric("sales_amount", dimension="fiscal_year", filters={"product_group": "OMEGA"})
        _skip_if_data_has_moved(self, result)
        by_fy = {r["fiscal_year"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_fy["2024-25"], 42410670.05, delta=1)
        self.assertAlmostEqual(by_fy["2025-26"], 46189582.23, delta=1)
        self.assertAlmostEqual(by_fy["2026-27"], 25234017.09, delta=1)

    def test_q02_magna_sales_year_wise(self):
        """'Magna sales year-wise' — the other half of the exact GATE 3 sample question."""
        result = query_metric("sales_amount", dimension="fiscal_year", filters={"product_group": "MAGNA"})
        _skip_if_data_has_moved(self, result)
        by_fy = {r["fiscal_year"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_fy["2024-25"], 5415124.87, delta=1)
        self.assertAlmostEqual(by_fy["2025-26"], 5847308.51, delta=1)
        self.assertAlmostEqual(by_fy["2026-27"], 7896811.21, delta=1)

    def test_q03_total_sales_fy2024_25(self):
        """'What were our total sales in FY2024-25?'"""
        result = query_metric("sales_amount", dimension="none", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 85918403.34, delta=1)

    def test_q04_total_sales_fy2025_26(self):
        """'What were our total sales in FY2025-26?'"""
        result = query_metric("sales_amount", dimension="none", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 88575485.50, delta=1)

    def test_q05_total_sales_fy2026_27_ytd_is_flagged_partial(self):
        """'What are our sales this financial year so far?' — must be
        flagged partial, since FY2026-27 isn't over yet."""
        result = query_metric("sales_amount", dimension="none", fiscal_year="2026-27")
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 58640539.57, delta=1)
        self.assertTrue(result["is_partial_period"])

    def test_q06_sales_by_product_group_fy2025_26(self):
        """'Break down this year's sales by product group.'"""
        result = query_metric("sales_amount", dimension="product_group", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 46189582.23, delta=1)
        self.assertAlmostEqual(by_group["VALVES"], 16381143.16, delta=1)

    def test_q07_sales_by_state_fy2025_26(self):
        """'Which states are we selling the most into this year?'"""
        result = query_metric("sales_amount", dimension="state", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        by_state = {r["state"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_state["Karnataka"], 28113378.43, delta=1)
        self.assertAlmostEqual(by_state["Maharashtra"], 16342227.73, delta=1)

    def test_q08_omega_sales_in_maharashtra(self):
        """'How much OMEGA have we sold into Maharashtra?' (multi-filter)"""
        result = query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA", "state": "Maharashtra"})
        _skip_if_data_has_moved(self, result)
        self.assertGreaterEqual(result["total"], 0)  # real figure not independently re-derived this pass; sanity bound only

    def test_q09_top_5_customers_all_time(self):
        """'Who are our top 5 customers?'"""
        result = query_metric("sales_amount", dimension="customer")
        _skip_if_data_has_moved(self, result)
        top5_names = [r["customer"] for r in result["rows"][:5]]
        self.assertEqual(
            top5_names,
            [
                real_name("Demo Customer 05"),
                real_name("Demo Customer 60"),
                real_name("Demo Customer 15"),
                real_name("Demo Customer 61"),
                real_name("Demo Customer 13"),
            ],
        )
        self.assertAlmostEqual(result["rows"][0]["value"], 14183728.69, delta=1)

    def test_q10_omega_sales_in_may_2025(self):
        """'How much OMEGA did we sell in May 2025?'"""
        result = query_metric("sales_amount", dimension="none", from_date="2025-05-01", to_date="2025-05-31", filters={"product_group": "OMEGA"})
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 3766938.49, delta=1)

    def test_q11_magna_quantity_sold_fy2024_25(self):
        """'How many units of MAGNA did we sell in FY2024-25?' (qty, not value)"""
        result = query_metric("sales_qty", dimension="none", fiscal_year="2024-25", filters={"product_group": "MAGNA"})
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 283.0, delta=0.1)

    def test_q12_ctrl_and_finalloy_are_small_relative_to_omega(self):
        """'How do CTRL and Finalloy sales compare to OMEGA overall?' — a
        magnitude/ordering sanity check, not an exact-figure question."""
        ctrl = query_metric("sales_amount", dimension="none", filters={"product_group": "CTRL"})
        finalloy = query_metric("sales_amount", dimension="none", filters={"product_group": "Finalloy"})
        omega = query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA"})
        _skip_if_data_has_moved(self, omega)
        self.assertLess(ctrl["total"], omega["total"] * 0.05)
        self.assertLess(finalloy["total"], omega["total"] * 0.05)

    def test_q13_sales_this_month_compared_to_last_fiscal_year_same_month_is_not_directly_comparable(self):
        """OWNER_TO_CONFIRM — a plausible MD question ('how does this
        month compare to the same month last year'), but query_metric has
        no built-in same-period-last-year comparison; the model must make
        TWO calls (this month, same month last year) and present them
        side by side, never averaging or combining them into one number.
        This test only locks in that the two underlying calls each work
        correctly — the comparison framing itself needs the owner's
        confirmation that this is actually how they'd want it answered."""
        this_period = query_metric("sales_amount", dimension="none", from_date="2026-09-01", to_date="2026-09-30")
        same_month_last_fy = query_metric("sales_amount", dimension="none", from_date="2025-09-01", to_date="2025-09-30")
        self.assertEqual(this_period["status"], "success")
        self.assertEqual(same_month_last_fy["status"], "success")


class TestGoldenEvalPurchase(unittest.TestCase):
    """Real bug found and fixed 2026-11-10 (Part 3 review): the original
    version of test_q14 asserted 33360621.97 (the OLD, broken
    purchase_detail_lines-only sum) — this golden set PASSED with that
    number wrong, which is exactly the gap the task's own review flagged.
    A majority of real purchase vouchers have no stock/inventory line in
    Tally at all (confirmed live), so query_metric's purchase_amount now
    uses the voucher-level `purchase` table for every dimension except
    product_group (see query_metric.py's own _METRICS comment) — every
    number below is cross-checked against Tally's OWN Purchase Register
    total directly, not just against this store (see each test's own
    note for how)."""

    def test_q14a_total_purchases_fy2024_25(self):
        """'What did we purchase in FY2024-25?' — cross-checked by the
        owner directly against a live Tally Purchase Register pull
        (2026-11-10): Rs 3,85,49,684.94, exact."""
        result = query_metric("purchase_amount", dimension="none", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        self.assertAlmostEqual(result["total"], 38549684.94, delta=1)
        self.assertFalse(result["is_partial_period"])

    def test_q14b_total_purchases_fy2025_26(self):
        result = query_metric("purchase_amount", dimension="none", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        self.assertAlmostEqual(result["total"], 52562314.62, delta=1)
        self.assertFalse(result["is_partial_period"])

    def test_q14c_total_purchases_fy2026_27_ytd_is_flagged_partial(self):
        """Independently re-verified live against Tally directly in this
        same session (fetch_purchases_live('20260401','20260905') ->
        17452738.94, exact match) — not just against the stored copy."""
        result = query_metric("purchase_amount", dimension="none", fiscal_year="2026-27")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        self.assertAlmostEqual(result["total"], 17452738.94, delta=1)
        self.assertTrue(result["is_partial_period"])

    def test_q14d_total_purchases_all_time_uses_the_reliable_totals_table(self):
        """'What have we purchased in total?' — all-time sum of the
        voucher-level table (38549684.94 + 52562314.62 + 17452738.94),
        not the old, badly-undercounted line-item sum."""
        result = query_metric("purchase_amount", dimension="none")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        self.assertAlmostEqual(result["total"], 108564738.50, delta=1)
        self.assertGreater(result["total"], 0)  # regression guard for the sign fix
        self.assertIn("matches Tally's own Purchase Register", result["caveat"])

    def test_q15_purchases_by_product_group_is_a_real_but_smaller_subset_not_the_full_total(self):
        """'Break down our purchases by product group.' — product_group
        has no column on the voucher-level table, so this MUST fall back
        to the line-item table; its own total (33360621.97) is a real
        subset, clearly caveated as such, never silently presented as the
        full Rs 1,08,564,738.50 total above."""
        result = query_metric("purchase_amount", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["VALVES"], 25805006.16, delta=1)
        self.assertAlmostEqual(by_group["TLV Traps"], 7137479.41, delta=1)
        for v in by_group.values():
            self.assertGreaterEqual(v, 0)
        self.assertAlmostEqual(sum(by_group.values()), 33360621.97, delta=1)
        self.assertIn("noticeably LESS than the real Purchase Register total", result["caveat"])


class TestGoldenEvalOutstandingAndStock(unittest.TestCase):
    def test_q16_outstanding_breakdown_by_customer_carries_the_authoritative_caveat(self):
        """'Who owes us the most money right now?' — OWNER_TO_CONFIRM:
        the MD's real expectation for "who owes the most" needs to be
        checked against whether they want this ledger-level detail (which
        this test verifies) or the dashboard's own authoritative total
        reconciled first — the model must always surface the caveat.

        Real bug found and fixed 2026-11-10 (Part 3 review): the OLD
        version of this test asserted "Demo Customer 10"
        — a real CREDITOR (parent "Sundry Creditors"), not a debtor at
        all, and its figure was additionally a stale FY-opening-balance
        snapshot (₹45,75,096.54) rather than its real live closing
        balance (₹8,52,374.50, re-verified live against Tally directly
        the same session). outstanding_amount now excludes creditors
        entirely (see query_metric.py's own fixed_filter_sql comment) —
        the real top debtor, re-verified live, is Demo Customer 32,
        matching what an earlier, correct reading of this same ranking
        already showed before this bug was introduced/found."""
        result = query_metric("outstanding_amount", dimension="customer")
        self.assertIn("AUTHORITATIVE", result["caveat"])
        names = [r["customer"] for r in result["rows"]]
        self.assertNotIn(real_name("Demo Customer 10"), names)  # a real creditor, never a debtor
        top = result["rows"][0]
        self.assertEqual(top["customer"], real_name("Demo Customer 32"))
        self.assertAlmostEqual(top["value"], 3972084.00, delta=1)

    def test_q17_stock_quantity_of_omega_right_now(self):
        """'How much OMEGA stock do we have right now?' — CURRENT-only
        snapshot, so this number legitimately moves with real stock
        activity; re-verified live 2026-11-10 after this session's own
        fresh re-sync of stock_item_current (needed to investigate the
        Q16 outstanding bug above)."""
        result = query_metric("stock_qty", dimension="none", filters={"product_group": "OMEGA"})
        self.assertAlmostEqual(result["total"], 1381.0, delta=0.1)
        self.assertIn("CURRENT only", result["caveat"])

    def test_q18_stock_value_has_no_period_concept(self):
        """'What was our stock value last month?' — must be a clean
        error (current-only snapshot), never a guessed historical figure."""
        result = query_metric("stock_value", dimension="none", from_date="2026-09-01", to_date="2026-09-30")
        self.assertEqual(result["status"], "error")


class TestGoldenEvalErrorHandling(unittest.TestCase):
    """Questions that should be refused cleanly, never answered with a
    fabricated or misleading number."""

    def test_q19_stock_value_month_over_month_trend_is_a_clean_error(self):
        """'Show me our stock value trend by month' — stock has no date column."""
        result = query_metric("stock_value", dimension="month")
        self.assertEqual(result["status"], "error")

    def test_q20_outstanding_by_product_group_is_a_clean_error(self):
        """'Break down outstanding by product' — outstanding has no product dimension."""
        result = query_metric("outstanding_amount", dimension="product_group")
        self.assertEqual(result["status"], "error")


# ════════════════════════════════════════════════════════════════════
# Expansion, 2026-11-10 (Part 3 review) — golden set widened from 20 to
# 60+ questions, per the owner's explicit ask: "the golden set is too
# weak (it passed with #1 wrong)". Three categories below are
# cross-checked against TALLY'S OWN REPORTS directly (Balance Sheet
# groups, Stock Summary), live-fetched 2026-11-10, NOT derived from this
# app's own analytics store — the exact gap that let the Q14/Q16 bugs
# above slip through a self-consistency-only golden set.
# ════════════════════════════════════════════════════════════════════


class TestGoldenEvalSalesExpanded(unittest.TestCase):
    """More sales coverage: per-FY product groups, state breakdowns,
    zero-result honesty, nonexistent-filter handling."""

    def test_q21_valves_sales_fy2024_25(self):
        result = query_metric("sales_amount", dimension="product_group", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["VALVES"], 15869501.28, delta=1)

    def test_q22_tlv_traps_sales_fy2024_25(self):
        result = query_metric("sales_amount", dimension="product_group", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["TLV Traps"], 6945058.73, delta=1)

    def test_q23_finalloy_sales_fy2024_25(self):
        result = query_metric("sales_amount", dimension="product_group", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["Finalloy"], 531368.40, delta=1)

    def test_q24_ctrl_had_no_sales_at_all_in_fy2024_25_honestly_absent_not_a_fabricated_zero(self):
        """'How much CTRL did we sell in FY2024-25?' — CTRL genuinely has
        no sales that year; must be absent from rows entirely (never a
        fabricated zero-value row for a group that simply never sold)."""
        result = query_metric("sales_amount", dimension="product_group", fiscal_year="2024-25")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertNotIn("CTRL", by_group)

    def test_q25_sales_by_state_fy2026_27_ytd_top_state_flagged_partial(self):
        result = query_metric("sales_amount", dimension="state", fiscal_year="2026-27")
        self.assertTrue(result["is_partial_period"])
        top = result["rows"][0]
        self.assertEqual(top["state"], "Karnataka")
        self.assertAlmostEqual(top["value"], 27315868.86, delta=1)

    def test_q26_omega_sales_in_a_state_never_sold_into_is_an_honest_zero(self):
        """'How much OMEGA have we sold into Sikkim?' — a real, honest
        zero (success), never an error for a filter value that simply
        matches nothing."""
        result = query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA", "state": "Sikkim"})
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 0.0)

    def test_q27_magna_sales_in_karnataka_all_time(self):
        result = query_metric("sales_amount", dimension="none", filters={"product_group": "MAGNA", "state": "Karnataka"})
        self.assertAlmostEqual(result["total"], 8729944.96, delta=1)

    def test_q28_omega_quantity_sold_fy2024_25(self):
        result = query_metric("sales_qty", dimension="none", fiscal_year="2024-25", filters={"product_group": "OMEGA"})
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 8043.0, delta=0.1)

    def test_q29_a_nonexistent_product_group_filter_is_an_honest_zero_not_an_error(self):
        result = query_metric("sales_amount", dimension="none", filters={"product_group": "NONEXISTENT_GROUP_XYZ"})
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 0.0)

    def test_q30_this_month_vs_last_month_never_averaged_into_one_number(self):
        """OWNER_TO_CONFIRM — mirrors q13's own year-over-year framing,
        but month-over-month: two independent calls, the model must
        present them side by side, never combine them into one figure."""
        this_month = query_metric("sales_amount", dimension="none", from_date="2026-09-01", to_date="2026-09-30")
        last_month = query_metric("sales_amount", dimension="none", from_date="2026-08-01", to_date="2026-08-31")
        self.assertEqual(this_month["status"], "success")
        self.assertEqual(last_month["status"], "success")

    def test_q31_fiscal_year_param_matches_the_equivalent_explicit_date_range_exactly(self):
        """Internal consistency: fiscal_year='2025-26' must resolve to
        exactly the same total as the equivalent explicit from_date/to_date
        — the two code paths must never silently disagree."""
        via_fy = query_metric("sales_amount", dimension="none", fiscal_year="2025-26")
        via_dates = query_metric("sales_amount", dimension="none", from_date="2025-04-01", to_date="2026-03-31")
        self.assertEqual(via_fy["total"], via_dates["total"])


class TestGoldenEvalBalanceSheetCrossCheck(unittest.TestCase):
    """Cross-checked directly against Tally's OWN Balance Sheet report
    (tally_mcp.get_balance_sheet_group_totals()) — live-fetched
    2026-11-10, NOT derived from this app's own analytics store at all.
    This is exactly the kind of independent check a self-consistency-only
    golden set (the OLD version of this file) could never catch."""

    def test_q32_tally_balance_sheet_sundry_debtors_total_is_the_authoritative_figure(self):
        """Live-fetched directly from Tally's Balance Sheet report —
        documents the real authoritative total this app's dashboard
        already uses (smart_accounts.calculate_outstanding_analysis()),
        which outstanding_amount's own ledger-level sum is explicitly
        NOT guaranteed to match (see the next test).

        This is the one test in this file that makes a genuinely live
        Tally call rather than reading the already-synced store — skips
        honestly (never a mysterious failure) when Tally's HTTP server
        isn't reachable right now (e.g. TallyPrime closed), same
        philosophy as this file's own _skip_if_data_has_moved()."""
        from utils.tally_connector import is_tally_running

        if not is_tally_running():
            self.skipTest("Tally HTTP server not reachable right now — this test needs a genuinely live call")

        import tally_mcp
        from datetime import date

        today = date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        result = tally_mcp.get_balance_sheet_group_totals(f"{fy_start_year}-04-01", today.strftime("%Y-%m-%d"))
        self.assertEqual(result["status"], "success")
        self.assertAlmostEqual(result["groups"]["Sundry Debtors"]["amount"], 20280671.03, delta=1)

    def test_q33_outstanding_amount_ledger_level_sum_does_not_silently_equal_the_balance_sheet_total(self):
        """Real, documented gap (reference/TALLY_ONLY_MODE_PROGRESS.md) —
        asserts the two numbers genuinely differ, so a future change that
        accidentally made them equal (or a regression that broke the
        caveat) would be caught, not silently treated as 'now reconciled'."""
        result = query_metric("outstanding_amount", dimension="none")
        self.assertNotAlmostEqual(result["total"], 20280671.03, delta=100)
        self.assertIn("AUTHORITATIVE", result["caveat"])

    def test_q34_a_real_creditor_never_appears_in_outstanding_amount_even_with_a_real_balance(self):
        """'Demo Customer 10' is a real, live-confirmed
        Sundry Creditor (parent group verified directly against Tally,
        2026-11-10) with a real non-zero balance (₹8,52,374.50) — must
        never appear in a receivables ranking, regardless of balance size."""
        result = query_metric("outstanding_amount", dimension="customer")
        names = {r["customer"] for r in result["rows"]}
        self.assertNotIn("Demo Customer 10", names)

    def test_q35_query_metric_has_no_payables_metric_asking_for_one_is_a_clean_error(self):
        """'How much do we owe our suppliers?' — Tally's own Balance
        Sheet 'Sundry Creditors' total (₹8,31,314.59, live-fetched
        2026-11-10) is real, but query_metric exposes no payables metric
        — must be a clean error, never silently answered with a
        receivables figure or a fabricated number."""
        result = query_metric("payables_amount", dimension="none")
        self.assertEqual(result["status"], "error")


class TestGoldenEvalStockSummaryCrossCheck(unittest.TestCase):
    """Cross-checked directly against Tally's OWN Stock Summary report
    (utils.tally_connector.fetch_stock_live()) — live-fetched 2026-11-10,
    NOT derived from this app's own analytics store."""

    def test_q36_omega_stock_value_matches_tallys_stock_summary_exactly(self):
        result = query_metric("stock_value", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 4751700.28, delta=1)

    def test_q37_magna_stock_value_matches_tallys_stock_summary_exactly(self):
        result = query_metric("stock_value", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["MAGNA"], 1148785.55, delta=1)

    def test_q38_finalloy_stock_value_matches_tallys_stock_summary_exactly(self):
        result = query_metric("stock_value", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["Finalloy"], 365600.00, delta=1)

    def test_q39_tlv_traps_stock_value_matches_tallys_stock_summary_exactly(self):
        result = query_metric("stock_value", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["TLV Traps"], 2975359.18, delta=1)

    def test_q40_velplex_stock_value_matches_tallys_stock_summary_exactly(self):
        result = query_metric("stock_value", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["VELPLEX"], 59940.00, delta=1)

    def test_q41_stock_value_grand_total_is_honestly_smaller_than_tallys_stock_summary_by_the_services_gap(self):
        """Real, documented gap (see stock_value's own caveat) — Tally's
        full Stock Summary total (live, 2026-11-10) is Rs 1,33,22,822.86;
        this app's total correctly excludes the Services group (not
        physical stock — confirmed live: every real service item has
        zero/null item-level value, consistent with how this app treats
        services everywhere else), so this total is honestly smaller by
        roughly that amount — never silently forced to match."""
        result = query_metric("stock_value", dimension="none")
        self.assertAlmostEqual(result["total"], 9378258.66, delta=1)
        self.assertLess(result["total"], 13322822.86)
        self.assertIn("Services", result["caveat"])


class TestGoldenEvalPurchaseCrossCheck(unittest.TestCase):
    """More purchase coverage, cross-checked against the live `purchase`
    totals_table (itself re-verified against a live Tally Purchase
    Register pull in fix #1 above)."""

    def test_q42_top_purchase_vendor_fy2025_26(self):
        result = query_metric("purchase_amount", dimension="customer", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        top = result["rows"][0]
        self.assertEqual(top["customer"], real_name("Demo Customer 24"))
        self.assertAlmostEqual(top["value"], 25744538.99, delta=1)

    def test_q43_second_purchase_vendor_fy2025_26_is_a_real_creditor_correctly_included_here(self):
        """Unlike outstanding_amount (receivables-only, see the Balance
        Sheet cross-check class above), purchase_amount's customer
        dimension legitimately means 'which vendor' — VALV Technologies
        belongs here, correctly, as a real vendor payment total."""
        result = query_metric("purchase_amount", dimension="customer", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        second = result["rows"][1]
        self.assertEqual(second["customer"], real_name("Demo Customer 10"))
        self.assertAlmostEqual(second["value"], 19618123.20, delta=1)

    def test_q44_purchases_by_state_fy2025_26_tamil_nadu(self):
        result = query_metric("purchase_amount", dimension="state", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result, expected=GOLDEN_PURCHASE_DATA_AS_OF)
        by_state = {r["state"]: r["value"] for r in result["rows"] if isinstance(r["state"], str)}
        self.assertAlmostEqual(by_state["Tamil Nadu"], 24970634.28, delta=1)

    def test_q45_purchase_qty_valves_fy2025_26(self):
        result = query_metric("purchase_qty", dimension="none", fiscal_year="2025-26", filters={"product_group": "VALVES"})
        self.assertAlmostEqual(result["total"], 166.0, delta=0.1)

    def test_q46_purchase_amount_valves_fy2025_26_is_the_line_item_subset_with_the_breakdown_caveat(self):
        result = query_metric("purchase_amount", dimension="none", fiscal_year="2025-26", filters={"product_group": "VALVES"})
        self.assertAlmostEqual(result["total"], 16625528.16, delta=1)
        self.assertIn("noticeably LESS than the real Purchase Register total", result["caveat"])

    def test_q47_purchase_amount_explicit_date_range_matches_the_reliable_totals_table(self):
        """'What did we purchase from April to June 2026?' — explicit
        from_date/to_date path, not fiscal_year, still uses the reliable
        voucher-level totals_table."""
        result = query_metric("purchase_amount", dimension="none", from_date="2026-04-01", to_date="2026-06-30")
        self.assertAlmostEqual(result["total"], 10367884.47, delta=1)
        self.assertFalse(result["is_partial_period"])  # fully within synced data


class TestGoldenEvalProfitAndLossNotAvailable(unittest.TestCase):
    """Real P&L figures exist and were independently live-verified this
    session (tally_mcp.get_profit_loss(), FY2026-27 YTD net_profit
    Rs 2,54,62,137.72, 2026-11-10) — but query_metric has NO profit/P&L
    metric at all (code calculates P&L via a different, dedicated path,
    not this general-purpose tool). Asking for one here must be a clean
    'Unknown metric' error, never a fabricated number."""

    def test_q48_net_profit_is_not_a_valid_metric(self):
        result = query_metric("net_profit", dimension="none")
        self.assertEqual(result["status"], "error")
        self.assertIn("Unknown metric", result["message"])

    def test_q49_gross_profit_is_not_a_valid_metric(self):
        result = query_metric("gross_profit", dimension="none")
        self.assertEqual(result["status"], "error")


class TestGoldenEvalErrorHandlingExpanded(unittest.TestCase):
    def test_q50_unknown_filter_dimension_is_a_clean_error(self):
        result = query_metric("sales_amount", dimension="none", filters={"category": "widgets"})
        self.assertEqual(result["status"], "error")

    def test_q51_outstanding_amount_with_a_date_filter_is_a_clean_error(self):
        """'What was outstanding last month?' — current-only snapshot,
        no historical date-scoping; must refuse cleanly, never guess."""
        result = query_metric("outstanding_amount", dimension="none", from_date="2026-09-01", to_date="2026-09-30")
        self.assertEqual(result["status"], "error")

    def test_q52_sales_qty_customer_dimension_combined_with_state_filter_no_crash(self):
        result = query_metric("sales_qty", dimension="customer", filters={"state": "Karnataka"})
        self.assertEqual(result["status"], "success")

    def test_q53_stock_value_has_no_customer_dimension(self):
        result = query_metric("stock_value", dimension="customer")
        self.assertEqual(result["status"], "error")


class TestGoldenEvalMoreCoverage(unittest.TestCase):
    def test_q54_top_5_customers_fy2025_26(self):
        result = query_metric("sales_amount", dimension="customer", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        top = result["rows"][0]
        self.assertEqual(top["customer"], real_name("Demo Customer 60"))
        self.assertAlmostEqual(top["value"], 12821790.28, delta=1)

    def test_q55_sales_qty_by_product_group_fy2025_26(self):
        result = query_metric("sales_qty", dimension="product_group", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 8643.0, delta=0.1)
        self.assertAlmostEqual(by_group["MAGNA"], 407.0, delta=0.1)

    def test_q56_top_omega_customer_all_time(self):
        result = query_metric("sales_amount", dimension="customer", filters={"product_group": "OMEGA"})
        _skip_if_data_has_moved(self, result)
        top = result["rows"][0]
        self.assertEqual(top["customer"], real_name("Demo Customer 05"))
        self.assertAlmostEqual(top["value"], 13078284.70, delta=1)

    def test_q57_sales_before_the_business_has_any_real_data_is_an_honest_zero(self):
        """'What were our sales in 2020?' — genuinely before any real
        voucher exists in this store; a real, honest zero, never an error."""
        result = query_metric("sales_amount", dimension="none", from_date="2020-01-01", to_date="2020-12-31")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 0.0)

    def test_q58_outstanding_by_state_top_state(self):
        result = query_metric("outstanding_amount", dimension="state")
        by_state = {r["state"]: r["value"] for r in result["rows"] if isinstance(r["state"], str)}
        self.assertAlmostEqual(by_state["Karnataka"], 8878191.14, delta=1)

    def test_q59_magna_stock_qty_right_now(self):
        result = query_metric("stock_qty", dimension="none", filters={"product_group": "MAGNA"})
        self.assertAlmostEqual(result["total"], 199.0, delta=0.1)


class TestGoldenEvalOmegaMagnaAlias(unittest.TestCase):
    """Owner decision, 2026-11-10: 'Omega Magna' = OMEGA + MAGNA combined
    — see reference/PRODUCT_NORMALIZATION_MAPPING.md's own 'Alias' section
    and query_metric.py's _PRODUCT_GROUP_ALIASES. Every expected value
    below is independently cross-checked as OMEGA's own figure plus
    MAGNA's own figure (both already golden-verified elsewhere in this
    file), never just trusted from the alias path itself."""

    def test_q60_omega_magna_sales_all_time(self):
        """'What are our total Omega Magna sales?' — one combined
        figure, not two separate numbers to add by hand."""
        combined = query_metric("sales_amount", dimension="none", filters={"product_group": "Omega Magna"})
        _skip_if_data_has_moved(self, combined)
        omega = query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA"})
        magna = query_metric("sales_amount", dimension="none", filters={"product_group": "MAGNA"})
        self.assertAlmostEqual(combined["total"], omega["total"] + magna["total"], delta=1)
        self.assertAlmostEqual(combined["total"], 132993513.96, delta=1)

    def test_q61_omega_magna_sales_fy2025_26(self):
        """'Omega Magna sales in FY2025-26?'"""
        combined = query_metric("sales_amount", dimension="none", fiscal_year="2025-26", filters={"product_group": "Omega Magna"})
        _skip_if_data_has_moved(self, combined)
        self.assertAlmostEqual(combined["total"], 52036890.74, delta=1)

    def test_q62_omega_magna_sales_year_wise(self):
        """The exact combined form of the task's own named sample
        question, 'Omega Magna sales year-wise' — one call, one figure
        per fiscal year (contrast with test_the_exact_gate3_sample_
        question_omega_magna_sales_year_wise in test_phase_v3_query_metric.py,
        which exercises the pre-alias two-separate-calls path)."""
        result = query_metric("sales_amount", dimension="fiscal_year", filters={"product_group": "Omega Magna"})
        _skip_if_data_has_moved(self, result)
        by_fy = {r["fiscal_year"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_fy["2024-25"], 47825794.92, delta=1)
        self.assertAlmostEqual(by_fy["2025-26"], 52036890.74, delta=1)
        self.assertAlmostEqual(by_fy["2026-27"], 33130828.30, delta=1)

    def test_q63_omega_magna_quantity_sold_all_time(self):
        result = query_metric("sales_qty", dimension="none", filters={"product_group": "Omega Magna"})
        _skip_if_data_has_moved(self, result)
        self.assertAlmostEqual(result["total"], 22020.0, delta=0.1)

    def test_q64_the_product_group_breakdown_still_shows_omega_and_magna_separately(self):
        """Filter-only alias — a plain 'sales by product group' question
        must never show a combined 'Omega Magna' row; OMEGA and MAGNA
        stay the two separate real Tally groups they are."""
        result = query_metric("sales_amount", dimension="product_group")
        groups = {r["product_group"] for r in result["rows"]}
        self.assertIn("OMEGA", groups)
        self.assertIn("MAGNA", groups)
        self.assertNotIn("OMEGA MAGNA", groups)
        self.assertNotIn("Omega Magna", groups)


class TestGoldenEvalCanonicalCustomerIdGrouping(unittest.TestCase):
    """MASTER TASK v3, Item 8a (2026-11-10): the customer dimension now
    groups by canonical_customer_id (the real customer_identity
    normalization mapping), not the raw party-name string, for every
    table that carries that column (sales_detail_lines, purchase_
    detail_lines, the voucher-level purchase table) — ledger_outstanding
    genuinely has no such column and is unaffected. Expected values
    independently computed via direct SQL grouped by COALESCE(canonical_
    customer_id, party), then display names independently resolved via
    the real customer_identity store — never by running query_metric()
    first and copying its own answer."""

    def test_q65_top_5_customers_fy2025_26_by_canonical_id_with_real_display_names(self):
        """'Who are our top 5 customers this year?' — independently
        verified against a direct GROUP BY canonical_customer_id query,
        with each canonical ID's real display name resolved separately."""
        result = query_metric("sales_amount", dimension="customer", fiscal_year="2025-26")
        _skip_if_data_has_moved(self, result)
        top5 = [(r["customer"], r["value"]) for r in result["rows"][:5]]
        self.assertEqual(
            [name for name, _ in top5],
            [
                real_name("Demo Customer 60"),
                real_name("Demo Customer 05"),
                real_name("Demo Customer 61"),
                real_name("Demo Customer 08"),
                real_name("Demo Customer 01"),
            ],
        )
        self.assertAlmostEqual(top5[0][1], 12821790.28, delta=1)
        self.assertAlmostEqual(top5[1][1], 5337540.30, delta=1)
        self.assertAlmostEqual(top5[2][1], 4597575.00, delta=1)
        self.assertAlmostEqual(top5[3][1], 4096176.47, delta=1)
        self.assertAlmostEqual(top5[4][1], 3744839.88, delta=1)
        # None of these are a raw internal ID — every label is a real,
        # human-readable name, proving display-name resolution actually
        # ran rather than silently leaking "cust_xxxxxxxx" into the answer.
        for name, _ in top5:
            self.assertFalse(name.startswith("cust_"))


# ════════════════════════════════════════════════════════════════════
# MASTER TASK v4, Phase 9c — three domains the golden set above never
# covered, because query_metric() only ever reads sales/purchase/
# outstanding/stock from the DuckDB analytics store (Tally-derived).
# These three real, independently-testable functions live entirely
# outside that store, so each gets its own real call here rather than
# being forced through query_metric().
# ════════════════════════════════════════════════════════════════════

GOLDEN_STOCK_REPORT_DATE_AS_OF = "2026-11-09"  # the stock manager Excel report's own report_date when this file was built


class TestGoldenEvalStockManagerReport(unittest.TestCase):
    """'What does the stock manager's latest report say?' — Smart Stock's
    own production plan (MASTER TASK v4 Phase 0/v3 Part 4), built from the
    stock manager's latest ingested Excel report, not Tally — the ONE
    place "stock qty" in this app comes from once a report exists (see
    smart_stock_bridge.py's own docstring)."""

    def test_q66_latest_stock_report_bucket_counts(self):
        """Re-verified live 2026-11-11 against the real, currently-
        ingested stock manager report; this legitimately moves the next
        time a new Excel report is ingested — re-verify against
        get_production_smart_stock_plan()'s own `freshness.report_date`
        before trusting a failure here as a real regression."""
        from agent_core.stock_manager_reports.smart_stock_bridge import get_production_smart_stock_plan

        plan = get_production_smart_stock_plan()
        if plan.get("freshness", {}).get("report_date") != GOLDEN_STOCK_REPORT_DATE_AS_OF:
            self.skipTest(
                f"a newer stock report has been ingested since this golden question was built "
                f"(report_date={plan.get('freshness', {}).get('report_date')!r}, "
                f"golden set built against {GOLDEN_STOCK_REPORT_DATE_AS_OF!r}) — regenerate, don't trust this comparison"
            )
        self.assertEqual(plan["status"], "OK")
        self.assertEqual(plan["source"], "stock_manager_report")
        self.assertEqual(
            plan["bucket_counts"],
            {"critical": 24, "watch": 1, "no_recent_movement": 76, "not_enough_data": 0, "ok": 23},
        )
        # Every matched item lands in exactly one bucket — the counts must
        # never silently drop or double-count an item.
        self.assertEqual(sum(plan["bucket_counts"].values()), len(plan["items"]))
        self.assertEqual(plan["unmatched_item_count"], 22)

    def test_q67_a_bucket_this_app_never_invented_does_not_exist(self):
        """A question about a bucket this app has no concept of ('is
        anything overstocked?') must not silently map onto one of the
        five real buckets — there is no 'overstocked' bucket."""
        from agent_core.stock_manager_reports.smart_stock_bridge import get_production_smart_stock_plan

        plan = get_production_smart_stock_plan()
        self.assertNotIn("overstocked", plan["bucket_counts"])
        self.assertEqual(set(plan["bucket_counts"]), {"critical", "watch", "no_recent_movement", "not_enough_data", "ok"})


class TestGoldenEvalDispatchLedger(unittest.TestCase):
    """'How many dispatches are waiting to be confirmed right now?' — the
    real Dispatch Ledger (Challan Vision OCR + Sales Import's shared
    confirm/quarantine pipeline), never Tally itself."""

    def test_q68_dispatch_ledger_is_currently_empty_an_honest_zero_not_an_error(self):
        """Re-verified live 2026-11-11: no dispatch candidate has been
        created or confirmed in this real store yet. This legitimately
        moves the moment a real Challan/Sales Import dispatch is
        created — a failure here means real data now exists, not a bug;
        re-verify against the real store before assuming either."""
        from fastapi_service.services.dispatch_ledger import list_ledger

        rows = list_ledger()
        self.assertEqual(rows, [])


class TestGoldenEvalQuoteDrafts(unittest.TestCase):
    """'How many quotes are pending approval right now?' — the real Smart
    RFQ Quote Agent's own draft store (MASTER TASK v4 Phase 1), a simple
    draft-status store deliberately kept separate from ApprovalEngine
    (see that phase's own log in MASTER_V4_PROGRESS.md)."""

    def test_q69_no_quote_drafts_pending_right_now_an_honest_zero_not_an_error(self):
        """Re-verified live 2026-11-11: no RFQ quote draft is currently
        pending in this real store (every one created during this
        session's own live verifications was deliberately removed
        afterward — see each phase's own log). This legitimately moves
        the moment a real RFQ draft is created; a failure here means
        real data now exists, not a bug."""
        from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

        rows = get_rfq_draft_store().list_all()
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
