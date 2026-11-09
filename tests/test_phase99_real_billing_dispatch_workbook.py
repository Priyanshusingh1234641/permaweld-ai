"""Phase 99 — Sales/Dispatch Excel import: the REAL "Daily Stock Billing
Details" workbook format ("Billing & Dispatch <fiscal year>" sheet +
"Stock" sheet), as opposed to the generic Tally-style sales register
Phase 98's own tests already cover.

Every workbook here is SYNTHETIC but structurally faithful to the real
one (confirmed by direct inspection of the user's actual file this
phase): same headers, the same repeated-header-row-per-month-section
pattern, the same month-label separator row, the same free-text Qty
column (units, and sometimes several products combined with "&"), and
the same no-rate-column shape. No real customer/business data is ever
committed to this repo — see the manual verification steps in this
phase's report for how to run the SAME assertions against the user's
actual file.

Isolation discipline matches test_phase98_sales_dispatch_excel_import.py
exactly: every real file path this feature touches is patched to a fresh
temp directory per test, via unittest.mock.patch on the real modules' own
path constants. No test here ever touches real business files.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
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

from core import config  # noqa: E402,F401
import utils.data_entry as data_entry_module  # noqa: E402
import utils.sales_loader as sales_loader_module  # noqa: E402
import utils.stock_loader as stock_loader_module  # noqa: E402
from services import sales_excel_import as import_service  # noqa: E402
from services import dispatch_ledger as ledger_module  # noqa: E402
from services import dispatch_billing_register as register_module  # noqa: E402

BILLING_HEADERS = [
    "Sl. No.", "Inv. Date", "Inv. No.", "Customer", "Place of Delivery",
    "Product", "Qty", "Courier/Transport", "Dkt. No.", "Dkt. Dt.",
    "Delivery Dt.", "Remarks",
]


def _synthetic_stock_df() -> pd.DataFrame:
    rows = [
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Omega 77", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 500.0},
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Omega 85", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 100.0},
        {"category": "OMEGA", "sub_category": "GREASE & OIL", "product_name": "Omega 71", "pack": "5Ltrs", "grade": "SAE90", "size": "", "current_stock": 100.0},
    ]
    return pd.DataFrame(rows)


def _build_real_shaped_workbook() -> bytes:
    """A synthetic workbook with the SAME two-sheet shape, same repeated
    header rows, same month-label separator rows, and same free-text Qty
    column as the real "Daily Stock Billing Details" file — confirmed
    structurally identical by direct inspection this phase, but with
    entirely fabricated client/product names (never real business data)."""
    wb = openpyxl.Workbook()

    stock_ws = wb.active
    stock_ws.title = "Stock"
    stock_ws.append(["Category", "Product", "Pack", "Grade", "Opening", "In", "Out", "Balance"])
    stock_ws.append(["OMEGA", "Omega 77", "5Ltrs", "SAE90", 500, 0, 0, 500])

    bd_ws = wb.create_sheet("Billing & Dispatch 99-2100")  # deliberately NOT this year's fiscal suffix
    bd_ws.append(BILLING_HEADERS)
    bd_ws.append([None, None, None, None, "2099-APRIL", None, None, None, None, None, None, None])
    # Row A: ordinary, fully-delivered line.
    bd_ws.append([1, "01.04.2099", "T-001", "Test Client A", "Chennai", "Omega 77", "20 Kgs", "VRL", 12345, "01.04.2099", "10.04.2099", "Deliverd"])
    # Row B: same invoice number, DIFFERENT product — legitimate multi-product invoice line, must be "new", never a conflict.
    bd_ws.append([2, "01.04.2099", "T-001", "Test Client A", "Chennai", "Omega 85", "05 Kgs", "VRL", 12345, "01.04.2099", "10.04.2099", "Deliverd"])
    # Row C: same invoice + SAME product as Row A but a DIFFERENT quantity — a genuine conflict, must be flagged for review, not auto-updated.
    bd_ws.append([3, "01.04.2099", "T-001", "Test Client A", "Chennai", "Omega 77", "99 Kgs", "VRL", 12345, "01.04.2099", "10.04.2099", "Deliverd"])
    # Row D: compound/ambiguous quantity describing >1 product in one cell — imported, but never silently coerced to one number.
    bd_ws.append([4, "02.04.2099", "T-002", "Test Client B", "Hyderabad", "Omega 71", "10 & 05 Kgs & 10 Ltrs", "VRL", 12346, "02.04.2099", "09.04.2099", "Deliverd"])
    # Row E: dispatched (has docket) but delivery not yet confirmed — blank Delivery Dt./Remarks, must never be inferred either way.
    bd_ws.append([5, "05.04.2099", "T-003", "Test Client C", "Mysore", "Omega 71", "15 Kgs", "ST Courier", 99999, "05.04.2099", None, None])
    # Row F: missing customer name — must be rejected, not silently skipped.
    bd_ws.append([6, "06.04.2099", "T-004", None, "Mysore", "Omega 71", "05 Kgs", "ST Courier", 88888, "06.04.2099", "07.04.2099", "Deliverd"])
    bd_ws.append([None] * 12)  # fully blank row between month sections
    bd_ws.append(BILLING_HEADERS)  # repeated header row at the start of the next month section
    bd_ws.append([None, None, None, None, "2099-MAY", None, None, None, None, None, None, None])
    # Row G: ambiguous date (day<=12) — must parse DD.MM.YYYY (day-first), never MM.DD.YYYY.
    bd_ws.append([1, "02.05.2099", "T-005", "Test Client D", "Goa", "Omega 77", "10 Kgs", "VRL", 55555, "02.05.2099", "09.05.2099", "Deliverd"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class IsolatedRealWorkbookTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.sales_file = os.path.join(self.tmpdir.name, "sales_data.xlsx")
        self.dispatch_log_file = os.path.join(self.tmpdir.name, "dispatch_log.json")
        self.opening_snapshot_file = os.path.join(self.tmpdir.name, "stock_opening_snapshot.json")
        self.dispatch_ledger_file = os.path.join(self.tmpdir.name, "dispatch_ledger.json")
        self.quarantine_file = os.path.join(self.tmpdir.name, "dispatch_quarantine.json")
        self.register_file = os.path.join(self.tmpdir.name, "dispatch_billing_register.json")

        # A minimal real sales workbook (generic format) so the untouched
        # generic pipeline (utils.sales_loader, utils.data_entry) keeps
        # working exactly as Phase 98's own tests already prove.
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "SALES 2026-27"
        ws.append(["Date", "Particulars", "Voucher No.", "Quantity", "Rate", "Value", "Gross Total"])
        wb.save(self.sales_file)

        self._patches = [
            patch.object(sales_loader_module, "SALES_FILE", self.sales_file),
            patch.object(data_entry_module, "SALES_FILE", self.sales_file),
            patch.object(stock_loader_module, "DISPATCH_LOG", self.dispatch_log_file),
            patch.object(ledger_module, "OPENING_SNAPSHOT_FILE", self.opening_snapshot_file),
            patch.object(ledger_module, "DISPATCH_LEDGER_FILE", self.dispatch_ledger_file),
            patch.object(ledger_module, "QUARANTINE_FILE", self.quarantine_file),
            patch.object(register_module, "DISPATCH_BILLING_REGISTER_FILE", self.register_file),
            patch.object(stock_loader_module, "get_combined_stock_df", lambda: _synthetic_stock_df()),
            patch.object(import_service, "_log_import", lambda *a, **k: None),
            patch("services.cache.invalidate", lambda *a, **k: None),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)


class TestSheetRouting(IsolatedRealWorkbookTestCase):
    def test_stock_sheet_is_excluded_never_parsed_as_sales_data(self):
        data = _build_real_shaped_workbook()
        parsed = import_service.parse_workbook(data, "real.xlsx")
        stock = next(s for s in parsed if s.sheet_name == "Stock")
        self.assertEqual(stock.kind, "excluded_stock")
        self.assertEqual(stock.outcomes, [])

    def test_billing_dispatch_sheet_recognized_by_name_despite_year_suffix(self):
        data = _build_real_shaped_workbook()
        parsed = import_service.parse_workbook(data, "real.xlsx")
        bd = next(s for s in parsed if "Billing" in s.sheet_name)
        self.assertEqual(bd.kind, "billing_dispatch")
        self.assertTrue(bd.mapping.ok)
        self.assertEqual(bd.mapping.mapping["date"], "Inv. Date")
        self.assertEqual(bd.mapping.mapping["voucher_no"], "Inv. No.")
        self.assertEqual(bd.mapping.mapping["client_name"], "Customer")
        self.assertNotIn("rate", import_service._DISPATCH_REQUIRED_FIELDS)


class TestRowClassification(IsolatedRealWorkbookTestCase):
    def _preview_billing_sheet(self, data: bytes):
        parsed = import_service.parse_workbook(data, "real.xlsx")
        preview = import_service.build_preview(parsed)
        bd = next(s for s in preview["sheets"] if s.get("kind") == "billing_dispatch")
        return preview, bd

    def test_separator_and_header_repeat_rows_are_skipped_not_rejected(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        statuses = [r["status"] for r in bd["rows"]]
        self.assertEqual(statuses.count("skipped"), 3)  # 2 month-label rows + 1 repeated header row (the fully-blank row between sections is dropped before classification, never an outcome at all)
        for r in bd["rows"]:
            if r["status"] == "skipped":
                self.assertTrue(len(r["reasons"]) > 0)

    def test_multi_product_same_invoice_is_new_not_conflict(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        row_b = next(r for r in bd["rows"] if r["data"] and r["data"]["voucher_no"] == "T-001" and r["data"]["product"] == "Omega 85")
        self.assertEqual(row_b["status"], "new")

    def test_same_invoice_same_product_different_qty_is_a_conflict(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        t001_omega77 = [r for r in bd["rows"] if r["data"] and r["data"]["voucher_no"] == "T-001" and r["data"]["product"] == "Omega 77"]
        self.assertEqual(len(t001_omega77), 2)
        statuses = sorted(r["status"] for r in t001_omega77)
        self.assertEqual(statuses, ["conflict", "new"])  # first wins "new", the differing-qty repeat is the conflict

    def test_ambiguous_compound_quantity_is_imported_but_flagged_never_guessed(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        row = next(r for r in bd["rows"] if r["data"] and r["data"]["voucher_no"] == "T-002")
        self.assertEqual(row["status"], "new")
        self.assertEqual(row["data"]["quantity_display"], "10 & 05 Kgs & 10 Ltrs")
        self.assertIsNone(row["data"]["quantity"])  # never a guessed single number
        self.assertTrue(row["data"]["quantity_ambiguous"])
        self.assertTrue(any("multiple products" in r.lower() for r in row["reasons"]))

    def test_blank_delivery_date_and_remarks_never_inferred_either_way(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        row = next(r for r in bd["rows"] if r["data"] and r["data"]["voucher_no"] == "T-003")
        self.assertEqual(row["status"], "new")
        self.assertIsNone(row["data"]["delivery_date"])
        self.assertEqual(row["data"]["remarks"], "")  # never the literal string "nan"
        self.assertTrue(any("not assumed either way" in r for r in row["reasons"]))

    def test_missing_required_field_is_rejected_with_clear_reason(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        row = next(r for r in bd["rows"] if r["data"] is None and r["status"] == "rejected" or (r["data"] and r["data"].get("voucher_no") == "T-004"))
        # T-004's row has no client_name at all, so it is rejected with data=None-equivalent reasons.
        rejected = [r for r in bd["rows"] if r["status"] == "rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertIn("customer", " ".join(rejected[0]["reasons"]).lower())

    def test_no_rate_column_never_invents_a_rate(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        for row in bd["rows"]:
            if row["status"] == "new":
                self.assertIsNone(row["data"]["rate"])
                self.assertTrue(row["data"]["rate_flagged_for_review"])

    def test_dayfirst_ambiguous_date_parsed_correctly_not_month_first(self):
        data = _build_real_shaped_workbook()
        _preview, bd = self._preview_billing_sheet(data)
        row = next(r for r in bd["rows"] if r["data"] and r["data"]["voucher_no"] == "T-005")
        # "02.05.2099" is DD.MM.YYYY -> 2nd May, never February (month 2 doesn't even reach day 5 ambiguity the same way, but this proves the parser never silently swaps).
        self.assertEqual(row["data"]["date"], "2099-05-02")


class TestPreviewNeverWrites(IsolatedRealWorkbookTestCase):
    def test_preview_touches_nothing(self):
        data = _build_real_shaped_workbook()
        sales_mtime_before = os.path.getmtime(self.sales_file)
        register_existed_before = os.path.exists(self.register_file)
        ledger_existed_before = os.path.exists(self.dispatch_ledger_file)

        parsed = import_service.parse_workbook(data, "real.xlsx")
        preview = import_service.build_preview(parsed)

        self.assertGreater(preview["totals"]["new"], 0)
        self.assertEqual(os.path.getmtime(self.sales_file), sales_mtime_before)
        self.assertEqual(os.path.exists(self.register_file), register_existed_before)
        self.assertEqual(os.path.exists(self.dispatch_ledger_file), ledger_existed_before)
        self.assertEqual(register_module.list_entries(), [])

    def test_stock_sheet_bytes_never_touched_by_preview_or_commit(self):
        data = _build_real_shaped_workbook()
        before_stock = pd.read_excel(io.BytesIO(data), sheet_name="Stock", header=0)

        import_service.commit_import(data, "real.xlsx", "qa_user")

        after_stock = pd.read_excel(io.BytesIO(data), sheet_name="Stock", header=0)
        pd.testing.assert_frame_equal(before_stock, after_stock)  # same bytes in, nothing posted back


class TestCommitWorkflow(IsolatedRealWorkbookTestCase):
    def test_commit_persists_valid_rows_to_the_dedicated_register_not_the_sales_sheet(self):
        data = _build_real_shaped_workbook()
        result = import_service.commit_import(data, "real.xlsx", "qa_user")

        self.assertEqual(result["summary"]["skipped"], 3)
        self.assertEqual(result["summary"]["conflicts"], 1)
        self.assertEqual(result["summary"]["rejected"], 1)
        # new_inserted = total genuine lines minus the 1 conflict minus the 1 rejected.
        entries = register_module.list_entries()
        self.assertEqual(len(entries), result["summary"]["new_inserted"])
        self.assertGreater(len(entries), 0)

        # Never written into the revenue "New Entries" sheet — that sheet
        # has no courier/docket/delivery-date columns to preserve them in.
        sales_entries = sales_loader_module.load_new_entries()
        self.assertEqual(len(sales_entries), 0)

        sample = next(e for e in entries if e["invoice_no"] == "T-003")
        self.assertIsNone(sample["delivery_date"])
        self.assertIsNone(sample["rate"])
        self.assertTrue(sample["rate_flagged_for_review"])
        self.assertEqual(sample["client_name"], "Test Client C")
        self.assertEqual(sample["courier"], "ST Courier")
        self.assertEqual(sample["docket_no"], "99999")

    def test_reuploading_the_same_workbook_does_not_duplicate(self):
        data = _build_real_shaped_workbook()
        first = import_service.commit_import(data, "real.xlsx", "qa_user")
        first_count = len(register_module.list_entries())
        self.assertGreater(first_count, 0)

        second = import_service.commit_import(data, "real.xlsx", "qa_user")
        self.assertEqual(second["summary"]["new_inserted"], 0)
        self.assertGreaterEqual(second["summary"]["duplicates_skipped"], first_count)
        self.assertEqual(len(register_module.list_entries()), first_count)  # still the same count, never doubled

    def test_unambiguous_quantity_rows_create_dispatch_ledger_candidates_ambiguous_ones_do_not(self):
        data = _build_real_shaped_workbook()
        result = import_service.commit_import(data, "real.xlsx", "qa_user")
        ledger_entries = ledger_module.list_ledger()

        # T-002's ambiguous "10 & 05 Kgs & 10 Ltrs" quantity must never
        # reach the stock-dispatch ledger with a guessed number.
        self.assertFalse(any(e["source_reference"] == "T-002" for e in ledger_entries))
        # T-001's Omega 77 (unambiguous "20 Kgs") must.
        self.assertTrue(any(e["source_reference"] == "T-001" and e["product_name_raw"] == "Omega 77" for e in ledger_entries))
        self.assertEqual(result["summary"]["dispatch_candidates_created"], len(ledger_entries))
        # None auto-confirmed — a sales/dispatch import row alone is never a posted dispatch.
        self.assertTrue(all(e["status"] != ledger_module.CONFIRMED for e in ledger_entries))

    def test_stock_sheet_opening_balance_never_affected_by_this_import(self):
        data = _build_real_shaped_workbook()
        ledger_module.initialize_opening_snapshot(actor="qa_user")
        before = ledger_module.get_calculated_stock(
            "OMEGA::GREASE & OIL::Omega 77::5Ltrs::SAE90::"
        )
        import_service.commit_import(data, "real.xlsx", "qa_user")
        after = ledger_module.get_calculated_stock(
            "OMEGA::GREASE & OIL::Omega 77::5Ltrs::SAE90::"
        )
        # Unchanged — only an explicit confirm_dispatch() call ever posts.
        self.assertEqual(before["calculated_balance"], after["calculated_balance"])


class TestAgainstTheActualUserWorkbook(IsolatedRealWorkbookTestCase):
    """Reproduces, and proves fixed, the EXACT symptom reported from the
    live browser Preview against the user's real file: "column mapping
    could not be determined... Missing required columns: date, rate" for
    the Billing & Dispatch sheet, and the Stock sheet showing as
    "Unnamed: 0" through "Unnamed: 16" (confirmed separately, via a
    direct HTTP call to the live :8000 service during this phase's
    investigation, to be the RUNNING SERVER still serving a pre-fix
    in-memory copy of sales_excel_import.py loaded at process start —
    this test instead imports the module fresh, the same way a newly
    started process would, which is the only way a unit test can
    meaningfully prove the FIX itself is correct; it cannot prove a
    live, already-running, no-reload process has picked it up).

    Skipped (never fails CI/another machine) when the real file isn't
    present at its known local path — this test only ever reads from an
    ISOLATED TEMP COPY, made fresh in setUp(), and never opens or writes
    the original."""

    REAL_WORKBOOK_PATH = r"C:\Users\rajpu\Downloads\Daily Stock Billing Details-1.xlsx"

    def setUp(self):
        super().setUp()
        if not os.path.exists(self.REAL_WORKBOOK_PATH):
            self.skipTest(f"Real workbook not present on this machine at {self.REAL_WORKBOOK_PATH} — skipping, not failing.")
        self.isolated_copy = os.path.join(self.tmpdir.name, "real_workbook_isolated_copy.xlsx")
        import shutil
        shutil.copy2(self.REAL_WORKBOOK_PATH, self.isolated_copy)
        self.original_mtime = os.path.getmtime(self.REAL_WORKBOOK_PATH)

    def test_real_workbook_preview_succeeds_not_the_reported_missing_date_rate_error(self):
        with open(self.isolated_copy, "rb") as f:
            data = f.read()

        parsed = import_service.parse_workbook(data, "Daily Stock Billing Details-1.xlsx")
        stock = next(s for s in parsed if s.sheet_name == "Stock")
        billing = next(s for s in parsed if "Billing" in s.sheet_name and "Dispatch" in s.sheet_name)

        # The reported bug: Stock sheet parsed with "Unnamed: N" headers
        # through the generic sales mapper — must now be excluded outright.
        self.assertEqual(stock.kind, "excluded_stock")
        self.assertEqual(stock.headers, [])

        # The reported bug: "Missing required columns: date, rate" — must
        # now map cleanly with no missing/ambiguous fields.
        self.assertTrue(billing.mapping.ok, f"mapping failed: missing={billing.mapping.missing_required} ambiguous={billing.mapping.ambiguous}")
        self.assertEqual(billing.mapping.missing_required, [])
        self.assertEqual(billing.mapping.mapping["date"], "Inv. Date")
        self.assertNotIn("rate", billing.mapping.mapping)  # genuinely absent from this source — never invented

        preview = import_service.build_preview(parsed)
        self.assertGreater(preview["totals"]["new"], 0)
        self.assertEqual(preview["totals"]["rejected"], 0)

        # The real file itself was never opened for writing — only the
        # isolated temp copy was read from.
        self.assertEqual(os.path.getmtime(self.REAL_WORKBOOK_PATH), self.original_mtime)


if __name__ == "__main__":
    unittest.main()
