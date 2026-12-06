"""MASTER TASK v3, Part 2 — the Data Accuracy Agent.

Every test uses an isolated analytics-store DuckDB file and an isolated
TallyHistoricalStore (tmp_path, never the real data/ files), and patches
every app-side source (sales_loader, stock_loader, smart_accounts,
dispatch/stock-transactions paths) to fixtures. No test touches real
data/sales_invoices.json, data/stock_transactions.json, data/desk1_sales/,
data/desk3_accounts/, or data/analytics_store/.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.analytics_store import build as analytics_build
from agent_core.data_accuracy import service as data_accuracy
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore


def _append(store: TallyHistoricalStore, entity_type: str, records: list[dict]) -> None:
    keys = [compute_stable_key(entity_type, r) for r in records]
    store.append_records(entity_type, records, keys)


class DataAccuracyTestBase(unittest.TestCase):
    """Builds a small, isolated analytics store from an isolated
    TallyHistoricalStore, then points every app-side loader this agent
    calls at a fixture instead of the real app data."""

    TEST_COMPANY = "Permaweld Test Company 2026-27"

    def setUp(self):
        import tempfile
        self._store_tmp = tempfile.TemporaryDirectory()
        self._db_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._store_tmp.cleanup)
        self.addCleanup(self._db_tmp.cleanup)
        self._tally_store = TallyHistoricalStore(store_dir=self._store_tmp.name)
        self._db_path = Path(self._db_tmp.name) / "analytics.duckdb"

        p1 = patch("agent_core.analytics_store.loaders.get_tally_historical_store", return_value=self._tally_store)
        p1.start(); self.addCleanup(p1.stop)
        for attr in ("QUOTE_LOG_PATH", "DISPATCH_LOG_PATH"):
            p = patch(f"agent_core.analytics_store.loaders.{attr}", r"C:\does\not\exist.json")
            p.start(); self.addCleanup(p.stop)
        p2 = patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame())
        p2.start(); self.addCleanup(p2.stop)

        # agent_core.data_accuracy.service calls get_connection()/
        # rebuild_analytics_store() with no db_path, relying on the
        # DEFAULT_DB_PATH module constant — patching that constant here
        # redirects every such call to this test's isolated DB file.
        p3 = patch("agent_core.analytics_store.build.DEFAULT_DB_PATH", self._db_path)
        p3.start(); self.addCleanup(p3.stop)

        # Which Tally company these fixtures belong to. Added 2026-12-06:
        # the snapshot tables (outstanding, payable, ledger_outstanding)
        # are now read as "the current company's latest sync", so a
        # fixture with no matching company is correctly ignored.
        p4 = patch(
            "utils.tally_company.get_target_companies",
            return_value=[{"name": self.TEST_COMPANY, "from": "2026-04-01", "to": None}],
        )
        p4.start(); self.addCleanup(p4.stop)

        # rebuild_analytics_store() logs every run to the real activity
        # log by default — see test_phase_v3_analytics_store.py's own
        # comment on this exact isolation requirement.
        p6 = patch("agent_core.analytics_store.build._log_rebuild_run")
        p6.start(); self.addCleanup(p6.stop)

        p4 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self._tally_store)
        p4.start(); self.addCleanup(p4.stop)

        # check_stock_manager_report_vs_tally() reads the REAL, global
        # stock-manager-report store singleton if left unpatched — never
        # a real on-disk report here. Defaults to "none received yet";
        # TestCheckStockManagerReportVsTally's own tests re-patch this
        # per-test with their own specific fixture report.
        self._stock_report_store_mock = MagicMock()
        self._stock_report_store_mock.get_latest_report.return_value = None
        p5 = patch("agent_core.stock_manager_reports.store.get_stock_report_store", return_value=self._stock_report_store_mock)
        p5.start(); self.addCleanup(p5.stop)

    def _rebuild(self):
        return analytics_build.rebuild_analytics_store(db_path=self._db_path)

    def _append(self, entity_type: str, records: list[dict]) -> None:
        _append(self._tally_store, entity_type, records)


class TestCheckSales(DataAccuracyTestBase):
    def test_matched_month_within_threshold(self):
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 10000.0}])
        self._rebuild()
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [9999.5]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        self.assertEqual(result["months"][0]["status"], data_accuracy.MATCHED)

    def test_discrepancy_month_beyond_threshold(self):
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 10000.0}])
        self._rebuild()
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [5000.0]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        self.assertEqual(result["months"][0]["status"], data_accuracy.DISCREPANCY_DETECTED)

    def test_gst_lines_are_excluded_from_tally_comparable_total(self):
        """The core fix: Tally's party-ledger amount is GST-inclusive;
        the comparable figure must subtract GST lines so it matches the
        app's GST-exclusive gross_total, confirmed live against real
        matched vouchers (see _gst_exclusive_amount_by_voucher's own
        docstring)."""
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 11800.0}])
        self._append("sales_detail", [{
            "date": "2026-04-01", "voucher_no": "S-1", "vch_type": "Sales", "party": "Acme",
            "ledger_entries": [
                {"ledger_name": "Acme", "amount": -11800.0, "is_party_ledger": "Yes"},
                {"ledger_name": "CGST PAYABLE", "amount": 900.0, "is_party_ledger": "No"},
                {"ledger_name": "SGST PAYABLE", "amount": 900.0, "is_party_ledger": "No"},
            ],
        }])
        self._rebuild()
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [10000.0]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        row = result["months"][0]
        self.assertEqual(row["tally_total"], 10000.0)  # 11800 - 900 - 900
        self.assertEqual(row["status"], data_accuracy.MATCHED)
        self.assertEqual(result["gst_fallback_voucher_count"], 0)

    def test_voucher_with_no_sales_detail_falls_back_to_gst_inclusive_amount(self):
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-NO-DETAIL", "party": "Acme", "vch_type": "Sales", "amount": 11800.0}])
        self._rebuild()
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [11800.0]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        self.assertEqual(result["gst_fallback_voucher_count"], 1)
        self.assertEqual(result["months"][0]["tally_total"], 11800.0)

    def test_month_present_in_only_one_source_is_data_not_available_not_zero(self):
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._rebuild()
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-05-01")], "gross_total": [500.0]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        statuses = {row["month"]: row["status"] for row in result["months"]}
        self.assertEqual(statuses["2026-04"], data_accuracy.DATA_NOT_AVAILABLE)
        self.assertEqual(statuses["2026-05"], data_accuracy.DATA_NOT_AVAILABLE)

    def test_analytics_store_not_built_yet_is_data_not_available(self):
        app_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [500.0]})
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_df):
            result = data_accuracy.check_sales()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)

    def test_app_source_unavailable_is_data_not_available_not_an_exception(self):
        with patch("utils.sales_loader._load_all_years_from_excel", side_effect=RuntimeError("boom")):
            result = data_accuracy.check_sales()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)


class TestCheckOutstanding(DataAccuracyTestBase):
    """UPDATED 2026-12-06. There is no longer an "app_excel" figure to
    compare against: outstanding_data.xlsx was archived on 2026-11-05 and
    smart_accounts._load_outstanding_from_excel() has now been deleted
    outright (owner: "Remove the old Excel code paths"). What this check
    compares is the figures TALLY ITSELF reports, which genuinely do
    disagree and are worth surfacing — bill-wise, ledger-level, and the
    Balance Sheet group total."""

    def test_the_tally_figures_are_all_shown_none_treated_as_authoritative(self):
        self._append("ledger_outstanding", [
            {"name": "Acme", "parent": "Sundry Debtors", "opening_balance": "0.00",
             "closing_balance": "50,000.00", "gstin": None, "state": "KA",
             "source_company": self.TEST_COMPANY},
        ])
        self._append("outstanding", [
            {"party": "Acme", "ref_no": "INV-1", "pending": 20000.0, "due_date": "2026-05-01",
             "overdue_days": 5, "source_company": self.TEST_COMPANY},
        ])
        self._rebuild()
        with patch("agent_core.tally_history.bills_current.balance_sheet_total", return_value=75000.0):
            result = data_accuracy.check_outstanding()
        self.assertEqual(result["status"], data_accuracy.MULTIPLE_SOURCES_DISAGREE)
        self.assertEqual(result["figures"]["ledger_outstanding"]["total"], 50000.0)
        self.assertEqual(result["figures"]["bill_wise_outstanding"]["total"], 20000.0)
        self.assertEqual(result["figures"]["balance_sheet_group"]["total"], 75000.0)

    def test_an_unreadable_balance_sheet_reports_an_error_not_zero(self):
        """A cross-check that cannot be read must say so. It must never
        become a 0 sitting next to two real figures, which would read as
        a catastrophic discrepancy."""
        with patch("agent_core.tally_history.bills_current.balance_sheet_total", return_value=None):
            result = data_accuracy.check_outstanding()
        self.assertIsNone(result["figures"]["balance_sheet_group"]["total"])
        self.assertIsNotNone(result["figures"]["balance_sheet_group"]["error"])

    def test_the_excel_comparison_figure_is_gone(self):
        result = data_accuracy.check_outstanding()
        self.assertNotIn("app_excel", result["figures"])


class TestCheckStock(DataAccuracyTestBase):
    """Real fix 2026-11-12 (SYSTEM_TEST_REPORT.md F4): check_stock() used
    to read utils.stock_loader._load_stock_data_from_excel() directly —
    the archived stock_data.xlsx, which crashed with "Worksheet named
    'Stock' not found" on every call. It now reads the stock manager's
    daily report (the same source TestCheckStockManagerReportVsTally
    below already uses), via self._stock_report_store_mock — the
    archived Excel file is never touched."""

    def _report(self, items, report_date="2026-11-09"):
        return {"report_date": report_date, "items": items}

    def test_matched_within_epsilon(self):
        self._append("stock_item_current", [
            {"name": "OMEGA 22 5KG", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "20.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = self._report(
            [{"code": "Omega 22", "pack": "5 KGS", "current_qty": 20.0, "is_service_item": False}]
        )
        result = data_accuracy.check_stock()
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["discrepancy_count"], 0)
        self.assertEqual(result["report_date"], "2026-11-09")

    def test_unit_synonym_kgs_vs_kg_is_treated_as_the_same_product(self):
        """Confirmed live this phase: without unit-synonym folding, "5
        KGS" (app) vs "5KG" (Tally) never match at all despite being the
        same real product."""
        self._append("stock_item_current", [
            {"name": "OMEGA 85 5KG", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "10.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = self._report(
            [{"code": "Omega 85", "pack": "5 KGS", "current_qty": 50.0, "is_service_item": False}]
        )
        result = data_accuracy.check_stock()
        self.assertEqual(result["products_checked"], 1)
        self.assertEqual(result["discrepancy_count"], 1)  # 50 vs 10 — a real, matched discrepancy

    def test_unmatched_product_is_reported_not_force_matched(self):
        self._append("stock_item_current", [
            {"name": "SOME OTHER ITEM", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "1.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = self._report(
            [{"code": "Totally Different Product", "pack": "", "current_qty": 5.0, "is_service_item": False}]
        )
        result = data_accuracy.check_stock()
        self.assertEqual(result["products_checked"], 0)
        self.assertEqual(result["unmatched_count"], 1)

    def test_service_items_excluded(self):
        """Mirrors TestCheckStockManagerReportVsTally's own
        test_service_items_excluded — check_stock() reads the same
        report now, so it must honor the same is_service_item exclusion.
        A real physical product is included alongside the service item
        so the report isn't ENTIRELY service items (which would
        correctly short-circuit to DATA_NOT_AVAILABLE — "no usable
        rows" — a different, already-covered case)."""
        self._append("stock_item_current", [
            {"name": "Air Leak Survey", "parent": "Services", "base_units": "Nos", "closing_balance": "5.00 Nos", "closing_value": "0.00", "closing_rate": None},
            {"name": "OMEGA 22 5KG", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "20.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = self._report([
            {"code": "Air Leak Survey", "pack": "", "current_qty": 99.0, "is_service_item": True},
            {"code": "Omega 22", "pack": "5 KGS", "current_qty": 20.0, "is_service_item": False},
        ])
        result = data_accuracy.check_stock()
        self.assertEqual(result["products_checked"], 1)
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["unmatched_count"], 0)

    def test_no_stock_table_is_data_not_available(self):
        self._rebuild()  # no stock_item_current rows appended — table never created
        self._stock_report_store_mock.get_latest_report.return_value = self._report(
            [{"code": "X", "pack": "", "current_qty": 1.0, "is_service_item": False}]
        )
        result = data_accuracy.check_stock()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)

    def test_no_report_received_yet_is_data_not_available_never_a_crash(self):
        """The real regression this fix closes: the archived Excel file
        (stock_data.xlsx) no longer exists at all, so the OLD code path
        crashed with "Worksheet named 'Stock' not found" on every call.
        The new path has no Excel file to crash on — "no report yet" is
        just an honest, ordinary DATA_NOT_AVAILABLE."""
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = None  # base class default, explicit here for clarity
        result = data_accuracy.check_stock()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)
        self.assertIn("no stock manager report", result["reason"])


class TestCheckStockManagerReportVsTally(DataAccuracyTestBase):
    """MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — unlike
    TestCheckStock above (which re-matches product names with honestly
    low coverage), this check reuses the resolved tally_item_name a
    stock report item was already matched to during ingestion, so
    every test here patches get_stock_report_store() directly rather
    than feeding in raw Excel rows."""

    def _report(self, items, report_date="2026-11-09"):
        return {"report_date": report_date, "items": items}

    def test_matched_within_epsilon(self):
        self._append("stock_item_current", [
            {"name": "OMEGA 77 5KG STD", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "20.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        report = self._report([{"tally_item_name": "OMEGA 77 5KG STD", "current_qty": 20.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["discrepancy_count"], 0)
        self.assertEqual(result["report_date"], "2026-11-09")

    def test_discrepancy_beyond_epsilon(self):
        self._append("stock_item_current", [
            {"name": "OMEGA 85 5KG", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "350.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        report = self._report([{"tally_item_name": "OMEGA 85 5KG", "current_qty": 240.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["discrepancy_count"], 1)
        row = result["discrepancies"][0]
        self.assertEqual(row["report_quantity"], 240.0)
        self.assertEqual(row["tally_quantity"], 350.0)
        self.assertEqual(row["difference"], -110.0)

    def test_item_the_report_could_not_resolve_is_unmatched_not_dropped(self):
        self._append("stock_item_current", [
            {"name": "SOME OTHER REAL ITEM", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "1.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        report = self._report([{"tally_item_name": None, "excel_label": "TLV MYSTERY ITEM", "current_qty": 5.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["products_checked"], 0)
        self.assertEqual(result["unmatched_count"], 1)
        self.assertIn("TLV MYSTERY ITEM", result["unmatched_items"])

    def test_resolved_name_with_no_matching_tally_record_is_unmatched_not_dropped(self):
        self._append("stock_item_current", [
            {"name": "SOME OTHER REAL ITEM", "parent": "OMEGA", "base_units": "KGS", "closing_balance": "1.00 KGS", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        report = self._report([{"tally_item_name": "A DIFFERENT TALLY NAME NOT IN THE TABLE", "current_qty": 5.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["products_checked"], 0)
        self.assertEqual(result["unmatched_count"], 1)
        self.assertIn("A DIFFERENT TALLY NAME NOT IN THE TABLE", result["unmatched_items"])

    def test_service_items_excluded(self):
        self._append("stock_item_current", [
            {"name": "Air Leak Survey", "parent": "Services", "base_units": "Nos", "closing_balance": "5.00 Nos", "closing_value": "0.00", "closing_rate": None},
        ])
        self._rebuild()
        report = self._report([{"tally_item_name": "Air Leak Survey", "current_qty": 999.0, "is_service_item": True}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["products_checked"], 0)
        self.assertEqual(result["unmatched_count"], 0)  # excluded entirely, not even counted as unmatched

    def test_no_report_ever_received_is_data_not_available(self):
        self._rebuild()
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = None
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)
        self.assertIn("no stock manager report", result["reason"])

    def test_analytics_store_not_built_yet_is_data_not_available(self):
        # Deliberately skips self._rebuild() — no db file exists yet at
        # the isolated DEFAULT_DB_PATH, so get_connection() itself raises
        # FileNotFoundError; this check must turn that into an honest
        # DATA_NOT_AVAILABLE, never let it escape as a raw exception.
        report = self._report([{"tally_item_name": "X", "current_qty": 1.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)
        self.assertIn("not built", result["reason"])

    def test_no_stock_item_current_table_is_data_not_available(self):
        self._rebuild()  # builds the db file, but with zero stock_item_current rows -> table never created
        report = self._report([{"tally_item_name": "X", "current_qty": 1.0, "is_service_item": False}])
        with patch("agent_core.stock_manager_reports.store.get_stock_report_store") as mock_store:
            mock_store.return_value.get_latest_report.return_value = report
            result = data_accuracy.check_stock_manager_report_vs_tally()
        self.assertEqual(result["status"], data_accuracy.DATA_NOT_AVAILABLE)
        self.assertIn("stock_item_current", result["reason"])


class TestCheckDispatchInvoiceRisk(unittest.TestCase):
    def test_zero_real_invoices_reports_zero_impact(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            invoices_path = Path(tmp) / "sales_invoices.json"
            tx_path = Path(tmp) / "stock_transactions.json"
            invoices_path.write_text("[]", encoding="utf-8")
            tx_path.write_text("[]", encoding="utf-8")
            with patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", str(invoices_path)), \
                 patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", str(tx_path)):
                result = data_accuracy.check_dispatch_invoice_risk()
        self.assertEqual(result["invoice_count"], 0)
        self.assertEqual(result["auto_deducted_stock_entries"], 0)
        self.assertEqual(result["duplicate_invoice_nos_found"], [])

    def test_duplicate_invoice_no_is_detected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            invoices_path = Path(tmp) / "sales_invoices.json"
            tx_path = Path(tmp) / "stock_transactions.json"
            invoices_path.write_text(json.dumps([
                {"invoice_no": "INV-1"}, {"invoice_no": "INV-1"}, {"invoice_no": "INV-2"},
            ]), encoding="utf-8")
            tx_path.write_text("[]", encoding="utf-8")
            with patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", str(invoices_path)), \
                 patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", str(tx_path)):
                result = data_accuracy.check_dispatch_invoice_risk()
        self.assertEqual(result["invoice_count"], 3)
        self.assertEqual(result["duplicate_invoice_nos_found"], ["INV-1"])

    def test_missing_files_do_not_raise(self):
        with patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.check_dispatch_invoice_risk()
        self.assertEqual(result["invoice_count"], 0)


class TestRunDataAccuracyCheck(DataAccuracyTestBase):
    def test_combines_all_checks_into_one_agent_result(self):
        self._append("sales", [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 100000.0}])
        self._rebuild()
        app_sales_df = pd.DataFrame({"date": [pd.Timestamp("2026-04-01")], "gross_total": [5000.0]})  # forces a real discrepancy, well beyond the Rs 1000 floor
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=app_sales_df), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()
        self.assertTrue(any(f["type"] == "sales_month_mismatch" for f in result.findings))
        self.assertTrue(any(f["type"] == "dispatch_invoice_double_deduction_risk" for f in result.findings))
        self.assertGreaterEqual(len(result.data["sales"]["months"]), 1)

    def test_negative_physical_stock_becomes_a_finding_service_items_excluded(self):
        """MASTER TASK v3 — owner decision: flag negative physical stock
        as a finding (never hidden); a negative SERVICE item balance
        (e.g. a survey) must never be counted as physical negative
        stock."""
        self._append("stock_item_current", [
            {"name": "OMEGA 58 5KG", "closing_balance": "(-)15.00 KGS", "closing_value": "0.00"},
            {"name": "Air Leak Survey", "closing_balance": "(-)32 Survey", "closing_value": "0.00"},
        ])
        self._append("stock_item_master", [
            {"name": "OMEGA 58 5KG", "parent": "OMEGA"},
            {"name": "Air Leak Survey", "parent": "Services"},
        ])
        self._rebuild()
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=pd.DataFrame()), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()

        negative_findings = [f for f in result.findings if f["type"] == "tally_negative_physical_stock"]
        self.assertEqual(len(negative_findings), 1)
        self.assertIn("OMEGA 58 5KG", negative_findings[0]["message"])
        self.assertNotIn("Air Leak Survey", negative_findings[0]["message"])
        self.assertEqual(result.data["tally_stock_summary"]["negative_stock_count"], 1)
        self.assertEqual(result.data["tally_stock_summary"]["service_item_count"], 1)

    def test_stock_manager_report_mismatch_surfaces_as_a_finding(self):
        self._append("stock_item_current", [
            {"name": "OMEGA 85 5KG", "parent": "OMEGA", "closing_balance": "350.00 KGS", "closing_value": "0.00"},
        ])
        self._rebuild()
        self._stock_report_store_mock.get_latest_report.return_value = {
            "report_date": "2026-11-09",
            "items": [{"tally_item_name": "OMEGA 85 5KG", "current_qty": 240.0, "is_service_item": False}],
        }
        with patch("utils.sales_loader._load_all_years_from_excel", return_value=pd.DataFrame()), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()
        mismatch_findings = [f for f in result.findings if f["type"] == "stock_manager_report_mismatch"]
        self.assertEqual(len(mismatch_findings), 1)
        self.assertIn("OMEGA 85 5KG", mismatch_findings[0]["message"])
        self.assertEqual(result.data["stock_manager_report_vs_tally"]["discrepancy_count"], 1)

    def test_a_failed_check_is_recorded_as_an_error_not_silently_dropped(self):
        self._stock_report_store_mock.get_latest_report.side_effect = RuntimeError("boom2")
        with patch("utils.sales_loader._load_all_years_from_excel", side_effect=RuntimeError("boom")), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()
        self.assertTrue(any("sales" in e for e in result.errors))
        self.assertTrue(any("stock" in e for e in result.errors))


class TestReportCache(unittest.TestCase):
    """Fix 2 (F2, 2026-11-12) — GET /api/data-accuracy/report must serve a
    cached result instantly instead of recomputing the full (11-25s+)
    live Tally-comparison fan-out on every page load. Every test points
    the cache file at an isolated tmp_path — never
    data/data_accuracy/last_report.json."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        cache_path = Path(self._tmp.name) / "last_report.json"
        p = patch("agent_core.data_accuracy.service._REPORT_CACHE_PATH", cache_path)
        p.start()
        self.addCleanup(p.stop)

    @staticmethod
    def _fake_result(summary="first check"):
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel

        return AgentResult(
            status=AgentStatus.SUCCESS, summary=summary, risk_level=RiskLevel.LOW,
            data={"checked_at": "2026-11-12T00:00:00+00:00", "sales": {}}, findings=[], errors=[],
        )

    def test_first_call_with_no_cache_computes_once_and_caches(self):
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result()) as mock_check:
            result = data_accuracy.get_report()
        mock_check.assert_called_once()
        self.assertEqual(result["summary"], "first check")
        self.assertEqual(result["status"], "success")

    def test_second_call_serves_the_cache_never_recomputes(self):
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result()) as mock_check:
            data_accuracy.get_report()
            data_accuracy.get_report()
            data_accuracy.get_report()
        mock_check.assert_called_once()

    def test_refresh_always_recomputes_even_with_a_warm_cache(self):
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result("first")) as mock_check:
            data_accuracy.get_report()
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result("second")) as mock_check2:
            refreshed = data_accuracy.refresh_report_cache()
            cached_after = data_accuracy.get_report()
        mock_check2.assert_called_once()
        self.assertEqual(refreshed["summary"], "second")
        self.assertEqual(cached_after["summary"], "second")

    def test_checked_at_reflects_when_it_was_actually_computed_not_now(self):
        """The UI's own "checked {time}" caption must stay honest once
        this is cached — checked_at must be the real computation time
        baked into the cached result, never refreshed to "now" on read."""
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result()):
            data_accuracy.get_report()
        result = data_accuracy.get_report()
        self.assertEqual(result["checked_at"], "2026-11-12T00:00:00+00:00")

    def test_a_computation_failure_never_corrupts_an_existing_warm_cache(self):
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", return_value=self._fake_result("good")):
            data_accuracy.get_report()
        with patch("agent_core.data_accuracy.service.run_data_accuracy_check", side_effect=RuntimeError("tally down")):
            with self.assertRaises(RuntimeError):
                data_accuracy.refresh_report_cache()
        still_cached = data_accuracy.get_report()
        self.assertEqual(still_cached["summary"], "good")


if __name__ == "__main__":
    unittest.main()
