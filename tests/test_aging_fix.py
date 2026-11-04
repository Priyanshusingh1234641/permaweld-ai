"""Regression test for the Phase 3 aging-bucket whitespace bug fix.

See AGING_ANALYSIS_REPORT.md for the full investigation.

Note on bucket names: the real source file (data/desk3_accounts/
outstanding_data.xlsx) uses these five aging buckets: 0-30, 30-60, 60-90,
90-180, 180-360 days. There is no >360 bucket in the current data (confirmed
in Phase 2.5 and re-confirmed in Phase 3 — not a bug, the file simply has no
bills that old right now). This test suite uses those real bucket names
rather than an invented scheme, per "do not fabricate."

Independently recomputes every bucket from the raw source file (bypassing
smart_accounts.py entirely) rather than hardcoding expected rupee values, so
this stays meaningful as the underlying data changes over time.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

OUTSTANDING_FILE = REPO_ROOT / "data" / "desk3_accounts" / "outstanding_data.xlsx"
BUCKET_COLUMNS = {
    "0-30": "(< 30 days )",
    "30-60": "30 to 60 days",
    "60-90": "60 to 90 days",
    "90-180": "90 to 180 days",
    "180-360": "180 to 360 days",
}


def _independent_bucket_sums() -> dict[str, float]:
    import pandas as pd

    xl = pd.ExcelFile(OUTSTANDING_FILE)
    sheet_name = next((s for s in xl.sheet_names if "bills receivable" in s.lower()), xl.sheet_names[0])
    raw = xl.parse(sheet_name, header=0)
    raw.columns = [str(c).strip() for c in raw.columns]
    raw = raw.dropna(how="all")
    return {
        label: float(pd.to_numeric(raw[col], errors="coerce").fillna(0).sum())
        for label, col in BUCKET_COLUMNS.items()
        if col in raw.columns
    }


@unittest.skipUnless(OUTSTANDING_FILE.exists(), "outstanding_data.xlsx not present in this environment")
class TestAgingBucketFix(unittest.TestCase):
    """MASTER TASK v3 — calculate_outstanding_analysis() now tries
    ledger-level Tally data FIRST (owner decision: ledger-level is the
    primary outstanding figure; bill-wise ageing is NOT_AVAILABLE from
    Tally in this environment). Every test below forces that Tally path
    empty (via monkeypatching _tally_ledger_level_outstanding), so the
    original Phase 3 Excel-aging-bucket regression guard this file
    exists for is still exercised exactly as before — see
    TestAgingNotAvailableWhenTallyIsPrimary below for the new, now-
    default behavior."""

    def setUp(self):
        import smart_accounts
        self._original = smart_accounts._tally_ledger_level_outstanding
        smart_accounts._tally_ledger_level_outstanding = lambda: []
        self.addCleanup(lambda: setattr(smart_accounts, "_tally_ledger_level_outstanding", self._original))

    def test_all_five_buckets_present(self):
        """Regression guard for the exact bug: '0-30' was previously
        missing from the aging dict entirely."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        self.assertEqual(set(result["aging"].keys()), set(BUCKET_COLUMNS.keys()))

    def test_each_bucket_matches_independent_calculation(self):
        from smart_accounts import calculate_outstanding_analysis

        expected = _independent_bucket_sums()
        result = calculate_outstanding_analysis()
        for label, expected_value in expected.items():
            with self.subTest(bucket=label):
                self.assertAlmostEqual(result["aging"][label], expected_value, delta=0.01)

    def test_bucket_0_30_specifically_not_zero(self):
        """The single most direct regression guard for this exact bug."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        self.assertGreater(result["aging"]["0-30"], 0)

    def test_aging_buckets_reconcile_with_total(self):
        """Every rupee of outstanding must fall into exactly one bucket —
        the sum of all buckets must equal total_outstanding."""
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        bucket_sum = sum(result["aging"].values())
        self.assertAlmostEqual(bucket_sum, result["total_outstanding"], delta=0.01)

    def test_outstanding_agent_aging_analysis_reconciles(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["AGING_ANALYSIS"]}))
        self.assertTrue(result.data["aging_analysis"]["reconciles_with_total"])


class TestAgingNotAvailableWhenTallyIsPrimary(unittest.TestCase):
    """MASTER TASK v3 — the new default behavior (no monkeypatching):
    with real Tally ledger_outstanding data present, ageing must be
    reported honestly as unavailable, never a fabricated 0 or stale
    Excel value that no longer sums to the new Tally-sourced total."""

    def test_calculate_outstanding_analysis_reports_ageing_unavailable(self):
        from smart_accounts import calculate_outstanding_analysis

        result = calculate_outstanding_analysis()
        if result.get("source") != "tally_ledger_level":
            self.skipTest("Tally ledger_outstanding data not present in this environment")
        self.assertEqual(result["aging"], {})
        self.assertFalse(result["ageing_available"])

    def test_outstanding_agent_aging_analysis_is_honestly_not_available(self):
        from smart_accounts import calculate_outstanding_analysis
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        if calculate_outstanding_analysis().get("source") != "tally_ledger_level":
            self.skipTest("Tally ledger_outstanding data not present in this environment")
        result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["AGING_ANALYSIS", "OVERDUE_ANALYSIS"]}))
        self.assertEqual(result.data["aging_analysis"]["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result.data["overdue_analysis"]["status"], "DATA_NOT_AVAILABLE")


if __name__ == "__main__":
    unittest.main()
