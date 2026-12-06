"""MASTER TASK v3 — Collections Agent audit, 2026-11-10.

Real bug found: `smart_accounts.load_outstanding()` read an Excel file
archived on 2026-11-05 and had no Tally-aware path at all — every real
caller (OutstandingAgent's collection-priority risk classification,
`customer_intelligence.build_customer_table()` → the Collections Agent,
`BusinessMonitoringAgent`'s outstanding_risk signal, the legacy Command
Center's `orchestrator.py`, several desk-page routers) was silently
getting an empty DataFrame, read downstream as "zero risk everywhere"
rather than "no data".

UPDATED 2026-12-06 — the Excel fallback is GONE. Owner instruction:
"Remove the old Excel data system COMPLETELY ... If Tally data is
missing or stale: show 'Not available' ... NEVER fall back to any Excel
file." `_load_outstanding_from_excel()` was deleted outright, so the
three dispatcher tests that pinned the `DATA_SOURCE=excel` branch are
replaced here by one that pins its ABSENCE.

Two further contract changes this suite now pins, both real bugs fixed
the same day (see agent_core/tally_history/bills_current.py):

  * records are scoped to the CURRENT Tally company — a prior financial
    year's company file carries its own still-open bills, and those were
    being summed on top of the current position (Rs 3.85 Cr reported
    against Rs 1.24 Cr real);
  * records are scoped to one sync RUN, via that run's manifest — the
    store is append-only, so a part-paid bill appends a SECOND record
    and both were being counted.

Every fixture below therefore carries a real `source_company` and
`ingested_at`, because a record without them is correctly ignored now.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import smart_accounts as sa

TEST_COMPANY = "Permaweld Test Company 2026-27"
RUN_AT = "2026-12-06T10:00:00+00:00"


def _record(party, pending, due_date, overdue_days, ref_no="REF-1", canonical_customer_id=None,
            source_company=TEST_COMPANY, ingested_at=RUN_AT):
    """A stored record in the shape ingestion.py really writes.
    `source_company` and `ingested_at` are not decoration — since
    2026-12-06 they are what scopes a read to the current company's
    latest sync."""
    return {
        "ingested_at": ingested_at,
        "stable_record_key": f"{source_company}|{party}|{ref_no}|{pending}",
        "data": {
            "party": party, "ref_no": ref_no, "pending": pending, "due_date": due_date,
            "overdue_days": overdue_days, "canonical_customer_id": canonical_customer_id,
            "source_company": source_company,
        },
    }


def _patch_company():
    """Pins which company these fixtures belong to, so no test depends on
    the machine's real TALLY_COMPANY setting."""
    return patch(
        "utils.tally_company.get_target_companies",
        return_value=[{"name": TEST_COMPANY, "from": "2026-04-01", "to": None}],
    )


def _patch_no_manifest():
    """No manifest for these fixtures, so the reader uses its documented
    pre-manifest fallback (latest run of the current company). The
    manifest path gets its own dedicated coverage in
    tests/test_outstanding_exact_from_tally.py."""
    return patch("agent_core.tally_history.bills_current._latest_manifest", return_value=None)


class TestLoadOutstandingFromTally(unittest.TestCase):
    """Pure function against a mocked store — never the real data/
    directory, never a live Tally call."""

    def test_empty_store_returns_empty_dataframe_not_an_error(self):
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = []
            df = sa._load_outstanding_from_tally()
        self.assertTrue(df.empty)

    def test_real_bill_produces_the_exact_shape_classify_client_risk_expects(self):
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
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
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [_record("Acme Ltd", 1000.0, "2099-01-01", -30)]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(df.iloc[0]["overdue_days"], 0)
        self.assertEqual(df.iloc[0]["days_0_30"], 1000.0)

    def test_blank_party_name_rows_are_dropped_never_a_blank_client(self):
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("", 500.0, "2026-01-01", 10, ref_no="BLANK"),
                _record("Real Customer", 500.0, "2026-01-01", 10),
            ]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["client_name"], "Real Customer")

    def test_another_companys_bills_are_never_included(self):
        """The Rs 3.85 Cr bug, as a regression guard: a prior financial
        year's company file has its own still-open bills and they must
        not be added to the current position."""
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("Current Co", 1000.0, "2026-11-01", 10),
                _record("Last Year Co", 9_999_999.0, "2025-11-01", 400,
                        ref_no="OLD-1", source_company="Permaweld Test Company 2025-2026"),
            ]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["client_name"], "Current Co")
        self.assertEqual(df["pending_amount"].sum(), 1000.0)

    def test_a_superseded_earlier_run_is_never_added_to_the_latest(self):
        """The part-payment double-count, as a regression guard: the same
        bill at two pending amounts, from two runs, is ONE bill at its
        latest amount — not two."""
        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("Acme Ltd", 5000.0, "2026-10-01", 40, ref_no="INV-7",
                        ingested_at="2026-12-01T10:00:00+00:00"),
                _record("Acme Ltd", 2000.0, "2026-10-01", 40, ref_no="INV-7",
                        ingested_at="2026-12-05T10:00:00+00:00"),
            ]
            df = sa._load_outstanding_from_tally()
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["pending_amount"], 2000.0)


class TestLoadOutstandingDispatch(unittest.TestCase):
    """load_outstanding() itself — the dispatcher real callers use.

    Real test-isolation bug found and fixed 2026-11-10: load_outstanding()
    caches its result, and sa._outstanding_cache is a module-level global
    shared across every test in the pytest process. Without resetting it
    here, whichever test runs FIRST permanently decides what every later
    call returns, regardless of what THIS test mocks."""

    def setUp(self):
        sa.reset_outstanding_cache()

    def tearDown(self):
        sa.reset_outstanding_cache()

    def test_tally_data_is_what_callers_get(self):
        tally_df = pd.DataFrame([{"client_name": "JSW", "pending_amount": 1000.0}])
        with patch("smart_accounts._load_outstanding_from_tally", return_value=tally_df):
            result = sa.load_outstanding()
        self.assertTrue(result.equals(tally_df))

    def test_tally_empty_returns_empty_and_never_opens_a_spreadsheet(self):
        """Requirement 3 in one test: nothing to report is reported as
        nothing, and no spreadsheet is opened trying to improve on it."""
        import openpyxl

        boom = AssertionError("a spreadsheet was read on the outstanding path")
        with patch("smart_accounts._load_outstanding_from_tally", return_value=pd.DataFrame()), \
                patch("pandas.ExcelFile", side_effect=boom), \
                patch("pandas.read_excel", side_effect=boom), \
                patch.object(openpyxl, "load_workbook", side_effect=boom):
            result = sa.load_outstanding()
        self.assertTrue(result.empty)

    def test_the_excel_loader_is_gone_and_data_source_excel_cannot_revive_it(self):
        """DATA_SOURCE=excel used to switch outstanding back to the
        archived register. The loader no longer exists, so the opt-in has
        nothing to switch to — and must not resurrect one."""
        self.assertFalse(hasattr(sa, "_load_outstanding_from_excel"))
        with patch.dict(os.environ, {"DATA_SOURCE": "excel"}), \
                patch("smart_accounts._load_outstanding_from_tally", return_value=pd.DataFrame()):
            result = sa.load_outstanding()
        self.assertTrue(result.empty)


class TestClassifyClientRiskWithTallyData(unittest.TestCase):
    """End-to-end (still fully mocked store): load_outstanding() ->
    classify_client_risk() -> real risk rows, the exact chain the
    Collections Agent and OutstandingAgent both depend on."""

    def setUp(self):
        sa.reset_outstanding_cache()

    def tearDown(self):
        sa.reset_outstanding_cache()

    def test_real_tally_bills_produce_real_risk_classification(self):
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        with _patch_company(), _patch_no_manifest(), \
                patch("agent_core.tally_history.store.get_tally_historical_store") as mock_store:
            mock_store.return_value.list_all.return_value = [
                _record("Demo Customer 32", 3972084.0, "2026-09-01", 400, ref_no="INV-A"),  # >360 -> CRITICAL
                _record("Small Co", 1000.0, "2026-11-01", 5, ref_no="INV-B"),  # 0-30 -> LOW
            ]
            df = sa.load_outstanding()
            risk = classify_client_risk(df)

        by_client = {r["client"]: r["risk"] for r in risk}
        self.assertEqual(by_client["Demo Customer 32"], "CRITICAL")
        self.assertEqual(by_client["Small Co"], "LOW")


if __name__ == "__main__":
    unittest.main()
