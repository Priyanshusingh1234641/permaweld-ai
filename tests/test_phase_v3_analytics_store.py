"""MASTER TASK v3, Part 2 — the DuckDB analytics store.

Every test here uses an isolated TallyHistoricalStore (tmp_path, never
data/tally_history/) and an isolated DuckDB file (tmp_path, never
data/analytics_store/). App-native loaders (tenders/quotations/dispatch)
are pointed at fixture files, never the real data/ files. No test calls
any real external API (no Tally, no customer-identity writes — the
canonical-id lookup used here is read-only against a fixture identity
store and never creates a new identity).
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.analytics_store import build, loaders
from agent_core.analytics_store.parsing import parse_compound_quantity, parse_money
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore


class TestParseMoney(unittest.TestCase):
    def test_comma_separated_amount(self):
        self.assertEqual(parse_money("88,482.00"), 88482.00)

    def test_none_is_none_not_zero(self):
        self.assertIsNone(parse_money(None))

    def test_blank_string_is_none_not_zero(self):
        self.assertIsNone(parse_money(""))

    def test_unparseable_text_is_none(self):
        self.assertIsNone(parse_money("N/A"))


class TestParseCompoundQuantity(unittest.TestCase):
    def test_negative_marker_prefix(self):
        self.assertEqual(parse_compound_quantity("(-)32 Survey"), (-32.0, "Survey"))

    def test_positive_with_decimal(self):
        self.assertEqual(parse_compound_quantity("4.00 KGS"), (4.0, "KGS"))

    def test_zero_with_unit(self):
        self.assertEqual(parse_compound_quantity("0 No's"), (0.0, "No's"))

    def test_none_is_none_none(self):
        self.assertEqual(parse_compound_quantity(None), (None, None))

    def test_blank_is_none_none(self):
        self.assertEqual(parse_compound_quantity(""), (None, None))

    def test_no_numeric_token_is_none_none(self):
        self.assertEqual(parse_compound_quantity("Not Applicable"), (None, None))


# Updated 2026-12-06. The snapshot entity types (outstanding, payable,
# ledger_outstanding) are now read as "the current company's latest sync"
# rather than "everything ever stored" — see agent_core/tally_history/
# bills_current.py for the Rs 3.85 Cr vs Rs 1.24 Cr bug that drove it. A
# fixture record therefore needs a real `source_company`, or the loader
# correctly ignores it as belonging to some other company's books.
TEST_COMPANY = "Permaweld Test Company 2026-27"
_SNAPSHOT_TYPES = ("outstanding", "payable", "ledger_outstanding", "stock_item_current", "stock_item_master")


def _append(store: TallyHistoricalStore, entity_type: str, records: list[dict]) -> None:
    if entity_type in _SNAPSHOT_TYPES:
        for record in records:
            record.setdefault("source_company", TEST_COMPANY)
    keys = [compute_stable_key(entity_type, r) for r in records]
    store.append_records(entity_type, records, keys)


class TestLoaders(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        patcher = patch("agent_core.analytics_store.loaders.get_tally_historical_store", return_value=self._store)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Which company these fixtures belong to — pinned so no test
        # depends on the machine's real TALLY_COMPANY setting.
        company_patcher = patch(
            "utils.tally_company.get_target_companies",
            return_value=[{"name": TEST_COMPANY, "from": "2026-04-01", "to": None}],
        )
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

    def test_load_sales_passes_through_fields(self):
        _append(self._store, "sales", [
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0, "canonical_customer_id": "cust_1"},
        ])
        rows, freshness = loaders.load_sales()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 1000.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_sales_detail_lines_flattens_one_row_per_inventory_entry(self):
        _append(self._store, "sales_detail", [
            {
                "date": "2026-04-01", "voucher_no": "S-1", "vch_type": "Sales", "party": "Acme",
                "canonical_customer_id": "cust_1",
                "inventory_entries": [
                    {"stock_item_name": "OMEGA 85 5KG", "actual_qty": 100.0, "rate_display": "100/KGS", "amount": 10000.0},
                    {"stock_item_name": "MAGNA 405 8G", "actual_qty": 2.0, "rate_display": "50/KGS", "amount": 100.0},
                ],
            },
        ])
        rows, _ = loaders.load_sales_detail_lines()
        self.assertEqual(len(rows), 2)
        names = {r["stock_item_name"] for r in rows}
        self.assertEqual(names, {"OMEGA 85 5KG", "MAGNA 405 8G"})

    def test_load_sales_detail_lines_voucher_with_no_inventory_entries_contributes_zero_rows(self):
        _append(self._store, "sales_detail", [
            {"date": "2026-04-01", "voucher_no": "S-2", "vch_type": "Sales", "party": "Acme",
             "inventory_entries": []},
        ])
        rows, _ = loaders.load_sales_detail_lines()
        self.assertEqual(rows, [])

    def test_load_ledger_master_parses_balances_to_numeric(self):
        _append(self._store, "ledger_master", [
            {"name": "Acme Ltd", "parent": "Sundry Debtors", "opening_balance": "1,000.00", "closing_balance": "2,500.50", "gstin": None, "state": "Karnataka"},
        ])
        rows, _ = loaders.load_ledger_master()
        self.assertEqual(rows[0]["opening_balance_value"], 1000.0)
        self.assertEqual(rows[0]["closing_balance_value"], 2500.50)

    def test_load_stock_item_current_parses_compound_quantity_and_value(self):
        _append(self._store, "stock_item_current", [
            {"name": "MAGNA 405 8G", "parent": "MAGNA", "base_units": "KGS", "closing_balance": "(-)8.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        rows, _ = loaders.load_stock_item_current()
        self.assertEqual(rows[0]["closing_balance_qty"], -8.0)
        self.assertEqual(rows[0]["closing_balance_unit"], "KGS")
        self.assertEqual(rows[0]["closing_value_amount"], 0.0)

    def test_load_outstanding_empty_store_returns_empty_not_an_error(self):
        rows, freshness = loaders.load_outstanding()
        self.assertEqual(rows, [])
        self.assertIsNone(freshness["updated_at"])

    def test_load_payment_passes_through_fields(self):
        """Phase B, Tally Full Accuracy (2026-12-05) — "payment" vouchers
        were already ingested but had no analytics_store loader at all.
        Mirrors test_load_sales_passes_through_fields above."""
        _append(self._store, "payment", [
            {"date": "2026-04-01", "voucher_no": "P-1", "party": "Acme", "vch_type": "Payment", "amount": 500.0, "source_company": "Co"},
        ])
        rows, freshness = loaders.load_payment()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 500.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_payable_empty_store_returns_empty_not_an_error(self):
        rows, freshness = loaders.load_payable()
        self.assertEqual(rows, [])
        self.assertIsNone(freshness["updated_at"])

    def test_load_sales_return_passes_through_fields(self):
        """Phase B, Tally Full Accuracy (2026-12-05) — Credit Note
        vouchers were already ingested but had no analytics_store loader."""
        _append(self._store, "sales_return", [
            {"date": "2026-04-01", "voucher_no": "CN-1", "party": "Acme", "vch_type": "Sales Return", "amount": 500.0, "source_company": "Co"},
        ])
        rows, freshness = loaders.load_sales_return()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 500.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_purchase_return_passes_through_fields(self):
        _append(self._store, "purchase_return", [
            {"date": "2026-04-01", "voucher_no": "DN-1", "party": "Acme", "vch_type": "Purchase Return", "amount": 250.0, "source_company": "Co"},
        ])
        rows, freshness = loaders.load_purchase_return()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 250.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_journal_passes_through_fields(self):
        _append(self._store, "journal", [
            {"date": "2026-04-01", "voucher_no": "J-1", "party": "Acme", "vch_type": "Journal", "amount": 100.0, "source_company": "Co"},
        ])
        rows, freshness = loaders.load_journal()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 100.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_gst_monthly_aggregates_by_month(self):
        from agent_core.tally_history.keys import compute_stable_key

        data1 = {"date": "2026-04-01", "total_gst": 1000.0, "source_entity_type": "sales_detail", "source_stable_key": "k1"}
        data2 = {"date": "2026-04-05", "total_gst": 400.0, "source_entity_type": "purchase_detail", "source_stable_key": "k2"}
        self._store.append_records("gst_detail", [data1], [compute_stable_key("gst_detail", data1)])
        self._store.append_records("gst_detail", [data2], [compute_stable_key("gst_detail", data2)])
        rows, freshness = loaders.load_gst_monthly()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["output_tax"], 1000.0)
        self.assertEqual(rows[0]["input_tax"], 400.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_payable_passes_through_fields_for_the_current_company(self):
        """Updated 2026-12-06. This used to pin the cross-company DEDUPE
        and deliberately tagged its fixture `source_company: "Co"`. Both
        changed: payables are now read as "the current company's latest
        sync" (see agent_core/tally_history/bills_current.py), so a bill
        belonging to some other company's books is correctly excluded
        rather than deduped against. The fixture therefore belongs to the
        current company, and a second one proves the exclusion."""
        _append(self._store, "payable", [
            {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0},
        ])
        rows, freshness = loaders.load_payable()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pending"], 100.0)
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_payable_excludes_another_companys_bills(self):
        _append(self._store, "payable", [
            {"party": "Acme Ltd", "ref_no": "R-1", "due_date": "2026-05-01", "pending": 100.0},
        ])
        _append(self._store, "payable", [
            {"party": "Old Co", "ref_no": "R-OLD", "due_date": "2025-05-01", "pending": 999999.0,
             "source_company": "Permaweld Test Company 2025-2026"},
        ])
        rows, _ = loaders.load_payable()
        self.assertEqual([r["party"] for r in rows], ["Acme Ltd"])

    def test_load_ledger_outstanding_resolves_bucket_directly_under_sundry_debtors(self):
        """Real bug fix, 2026-11-10 (Part 3 review): the new
        debtor_creditor_bucket column, zero-hop case (no `group` records
        needed at all)."""
        _append(self._store, "ledger_outstanding", [
            {"name": "Acme Ltd", "parent": "Sundry Debtors", "closing_balance": "1,000.00"},
        ])
        rows, _ = loaders.load_ledger_outstanding()
        self.assertEqual(rows[0]["debtor_creditor_bucket"], "Sundry Debtors")

    def test_load_ledger_outstanding_resolves_bucket_through_a_nested_industry_subgroup(self):
        """Mirrors the real, live-confirmed finding: 'Demo Customer 42'
        (parent 'Manufacturing') is a real Sundry Debtor, one hop up the
        real Tally group hierarchy — must resolve correctly via the
        stored `group` entity type, never by a flat parent=='Sundry
        Debtors' string match."""
        _append(self._store, "group", [
            {"name": "Manufacturing", "parent": "Sundry Debtors", "is_revenue": "No", "is_deemedpositive": "Yes"},
        ])
        _append(self._store, "ledger_outstanding", [
            {"name": "Demo Customer 42", "parent": "Manufacturing", "closing_balance": "7,09,111.00"},
        ])
        rows, _ = loaders.load_ledger_outstanding()
        self.assertEqual(rows[0]["debtor_creditor_bucket"], "Sundry Debtors")

    def test_load_ledger_outstanding_resolves_a_real_creditor_as_creditor_not_debtor(self):
        """Mirrors the real, live-confirmed finding: 'VALV TECHNOLOGIES
        PRIVATE LIMITED' (parent 'Sundry Creditors') was appearing in a
        'top debtors' ranking before this fix — must resolve to the
        Creditors bucket, never silently treated as a debtor."""
        _append(self._store, "ledger_outstanding", [
            {"name": "Demo Customer 10", "parent": "Sundry Creditors", "closing_balance": "8,52,374.50"},
        ])
        rows, _ = loaders.load_ledger_outstanding()
        self.assertEqual(rows[0]["debtor_creditor_bucket"], "Sundry Creditors")

    def test_load_ledger_outstanding_unrelated_group_resolves_to_none_never_guessed(self):
        _append(self._store, "ledger_outstanding", [
            {"name": "Demo Customer 52", "parent": "Bank Accounts", "closing_balance": "50,000.00"},
        ])
        rows, _ = loaders.load_ledger_outstanding()
        self.assertIsNone(rows[0]["debtor_creditor_bucket"])

    def test_load_ledger_outstanding_works_with_zero_group_records(self):
        """No `group` entity type synced at all yet — must not crash;
        zero-hop ledgers (the common case) still resolve correctly."""
        rows, _ = loaders.load_ledger_outstanding()
        self.assertEqual(rows, [])
        _append(self._store, "ledger_outstanding", [
            {"name": "Acme Ltd", "parent": "Sundry Debtors", "closing_balance": "1,000.00"},
        ])
        rows, _ = loaders.load_ledger_outstanding()
        self.assertEqual(rows[0]["debtor_creditor_bucket"], "Sundry Debtors")


class TestAppNativeLoaders(unittest.TestCase):
    """tenders/quotations/dispatch — fixture files only, never the real
    data/ files. canonical_customer_id resolution is read-only against a
    fixture identity store (never creates a new identity)."""

    def test_load_quotations_from_fixture_file_with_unmatched_customer(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            quote_log = Path(tmp) / "quote_log.json"
            quote_log.write_text(json.dumps([
                {"quote_no": "Q-1/01/2026", "date": "2026-01-01", "client": "Totally Unknown Co", "state": "KA", "grand_total": 5000.0},
            ]), encoding="utf-8")
            with patch("agent_core.analytics_store.loaders.QUOTE_LOG_PATH", str(quote_log)):
                rows, freshness = loaders.load_quotations()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["client"], "Totally Unknown Co")
        self.assertIsNone(rows[0]["canonical_customer_id"])  # no existing identity resembles it — never fabricated
        self.assertIsNotNone(freshness["updated_at"])

    def test_load_quotations_missing_file_returns_empty(self):
        with patch("agent_core.analytics_store.loaders.QUOTE_LOG_PATH", r"C:\does\not\exist.json"):
            rows, freshness = loaders.load_quotations()
        self.assertEqual(rows, [])
        self.assertIsNone(freshness["updated_at"])

    def test_load_dispatch_from_fixture_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "dispatch_log.json"
            log.write_text(json.dumps([{"date": "2026-01-01", "product_name": "OMEGA 85 5KG", "quantity": 5, "reference": "INV-1", "type": "sale"}]), encoding="utf-8")
            with patch("agent_core.analytics_store.loaders.DISPATCH_LOG_PATH", str(log)):
                rows, freshness = loaders.load_dispatch()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["product_name"], "OMEGA 85 5KG")
        self.assertIsNotNone(freshness["updated_at"])


class TestRebuildAnalyticsStore(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._store_tmp = tempfile.TemporaryDirectory()
        self._db_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._store_tmp.cleanup)
        self.addCleanup(self._db_tmp.cleanup)
        self._store = TallyHistoricalStore(store_dir=self._store_tmp.name)
        self._db_path = Path(self._db_tmp.name) / "analytics.duckdb"

        patcher = patch("agent_core.analytics_store.loaders.get_tally_historical_store", return_value=self._store)
        patcher.start()
        self.addCleanup(patcher.stop)

        # App-native sources: point at nonexistent files so those loaders
        # return cleanly-empty results (never touches real data/).
        for attr in ("QUOTE_LOG_PATH", "DISPATCH_LOG_PATH"):
            p = patch(f"agent_core.analytics_store.loaders.{attr}", r"C:\does\not\exist.json")
            p.start()
            self.addCleanup(p.stop)
        tender_patcher = patch("utils.tender_loader.get_combined_tender_df", return_value=__import__("pandas").DataFrame())
        tender_patcher.start()
        self.addCleanup(tender_patcher.stop)

        # Confirmed the hard way earlier this phase (see agent_core/tally_
        # history/voucher_detail_ingestion.py's own comment on the same
        # class of bug): rebuild_analytics_store() logs every run via
        # _log_rebuild_run() -> persist_activity_log(), which would
        # otherwise write real entries into data/agent_reports/
        # agent_activity_log.json on every test run. Patched to a no-op.
        log_patcher = patch("agent_core.analytics_store.build._log_rebuild_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

    def test_rebuild_creates_tables_with_real_row_counts(self):
        _append(self._store, "sales", [
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        result = build.rebuild_analytics_store(db_path=self._db_path)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["tables"]["sales"]["row_count"], 1)
        self.assertEqual(result["tables"]["outstanding"]["row_count"], 0)

        con = build.get_connection(self._db_path)
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1)
            # An empty-loader table is never created at all.
            tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
            self.assertNotIn("outstanding", tables)
            self.assertIn("sync_freshness", tables)
        finally:
            con.close()

    def test_rebuild_is_idempotent_truncate_and_reload_not_additive(self):
        _append(self._store, "sales", [
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        build.rebuild_analytics_store(db_path=self._db_path)
        build.rebuild_analytics_store(db_path=self._db_path)  # second call must not double the rows
        con = build.get_connection(self._db_path)
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 1)
        finally:
            con.close()

    def test_product_group_join_resolves_via_tally_stock_group(self):
        _append(self._store, "sales_detail", [
            {"date": "2026-04-01", "voucher_no": "S-1", "vch_type": "Sales", "party": "Acme",
             "inventory_entries": [{"stock_item_name": "MAGNA 405 8G", "actual_qty": 2.0, "amount": 100.0}]},
        ])
        _append(self._store, "stock_item_current", [
            {"name": "MAGNA 405 8G", "parent": "MAGNA", "base_units": "KGS", "closing_balance": "0.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        build.rebuild_analytics_store(db_path=self._db_path)
        con = build.get_connection(self._db_path)
        try:
            row = con.execute("SELECT product_group FROM sales_detail_lines WHERE stock_item_name = 'MAGNA 405 8G'").fetchone()
            self.assertEqual(row[0], "MAGNA")
        finally:
            con.close()

    def test_product_group_is_null_not_guessed_when_no_master_match(self):
        _append(self._store, "sales_detail", [
            {"date": "2026-04-01", "voucher_no": "S-1", "vch_type": "Sales", "party": "Acme",
             "inventory_entries": [{"stock_item_name": "Something Never In Master", "actual_qty": 1.0, "amount": 1.0}]},
        ])
        # The stock table must exist (so the product_group column is added
        # at all) but contain no row matching THIS line's stock_item_name —
        # a genuinely different item that happens to share no name with it.
        _append(self._store, "stock_item_current", [
            {"name": "OMEGA 85 5KG", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "0.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        build.rebuild_analytics_store(db_path=self._db_path)
        con = build.get_connection(self._db_path)
        try:
            row = con.execute("SELECT product_group FROM sales_detail_lines").fetchone()
            self.assertIsNone(row[0])
        finally:
            con.close()

    def test_one_broken_loader_does_not_abort_the_rest(self):
        _append(self._store, "sales", [
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        with patch("agent_core.analytics_store.build.loaders.load_purchase", side_effect=RuntimeError("boom")):
            result = build.rebuild_analytics_store(db_path=self._db_path)
        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertEqual(result["tables"]["sales"]["row_count"], 1)
        self.assertIn("purchase", result["tables"])
        self.assertTrue(any("purchase" in e for e in result["errors"]))

    def test_get_connection_before_first_build_raises_not_a_blank_result(self):
        never_built = Path(self._db_tmp.name) / "never_built.duckdb"
        with self.assertRaises(FileNotFoundError):
            build.get_connection(never_built)

    def test_get_connection_default_is_read_only(self):
        build.rebuild_analytics_store(db_path=self._db_path)
        con = build.get_connection(self._db_path)
        try:
            with self.assertRaises(Exception):
                con.execute('CREATE TABLE should_fail AS SELECT 1')
        finally:
            con.close()


class TestRebuildActivityLogging(unittest.TestCase):
    """Global rule 15 — every scheduled job logs each run (duration/
    status/counts) to the activity log. A SEPARATE class from
    TestRebuildAnalyticsStore, deliberately NOT patching _log_rebuild_run
    itself — only persist_activity_log (the real file write) — so the
    real logging call is exercised, not bypassed."""

    def setUp(self):
        import tempfile
        self._store_tmp = tempfile.TemporaryDirectory()
        self._db_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._store_tmp.cleanup)
        self.addCleanup(self._db_tmp.cleanup)
        self._store = TallyHistoricalStore(store_dir=self._store_tmp.name)
        self._db_path = Path(self._db_tmp.name) / "analytics.duckdb"

        p1 = patch("agent_core.analytics_store.loaders.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)
        for attr in ("QUOTE_LOG_PATH", "DISPATCH_LOG_PATH"):
            p = patch(f"agent_core.analytics_store.loaders.{attr}", r"C:\does\not\exist.json")
            p.start(); self.addCleanup(p.stop)
        p2 = patch("utils.tender_loader.get_combined_tender_df", return_value=__import__("pandas").DataFrame())
        p2.start(); self.addCleanup(p2.stop)
        # The one thing actually mocked: the real file write. _log_rebuild_run
        # itself runs for real, exercising the real logging call.
        p3 = patch("agent_core.integrations.activity_logging.persist_activity_log")
        self._persist_mock = p3.start()
        self.addCleanup(p3.stop)

    def test_rebuild_is_logged_with_agent_name_and_scheduled_trigger(self):
        _append(self._store, "sales", [
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        build.rebuild_analytics_store(db_path=self._db_path)
        self.assertTrue(self._persist_mock.called)
        logged = self._persist_mock.call_args[0][0]
        self.assertEqual(logged.agent_name, "AnalyticsStoreRebuild")
        self.assertEqual(logged.trigger, "scheduled")

    def test_logging_failure_never_fails_the_real_rebuild_result(self):
        self._persist_mock.side_effect = RuntimeError("disk full")
        result = build.rebuild_analytics_store(db_path=self._db_path)
        self.assertEqual(result["status"], "OK")


if __name__ == "__main__":
    unittest.main()
