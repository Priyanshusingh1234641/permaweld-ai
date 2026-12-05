"""MASTER TASK v3, Part 2 — voucher_detail_ingestion.py tests.

Before this phase, this module had ZERO test coverage and no real caller
anywhere in the app (confirmed by grep before writing any code) — any
existing `sales_detail`/etc. records in the real store came from a one-off
manual invocation, not an ongoing process. These tests cover both the
(pre-existing but newly wired-up) ingestion logic and the two real,
evidenced fixes this phase makes: an incremental sync cursor (never the
full historical window on every call) and run_scheduled_ingestion(), the
new single entry point that finally makes `sales_detail` keep itself
current automatically.

Same temp-store-dir isolation convention as test_phase27_tally_ingestion.py
— no test in this file touches real data/tally_history/, real
data/customer_identity/, or the real activity log.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.store import TallyHistoricalStore


def _detail_row(voucher_no: str = "S-1", date: str = "20260401", party: str = "Acme") -> dict:
    """A minimal, real-shaped row matching what
    utils.tally_connector.fetch_voucher_register_detail_live() actually
    returns — a plain dict, never a DataFrame (unlike the summary
    fetchers)."""
    return {
        "date": date,
        "voucher_no": voucher_no,
        "vch_type": "Sales",
        "party": party,
        "ledger_entries": [{"ledger": party, "amount": -1000.0}],
        "inventory_entries": [{"item": "OMEGA 85", "qty": "10 Nos", "rate": "100", "amount": 1000.0}],
        "narration": "",
        "reference": "",
        "gstin": "",
        "place_of_supply": "",
    }


class TestVoucherDetailIngestion(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        store_patcher = patch("agent_core.tally_history.voucher_detail_ingestion.get_tally_historical_store")
        mock_get_store = store_patcher.start()
        self.addCleanup(store_patcher.stop)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        mock_get_store.return_value = self._store

        from agent_core.customer_identity.store import CustomerIdentityStore

        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store")
        mock_get_identity_store = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")
        mock_get_identity_store.return_value = self._identity_store

        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.voucher_detail_ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        mock_get_cursor_store.return_value = self._cursor_store

        # run_detail_ingestion() also calls ingestion.py's own
        # _log_ingestion_run — isolate the same way
        # test_phase27_tally_ingestion.py already does, for the same
        # "must never touch the real activity log" reason.
        log_patcher = patch("agent_core.tally_history.voucher_detail_ingestion._log_ingestion_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

        # MASTER TASK v3 — company-targeting fix. run_detail_ingestion()
        # now verifies the open company before fetching/writing anything.
        env_patcher = patch.dict("os.environ", {"TALLY_COMPANY": "Fixture Test Co"}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        company_patcher = patch("utils.tally_connector.get_company_name", return_value="Fixture Test Co")
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

    def _run_detail(self, *, sales_detail=None, other_rows=None, **kwargs):
        """Runs the real run_detail_ingestion() with is_tally_running
        mocked True and fetch_voucher_register_detail_live mocked so that
        a "Sales" voucher-type request returns `sales_detail` (a row list,
        a side_effect callable, or an exception) and every OTHER
        voucher-type request returns `other_rows` (default: empty list).
        Uses ExitStack, not a parenthesized `with (...)` tuple — see
        test_phase27_tally_ingestion.py's own _run_ingestion() docstring
        for why `*unpacking` inside that syntax is a real, confirmed bug,
        not a hypothetical."""
        other_rows = other_rows if other_rows is not None else []

        def fake_fetch(voucher_type_name, from_date, to_date):
            if voucher_type_name == "Sales":
                if sales_detail is None:
                    return []
                if isinstance(sales_detail, BaseException):
                    raise sales_detail
                if callable(sales_detail):
                    return sales_detail(from_date, to_date)
                return sales_detail
            return other_rows

        with ExitStack() as stack:
            stack.enter_context(patch("utils.tally_connector.is_tally_running", return_value=True))
            stack.enter_context(patch("utils.tally_connector.fetch_voucher_register_detail_live", side_effect=fake_fetch))
            from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion
            return run_detail_ingestion(**kwargs)

    def test_tally_unavailable_fetches_nothing_and_fabricates_nothing(self):
        with patch("utils.tally_connector.is_tally_running", return_value=False):
            from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion
            result = run_detail_ingestion()

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")
        self.assertEqual(result["records_added"], 0)
        self.assertEqual(self._store.count(), 0)

    def test_sales_detail_is_ingested_with_line_item_fields_intact(self):
        result = self._run_detail(sales_detail=[_detail_row()], to_date="20260401")

        self.assertEqual(result["status"], "OK")
        sales_detail_entries = self._store.list_all("sales_detail")
        self.assertEqual(len(sales_detail_entries), 1)
        stored = sales_detail_entries[0]["data"]
        # Never collapses or drops the real line-item content.
        self.assertEqual(stored["inventory_entries"][0]["item"], "OMEGA 85")
        self.assertEqual(stored["ledger_entries"][0]["ledger"], "Acme")

    def test_entity_types_filter_limits_which_voucher_types_are_fetched(self):
        requested: list[str] = []

        def capturing_fetch(voucher_type_name, from_date, to_date):
            requested.append(voucher_type_name)
            return []

        with ExitStack() as stack:
            stack.enter_context(patch("utils.tally_connector.is_tally_running", return_value=True))
            stack.enter_context(patch("utils.tally_connector.fetch_voucher_register_detail_live", side_effect=capturing_fetch))
            from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion
            run_detail_ingestion(to_date="20260401", entity_types=("receipt_detail", "payment_detail"))

        self.assertEqual(set(requested), {"Receipt", "Payment"})

    def test_first_run_uses_the_historical_floor_per_entity(self):
        """Owner decision (2026-11-05) — fetches are now chunked into
        month-sized windows (see _month_windows()), so a wide first-run
        range yields multiple fetch calls, not one — but the FIRST
        chunk's from_date must still be the real historical floor."""
        from agent_core.tally_history.sync_cursor import EARLIEST_HISTORICAL_DATE

        captured: list[str] = []

        def capturing_sales(from_date, to_date):
            captured.append(from_date)
            return []

        self._run_detail(sales_detail=capturing_sales, to_date="20260401")
        self.assertEqual(captured[0], EARLIEST_HISTORICAL_DATE)
        self.assertGreater(len(captured), 1)  # locks in month-chunking for a multi-year range

    def test_second_run_uses_the_incremental_cursor_window_not_full_history(self):
        from agent_core.tally_history.sync_cursor import EARLIEST_HISTORICAL_DATE, LOOKBACK_DAYS
        from datetime import datetime, timedelta

        self._run_detail(to_date="20260401")  # first run: records a cursor for sales_detail

        captured: list[str] = []

        def capturing_sales(from_date, to_date):
            captured.append(from_date)
            return []

        self._run_detail(sales_detail=capturing_sales, to_date="20260410")

        expected = (datetime(2026, 4, 1) - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
        self.assertEqual(captured[0], expected)
        self.assertNotEqual(captured[0], EARLIEST_HISTORICAL_DATE)

    def test_a_failure_is_recorded_in_the_cursor_not_silently_lost(self):
        result = self._run_detail(sales_detail=RuntimeError("simulated failure"), to_date="20260401")

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        cursor = self._cursor_store.get("sales_detail")
        self.assertEqual(cursor.last_status, "error")
        self.assertIn("simulated failure", cursor.last_error)
        self.assertIsNone(cursor.synced_through)

    def test_one_entitys_failure_does_not_abort_the_others(self):
        result = self._run_detail(sales_detail=RuntimeError("sales down"), other_rows=[_detail_row(voucher_no="P-1")], to_date="20260401")

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertIn("sales_detail", result["errors"][0])
        # purchase_detail (and every other non-"Sales" type) still got its
        # own real rows ingested despite sales_detail's failure.
        self.assertGreater(self._store.count("purchase_detail"), 0)


class TestMonthWindows(unittest.TestCase):
    """Owner decision (2026-11-05) — journal_detail's live fetch was
    confirmed (twice, not transient) to time out at 120s on a wide date
    range. _month_windows() splits a fetch into calendar-month-aligned
    chunks so no single live request spans more than one month."""

    def test_range_within_one_month_yields_a_single_window(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self.assertEqual(_month_windows("20260401", "20260410"), [("20260401", "20260410")])

    def test_range_spanning_two_months_splits_at_the_month_boundary(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self.assertEqual(
            _month_windows("20260322", "20260410"),
            [("20260322", "20260331"), ("20260401", "20260410")],
        )

    def test_range_spanning_a_year_boundary_splits_correctly(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self.assertEqual(
            _month_windows("20251215", "20260115"),
            [("20251215", "20251231"), ("20260101", "20260115")],
        )

    def test_full_year_range_yields_twelve_windows_each_a_calendar_month(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        windows = _month_windows("20250101", "20251231")
        self.assertEqual(len(windows), 12)
        self.assertEqual(windows[0], ("20250101", "20250131"))
        self.assertEqual(windows[-1], ("20251201", "20251231"))

    def test_single_day_range_yields_one_window_of_that_day(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self.assertEqual(_month_windows("20260415", "20260415"), [("20260415", "20260415")])

    def test_from_date_after_to_date_yields_no_windows_never_raises(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self.assertEqual(_month_windows("20260410", "20260401"), [])

    def test_windows_are_contiguous_with_no_gap_or_overlap(self):
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        windows = _month_windows("20220401", "20261105")  # the real EARLIEST_HISTORICAL_DATE-to-today shape
        for (prev_from, prev_to), (cur_from, cur_to) in zip(windows, windows[1:]):
            from datetime import datetime, timedelta
            prev_to_date = datetime.strptime(prev_to, "%Y%m%d").date()
            cur_from_date = datetime.strptime(cur_from, "%Y%m%d").date()
            self.assertEqual(cur_from_date, prev_to_date + timedelta(days=1))


class TestRunScheduledIngestion(unittest.TestCase):
    """MASTER TASK v3, Part 2 — run_scheduled_ingestion() is the single new
    entry point the daily scheduler now calls, combining the (pre-existing)
    summary ingestion and the (previously unwired) detail ingestion into
    one logical run."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        store_patcher_a = patch("agent_core.tally_history.ingestion.get_tally_historical_store")
        mock_a = store_patcher_a.start()
        self.addCleanup(store_patcher_a.stop)
        store_patcher_b = patch("agent_core.tally_history.voucher_detail_ingestion.get_tally_historical_store")
        mock_b = store_patcher_b.start()
        self.addCleanup(store_patcher_b.stop)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        mock_a.return_value = self._store
        mock_b.return_value = self._store

        from agent_core.customer_identity.store import CustomerIdentityStore

        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store")
        mock_identity = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")
        mock_identity.return_value = self._identity_store

        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher_a = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_cursor_a = cursor_patcher_a.start()
        self.addCleanup(cursor_patcher_a.stop)
        cursor_patcher_b = patch("agent_core.tally_history.voucher_detail_ingestion.get_sync_cursor_store")
        mock_cursor_b = cursor_patcher_b.start()
        self.addCleanup(cursor_patcher_b.stop)
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        mock_cursor_a.return_value = self._cursor_store
        mock_cursor_b.return_value = self._cursor_store

        # _log_ingestion_run must be patched in BOTH modules' own
        # namespaces: voucher_detail_ingestion.py imports it directly
        # (`from agent_core.tally_history.ingestion import ...,
        # _log_ingestion_run`), so that already-bound name lives in ITS
        # namespace too — patching only ingestion._log_ingestion_run
        # leaves run_detail_ingestion() still calling the real,
        # unpatched function. Confirmed the hard way: an earlier version
        # of this test file patched only one of the two and silently
        # wrote 3 real entries into data/agent_reports/
        # agent_activity_log.json before this was caught and fixed.
        log_patcher_a = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        log_patcher_a.start()
        self.addCleanup(log_patcher_a.stop)
        log_patcher_b = patch("agent_core.tally_history.voucher_detail_ingestion._log_ingestion_run")
        log_patcher_b.start()
        self.addCleanup(log_patcher_b.stop)

        # MASTER TASK v3 — company-targeting fix. Both legs verify the
        # open company before fetching/writing anything.
        env_patcher = patch.dict("os.environ", {"TALLY_COMPANY": "Fixture Test Co"}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        company_patcher = patch("utils.tally_connector.get_company_name", return_value="Fixture Test Co")
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

    def test_combines_summary_and_detail_results_when_tally_is_available(self):
        with ExitStack() as stack:
            stack.enter_context(patch("utils.tally_connector.is_tally_running", return_value=True))
            for name in (
                "fetch_sales_live", "fetch_purchases_live", "fetch_stock_live", "fetch_outstanding_live",
                "fetch_payables_live",
                "fetch_receipts_live", "fetch_payments_live", "fetch_journal_live", "fetch_contra_live",
                "fetch_sales_returns_live", "fetch_purchase_returns_live",
            ):
                import pandas as pd
                stack.enter_context(patch(f"utils.tally_connector.{name}", return_value=pd.DataFrame()))
            stack.enter_context(patch("utils.tally_connector.fetch_voucher_register_detail_live", return_value=[_detail_row()]))

            from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion
            result = run_scheduled_ingestion()

        self.assertEqual(result["status"], "OK")
        self.assertIn("summary", result)
        self.assertIn("detail", result)
        # sales_detail was real-ingested via the detail leg (7 detail
        # entity types all return the same fixture row in this test).
        self.assertGreater(result["detail"]["records_added"], 0)

    def test_both_legs_report_tally_unavailable_honestly(self):
        with patch("utils.tally_connector.is_tally_running", return_value=False):
            from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion
            result = run_scheduled_ingestion()

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")
        self.assertEqual(result["summary"]["status"], "TALLY_UNAVAILABLE")
        self.assertEqual(result["detail"]["status"], "TALLY_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
