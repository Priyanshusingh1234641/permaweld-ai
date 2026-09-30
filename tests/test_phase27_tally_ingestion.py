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
            patch("utils.tally_connector.fetch_sales_live", return_value=sales_fixture),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=empty),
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
            patch("utils.tally_connector.fetch_sales_live", return_value=sales_fixture),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=empty),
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
            patch("utils.tally_connector.fetch_sales_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", side_effect=RuntimeError("Tally timeout")),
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


if __name__ == "__main__":
    unittest.main()
