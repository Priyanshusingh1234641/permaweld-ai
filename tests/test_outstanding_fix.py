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

    def test_load_outstanding_matches_independent_calculation(self):
        """MASTER TASK v3 — calculate_outstanding_analysis() now sources
        total_outstanding from Tally ledger-level data when available
        (see test_phase_v3_ledger_outstanding_switch.py), so this
        Excel-independent check now targets load_outstanding() itself —
        the Excel path's own regression guard, still exercised whenever
        that path runs (e.g. Tally has no ledger_outstanding data)."""
        from smart_accounts import load_outstanding

        expected = _independent_raw_total()
        df = load_outstanding()
        actual = float(df["pending_amount"].sum()) if "pending_amount" in df.columns else 0.0
        self.assertAlmostEqual(actual, expected, delta=0.01)
        self.assertGreater(actual, 0)

    def test_calculate_outstanding_analysis_is_not_the_old_broken_zero(self):
        """The single most direct regression guard: this must never again
        silently return 0 while real pending amounts exist in the source."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        self.assertNotEqual(result["total_outstanding"], 0)

    def test_response_shape_unchanged(self):
        """The original fix's keys must still all be present — MASTER
        TASK v3 only ADDED "source"/"ageing_available" (so existing
        callers reading any of the original keys never break), never
        removed or renamed one."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        required_keys = {
            "total_outstanding", "od_limit", "od_pct", "od_free",
            "critical_amount", "critical_count", "overdue_count",
            "top_outstanding", "aging",
        }
        self.assertTrue(required_keys.issubset(result.keys()))
        self.assertIsInstance(result["aging"], dict)
        self.assertIsInstance(result["top_outstanding"], list)

    def test_agent_core_financial_agent_still_returns_a_real_number(self):
        """FinancialAgent deliberately uses its own source
        (agent_core/agents/_shared_financial_data.py, a different Excel
        sheet than smart_accounts.py's own loader) — confirms this fix
        did not change its behavior. MASTER TASK v3 — calculate_
        outstanding_analysis() now tries ledger-level Tally data FIRST
        (owner decision), so the two are no longer expected to agree
        numerically; FinancialAgent has not been switched to Tally in
        this pass (its own, separate source stays unchanged)."""
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        result = FinancialAgent().execute(AgentContext(input_data={"capabilities": ["outstanding_analysis"]}))
        agent_total = result.data["outstanding_analysis"]["total_outstanding"]

        self.assertGreater(agent_total, 0)


if __name__ == "__main__":
    unittest.main()
