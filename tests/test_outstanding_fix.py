"""Regression test for the Phase 2.5 outstanding-data bug fix.

See OUTSTANDING_BUG_ROOT_CAUSE.md for the full investigation.
Root cause: smart_accounts.py::load_outstanding() parsed the "Bills Receivable"
sheet with header=1 instead of header=0, causing every downstream figure to
silently compute as 0 (or an ineffective count) with no error raised.

This test does NOT hardcode the expected rupee value — the real
outstanding_data.xlsx file may be updated over time. Instead it independently
recomputes the true total straight from the raw source file (bypassing
smart_accounts.py entirely) inside the test itself, and asserts the
production function's result matches that fresh, independent calculation.
This means the test stays meaningful even if the underlying data changes,
and would fail again if this exact bug (or an equivalent one) were
reintroduced.

Read-only — never writes to data/desk3_accounts/outstanding_data.xlsx.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

OUTSTANDING_FILE = REPO_ROOT / "data" / "desk3_accounts" / "outstanding_data.xlsx"


def _independent_raw_total() -> float:
    """Recomputes the true outstanding total directly from the raw Excel
    file, using plain pandas only — no code from smart_accounts.py or
    utils/outstanding_loader.py is used here, by design."""
    import pandas as pd

    xl = pd.ExcelFile(OUTSTANDING_FILE)
    sheet_name = next(
        (s for s in xl.sheet_names if "bills receivable" in s.lower()),
        xl.sheet_names[0],
    )
    raw = xl.parse(sheet_name, header=0)
    raw.columns = [str(c).strip() for c in raw.columns]
    raw = raw.dropna(how="all")
    pending_col = next(c for c in raw.columns if c.strip().lower() == "pending")
    return float(pd.to_numeric(raw[pending_col], errors="coerce").fillna(0).sum())


@unittest.skipUnless(OUTSTANDING_FILE.exists(), "outstanding_data.xlsx not present in this environment")
class TestOutstandingDataFix(unittest.TestCase):
    def test_load_outstanding_produces_pending_amount_column(self):
        from smart_accounts import load_outstanding

        df = load_outstanding()
        self.assertFalse(df.empty)
        self.assertIn("pending_amount", df.columns)

    def test_load_outstanding_row_count_matches_raw_file(self):
        """Regression guard for the off-by-one row count the bug caused
        (74 instead of the true 75-at-time-of-writing) — compares against a
        freshly, independently counted raw row count rather than a
        hardcoded number."""
        import pandas as pd
        from smart_accounts import load_outstanding

        xl = pd.ExcelFile(OUTSTANDING_FILE)
        sheet_name = next((s for s in xl.sheet_names if "bills receivable" in s.lower()), xl.sheet_names[0])
        raw = xl.parse(sheet_name, header=0).dropna(how="all")
        expected_row_count = len(raw)

        df = load_outstanding()
        self.assertEqual(len(df), expected_row_count)

    def test_calculate_outstanding_analysis_matches_independent_calculation(self):
        from smart_accounts import calculate_outstanding_analysis

        expected = _independent_raw_total()
        result = calculate_outstanding_analysis()
        # Allow only legitimate floating-point rounding, per instructions.
        self.assertAlmostEqual(result["total_outstanding"], expected, delta=0.01)
        self.assertGreater(result["total_outstanding"], 0)

    def test_calculate_outstanding_analysis_is_not_the_old_broken_zero(self):
        """The single most direct regression guard: this must never again
        silently return 0 while real pending amounts exist in the source."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        self.assertNotEqual(result["total_outstanding"], 0)

    def test_response_shape_unchanged(self):
        """The fix must not change the API response schema."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        expected_keys = {
            "total_outstanding", "od_limit", "od_pct", "od_free",
            "critical_amount", "critical_count", "overdue_count",
            "top_outstanding", "aging",
        }
        self.assertEqual(set(result.keys()), expected_keys)
        self.assertIsInstance(result["aging"], dict)
        self.assertIsInstance(result["top_outstanding"], list)

    def test_agent_core_financial_agent_was_already_correct_and_still_is(self):
        """FinancialAgent deliberately used the correct source all along
        (agent_core/agents/_shared_financial_data.py) — confirms this fix
        did not change its behavior, and both now agree with each other."""
        from smart_accounts import calculate_outstanding_analysis
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        smart_accounts_total = calculate_outstanding_analysis()["total_outstanding"]

        result = FinancialAgent().execute(AgentContext(input_data={"capabilities": ["outstanding_analysis"]}))
        agent_total = result.data["outstanding_analysis"]["total_outstanding"]

        self.assertAlmostEqual(smart_accounts_total, agent_total, delta=0.01)


if __name__ == "__main__":
    unittest.main()
