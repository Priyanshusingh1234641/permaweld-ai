"""Regression test for the Phase 16 Total Outstanding data-authority fix.

See PHASE16_OUTSTANDING_DATA_AUTHORITY_AUDIT.md for the full trace. Root
cause: fastapi_service/routers/overview.py's `_compute_kpis()` checked for
a "total_outstanding" column on smart_accounts.load_outstanding()'s
result, but that function's real column is "pending_amount" — the check
was always False in the live/normal path, so this endpoint silently fell
through to a billing-register payment-status ESTIMATE (a 50%-partial-
payment heuristic in agents/accounts_agent.py), not the real outstanding
ledger. Measured live before the fix: this endpoint reported Rs 74.5L
while smart_accounts.calculate_outstanding_analysis() — the same function
OutstandingAgent, GET /api/accounts/outstanding, and the /outstanding
page's own headline all already treat as sole authoritative — was
Rs 175.3L for the identical underlying data.

This test does NOT hardcode either rupee figure — the real
outstanding_data.xlsx file may be updated over time. It asserts the fixed
production function's result matches calculate_outstanding_analysis()'s
own live result, so it stays meaningful as data changes and would fail
again if this exact bug (or an equivalent divergence) were reintroduced.

Read-only — never writes to any data file.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

OUTSTANDING_FILE = REPO_ROOT / "data" / "desk3_accounts" / "outstanding_data.xlsx"


@unittest.skipUnless(OUTSTANDING_FILE.exists(), "outstanding_data.xlsx not present in this environment")
class TestOverviewOutstandingAuthorityFix(unittest.TestCase):
    def test_smart_accounts_load_outstanding_has_no_total_outstanding_column(self):
        """Locks in the actual root cause: this function's real column name
        is pending_amount. If a future change ever adds a total_outstanding
        column here too, that's fine — but this test documents precisely
        why the old `"total_outstanding" in out_df.columns` check in
        overview.py could never have worked against today's schema."""
        from smart_accounts import load_outstanding

        df = load_outstanding()
        self.assertIn("pending_amount", df.columns)
        self.assertNotIn("total_outstanding", df.columns)

    def test_overview_total_outstanding_matches_the_authoritative_figure(self):
        from smart_accounts import calculate_outstanding_analysis
        from routers.overview import _compute_kpis
        from utils.sales_loader import get_available_years

        expected = calculate_outstanding_analysis()["total_outstanding"]
        years = get_available_years()
        self.assertTrue(years, "expected at least one sales year to be available")

        kpi = _compute_kpis(years[-1])
        self.assertAlmostEqual(kpi["total_outstanding"], expected, delta=0.01)

    def test_overview_total_outstanding_is_not_a_billing_register_estimate(self):
        """Before the fix, overview.py's total_outstanding equalled the
        billing register's own outstanding_amount sum (a payment-status
        heuristic), not the real ledger figure. Guards against silently
        regressing back to that fallback in the normal (non-exception)
        path — the two are expected to differ on real data."""
        from smart_accounts import calculate_outstanding_analysis
        from services.data_helpers import load_billing_df
        from routers.overview import _compute_kpis
        from utils.sales_loader import get_available_years

        years = get_available_years()
        kpi = _compute_kpis(years[-1])
        authoritative = calculate_outstanding_analysis()["total_outstanding"]

        billing = load_billing_df()
        if billing.empty or "outstanding_amount" not in billing.columns:
            self.skipTest("no billing register data available to compare against")
        import pandas as pd

        billing_estimate = float(pd.to_numeric(billing["outstanding_amount"], errors="coerce").sum())
        if abs(billing_estimate - authoritative) < 0.01:
            self.skipTest("billing estimate happens to equal the authoritative figure for this data — not a meaningful comparison today")
        self.assertNotAlmostEqual(kpi["total_outstanding"], billing_estimate, delta=0.01)


if __name__ == "__main__":
    unittest.main()
