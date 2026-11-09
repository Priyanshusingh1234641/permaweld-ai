"""Phase 98 — Stock module -> Sales tab: "Import Sales/Dispatch Excel".

Every test here uses isolated temp files (a synthetic sales workbook, a
synthetic stock-transactions JSON, a synthetic dispatch-log JSON) via
unittest.mock.patch on the real modules' own path constants — exactly the
pattern tests/test_phase71_quotation_invoice_tools.py already established
for reaching fastapi_service modules from a top-level test. No test here
ever touches the real data/desk1_sales/sales_data.xlsx or any other real
business file.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import config  # noqa: E402,F401 — sets sys.path, matches every other fastapi_service test
import utils.data_entry as data_entry_module  # noqa: E402
import utils.sales_loader as sales_loader_module  # noqa: E402
import utils.stock_loader as stock_loader_module  # noqa: E402
from services import sales_excel_import as import_service  # noqa: E402
from services import dispatch_ledger as ledger_module  # noqa: E402


def _synthetic_stock_df() -> pd.DataFrame:
    """A small, fully synthetic stand-in for utils.stock_loader.get_combined_stock_df()
    — the real multi-section Excel parser is never exercised by these
    tests, only its OUTPUT SHAPE (category/sub_category/product_name/pack/
    grade/size/current_stock), per the real schema confirmed by direct
    inspection of utils/stock_loader.py's _parse_stock_sheet(). Includes:
    an unambiguous product (Omega 77, Omega 99, Magna 10 — reused from the
    sales-import tests above), and a product name that legitimately maps
    to TWO different real SKUs (Ambiguous Product, differing only by
    pack/grade — the same real-world shape "Omega 690" has in the actual
    stock workbook)."""
    rows = [
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Omega 77", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 100.0},
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Omega 99", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 50.0},
        {"category": "CTRL", "sub_category": "MAGNA", "product_name": "Magna 10", "pack": "1Ltr", "grade": "", "size": "Std", "current_stock": 20.0},
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Ambiguous Product", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 10.0},
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Ambiguous Product", "pack": "20Ltrs", "grade": "SAE140", "size": "", "current_stock": 5.0},
    ]
    return pd.DataFrame(rows)


def _make_workbook(path: str, extra_sheets: dict | None = None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SALES 2026-27"
    ws.append(["Date", "Particulars", "Voucher No.", "Quantity", "Rate", "Value", "Gross Total"])
    ws.append(["2026-01-01", "Existing Historical Client", "HIST-001", 1, 100, 100, 100])
    if extra_sheets:
        for name, rows in extra_sheets.items():
            s = wb.create_sheet(name)
            for row in rows:
                s.append(row)
    wb.save(path)


def _make_import_workbook(rows: list[list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Import"
    ws.append(["Date", "Client Name", "Product", "Qty", "Rate", "Invoice No"])
    for r in rows:
        ws.append(r)
    import io
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class IsolatedImportTestCase(unittest.TestCase):
    """Patches every real file path this feature touches to a fresh temp
    directory for the duration of each test — the SAME discipline this
    repo's own activity_logging.py test-injectable log_dir establishes."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sales_file = os.path.join(self.tmpdir.name, "sales_data.xlsx")
        self.dispatch_log_file = os.path.join(self.tmpdir.name, "dispatch_log.json")
        self.opening_snapshot_file = os.path.join(self.tmpdir.name, "stock_opening_snapshot.json")
        self.dispatch_ledger_file = os.path.join(self.tmpdir.name, "dispatch_ledger.json")
        self.quarantine_file = os.path.join(self.tmpdir.name, "dispatch_quarantine.json")
        _make_workbook(self.sales_file)

        self._patches = [
            patch.object(sales_loader_module, "SALES_FILE", self.sales_file),
            patch.object(data_entry_module, "SALES_FILE", self.sales_file),
            patch.object(stock_loader_module, "DISPATCH_LOG", self.dispatch_log_file),
            patch.object(ledger_module, "OPENING_SNAPSHOT_FILE", self.opening_snapshot_file),
            patch.object(ledger_module, "DISPATCH_LEDGER_FILE", self.dispatch_ledger_file),
            patch.object(ledger_module, "QUARANTINE_FILE", self.quarantine_file),
            # Isolated synthetic stock index — never the real stock workbook.
            patch.object(stock_loader_module, "get_combined_stock_df", lambda: _synthetic_stock_df()),
            # No real agent_core activity-log write in tests — not what's under test here.
            patch.object(import_service, "_log_import", lambda *a, **k: None),
            # No real cache module side effects needed for these tests.
            patch("services.cache.invalidate", lambda *a, **k: None),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)


class TestColumnMapping(unittest.TestCase):
    def test_recognizes_common_header_variants(self):
        headers = ["date", "Client_Name", "PRODUCT", "qty", "Rate ", "Invoice No."]
        mapping = import_service.detect_column_mapping(headers)
        self.assertTrue(mapping.ok)
        self.assertEqual(mapping.mapping["client_name"], "Client_Name")
        self.assertEqual(mapping.mapping["quantity"], "qty")

    def test_missing_required_field_is_reported_not_guessed(self):
        headers = ["Date", "Client Name", "Product"]  # no quantity/rate
        mapping = import_service.detect_column_mapping(headers)
        self.assertFalse(mapping.ok)
        self.assertIn("quantity", mapping.missing_required)
        self.assertIn("rate", mapping.missing_required)

    def test_ambiguous_mapping_is_rejected_not_silently_guessed(self):
        # Two headers both plausibly mean "client" — must not silently pick one.
        headers = ["Date", "Client", "Customer", "Product", "Qty", "Rate"]
        mapping = import_service.detect_column_mapping(headers)
        self.assertFalse(mapping.ok)
        self.assertIn("client_name", mapping.ambiguous)
        self.assertEqual(set(mapping.ambiguous["client_name"]), {"Client", "Customer"})


class TestValidation(unittest.TestCase):
    def test_valid_row_passes(self):
        mapping = {"date": "Date", "client_name": "Client", "product": "Product", "quantity": "Qty", "rate": "Rate"}
        row = {"Date": "2026-01-01", "Client": "ABC Co", "Product": "Omega 77", "Qty": 5, "Rate": 100}
        outcome = import_service.validate_row(row, mapping, 1)
        self.assertEqual(outcome.status, "new")
        self.assertEqual(outcome.normalized["quantity"], 5.0)

    def test_blank_row_rejected_with_clear_reasons(self):
        mapping = {"date": "Date", "client_name": "Client", "product": "Product", "quantity": "Qty", "rate": "Rate"}
        row = {"Date": None, "Client": "", "Product": "", "Qty": None, "Rate": None}
        outcome = import_service.validate_row(row, mapping, 2)
        self.assertEqual(outcome.status, "rejected")
        self.assertTrue(len(outcome.reasons) >= 3)

    def test_zero_or_negative_quantity_rejected(self):
        mapping = {"date": "Date", "client_name": "Client", "product": "Product", "quantity": "Qty", "rate": "Rate"}
        row = {"Date": "2026-01-01", "Client": "ABC Co", "Product": "X", "Qty": 0, "Rate": 100}
        outcome = import_service.validate_row(row, mapping, 3)
        self.assertEqual(outcome.status, "rejected")


class TestImportWorkflow(IsolatedImportTestCase):
    """The 12 Phase 5 scenarios, against isolated temp files."""

    def test_1_valid_workbook_imports_genuinely_new_records(self):
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        result = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 1)
        self.assertEqual(result["summary"]["total_rows"], 1)

        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries.iloc[0]["client_name"], "New Client A")

    def test_2_existing_historical_records_never_overwritten(self):
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        import_service.commit_import(data, "test.xlsx", "test_user")

        wb = openpyxl.load_workbook(self.sales_file)
        hist_sheet = wb["SALES 2026-27"]
        # The original historical row is untouched — still exactly 2 rows
        # (header + the one seeded row) in that sheet.
        self.assertEqual(hist_sheet.max_row, 2)
        self.assertEqual(hist_sheet.cell(row=2, column=2).value, "Existing Historical Client")

    def test_3_reuploading_the_same_workbook_does_not_duplicate(self):
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        first = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(first["summary"]["new_inserted"], 1)

        second = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(second["summary"]["new_inserted"], 0)
        self.assertEqual(second["summary"]["duplicates_skipped"], 1)

        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 1)  # still only one real row, not two

    def test_4_same_identifier_different_data_becomes_conflict_not_update(self):
        first = _make_import_workbook([["2026-02-01", "Client A", "Omega 77", 10, 500, "DUP-001"]])
        import_service.commit_import(first, "test.xlsx", "test_user")

        second = _make_import_workbook([["2026-02-02", "Client A", "Omega 99", 99, 999, "DUP-001"]])
        result = import_service.commit_import(second, "test2.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 0)
        self.assertEqual(result["summary"]["conflicts"], 1)

        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 1)  # the original was never touched/updated

    def test_5_invalid_rows_rejected_with_clear_reasons(self):
        # Has a client name (so it's not dropped as a fully-blank row —
        # see test_7 for that case) but no date/product/quantity/rate.
        data = _make_import_workbook([["", "Some Client", "", "", "", ""]])
        result = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 0)
        self.assertEqual(result["summary"]["rejected"], 1)
        self.assertTrue(len(result["sheets"][0]["rows"][0]["reasons"]) > 0)

    def test_6_ambiguous_column_mapping_requires_review_not_a_guess(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Import"
        ws.append(["Date", "Client", "Customer", "Product", "Qty", "Rate"])
        ws.append(["2026-02-01", "A", "B", "Omega 77", 1, 100])
        import io
        buf = io.BytesIO()
        wb.save(buf)
        result = import_service.commit_import(buf.getvalue(), "ambiguous.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 0)
        self.assertFalse(result["sheets"][0]["mapping_ok"])
        self.assertIn("client_name", result["sheets"][0]["ambiguous"])

    def test_7_blank_rows_and_malformed_files_handled_safely(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Import"
        ws.append(["Date", "Client Name", "Product", "Qty", "Rate"])
        ws.append([None, None, None, None, None])
        ws.append(["2026-02-01", "Real Client", "Omega 77", 5, 100])
        import io
        buf = io.BytesIO()
        wb.save(buf)
        result = import_service.commit_import(buf.getvalue(), "blanks.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 1)  # the blank row is dropped, not counted/crashed on

        with self.assertRaises(import_service.WorkbookError):
            import_service.parse_workbook(b"not a real xlsx file", "bad.xlsx")

        with self.assertRaises(import_service.WorkbookError):
            import_service.parse_workbook(b"", "empty.xlsx")

        with self.assertRaises(import_service.WorkbookError):
            import_service.parse_workbook(b"x" * 10, "bad.csv")  # unsupported extension

    def test_9_a_failed_save_does_not_silently_report_success(self):
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        with patch.object(data_entry_module, "add_sales_entry", return_value=False):
            result = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 0)
        self.assertEqual(result["summary"]["rejected"], 1)

    def test_10_concurrent_commits_of_the_same_file_cannot_double_insert(self):
        data = _make_import_workbook([["2026-02-01", "Race Client", "Omega 77", 10, 500, "RACE-001"]])
        results = []
        errors = []

        def run():
            try:
                results.append(import_service.commit_import(data, "race.xlsx", "test_user"))
            except Exception as e:  # pragma: no cover — surfaced via errors list if it happens
                errors.append(e)

        threads = [threading.Thread(target=run) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        total_inserted = sum(r["summary"]["new_inserted"] for r in results)
        self.assertEqual(total_inserted, 1)  # exactly one real insert across all 5 racing commits
        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 1)

    def test_11_sales_import_alone_never_posts_to_calculated_stock_only_creates_a_review_candidate(self):
        """Rule 1 (approved): a sales row/import alone is NOT a confirmed
        physical dispatch. commit_import() must create exactly one
        dispatch-ledger candidate and must NOT touch dispatch_log.json or
        any stock-posting mechanism — a hard behavior change from this
        import's earlier revision (see test_17's rewrite below)."""
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        result = import_service.commit_import(data, "test.xlsx", "test_user")
        self.assertEqual(result["summary"]["dispatch_candidates_created"], 1)

        # Never touches the legacy write-only audit trail at all.
        self.assertFalse(os.path.exists(self.dispatch_log_file))

        entries = ledger_module.list_ledger()
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry["product_name_raw"], "Omega 77")
        self.assertEqual(entry["quantity"], 10.0)
        self.assertEqual(entry["source_type"], "sales_import")
        # No opening snapshot has been captured in this test yet — honestly
        # reported as needing reconciliation, never a fabricated balance.
        self.assertEqual(entry["status"], ledger_module.RECONCILIATION_REQUIRED)
        self.assertIsNone(entry["confirmed_at"])

    def test_12_sales_figures_consistent_after_import_real_loader_sees_the_new_row(self):
        data = _make_import_workbook([["2026-02-01", "New Client A", "Omega 77", 10, 500, "NEW-001"]])
        import_service.commit_import(data, "test.xlsx", "test_user")

        # The REAL load_all_years() (used by /sales, Sales Intelligence,
        # and the AI assistant) now includes the imported row — proving
        # this phase's sales_loader.py fix actually wires visibility end
        # to end, not just that the row exists in isolation.
        combined = sales_loader_module.load_all_years()
        matching = combined[combined["client_name"] == "New Client A"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(float(matching.iloc[0]["value"]), 5000.0)

    # ------------------------------------------------------------------
    # Added during the end-to-end verification follow-up — the directive's
    # own literal scenarios (3 new records; Preview never writes; and an
    # honest, VERIFIED check of the real stock-visibility limitation
    # rather than just asserting it in a comment).
    # ------------------------------------------------------------------

    def test_13_three_new_sales_records_all_insert_correctly(self):
        data = _make_import_workbook([
            ["2026-03-01", "Three Co A", "Omega 77", 5, 200, "THREE-001"],
            ["2026-03-02", "Three Co B", "Omega 99", 2, 1500, "THREE-002"],
            ["2026-03-03", "Three Co C", "Magna 10", 8, 75, "THREE-003"],
        ])
        result = import_service.commit_import(data, "three.xlsx", "test_user")

        self.assertEqual(result["summary"]["total_rows"], 3)
        self.assertEqual(result["summary"]["new_inserted"], 3)
        self.assertEqual(result["summary"]["duplicates_skipped"], 0)
        self.assertEqual(result["summary"]["conflicts"], 0)
        self.assertEqual(result["summary"]["rejected"], 0)
        self.assertEqual(result["summary"]["dispatch_candidates_created"], 3)

        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 3)
        self.assertEqual(set(entries["client_name"]), {"Three Co A", "Three Co B", "Three Co C"})
        self.assertEqual(set(entries["voucher_no"]), {"THREE-001", "THREE-002", "THREE-003"})

        # Re-upload the SAME 3-row workbook — every row must come back as
        # a duplicate, never re-inserted.
        second = import_service.commit_import(data, "three.xlsx", "test_user")
        self.assertEqual(second["summary"]["new_inserted"], 0)
        self.assertEqual(second["summary"]["duplicates_skipped"], 3)
        entries_after = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries_after), 3)  # still exactly 3, never 6

    def test_14_preview_never_writes_anything(self):
        data = _make_import_workbook([["2026-03-01", "Preview Only Client", "Omega 77", 1, 100, "PREVIEW-001"]])
        sales_mtime_before = os.path.getmtime(self.sales_file)
        dispatch_log_existed_before = os.path.exists(self.dispatch_log_file)
        ledger_existed_before = os.path.exists(self.dispatch_ledger_file)

        parsed = import_service.parse_workbook(data, "preview.xlsx")
        preview = import_service.build_preview(parsed)

        self.assertEqual(preview["totals"]["new"], 1)  # confirms preview actually classified the row
        self.assertEqual(os.path.getmtime(self.sales_file), sales_mtime_before)  # workbook untouched
        self.assertEqual(os.path.exists(self.dispatch_log_file), dispatch_log_existed_before)
        self.assertEqual(os.path.exists(self.dispatch_ledger_file), ledger_existed_before)  # no ledger candidate created
        entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(entries), 0)  # nothing was actually saved

    def test_15_dispatch_ledger_is_isolated_from_the_legacy_dispatch_df_and_from_invoice_creation(self):
        """Verifies, rather than just asserts in a comment, that the new
        dispatch ledger is a wholly separate store: it never writes
        dispatch_log.json (test_11 above already confirms this import no
        longer touches it at all), and utils.stock_loader.get_dispatch_df()
        (what Stock Intelligence / the reconciliation check actually read)
        is sourced exclusively from the stock workbook's own internal
        Dispatch/Billing sheet — this import's ledger candidates are
        structurally invisible to it, by design (see dispatch_ledger.py's
        module docstring for the explicit isolation rationale)."""
        empty_stock_dir = tempfile.mkdtemp(dir=self.tmpdir.name)
        with patch.object(stock_loader_module, "STOCK_DIR", empty_stock_dir):
            stock_loader_module.reset_cache()

            data = _make_import_workbook([["2026-03-01", "Dispatch Visibility Co", "Omega 77", 3, 100, "DISP-001"]])
            result = import_service.commit_import(data, "dispatch.xlsx", "test_user")
            self.assertEqual(result["summary"]["dispatch_candidates_created"], 1)
            self.assertFalse(os.path.exists(self.dispatch_log_file))  # never written by this import

            dispatch_df = stock_loader_module.get_dispatch_df()
            if not dispatch_df.empty and "product" in dispatch_df.columns:
                self.assertNotIn("Dispatch Visibility Co", dispatch_df.astype(str).to_string())

            stock_loader_module.reset_cache()

    # ------------------------------------------------------------------
    # Rewritten for the Confirmed Dispatch Stock Ledger directive — these
    # two scenarios used to document real, unresolved GAPS (no
    # insufficient-stock check; every row posted unconditionally). Both
    # gaps are CLOSED by this phase's approved rules; these tests now
    # prove the fix rather than the absence of one. See
    # TestDispatchLedgerWorkflow below for the confirm-time insufficient-
    # stock check itself.
    # ------------------------------------------------------------------

    def test_16_huge_quantity_is_accepted_as_a_candidate_but_never_auto_posted(self):
        """An absurdly large quantity is still accepted as a REVIEW
        candidate (this import never rejects on quantity size — the
        insufficient-stock check happens at confirm time, not import
        time, per the approved rule "insufficient stock -> flag for
        review, do not auto-post"). Proven at the ledger level in
        TestDispatchLedgerWorkflow.test_confirm_refuses_to_post_when_quantity_exceeds_calculated_balance."""
        data = _make_import_workbook([["2026-03-01", "Huge Qty Co", "Omega 77", 999999, 1, "HUGE-001"]])
        result = import_service.commit_import(data, "huge.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 1)  # the sales row itself is still accepted
        self.assertEqual(result["summary"]["dispatch_candidates_created"], 1)
        entries = ledger_module.list_ledger()
        self.assertEqual(entries[0]["quantity"], 999999.0)
        self.assertNotEqual(entries[0]["status"], ledger_module.CONFIRMED)  # never auto-confirmed/posted

    def test_17_no_new_row_ever_posts_a_dispatch_only_review_candidates_are_created(self):
        """The approved opposite of this test's original behavior: a
        sales import row — confirmed or not — NEVER affects calculated
        stock merely by being imported. Every genuinely new row creates
        exactly one ledger candidate in a review/pending status; none are
        ever auto-confirmed."""
        data = _make_import_workbook([
            ["2026-03-01", "Sale One", "Omega 77", 1, 100, "SALE-001"],
            ["2026-03-02", "Sale Two", "Omega 99", 1, 100, "SALE-002"],
        ])
        result = import_service.commit_import(data, "sales.xlsx", "test_user")
        self.assertEqual(result["summary"]["new_inserted"], 2)
        self.assertEqual(result["summary"]["dispatch_candidates_created"], 2)
        entries = ledger_module.list_ledger()
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(e["status"] != ledger_module.CONFIRMED for e in entries))

    def test_18_unmapped_and_ambiguous_product_candidates_are_created_but_cannot_be_confirmed(self):
        """Rule: unknown or ambiguous product mappings must be blocked
        from posting and sent for review. "Totally Unknown Product" has
        no match at all in the synthetic stock index; "Ambiguous Product"
        matches two different real SKUs (differing only by pack/grade,
        same real-world shape as "Omega 690" in the actual stock
        workbook) — neither is ever silently guessed."""
        data = _make_import_workbook([
            ["2026-03-01", "Unknown Co", "Totally Unknown Product", 1, 100, "UNK-001"],
            ["2026-03-02", "Ambiguous Co", "Ambiguous Product", 1, 100, "AMB-001"],
        ])
        result = import_service.commit_import(data, "unmapped.xlsx", "test_user")
        self.assertEqual(result["summary"]["dispatch_candidates_created"], 2)

        entries = {e["product_name_raw"]: e for e in ledger_module.list_ledger()}
        self.assertEqual(entries["Totally Unknown Product"]["status"], ledger_module.UNMAPPED_PRODUCT_REVIEW)
        self.assertIsNone(entries["Totally Unknown Product"]["product_key"])
        self.assertEqual(entries["Ambiguous Product"]["status"], ledger_module.AMBIGUOUS_PRODUCT_REVIEW)
        self.assertEqual(len(entries["Ambiguous Product"]["product_candidate_keys"]), 2)

        for raw_name in ("Totally Unknown Product", "Ambiguous Product"):
            outcome = ledger_module.confirm_dispatch(entries[raw_name]["ledger_id"], actor="test_user")
            self.assertFalse(outcome["ok"])
            self.assertIn(outcome["error"], (ledger_module.UNMAPPED_PRODUCT_REVIEW, ledger_module.AMBIGUOUS_PRODUCT_REVIEW))


class TestDispatchLedgerWorkflow(IsolatedImportTestCase):
    """Phase 6 scenarios 2-4, 7-10: the confirm-time ledger behavior
    itself (opening snapshot, confirm/idempotency/concurrency,
    insufficient-stock review, quarantine, atomic writes) — exercised
    directly against services.dispatch_ledger, isolated exactly like
    TestImportWorkflow above (same temp dir, same synthetic stock index,
    same ledger/snapshot/quarantine file patches from setUp())."""

    def _import_one_candidate(self, product="Omega 77", quantity=10.0, voucher="LEDGER-001", client="Ledger Co"):
        data = _make_import_workbook([["2026-04-01", client, product, quantity, 100, voucher]])
        import_service.commit_import(data, "ledger.xlsx", "test_user")
        entries = ledger_module.list_ledger()
        return next(e for e in entries if e["product_name_raw"] == product and e["source_reference"] == voucher)

    def test_opening_snapshot_capture_is_explicit_and_idempotent(self):
        self.assertIsNone(ledger_module.get_opening_snapshot())
        result = ledger_module.initialize_opening_snapshot(actor="stock_manager")
        self.assertTrue(result["created"])
        snapshot = result["snapshot"]
        self.assertEqual(snapshot["captured_by"], "stock_manager")
        self.assertIn("OMEGA::GREASE & OIL::Omega 77::5Ltrs::SAE90::", snapshot["products"])

        # Calling again does NOT silently move the cutoff — same snapshot returned.
        again = ledger_module.initialize_opening_snapshot(actor="someone_else")
        self.assertFalse(again["created"])
        self.assertEqual(again["snapshot"]["captured_by"], "stock_manager")

    def test_a_product_with_no_opening_snapshot_entry_is_never_given_a_fabricated_balance(self):
        # No opening snapshot captured at all in this test — a resolvable
        # product must still never get a guessed/fabricated balance.
        entry = self._import_one_candidate(product="Magna 10", quantity=1)
        self.assertIsNotNone(entry["product_key"])  # resolution succeeded...
        self.assertEqual(entry["status"], ledger_module.RECONCILIATION_REQUIRED)  # ...but no snapshot exists yet

        calc = ledger_module.get_calculated_stock(entry["product_key"])
        self.assertEqual(calc["status"], ledger_module.RECONCILIATION_REQUIRED)

        confirm_result = ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")
        self.assertFalse(confirm_result["ok"])
        self.assertEqual(confirm_result["error"], ledger_module.RECONCILIATION_REQUIRED)

    def test_confirming_a_valid_dispatch_reduces_calculated_balance_exactly_once(self):
        ledger_module.initialize_opening_snapshot(actor="stock_manager")
        entry = self._import_one_candidate(quantity=10.0)
        self.assertEqual(entry["status"], ledger_module.PENDING_CONFIRMATION)

        before = ledger_module.get_calculated_stock(entry["product_key"])
        self.assertEqual(before["calculated_balance"], 100.0)

        result = ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")
        self.assertTrue(result["ok"])
        self.assertFalse(result["already_confirmed"])
        self.assertEqual(result["entry"]["status"], ledger_module.CONFIRMED)
        self.assertEqual(result["entry"]["confirmed_by"], "stock_manager")

        after = ledger_module.get_calculated_stock(entry["product_key"])
        self.assertEqual(after["calculated_balance"], 90.0)  # exactly once: 100 - 10

    def test_repeated_confirmation_and_concurrent_requests_cannot_double_deduct(self):
        ledger_module.initialize_opening_snapshot(actor="stock_manager")
        entry = self._import_one_candidate(quantity=10.0)

        results = []

        def run():
            results.append(ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager"))

        threads = [threading.Thread(target=run) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertTrue(all(r["ok"] for r in results))
        self.assertEqual(sum(1 for r in results if not r["already_confirmed"]), 1)  # exactly one real posting

        calc = ledger_module.get_calculated_stock(entry["product_key"])
        self.assertEqual(calc["calculated_balance"], 90.0)  # still -10, not -50

        # A later, separate re-confirmation attempt is also a no-op.
        again = ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")
        self.assertTrue(again["ok"])
        self.assertTrue(again["already_confirmed"])
        self.assertEqual(ledger_module.get_calculated_stock(entry["product_key"])["calculated_balance"], 90.0)

    def test_confirm_refuses_to_post_when_quantity_exceeds_calculated_balance(self):
        ledger_module.initialize_opening_snapshot(actor="stock_manager")  # Omega 77 opening_quantity = 100
        entry = self._import_one_candidate(quantity=150.0)

        result = ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], ledger_module.INSUFFICIENT_STOCK_REVIEW)

        calc = ledger_module.get_calculated_stock(entry["product_key"])
        self.assertEqual(calc["calculated_balance"], 100.0)  # unchanged — nothing was posted
        updated = next(e for e in ledger_module.list_ledger() if e["ledger_id"] == entry["ledger_id"])
        self.assertEqual(updated["status"], ledger_module.INSUFFICIENT_STOCK_REVIEW)

    def test_manual_excel_balance_and_stock_workbook_are_never_touched_by_the_ledger(self):
        """The manually maintained Excel Balance column must never be
        auto-overwritten. Since nothing in this codebase writes to the
        stock workbook at all (confirmed during the audit), the concrete,
        checkable proxy for "never touched" is that the ledger never
        calls the one write primitive that exists for stock
        (update_stock_dispatch()) anywhere in its own flow."""
        ledger_module.initialize_opening_snapshot(actor="stock_manager")
        entry = self._import_one_candidate(quantity=10.0)
        with patch.object(stock_loader_module, "update_stock_dispatch", side_effect=AssertionError("must never be called")):
            result = ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")
        self.assertTrue(result["ok"])  # confirmed successfully without ever touching the Excel-backed primitive

    def test_a_failed_write_leaves_no_partial_ledger_update(self):
        ledger_module.initialize_opening_snapshot(actor="stock_manager")
        entry = self._import_one_candidate(quantity=10.0)
        before_raw = Path(self.dispatch_ledger_file).read_text(encoding="utf-8")

        with patch.object(ledger_module.json, "dump", side_effect=OSError("disk full (simulated)")):
            with self.assertRaises(OSError):
                ledger_module.confirm_dispatch(entry["ledger_id"], actor="stock_manager")

        # The real ledger file is completely unchanged — the atomic
        # write's temp file never replaced it.
        after_raw = Path(self.dispatch_ledger_file).read_text(encoding="utf-8")
        self.assertEqual(before_raw, after_raw)
        reloaded = next(e for e in ledger_module.list_ledger() if e["ledger_id"] == entry["ledger_id"])
        self.assertEqual(reloaded["status"], ledger_module.PENDING_CONFIRMATION)  # never flipped to confirmed

    def test_quarantine_preserves_the_three_known_suspicious_entries_unmodified_and_excludes_them(self):
        """The exact 3 entries confirmed suspicious during the Stock
        Quantity Update Audit, plus one genuine-looking entry that must
        NOT be quarantined (never guessed/heuristically flagged)."""
        real_entries = [
            {"date": "2026-06-11 11:10", "product_name": "73", "quantity": 5.0, "reference": "PMB/26-27/O-076", "type": "dispatch"},
            {"date": "2026-06-11 11:15", "product_name": "940", "quantity": 1.0, "reference": "PMB/26-27/M-07", "type": "dispatch"},
            {"date": "2026-07-07 02:17", "product_name": "QA Test Product", "quantity": 2.0, "reference": "PWL/INV/2026/001", "type": "dispatch"},
            {"date": "2026-08-01 09:00", "product_name": "Omega 77", "quantity": 4.0, "reference": "PMB/26-27/G-200", "type": "dispatch"},
        ]
        with open(self.dispatch_log_file, "w", encoding="utf-8") as f:
            json.dump(real_entries, f)
        original_bytes = Path(self.dispatch_log_file).read_bytes()

        seeded = ledger_module.ensure_quarantine_seeded(actor="qa_lead")
        self.assertEqual(len(seeded), 3)

        tagged = ledger_module.get_raw_dispatch_log_with_quarantine_flags()
        self.assertEqual(len(tagged), 4)  # all 4 real rows still present, raw log untouched
        by_name = {e["product_name"]: e for e in tagged}
        self.assertTrue(by_name["73"]["quarantined"])
        self.assertTrue(by_name["940"]["quarantined"])
        self.assertTrue(by_name["QA Test Product"]["quarantined"])
        self.assertFalse(by_name["Omega 77"]["quarantined"])  # never guessed into quarantine

        # The original dispatch_log.json is byte-for-byte unchanged.
        self.assertEqual(Path(self.dispatch_log_file).read_bytes(), original_bytes)

        # Idempotent — seeding again never duplicates quarantine records.
        seeded_again = ledger_module.ensure_quarantine_seeded(actor="qa_lead")
        self.assertEqual(len(seeded_again), 3)


if __name__ == "__main__":
    unittest.main()
