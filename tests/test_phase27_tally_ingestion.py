"""Phase 27 — Automated Append-Only Tally Ingestion tests.

Uses a real temporary store directory for every test (never the real
data/tally_history/), matching kill_switch.py's / alert_lifecycle_store.py's
own existing test convention. No test hits a real Tally instance — the
"available" path is exercised with an explicit mocked/fixture DataFrame
that is never presented as real Tally data, per this phase's own rule.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.normalize import (
    normalize_outstanding_rows,
    normalize_stock_rows,
    normalize_voucher_rows,
)
from agent_core.tally_history.store import TallyHistoricalStore


class TestStableKeyGeneration(unittest.TestCase):
    def test_same_record_same_key(self):
        record = {"date": "2026-04-01", "voucher_no": "S-101", "party": "Acme Ltd", "vch_type": "Sales", "amount": 5000.0}
        self.assertEqual(compute_stable_key("sales", record), compute_stable_key("sales", dict(record)))

    def test_different_records_different_key(self):
        a = {"date": "2026-04-01", "voucher_no": "S-101", "party": "Acme Ltd", "vch_type": "Sales", "amount": 5000.0}
        b = {"date": "2026-04-01", "voucher_no": "S-102", "party": "Acme Ltd", "vch_type": "Sales", "amount": 5000.0}
        self.assertNotEqual(compute_stable_key("sales", a), compute_stable_key("sales", b))

    def test_key_is_case_and_whitespace_stable(self):
        a = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0}
        b = {"party": "  ACME LTD  ", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0}
        self.assertEqual(compute_stable_key("outstanding", a), compute_stable_key("outstanding", b))

    def test_outstanding_key_changes_when_pending_amount_changes(self):
        # Documented limitation: no Tally version/update id exists, so a
        # part-payment produces a NEW key rather than overwriting the old one.
        a = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0}
        b = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 40.0}
        self.assertNotEqual(compute_stable_key("outstanding", a), compute_stable_key("outstanding", b))

    def test_outstanding_key_changes_when_source_company_changes(self):
        """Phase B, Tally Full Accuracy (2026-12-05) — real bug: a bill
        carried forward across a company split, re-confirmed live under
        the NEW current company with an UNCHANGED pending amount, used
        to hash to the identical key as the original record stored
        under the OLD company — append_records() then silently skipped
        it as already-seen, so the bill could never be re-tagged to the
        current company (confirmed live: 24 of 84 real open bills stuck
        this way). source_company is now part of this key specifically
        so the same bill gets a fresh record per company it's
        reconfirmed under; dedupe_cross_company_bill_records() already
        resolves the resulting pair back to one, preferring the current
        company (see tests/test_cross_company_dedup.py)."""
        a = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0, "source_company": "Old Co"}
        b = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0, "source_company": "New Co"}
        self.assertNotEqual(compute_stable_key("outstanding", a), compute_stable_key("outstanding", b))

    def test_outstanding_key_still_idempotent_for_the_same_company(self):
        a = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0, "source_company": "Co"}
        b = {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0, "source_company": "Co"}
        self.assertEqual(compute_stable_key("outstanding", a), compute_stable_key("outstanding", b))

    def test_stock_key_same_product_same_day_is_idempotent(self):
        a = {"product": "Widget A", "as_on_date": "20260907"}
        b = {"product": "Widget A", "as_on_date": "20260907"}
        self.assertEqual(compute_stable_key("stock", a), compute_stable_key("stock", b))

    def test_stock_key_differs_across_days(self):
        a = {"product": "Widget A", "as_on_date": "20260907"}
        b = {"product": "Widget A", "as_on_date": "20260908"}
        self.assertNotEqual(compute_stable_key("stock", a), compute_stable_key("stock", b))

    def test_unknown_entity_type_raises(self):
        with self.assertRaises(ValueError):
            compute_stable_key("unknown_entity", {})


class TestNormalize(unittest.TestCase):
    def test_normalize_voucher_rows_matches_connector_schema(self):
        df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        out = normalize_voucher_rows(df, "Sales")
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["date"], "2026-04-01")
        self.assertEqual(out[0]["voucher_no"], "S-1")
        self.assertEqual(out[0]["amount"], 1000.0)

    def test_normalize_empty_dataframe(self):
        self.assertEqual(normalize_voucher_rows(pd.DataFrame(), "Sales"), [])
        self.assertEqual(normalize_stock_rows(pd.DataFrame(), "20260907"), [])
        self.assertEqual(normalize_outstanding_rows(pd.DataFrame()), [])


class TestTallyHistoricalStoreAppendOnly(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self) -> TallyHistoricalStore:
        return TallyHistoricalStore(store_dir=self._tmp.name)

    def test_first_ingestion_adds_records(self):
        store = self._store()
        records = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        keys = [compute_stable_key("sales", r) for r in records]
        result = store.append_records("sales", records, keys)
        self.assertEqual(result.records_added, 1)
        self.assertEqual(result.duplicates_skipped, 0)
        self.assertEqual(store.count(), 1)

    def test_second_identical_ingestion_adds_zero_duplicates(self):
        store = self._store()
        records = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        keys = [compute_stable_key("sales", r) for r in records]

        first = store.append_records("sales", records, keys)
        second = store.append_records("sales", records, keys)

        self.assertEqual(first.records_added, 1)
        self.assertEqual(second.records_added, 0)
        self.assertEqual(second.duplicates_skipped, 1)
        self.assertEqual(store.count(), 1)  # never grew

    def test_new_record_gets_appended_alongside_existing(self):
        store = self._store()
        r1 = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        store.append_records("sales", r1, [compute_stable_key("sales", r) for r in r1])

        r2 = [{"date": "2026-04-02", "voucher_no": "S-2", "party": "Acme", "vch_type": "Sales", "amount": 2000.0}]
        result = store.append_records("sales", r2, [compute_stable_key("sales", r) for r in r2])

        self.assertEqual(result.records_added, 1)
        self.assertEqual(store.count(), 2)

    def test_existing_historical_records_survive_a_reload_from_disk(self):
        store1 = self._store()
        r1 = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        key1 = compute_stable_key("sales", r1[0])
        store1.append_records("sales", r1, [key1])

        # A fresh store instance pointed at the same directory (simulating a
        # process restart) must see the previously persisted record intact.
        store2 = self._store()
        self.assertEqual(store2.count(), 1)
        self.assertIsNotNone(store2.get_record(key1))
        self.assertEqual(store2.get_record(key1)["data"]["voucher_no"], "S-1")

    def test_append_records_never_mutates_an_existing_stored_record(self):
        store = self._store()
        r1 = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        key1 = compute_stable_key("sales", r1[0])
        store.append_records("sales", r1, [key1])
        original = dict(store.get_record(key1))

        # Re-submitting the identical record (a duplicate) must not touch
        # the stored copy at all.
        store.append_records("sales", r1, [key1])
        self.assertEqual(store.get_record(key1), original)

    def test_mismatched_lengths_rejected(self):
        store = self._store()
        with self.assertRaises(ValueError):
            store.append_records("sales", [{"a": 1}], ["k1", "k2"])

    def test_last_run_at_for_returns_the_most_recent_run_for_that_entity_type(self):
        store = self._store()
        r1 = [{"name": "Widget"}]
        store.append_records("stock_item_current", r1, [compute_stable_key("stock_item_current", r1[0])])
        first_run_at = store.get_meta()["last_run_at"]

        r2 = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}]
        store.append_records("sales", r2, [compute_stable_key("sales", r2[0])])

        self.assertEqual(store.last_run_at_for("stock_item_current"), first_run_at)

    def test_last_run_at_for_returns_none_for_an_entity_type_never_run(self):
        store = self._store()
        self.assertIsNone(store.last_run_at_for("stock_item_current"))


class TestRunIngestion(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        patcher = patch("agent_core.tally_history.ingestion.get_tally_historical_store")
        mock_get_store = patcher.start()
        self.addCleanup(patcher.stop)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        mock_get_store.return_value = self._store

        # Phase 28 — ingestion now also resolves canonical customer identity
        # per record (agent_core.customer_identity.service). Isolate that
        # store too, exactly like the tally historical store above, so this
        # fixture-based test NEVER writes "Acme" into the real
        # data/customer_identity/ store.
        from agent_core.customer_identity.store import CustomerIdentityStore

        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store")
        mock_get_identity_store = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")
        mock_get_identity_store.return_value = self._identity_store

        # MASTER TASK v3, Part 2 — run_ingestion() now also reads/writes a
        # per-entity sync cursor (agent_core.tally_history.sync_cursor) to
        # compute each entity's incremental from_date and record every
        # attempt's outcome. Isolated the exact same way as the two stores
        # above — this test must NEVER touch the real
        # data/tally_history/sync_cursors.json file.
        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        mock_get_cursor_store.return_value = self._cursor_store

        # MASTER TASK v3, Part 2 — run_ingestion() now also writes one
        # activity-log entry per run (agent_core.integrations.
        # activity_logging), the SAME existing convention
        # sales_excel_import.py's own test suite already isolates by
        # patching the wrapper function itself to a no-op (its log_dir is
        # not caller-injectable, unlike the two stores above) — this test
        # must never touch the real data/agent_reports/agent_activity_log.json.
        log_patcher = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

        # MASTER TASK v3 — company-targeting fix. run_ingestion() now
        # verifies the open company before fetching/writing anything —
        # fixed to a deterministic, matching pair here so this fixture-
        # based test suite (which predates and is not testing that guard)
        # is never affected by whatever company a REAL Tally instance
        # happens to have open, and never makes a real network call.
        env_patcher = patch.dict("os.environ", {"TALLY_COMPANY": "Fixture Test Co"}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        company_patcher = patch("utils.tally_connector.get_company_name", return_value="Fixture Test Co")
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

    def test_reports_tally_unavailable_without_fabricating_data(self):
        with patch("utils.tally_connector.is_tally_running", return_value=False):
            from agent_core.tally_history.ingestion import run_ingestion
            result = run_ingestion()

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")
        self.assertEqual(result["records_fetched"], 0)
        self.assertEqual(result["records_added"], 0)
        self.assertEqual(self._store.count(), 0)

    def test_ingests_a_fixture_batch_when_tally_is_available(self):
        # This DataFrame is a deterministic unit-test FIXTURE only — never
        # presented as real Tally data (see PHASE27 report, Part 10).
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        empty = pd.DataFrame()

        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            # Hermeticity fix (2026-12-09): run_ingestion() also refreshes
            # Tally's Balance Sheet group totals. That call was never mocked
            # here, so this test reached for a live Tally and depended on
            # fetch_and_store() reporting a silent "OK" when it stored
            # nothing. Now that a store-nothing refresh correctly reports
            # FAILED (it is what left a stale receivables headline in place
            # on 2026-12-09), the unmocked call would make every run here
            # PARTIAL_ERROR. Stubbed so this test covers voucher ingestion,
            # which is what it is about. groups_stored=0 keeps the balance
            # sheet out of this test's record-count assertions (ingestion.py
            # adds groups_stored into records_fetched/records_added).
            patch("agent_core.tally_history.balance_sheet_totals.fetch_and_store",
                  return_value={"status": "OK", "groups_stored": 0}),
            patch("utils.tally_connector.fetch_sales_live", return_value=sales_fixture),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=empty),
            patch("utils.tally_connector.fetch_payables_live", return_value=empty),
            patch("utils.tally_connector.fetch_receipts_live", return_value=empty),
            patch("utils.tally_connector.fetch_payments_live", return_value=empty),
            patch("utils.tally_connector.fetch_journal_live", return_value=empty),
            patch("utils.tally_connector.fetch_contra_live", return_value=empty),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=empty),
        ):
            from agent_core.tally_history.ingestion import run_ingestion
            result = run_ingestion(to_date="20260401")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["records_added"], 1)
        self.assertEqual(self._store.count(), 1)

    def test_a_failed_entity_fetch_does_not_erase_previously_ingested_history(self):
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        empty = pd.DataFrame()

        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            # Hermeticity fix (2026-12-09): run_ingestion() also refreshes
            # Tally's Balance Sheet group totals. That call was never mocked
            # here, so this test reached for a live Tally and depended on
            # fetch_and_store() reporting a silent "OK" when it stored
            # nothing. Now that a store-nothing refresh correctly reports
            # FAILED (it is what left a stale receivables headline in place
            # on 2026-12-09), the unmocked call would make every run here
            # PARTIAL_ERROR. Stubbed so this test covers voucher ingestion,
            # which is what it is about. groups_stored=0 keeps the balance
            # sheet out of this test's record-count assertions (ingestion.py
            # adds groups_stored into records_fetched/records_added).
            patch("agent_core.tally_history.balance_sheet_totals.fetch_and_store",
                  return_value={"status": "OK", "groups_stored": 0}),
            patch("utils.tally_connector.fetch_sales_live", return_value=sales_fixture),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=empty),
            patch("utils.tally_connector.fetch_payables_live", return_value=empty),
            patch("utils.tally_connector.fetch_receipts_live", return_value=empty),
            patch("utils.tally_connector.fetch_payments_live", return_value=empty),
            patch("utils.tally_connector.fetch_journal_live", return_value=empty),
            patch("utils.tally_connector.fetch_contra_live", return_value=empty),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=empty),
        ):
            from agent_core.tally_history.ingestion import run_ingestion
            run_ingestion(to_date="20260401")

        self.assertEqual(self._store.count(), 1)

        # Second run: outstanding fetch now raises. Sales/purchase/stock
        # still succeed (as no-ops here) — the earlier sales record must
        # remain exactly as it was.
        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            # Hermeticity fix (2026-12-09): run_ingestion() also refreshes
            # Tally's Balance Sheet group totals. That call was never mocked
            # here, so this test reached for a live Tally and depended on
            # fetch_and_store() reporting a silent "OK" when it stored
            # nothing. Now that a store-nothing refresh correctly reports
            # FAILED (it is what left a stale receivables headline in place
            # on 2026-12-09), the unmocked call would make every run here
            # PARTIAL_ERROR. Stubbed so this test covers voucher ingestion,
            # which is what it is about. groups_stored=0 keeps the balance
            # sheet out of this test's record-count assertions (ingestion.py
            # adds groups_stored into records_fetched/records_added).
            patch("agent_core.tally_history.balance_sheet_totals.fetch_and_store",
                  return_value={"status": "OK", "groups_stored": 0}),
            patch("utils.tally_connector.fetch_sales_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", side_effect=RuntimeError("Tally timeout")),
            patch("utils.tally_connector.fetch_payables_live", return_value=empty),
            patch("utils.tally_connector.fetch_receipts_live", return_value=empty),
            patch("utils.tally_connector.fetch_payments_live", return_value=empty),
            patch("utils.tally_connector.fetch_journal_live", return_value=empty),
            patch("utils.tally_connector.fetch_contra_live", return_value=empty),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=empty),
        ):
            from agent_core.tally_history.ingestion import run_ingestion
            result = run_ingestion(to_date="20260401")

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertIn("outstanding", result["errors"][0])
        self.assertEqual(self._store.count(), 1)  # unchanged, not erased


# MASTER TASK v3, Part 2 — incremental sync cursor tests. Reproduces and
# verifies the fix for the real reliability bug documented in
# agent_core/tally_history/sync_cursor.py's own header and
# reference/DATA_SOURCES_AND_FRESHNESS.md's correction note: the
# pre-existing code always re-requested the full "20220401" historical
# window for every entity, every single scheduled run — these tests prove
# the new default instead uses each entity's own small, bounded,
# incremental window, and that a sync failure is no longer silently lost
# (it is now always recorded, success or failure, in the sync cursor).
class TestIncrementalSyncCursor(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        patcher = patch("agent_core.tally_history.ingestion.get_tally_historical_store")
        mock_get_store = patcher.start()
        self.addCleanup(patcher.stop)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        mock_get_store.return_value = self._store

        from agent_core.customer_identity.store import CustomerIdentityStore

        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store")
        mock_get_identity_store = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")
        mock_get_identity_store.return_value = self._identity_store

        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        mock_get_cursor_store.return_value = self._cursor_store

        log_patcher = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

        # MASTER TASK v3 — company-targeting fix. Same reasoning as
        # TestRunIngestion.setUp() above.
        env_patcher = patch.dict("os.environ", {"TALLY_COMPANY": "Fixture Test Co"}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        company_patcher = patch("utils.tally_connector.get_company_name", return_value="Fixture Test Co")
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

        self._empty = pd.DataFrame()

    def _run_ingestion(self, *, sales=None, **kwargs):
        """Runs the real run_ingestion() with is_tally_running mocked True,
        all nine non-sales fetchers mocked to return empty, and
        fetch_sales_live mocked to `sales` (a return_value, a side_effect
        callable, or an exception instance/class — passed straight through
        to unittest.mock as whichever kwarg fits; default: return empty).
        Uses contextlib.ExitStack instead of a parenthesized `with (...)`
        tuple: PEP 617's parenthesized-context-manager grammar does NOT
        support `*unpacking` a dynamic list inside it — confirmed live
        while writing this (`with (a, *patches):` parses as ONE tuple
        expression, not multiple context managers, and raises
        "'tuple' object does not support the context manager protocol" —
        not a hypothetical, a real error hit here)."""
        names = [
            "fetch_purchases_live", "fetch_stock_live", "fetch_outstanding_live",
            "fetch_payables_live",
            "fetch_receipts_live", "fetch_payments_live", "fetch_journal_live",
            "fetch_contra_live", "fetch_sales_returns_live", "fetch_purchase_returns_live",
        ]
        with ExitStack() as stack:
            stack.enter_context(patch("utils.tally_connector.is_tally_running", return_value=True))
            # same hermeticity fix as above
            stack.enter_context(patch("agent_core.tally_history.balance_sheet_totals.fetch_and_store",
                                      return_value={"status": "OK", "groups_stored": 0}))
            if sales is None:
                stack.enter_context(patch("utils.tally_connector.fetch_sales_live", return_value=self._empty))
            elif isinstance(sales, BaseException) or (isinstance(sales, type) and issubclass(sales, BaseException)):
                stack.enter_context(patch("utils.tally_connector.fetch_sales_live", side_effect=sales))
            elif callable(sales):
                stack.enter_context(patch("utils.tally_connector.fetch_sales_live", side_effect=sales))
            else:
                stack.enter_context(patch("utils.tally_connector.fetch_sales_live", return_value=sales))
            for name in names:
                stack.enter_context(patch(f"utils.tally_connector.{name}", return_value=self._empty))

            from agent_core.tally_history.ingestion import run_ingestion
            return run_ingestion(**kwargs)

    def test_first_ever_run_with_no_explicit_from_date_uses_the_historical_floor(self):
        """No cursor exists yet -> every entity must still get the real
        historical floor (never an accidentally-narrow window that would
        silently skip genuine pre-existing history on day one). Fix
        (Tally sales-register slowness) — that floor-to-today range is
        chunked by calendar month, so the FIRST chunk's from_date is the
        real historical floor, followed by many more month windows."""
        from agent_core.tally_history.sync_cursor import EARLIEST_HISTORICAL_DATE
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        captured_from_dates: list[str] = []

        def capturing_fetch_sales(from_date, to_date):
            captured_from_dates.append(from_date)
            return self._empty

        self._run_ingestion(sales=capturing_fetch_sales, to_date="20260401")

        expected_windows = _month_windows(EARLIEST_HISTORICAL_DATE, "20260401")
        self.assertEqual(captured_from_dates, [w[0] for w in expected_windows])
        self.assertEqual(captured_from_dates[0], EARLIEST_HISTORICAL_DATE)

    def test_second_run_uses_a_small_window_from_the_recorded_cursor_not_the_full_history(self):
        """This is the actual fix: after one successful sync, the NEXT
        run's from_date must be derived from the cursor (recent, bounded),
        never the original hardcoded multi-year floor — the real cause of
        the reliability bug this phase fixes (an unbounded full-history
        re-fetch on every single scheduled run).

        Fix (Tally sales-register slowness, 2026-11-12) — _run_dated_entity
        now chunks [from_date, to_date] into calendar-month windows (see
        agent_core.tally_history.voucher_detail_ingestion._month_windows()),
        so fetch_sales_live can be called more than once per run; this
        window (20260322..20260410) itself crosses a month boundary, so
        it must see exactly the 2 windows _month_windows() itself would
        produce for that exact range — asserted directly against that
        real function, never a re-derived/duplicated expectation."""
        from agent_core.tally_history.sync_cursor import EARLIEST_HISTORICAL_DATE, LOOKBACK_DAYS
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows
        from datetime import datetime, timedelta

        self._run_ingestion(to_date="20260401")  # first run: records a cursor

        captured_from_dates: list[str] = []

        def capturing_fetch_sales(from_date, to_date):
            captured_from_dates.append(from_date)
            return self._empty

        self._run_ingestion(sales=capturing_fetch_sales, to_date="20260410")

        expected_start = (datetime(2026, 4, 1) - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
        expected_windows = _month_windows(expected_start, "20260410")
        self.assertEqual(captured_from_dates, [w[0] for w in expected_windows])
        self.assertNotIn(EARLIEST_HISTORICAL_DATE, captured_from_dates)

    def test_force_full_bypasses_the_cursor_and_uses_the_historical_floor_again(self):
        """Fix (Tally sales-register slowness) — force_full's real
        historical-floor-to-today window is exactly the multi-year case
        this fix targets (the live 83s-for-one-request measurement, see
        SYSTEM_TEST_REPORT.md F3/Fix 5); the FIRST chunked from_date must
        still be the real historical floor, now followed by many more
        calendar-month windows rather than one giant one."""
        from agent_core.tally_history.sync_cursor import EARLIEST_HISTORICAL_DATE
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        self._run_ingestion(to_date="20260401")  # first run: records a cursor

        captured_from_dates: list[str] = []

        def capturing_fetch_sales(from_date, to_date):
            captured_from_dates.append(from_date)
            return self._empty

        self._run_ingestion(sales=capturing_fetch_sales, to_date="20260410", force_full=True)

        expected_windows = _month_windows(EARLIEST_HISTORICAL_DATE, "20260410")
        self.assertEqual(captured_from_dates, [w[0] for w in expected_windows])
        self.assertGreater(len(captured_from_dates), 1)  # the actual multi-chunk case this fix targets
        self.assertEqual(captured_from_dates[0], EARLIEST_HISTORICAL_DATE)

    def test_explicit_from_date_still_overrides_every_entity_exactly_as_before(self):
        """Backward compatibility: a caller that passes a real from_date
        explicitly (e.g. an existing test, or a deliberate admin request
        for a specific window) must see that EXACT date used as the FIRST
        chunk's from_date, with no cursor lookup at all — unchanged from
        the pre-Part-2 contract. Still chunked by month like every other
        date-ranged entity (Tally sales-register slowness fix) since this
        range (over a year) spans many months."""
        from agent_core.tally_history.voucher_detail_ingestion import _month_windows

        captured_from_dates: list[str] = []

        def capturing_fetch_sales(from_date, to_date):
            captured_from_dates.append(from_date)
            return self._empty

        self._run_ingestion(sales=capturing_fetch_sales, from_date="20250101", to_date="20260401")

        expected_windows = _month_windows("20250101", "20260401")
        self.assertEqual(captured_from_dates, [w[0] for w in expected_windows])
        self.assertEqual(captured_from_dates[0], "20250101")

    def test_a_real_failure_is_recorded_in_the_sync_cursor_not_silently_lost(self):
        """This is the other half of the fix: the pre-existing code's
        per-entity try/except caught a failure into an in-memory `errors`
        list that nothing ever persisted — this test proves the failure
        is now always visible afterward, via the cursor store, which is
        what the Data Accuracy page (Part 2) and any future "sync has been
        failing" alert will read."""
        result = self._run_ingestion(sales=RuntimeError("simulated Tally timeout"), to_date="20260401")

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        sales_cursor = self._cursor_store.get("sales")
        self.assertEqual(sales_cursor.last_status, "error")
        self.assertIn("simulated Tally timeout", sales_cursor.last_error)
        self.assertEqual(sales_cursor.consecutive_failures, 1)
        self.assertIsNone(sales_cursor.synced_through)  # a failed attempt must never advance the cursor

    def test_consecutive_failures_resets_on_the_next_success(self):
        self._run_ingestion(sales=RuntimeError("down"), to_date="20260401")
        self.assertEqual(self._cursor_store.get("sales").consecutive_failures, 1)

        self._run_ingestion(to_date="20260402")

        cursor = self._cursor_store.get("sales")
        self.assertEqual(cursor.consecutive_failures, 0)
        self.assertEqual(cursor.last_status, "success")
        self.assertEqual(cursor.synced_through, "20260402")


if __name__ == "__main__":
    unittest.main()
