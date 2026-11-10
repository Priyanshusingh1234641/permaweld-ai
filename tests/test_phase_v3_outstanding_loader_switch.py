"""MASTER TASK v3 — Collections Agent audit, 2026-11-10.

Real bug found: `smart_accounts.load_outstanding()` read an Excel file
archived on 2026-11-05 (`data/_archive_excel/2026-11-05/desk3_accounts/
outstanding_data.xlsx`) and had no Tally-aware path at all — every real
caller (OutstandingAgent's collection-priority risk classification,
`customer_intelligence.build_customer_table()` → the Collections Agent,
`BusinessMonitoringAgent`'s outstanding_risk signal, the legacy Command
Center's `orchestrator.py`, several desk-page routers) has been silently
getting `[]`/an empty DataFrame ever since, read downstream as "zero
risk everywhere" rather than "no data". `load_outstanding()` now tries
Tally's own per-bill "outstanding" records first (same output shape —
client_name/pending_amount/due_date/the six ageing buckets/
aging_category — real consumers need no change), falling back to Excel
only via an explicit `DATA_SOURCE=excel` opt-in (never automatic),
mirroring the exact precedent `utils/sales_loader.py::load_all_years()`
already established for sales.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import smart_accounts as sa


def _record(party, pending, due_date, overdue_days, ref_no="REF-1", canonical_customer_id=None):
    return {"data": {
        "party": party, "ref_no": ref_no, "pending": pending, "due_date": due_date,
        "overdue_days": overdue_days, "canonical_customer_id": canonical_customer_id,
    }}


class TestLoadOutstandingFromTally(unittest.TestCase):
    """Pure function against a mocked store — never the real data/
    directory, never a live Tally call."""

    def test_empty_store_returns_empty_dataframe_not_an_error(self):
        with patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = []
            df = sa._load_outstanding_from_tally()
        self.assertTrue(df.empty)

    def test_real_bill_produces_the_exact_shape_classify_client_risk_expects(self):
        with patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("Demo Customer 32", 3972084.0, "2026-09-01", 72, ref_no="INV-100", canonical_customer_id="cust_1"),
            ]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertEqual(row["client_name"], "Demo Customer 32")
        self.assertEqual(row["pending_amount"], 3972084.0)
        self.assertEqual(row["overdue_days"], 72)
        # 72 days -> the days_60_90 bucket, exactly one populated.
        self.assertEqual(row["days_60_90"], 3972084.0)
        for other in ("days_0_30", "days_30_60", "days_90_180", "days_180_360", "days_360_plus"):
            self.assertEqual(row[other], 0.0)
        self.assertEqual(row["aging_category"], "Low (60-90 days)")

    def test_not_yet_due_bill_is_clamped_into_the_0_30_bucket_never_dropped(self):
        """Mirrors agent_core.tally_history.outstanding_rollup's own
        documented rule: a negative overdue_days (not yet due) is
        clamped to 0, not silently excluded."""
        with patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [_record("Acme Ltd", 1000.0, "2099-01-01", -30)]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(df.iloc[0]["overdue_days"], 0)
        self.assertEqual(df.iloc[0]["days_0_30"], 1000.0)

    def test_blank_party_name_rows_are_dropped_never_a_blank_client(self):
        with patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("", 500.0, "2026-01-01", 10),
                _record("Real Customer", 500.0, "2026-01-01", 10),
            ]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["client_name"], "Real Customer")


class TestLoadOutstandingDispatch(unittest.TestCase):
    """load_outstanding() itself — the dispatcher real callers use.

    Real test-isolation bug found and fixed 2026-11-10 (same day as the
    live-send safety incident, unrelated to it): load_outstanding() now
    correctly caches its result regardless of which path filled it (see
    smart_accounts.py's own fix note) — but that means sa._outstanding_cache
    is a real module-level global shared across every test in the whole
    pytest process. Without resetting it here, whichever test runs FIRST
    (in this file, or an earlier file in the same session) permanently
    decides what every later call to load_outstanding() returns,
    regardless of what THIS test mocks — exactly reproduced when this
    file was run as part of the full suite rather than in isolation."""

    def setUp(self):
        sa.reset_outstanding_cache()

    def tearDown(self):
        sa.reset_outstanding_cache()

    def test_tally_data_present_is_used_regardless_of_data_source_env(self):
        tally_df = pd.DataFrame([{"client_name": "JSW", "pending_amount": 1000.0}])
        with patch("smart_accounts._load_outstanding_from_tally", return_value=tally_df), \
             patch("smart_accounts._load_outstanding_from_excel") as mock_excel:
            result = sa.load_outstanding()
        self.assertTrue(result.equals(tally_df))
        mock_excel.assert_not_called()

    def test_tally_empty_and_tally_only_mode_returns_empty_not_excel(self):
        with patch("smart_accounts._load_outstanding_from_tally", return_value=pd.DataFrame()), \
             patch("utils.data_source_mode.is_tally_only", return_value=True), \
             patch("smart_accounts._load_outstanding_from_excel") as mock_excel:
            result = sa.load_outstanding()
        self.assertTrue(result.empty)
        mock_excel.assert_not_called()

    def test_tally_empty_and_explicit_data_source_excel_falls_back(self):
        excel_df = pd.DataFrame([{"client_name": "Legacy Co", "pending_amount": 500.0}])
        with patch("smart_accounts._load_outstanding_from_tally", return_value=pd.DataFrame()), \
             patch("utils.data_source_mode.is_tally_only", return_value=False), \
             patch("smart_accounts._load_outstanding_from_excel", return_value=excel_df):
            result = sa.load_outstanding()
        self.assertTrue(result.equals(excel_df))


class TestClassifyClientRiskWithTallyData(unittest.TestCase):
    """End-to-end (still fully mocked store): load_outstanding() ->
    classify_client_risk() -> real risk rows, the exact chain the
    Collections Agent and OutstandingAgent both depend on.

    Also resets sa._outstanding_cache (see TestLoadOutstandingDispatch's
    docstring) so this test's own load_outstanding() call always goes
    through the mocked store rather than a cache left behind by whatever
    test ran first in the process."""

    def setUp(self):
        sa.reset_outstanding_cache()

    def tearDown(self):
        sa.reset_outstanding_cache()

    def test_real_tally_bills_produce_real_risk_classification(self):
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        with patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("Demo Customer 32", 3972084.0, "2026-09-01", 400),  # >360 -> CRITICAL
                _record("Small Co", 1000.0, "2026-11-01", 5),  # 0-30 -> LOW
            ]
            df = sa.load_outstanding()
            risk = classify_client_risk(df)

        by_client = {r["client"]: r["risk"] for r in risk}
        self.assertEqual(by_client["Demo Customer 32"], "CRITICAL")
        self.assertEqual(by_client["Small Co"], "LOW")


if __name__ == "__main__":
    unittest.main()
