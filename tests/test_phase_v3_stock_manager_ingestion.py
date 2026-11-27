"""MASTER TASK v3 — Stock Manager daily Excel ingestion (STEP 1/STEP 2).

Covers agent_core/stock_manager_reports/: validation.py, parser.py,
item_mapping.py, store.py, dispatch_store.py, freshness.py, ingestion.py.

Every workbook here is SYNTHETIC but structurally faithful to the real
"Daily Stock Billing Details" format (confirmed by direct inspection of
the real sample files in data/incoming/stock_manager/, which are
gitignored and never read by this test) — same Stock-sheet 3-block
layout with its row-3 header, row-4+ group/sub-group header rows, and
forward-filled product codes; same "Billing & Dispatch <FY>" sheet
header and DD.MM.YYYY dispatch dates. See
reference/STOCK_MANAGER_INGESTION_PROGRESS.md for the full analysis
this format comes from.

Isolation discipline matches the rest of this suite: every store this
code touches is pointed at a tmp_path directory, never the real
data/stock_manager_reports/; Tally access (stock_item_master lookups)
is a plain in-memory fixture, never TallyHistoricalStore's real file.
"""
from __future__ import annotations

import json
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_manager_reports import dispatch_store as dispatch_store_mod
from agent_core.stock_manager_reports import freshness
from agent_core.stock_manager_reports import ingestion
from agent_core.stock_manager_reports import item_mapping
from agent_core.stock_manager_reports import parser
from agent_core.stock_manager_reports import store as store_mod
from agent_core.stock_manager_reports import validation
from agent_core.stock_manager_reports.dispatch_store import DispatchStore
from agent_core.stock_manager_reports.parser import StockReportItem
from agent_core.stock_manager_reports.store import StockReportStore
from agent_core.stock_manager_reports.validation import EXPECTED_DISPATCH_COLUMNS, StockManagerFormatError

DISPATCH_SHEET_NAME = "Billing & Dispatch 26-2027"


def _build_sample_workbook(
    path: Path, report_date: str = "09-11-2026", dispatch_rows: list[list] | None = None, stock_sheet_title: str = "Stock",
) -> None:
    wb = openpyxl.Workbook()
    stock_ws = wb.active
    stock_ws.title = stock_sheet_title
    stock_ws.cell(row=2, column=1, value=f"STOCK LIST on {report_date}")
    stock_ws.cell(row=3, column=1, value="Product")
    header = [
        "Product", "Pack", "Grade", "Qty", "Dispatch", "Bal. Qty",
        "Product", "Pack", "Grade", "Qty", "Dispatch", "Bal. Qty",
        "Product", "Size", "Qty", "Dispatch", "Bal. Qty",
    ]
    for i, h in enumerate(header, start=1):
        stock_ws.cell(row=3, column=i, value=h)

    # Block 1 (cols 1-6): OMEGA top group, GREASE & OIL sub group, a
    # forward-filled second pack row for the sub-group item.
    rows_block1 = [
        ("OMEGA", None, None, None, None, None),
        ("77", "5KG", "STD", 10, 3, 7),
        ("GREASE & OIL", None, None, None, None, None),
        ("89", "5KG", "NLGI2", 5, 1, 4),
        (None, "1KG", "NLGI2", 2, 0, 2),  # forward-fill: same code "89" as above
    ]
    for i, row in enumerate(rows_block1, start=4):
        for j, v in enumerate(row, start=1):
            stock_ws.cell(row=i, column=j, value=v)

    # Block 2 (cols 7-12): VELPLEX top group only, no sub-group.
    rows_block2 = [
        ("VELPLEX", None, None, None, None, None),
        ("CSHT 2", "18KG", None, 20, 5, 15),
    ]
    for i, row in enumerate(rows_block2, start=4):
        for j, v in enumerate(row, start=7):
            stock_ws.cell(row=i, column=j, value=v)

    # Block 3 (cols 13-17): TLV top group, no Grade column.
    rows_block3 = [
        ("TLV", None, None, None, None),
        ("JA3-16", "15mm", 8, 2, 6),
    ]
    for i, row in enumerate(rows_block3, start=4):
        for j, v in enumerate(row, start=13):
            stock_ws.cell(row=i, column=j, value=v)

    dispatch_ws = wb.create_sheet(DISPATCH_SHEET_NAME)
    for i, h in enumerate(EXPECTED_DISPATCH_COLUMNS, start=1):
        dispatch_ws.cell(row=1, column=i, value=h)

    if dispatch_rows is None:
        dispatch_rows = [
            [1, "05.11.2026", "1234", "ABC Corp", "Mumbai", "OMEGA 77 5KG", "10", "XYZ Transport", "D100", "06.11.2026", "08.11.2026", "OK"],
            [2, "05.11.2026", "1235", "ABC Corp", "Mumbai", "OMEGA 77 5KG & TLV JA3-16", "5 & 3", "XYZ Transport", "D101", "06.11.2026", "08.11.2026", None],
            [3, "05.11.2026", "1236", "GHI Pvt Ltd", "Pune", "OMEGA 77/85 5KG", "5", None, None, None, None, None],
            [None, None, None, None, "2026-11", None, None, None, None, None, None, None],  # month header row
            [None, None, None, None, None, None, None, None, None, None, None, None],  # blank row
            [4, "07.11.2026", "1237", "DEF Ltd", "Delhi", "TLV JA3-16", "4", None, None, None, None, None],
        ]
    for ri, row in enumerate(dispatch_rows, start=2):
        for ci, v in enumerate(row, start=1):
            dispatch_ws.cell(row=ri, column=ci, value=v)

    wb.save(path)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(_tmp_dir()))
        self.path = self.tmp / "sample.xlsx"
        _build_sample_workbook(self.path)

    def test_valid_workbook_passes(self):
        result = validation.validate_workbook(str(self.path))
        self.assertEqual(result["stock_sheet"], "Stock")
        self.assertEqual(result["dispatch_sheet"], DISPATCH_SHEET_NAME)

    def test_renamed_stock_sheet_falls_back_to_header_match(self):
        # 2026-11-26 fastapi_task.log incident: the stock manager's tool
        # renamed the sheet but its row-3 header/A2 title still look like
        # the usual format — this must be tolerated (with a warning
        # logged), never crash with "Worksheet named 'Stock' not found".
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].title = "StockRenamed"
        wb.save(self.path)
        with self.assertLogs("agent_core.stock_manager_reports.validation", level="WARNING") as log_ctx:
            result = validation.validate_workbook(str(self.path))
        self.assertEqual(result["stock_sheet"], "StockRenamed")
        self.assertTrue(any("StockRenamed" in msg for msg in log_ctx.output))

    def test_renamed_stock_sheet_case_insensitive_match(self):
        case_path = self.tmp / "case_insensitive.xlsx"
        _build_sample_workbook(case_path, stock_sheet_title="STOCK")
        with self.assertLogs("agent_core.stock_manager_reports.validation", level="WARNING"):
            result = validation.validate_workbook(str(case_path))
        self.assertEqual(result["stock_sheet"], "STOCK")

    def test_renamed_stock_sheet_with_unrecognizable_layout_still_rejected(self):
        # Tolerance is for a RENAME, never for a genuinely different
        # file — if the layout doesn't match either, it must still fail
        # loudly and specifically, per this module's own docstring.
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].title = "SomethingElseEntirely"
        wb["SomethingElseEntirely"].cell(row=3, column=6, value="Not Bal. Qty")
        wb.save(self.path)
        with self.assertRaises(StockManagerFormatError) as ctx:
            validation.validate_workbook(str(self.path))
        self.assertIn("Stock", str(ctx.exception))

    def test_dispatch_header_mismatch_rejected(self):
        wb = openpyxl.load_workbook(self.path)
        wb[DISPATCH_SHEET_NAME].cell(row=1, column=1, value="Something Else")
        wb.save(self.path)
        with self.assertRaises(StockManagerFormatError):
            validation.validate_workbook(str(self.path))

    def test_stock_header_row_mismatch_rejected(self):
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].cell(row=3, column=6, value="Something Else")  # breaks the 3x "Bal. Qty" count
        wb.save(self.path)
        with self.assertRaises(StockManagerFormatError):
            validation.validate_workbook(str(self.path))

    def test_not_an_excel_file_rejected(self):
        bad = self.tmp / "bad.xlsx"
        bad.write_text("not an excel file")
        with self.assertRaises(StockManagerFormatError):
            validation.validate_workbook(str(bad))


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(_tmp_dir()))
        self.path = self.tmp / "sample.xlsx"
        _build_sample_workbook(self.path)

    def test_parse_report_date(self):
        self.assertEqual(parser.parse_report_date(str(self.path)), date(2026, 11, 9))

    def test_parse_report_date_malformed_raises(self):
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].cell(row=2, column=1, value="not a date")
        wb.save(self.path)
        with self.assertRaises(StockManagerFormatError):
            parser.parse_report_date(str(self.path))

    def test_parse_report_date_tolerates_renamed_stock_sheet(self):
        # Direct regression for the 2026-11-26 fastapi_task.log incident:
        # parse_report_date() used to hardcode wb["Stock"] directly,
        # bypassing validate_workbook()'s own tolerant resolution (unlike
        # parse_stock_sheet()/parse_dispatch_sheet() below), so a rename
        # crashed here with a bare "Worksheet named 'Stock' not found"
        # instead of a clear StockManagerFormatError or a tolerated match.
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].title = "StockRenamed"
        wb.save(self.path)
        with self.assertLogs("agent_core.stock_manager_reports.validation", level="WARNING"):
            self.assertEqual(parser.parse_report_date(str(self.path)), date(2026, 11, 9))

    def test_parse_stock_sheet_groups_and_forward_fill(self):
        items = parser.parse_stock_sheet(str(self.path))
        by_code = {(i.top_group, i.sub_group, i.code, i.pack): i for i in items}

        omega = by_code[("OMEGA", None, "77", "5KG")]
        self.assertEqual(omega.grade, "STD")
        self.assertEqual(omega.opening_qty, 10)
        self.assertEqual(omega.dispatched_qty, 3)
        self.assertEqual(omega.current_qty, 7)

        grease_5kg = by_code[("OMEGA", "GREASE & OIL", "89", "5KG")]
        self.assertEqual(grease_5kg.current_qty, 4)
        grease_1kg = by_code[("OMEGA", "GREASE & OIL", "89", "1KG")]  # forward-filled code
        self.assertEqual(grease_1kg.current_qty, 2)

        velplex = by_code[("VELPLEX", None, "CSHT 2", "18KG")]
        self.assertEqual(velplex.current_qty, 15)

        tlv = [i for i in items if i.top_group == "TLV"][0]
        self.assertIsNone(tlv.grade)  # block 3 has no Grade column
        self.assertEqual(tlv.size, "15mm")
        self.assertEqual(tlv.current_qty, 6)

        self.assertEqual(len(items), 5)  # 77, 89/5KG, 89/1KG, CSHT2, JA3-16 — exactly these 5 real item rows

    def test_parse_dispatch_sheet_rows_and_skip_rules(self):
        rows = parser.parse_dispatch_sheet(str(self.path))
        # month-header row, blank row are skipped; 4 real rows remain
        self.assertEqual(len(rows), 4)
        self.assertEqual([r.inv_no for r in rows], ["1234", "1235", "1236", "1237"])

    def test_dispatch_tally_voucher_no_derivation(self):
        # 2-digit fiscal-year form ("26-27") — Tally's own real voucher-
        # series code, confirmed against all 1,558 real ingested sales
        # vouchers (STEP 2 verification); NOT this codebase's other
        # "2026-27"-style fiscal-year LABEL convention, which looked
        # right by analogy but was never actually confirmed for this
        # specific string until a live tally_link_confirmed check caught
        # it.
        rows = parser.parse_dispatch_sheet(str(self.path))
        row = next(r for r in rows if r.inv_no == "1234")
        self.assertEqual(row.tally_voucher_no, "PMB/26-27/1234")

    def test_dispatch_clean_multi_product_split(self):
        rows = parser.parse_dispatch_sheet(str(self.path))
        row = next(r for r in rows if r.inv_no == "1235")
        self.assertFalse(row.needs_review)
        self.assertEqual(len(row.line_items), 2)
        self.assertEqual(row.line_items[0].qty_text, "5")
        self.assertEqual(row.line_items[1].qty_text, "3")

    def test_dispatch_ambiguous_product_flagged_needs_review(self):
        rows = parser.parse_dispatch_sheet(str(self.path))
        row = next(r for r in rows if r.inv_no == "1236")
        self.assertTrue(row.needs_review)
        self.assertEqual(len(row.line_items), 1)  # never guessed into a fabricated split

    def test_dispatch_missing_optional_fields_are_none_not_fabricated(self):
        rows = parser.parse_dispatch_sheet(str(self.path))
        row = next(r for r in rows if r.inv_no == "1237")
        self.assertIsNone(row.transporter)
        self.assertIsNone(row.dkt_date)
        self.assertIsNone(row.remarks)

    def test_fiscal_year_of_boundary(self):
        self.assertEqual(parser.fiscal_year_of(date(2026, 4, 1)), "2026-27")
        self.assertEqual(parser.fiscal_year_of(date(2026, 3, 31)), "2025-26")


class ItemMappingTests(unittest.TestCase):
    def test_build_candidate_labels_order(self):
        item = StockReportItem(top_group="OMEGA", sub_group="GREASE & OIL", code="89", pack="5KG", size=None, grade="NLGI2", opening_qty=5, dispatched_qty=1, current_qty=4)
        labels = item_mapping.build_candidate_labels(item)
        self.assertEqual(labels[0], "GREASE & OIL 89 5KG NLGI2")
        self.assertIn("OMEGA 89 5KG NLGI2", labels)

    def test_resolve_exact_normalized_match(self):
        item = StockReportItem(top_group="OMEGA", sub_group=None, code="77", pack="5KG", size=None, grade="STD", opening_qty=1, dispatched_qty=0, current_qty=1)
        tally_names = ["OMEGA 77 5KG STD"]
        name, label = item_mapping.resolve_tally_item_name(item, tally_names)
        self.assertEqual(name, "OMEGA 77 5KG STD")

    def test_resolve_squash_match_ignores_separators(self):
        item = StockReportItem(top_group="TLV", sub_group=None, code="JA3-16", pack=None, size="15mm", grade=None, opening_qty=1, dispatched_qty=0, current_qty=1)
        tally_names = ["TLV-JA3_16/15MM"]  # same chars, different separators
        name, label = item_mapping.resolve_tally_item_name(item, tally_names)
        self.assertEqual(name, "TLV-JA3_16/15MM")

    def test_resolve_no_match_returns_none(self):
        item = StockReportItem(top_group="ZZZ", sub_group=None, code="NOTHING-LIKE-THIS", pack=None, size=None, grade=None, opening_qty=1, dispatched_qty=0, current_qty=1)
        name, label = item_mapping.resolve_tally_item_name(item, ["COMPLETELY UNRELATED ITEM"])
        self.assertIsNone(name)
        self.assertTrue(label)  # excel_label still returned so it can be added to the mapping file

    def test_resolve_override_applied_even_unconfirmed(self):
        item = StockReportItem(top_group="ZETA LUBE", sub_group=None, code="201", pack="15 KGS", size=None, grade="NLGI 2", opening_qty=1, dispatched_qty=0, current_qty=1)
        label = item_mapping.build_candidate_labels(item)[0]
        overrides = {label: "Zeta Lube 201 - Real Tally Name"}
        name, _ = item_mapping.resolve_tally_item_name(item, [], overrides=overrides)
        self.assertEqual(name, "Zeta Lube 201 - Real Tally Name")

    def test_load_overrides_accepts_both_string_and_object_forms(self):
        tmp = Path(self.enterContext(_tmp_dir()))
        mapping_path = tmp / "mapping.json"
        mapping_path.write_text(json.dumps({
            "overrides": {
                "confirmed string entry": "Real Tally Name A",
                "unconfirmed object entry": {"tally_item_name": "Real Tally Name B", "confirmed": False},
            },
            "needs_review": ["some unmapped item"],
        }))
        overrides = item_mapping.load_overrides(mapping_path)
        self.assertEqual(overrides["confirmed string entry"], "Real Tally Name A")
        self.assertEqual(overrides["unconfirmed object entry"], "Real Tally Name B")

    def test_load_overrides_missing_file_returns_empty(self):
        self.assertEqual(item_mapping.load_overrides(Path("does/not/exist.json")), {})

    def test_load_overrides_corrupt_file_returns_empty(self):
        tmp = Path(self.enterContext(_tmp_dir()))
        bad = tmp / "bad.json"
        bad.write_text("{not valid json")
        self.assertEqual(item_mapping.load_overrides(bad), {})

    def test_resolve_all_batch_shape(self):
        items = [StockReportItem(top_group="OMEGA", sub_group=None, code="77", pack="5KG", size=None, grade="STD", opening_qty=1, dispatched_qty=0, current_qty=1)]
        out = item_mapping.resolve_all(items, ["OMEGA 77 5KG STD"], overrides={})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["tally_item_name"], "OMEGA 77 5KG STD")
        self.assertEqual(out[0]["current_qty"], 1)


class StockReportStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(_tmp_dir()))
        self.store = StockReportStore(store_dir=self.tmp)

    def test_save_and_get_report(self):
        items = [{"code": "77", "current_qty": 7}]
        saved = self.store.save_report(date(2026, 11, 9), items, "sample.xlsx")
        self.assertEqual(saved["item_count"], 1)
        fetched = self.store.get_report(date(2026, 11, 9))
        self.assertEqual(fetched["items"], items)
        self.assertEqual(fetched["source_file_name"], "sample.xlsx")

    def test_get_report_missing_date_returns_none(self):
        self.assertIsNone(self.store.get_report(date(2099, 1, 1)))

    def test_list_report_dates_sorted_and_latest(self):
        self.store.save_report(date(2026, 11, 6), [], "a.xlsx")
        self.store.save_report(date(2026, 11, 9), [], "b.xlsx")
        self.store.save_report(date(2026, 11, 4), [], "c.xlsx")
        self.assertEqual(self.store.list_report_dates(), [date(2026, 11, 4), date(2026, 11, 6), date(2026, 11, 9)])
        self.assertEqual(self.store.get_latest_report()["source_file_name"], "b.xlsx")

    def test_resaving_same_date_overwrites_only_that_date(self):
        self.store.save_report(date(2026, 11, 6), [{"code": "old"}], "a.xlsx")
        self.store.save_report(date(2026, 11, 9), [{"code": "keep"}], "b.xlsx")
        self.store.save_report(date(2026, 11, 6), [{"code": "new"}], "a2.xlsx")
        self.assertEqual(self.store.get_report(date(2026, 11, 6))["items"], [{"code": "new"}])
        self.assertEqual(self.store.get_report(date(2026, 11, 9))["items"], [{"code": "keep"}])  # untouched

    def test_raw_file_copied_when_source_path_given(self):
        src = self.tmp / "original.xlsx"
        src.write_bytes(b"fake xlsx bytes")
        self.store.save_report(date(2026, 11, 9), [], "original.xlsx", source_path=src)
        raw_copy = self.tmp / "raw" / "2026-11-09.xlsx"
        self.assertTrue(raw_copy.exists())
        self.assertEqual(raw_copy.read_bytes(), b"fake xlsx bytes")


class DispatchStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(_tmp_dir()))
        self.store = DispatchStore(store_dir=self.tmp)

    def _row(self, inv_date="2026-11-05", inv_no="1234", **overrides):
        base = {"inv_date": inv_date, "inv_no": inv_no, "customer": "ABC", "remarks": None}
        base.update(overrides)
        return base

    def test_new_rows_counted_as_new(self):
        counts = self.store.ingest_rows([self._row()], source_report_date="2026-11-09")
        self.assertEqual(counts, {"new": 1, "updated": 0, "unchanged": 0})
        self.assertEqual(len(self.store.list_all()), 1)

    def test_identical_reimport_is_unchanged(self):
        self.store.ingest_rows([self._row()], source_report_date="2026-11-09")
        counts = self.store.ingest_rows([self._row()], source_report_date="2026-11-10")
        self.assertEqual(counts, {"new": 0, "updated": 0, "unchanged": 1})

    def test_newer_report_updates_a_changed_row(self):
        self.store.ingest_rows([self._row(remarks=None)], source_report_date="2026-11-09")
        counts = self.store.ingest_rows([self._row(remarks="Delivered")], source_report_date="2026-11-10")
        self.assertEqual(counts["updated"], 1)
        self.assertEqual(self.store.list_all()[0]["remarks"], "Delivered")

    def test_older_report_never_clobbers_newer_data(self):
        self.store.ingest_rows([self._row(remarks="Delivered")], source_report_date="2026-11-10")
        # a backfill / out-of-order re-import of an OLDER report, with stale content for the same row
        counts = self.store.ingest_rows([self._row(remarks=None)], source_report_date="2026-11-06")
        self.assertEqual(counts["updated"], 0)
        self.assertEqual(self.store.list_all()[0]["remarks"], "Delivered")  # newer content preserved

    def test_ingestion_order_independent_final_state(self):
        rows_day1 = [self._row(inv_no="1", remarks="A")]
        rows_day2 = [self._row(inv_no="1", remarks="B")]

        store_forward = DispatchStore(store_dir=self.tmp / "forward")
        store_forward.ingest_rows(rows_day1, source_report_date="2026-11-04")
        store_forward.ingest_rows(rows_day2, source_report_date="2026-11-06")

        store_backward = DispatchStore(store_dir=self.tmp / "backward")
        store_backward.ingest_rows(rows_day2, source_report_date="2026-11-06")
        store_backward.ingest_rows(rows_day1, source_report_date="2026-11-04")

        self.assertEqual(store_forward.list_all()[0]["remarks"], store_backward.list_all()[0]["remarks"])
        self.assertEqual(store_forward.list_all()[0]["remarks"], "B")  # the chronologically-newer content wins either way

    def test_persists_to_disk_and_reloads(self):
        self.store.ingest_rows([self._row()], source_report_date="2026-11-09")
        reloaded = DispatchStore(store_dir=self.tmp)
        self.assertEqual(len(reloaded.list_all()), 1)


class FreshnessTests(unittest.TestCase):
    def test_fresh_report_is_ok(self):
        now = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)
        result = freshness.compute_freshness(date(2026, 11, 10), now=now)
        self.assertEqual(result["status"], freshness.OK)

    def test_report_over_24h_old_is_amber(self):
        now = datetime(2026, 11, 11, 10, 0, tzinfo=timezone.utc)  # >24h past 2026-11-10 midnight
        result = freshness.compute_freshness(date(2026, 11, 10), now=now)
        self.assertEqual(result["status"], freshness.AMBER)

    def test_report_over_7days_old_is_red(self):
        now = datetime(2026, 11, 10, 0, 0, tzinfo=timezone.utc) + timedelta(days=8)
        result = freshness.compute_freshness(date(2026, 11, 2), now=now)
        self.assertEqual(result["status"], freshness.RED)

    def test_label_includes_report_date(self):
        result = freshness.compute_freshness(date(2026, 11, 10), now=datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc))
        self.assertIn("2026-11-10", result["label"])

    def test_no_report_freshness_never_fabricates_a_date(self):
        result = freshness.no_report_freshness()
        self.assertIsNone(result["report_date"])
        self.assertEqual(result["status"], "unavailable")


def _tmp_dir():
    import tempfile
    from contextlib import contextmanager

    @contextmanager
    def _cm():
        with tempfile.TemporaryDirectory() as d:
            yield d
    return _cm()


class IngestionTests(unittest.TestCase):
    """End-to-end ingest_report(), with Tally access replaced by a plain
    in-memory stock_item_master fixture so the real TallyHistoricalStore
    file is never touched (Tally stays read-only everywhere else too)."""

    TALLY_RECORDS = [
        {"data": {"name": "OMEGA 77 5KG STD", "parent": "OMEGA"}},
        {"data": {"name": "OMEGA 89 5KG NLGI2", "parent": "OMEGA Grease"}},
        {"data": {"name": "OMEGA 89 1KG NLGI2", "parent": "OMEGA Grease"}},
        {"data": {"name": "VELPLEX CSHT 2 18KG", "parent": "VELPLEX"}},
        {"data": {"name": "TLV JA3-16 15MM", "parent": "TLV Traps"}},
    ]

    def setUp(self):
        self.tmp = Path(self.enterContext(_tmp_dir()))
        self.path = self.tmp / "sample.xlsx"
        _build_sample_workbook(self.path)

        store_mod._STORE = StockReportStore(store_dir=self.tmp / "stores")
        dispatch_store_mod._STORE = DispatchStore(store_dir=self.tmp / "stores")
        self.addCleanup(store_mod.reset_stock_report_store)
        self.addCleanup(dispatch_store_mod.reset_dispatch_store)

        fake_tally_store = _FakeTallyStore(self.TALLY_RECORDS)
        p2 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=fake_tally_store)
        p2.start()
        self.addCleanup(p2.stop)
        # ingestion.py imports load_overrides by name, so the real
        # reference/stock_manager_item_mapping.json (whose own entries
        # happen to collide with this test's toy "TLV JA3-16 15mm"
        # label) must be patched out at ITS import site, not item_mapping's.
        p3 = patch("agent_core.stock_manager_reports.ingestion.load_overrides", return_value={})
        p3.start()
        self.addCleanup(p3.stop)

    def test_ingest_report_end_to_end(self):
        result = ingestion.ingest_report(str(self.path), uploaded_by="desk4")
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["report_date"], "2026-11-09")
        self.assertEqual(result["stock_item_count"], 5)
        self.assertEqual(result["stock_unresolved_count"], 0)  # every synthetic item matches the fixture
        self.assertEqual(result["dispatch_rows_in_report"], 4)
        self.assertEqual(result["dispatch_needs_review"], 1)

        saved = store_mod.get_stock_report_store().get_report(date(2026, 11, 9))
        omega = next(i for i in saved["items"] if i["code"] == "77")
        self.assertEqual(omega["tally_item_name"], "OMEGA 77 5KG STD")
        self.assertEqual(omega["business_unit"], "OMEGA")
        self.assertFalse(omega["is_service_item"])

        dispatch_rows = dispatch_store_mod.get_dispatch_store().list_all()
        self.assertEqual(len(dispatch_rows), 4)

    def test_ingest_report_rejects_bad_format_without_writing_anything(self):
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].title = "SomethingElseEntirely"
        wb["SomethingElseEntirely"].cell(row=3, column=6, value="Not Bal. Qty")
        wb.save(self.path)
        with self.assertRaises(StockManagerFormatError):
            ingestion.ingest_report(str(self.path))
        self.assertEqual(store_mod.get_stock_report_store().list_report_dates(), [])
        self.assertEqual(dispatch_store_mod.get_dispatch_store().list_all(), [])

    def test_ingest_report_tolerates_renamed_stock_sheet(self):
        # End-to-end regression for the 2026-11-26 fastapi_task.log
        # incident — a renamed-but-otherwise-valid Stock sheet must
        # ingest normally (with a warning logged), never crash the
        # whole ingestion with a bare "Worksheet named 'Stock' not found".
        wb = openpyxl.load_workbook(self.path)
        wb["Stock"].title = "StockRenamed"
        wb.save(self.path)
        with self.assertLogs("agent_core.stock_manager_reports.validation", level="WARNING"):
            result = ingestion.ingest_report(str(self.path))
        self.assertEqual(str(result["report_date"]), "2026-11-09")
        self.assertEqual(store_mod.get_stock_report_store().list_report_dates(), [date(2026, 11, 9)])

    def test_reimporting_same_report_is_idempotent(self):
        first = ingestion.ingest_report(str(self.path))
        second = ingestion.ingest_report(str(self.path))
        self.assertEqual(first["report_date"], second["report_date"])
        self.assertEqual(second["dispatch_new"], 0)
        self.assertEqual(second["dispatch_unchanged"], 4)
        self.assertEqual(store_mod.get_stock_report_store().list_report_dates(), [date(2026, 11, 9)])


class _FakeTallyStore:
    def __init__(self, records):
        self._records = records

    def list_all(self, entity_type=None):
        return self._records


if __name__ == "__main__":
    unittest.main()
