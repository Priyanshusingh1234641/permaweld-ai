"""Regression test for a Phase 9 bug fix: utils/outstanding_loader.py's
own `load_outstanding()` (sheet1, client-wise) had the exact same
header-row bug smart_accounts.py's sibling function had before the Phase
2.5 fix (OUTSTANDING_BUG_ROOT_CAUSE.md) — `header=1` treated the true
header row (index 0) as data, so every column name became a data value,
`total_outstanding`/`client_name`/aging columns were never created, and
`get_outstanding_summary()` silently returned 0 with no error.

Confirmed live-impacting (not just a latent/dead-code issue) before this
fix: `fastapi_service/routers/client.py`'s per-client outstanding lookup
consumed `sheet1` directly and always returned 0/missing for every client.
`fastapi_service/routers/alerts.py`'s "Critical (>360 days)" outstanding
alert and `fastapi_service/routers/predictions.py`'s cash-flow
`critical_amt` also read `sheet1`, but were verified UNCHANGED by this fix
(both stay 0 before and after, since this data source has no >360-day
aging bucket at all — confirmed against the same raw file this test
reads) — this test guards that too, so a future data update that
introduces a >360-day bucket is exercised correctly rather than silently
assumed impossible forever.

Root cause, fix, and full call-site impact analysis: see
DATA_AUTHORITY_FINAL_AUDIT.md (Phase 9).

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
    """Recomputes the true total directly from the raw file — no code from
    utils/outstanding_loader.py or smart_accounts.py is used here."""
    import pandas as pd

    xl = pd.ExcelFile(OUTSTANDING_FILE)
    raw = xl.parse(xl.sheet_names[0], header=0).dropna(how="all")
    pending_col = next(c for c in raw.columns if str(c).strip().lower() == "pending")
    return float(pd.to_numeric(raw[pending_col], errors="coerce").fillna(0).sum())


@unittest.skipUnless(OUTSTANDING_FILE.exists(), "outstanding_data.xlsx not present in this environment")
class TestOutstandingLoaderSheet1Fix(unittest.TestCase):
    def setUp(self):
        # load_outstanding() module-level-caches its result — clear it so
        # each test observes a fresh parse rather than another test's cache.
        import utils.outstanding_loader as ol
        ol._outstanding_cache = None

    def test_sheet1_produces_real_column_names_not_data_values(self):
        from utils.outstanding_loader import load_outstanding

        df1 = load_outstanding()["sheet1"]
        self.assertFalse(df1.empty)
        for expected_col in ("client_name", "total_outstanding", "days_0_30", "days_90_180"):
            self.assertIn(expected_col, df1.columns)

    def test_sheet1_total_matches_independent_calculation(self):
        from utils.outstanding_loader import load_outstanding

        expected = _independent_raw_total()
        df1 = load_outstanding()["sheet1"]
        self.assertAlmostEqual(df1["total_outstanding"].sum(), expected, delta=0.01)

    def test_sheet1_total_matches_smart_accounts_excel_fallback_source(self):
        """MASTER TASK v3 — calculate_outstanding_analysis() now tries
        ledger-level Tally data FIRST (owner decision: ledger-level is
        the primary outstanding figure); the two Excel loaders are
        expected to agree with EACH OTHER still (this test, forcing the
        Tally path empty to reach smart_accounts.py's own Excel path),
        but no longer with the Tally-primary production result — see
        test_outstanding_fix.py's equivalent update for that distinction."""
        import smart_accounts
        from utils.outstanding_loader import load_outstanding

        original = smart_accounts._tally_ledger_level_outstanding
        smart_accounts._tally_ledger_level_outstanding = lambda: []
        try:
            excel_fallback_total = smart_accounts.calculate_outstanding_analysis()["total_outstanding"]
        finally:
            smart_accounts._tally_ledger_level_outstanding = original
        sheet1_total = load_outstanding()["sheet1"]["total_outstanding"].sum()
        self.assertAlmostEqual(excel_fallback_total, sheet1_total, delta=0.01)

    def test_get_outstanding_summary_is_not_the_old_broken_zero(self):
        from utils.outstanding_loader import get_outstanding_summary

        summary = get_outstanding_summary()
        self.assertNotEqual(summary["total_outstanding"], 0)
        self.assertGreater(summary["total_clients"], 0)

    def test_row_count_matches_raw_file(self):
        import pandas as pd
        from utils.outstanding_loader import load_outstanding

        xl = pd.ExcelFile(OUTSTANDING_FILE)
        raw = xl.parse(xl.sheet_names[0], header=0).dropna(how="all")
        expected_row_count = len(raw)

        df1 = load_outstanding()["sheet1"]
        self.assertEqual(len(df1), expected_row_count)

    def test_no_critical_360_plus_bucket_exists_in_this_data(self):
        """Documents, rather than assumes, that this fix does not suddenly
        flood alerts.py's 'Critical (>360 days)' check with new results —
        this source has no >360-day aging column at all. If a future data
        update adds one, this test will fail here, prompting a deliberate
        look at alerts.py's behavior rather than a silent surprise."""
        from utils.outstanding_loader import load_outstanding

        df1 = load_outstanding()["sheet1"]
        self.assertNotIn("days_360_plus", df1.columns)
        if "aging_category" in df1.columns:
            self.assertEqual((df1["aging_category"] == "Critical (>360 days)").sum(), 0)

    def test_response_shape_unchanged(self):
        """The fix must not change get_outstanding_summary()'s schema."""
        from utils.outstanding_loader import get_outstanding_summary

        result = get_outstanding_summary()
        self.assertEqual(
            set(result.keys()),
            {"total_outstanding", "critical_clients", "high_risk_clients", "total_clients"},
        )


if __name__ == "__main__":
    unittest.main()
