"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: the watched
folder poller (scripts/stock_manager_folder_watcher.py).

Every test uses its own tmp_path "watch folder" and state/store
directories — never the real data/incoming/stock_manager/ or
data/stock_manager_reports/.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import openpyxl

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.stock_manager_reports import dispatch_store as dispatch_store_mod
from agent_core.stock_manager_reports import store as store_mod
from agent_core.stock_manager_reports.dispatch_store import DispatchStore
from agent_core.stock_manager_reports.store import StockReportStore
from agent_core.stock_manager_reports.validation import EXPECTED_DISPATCH_COLUMNS
from scripts import stock_manager_folder_watcher as watcher


def _build_valid_workbook(path: Path, report_date: str = "09-11-2026") -> None:
    wb = openpyxl.Workbook()
    stock_ws = wb.active
    stock_ws.title = "Stock"
    stock_ws.cell(row=2, column=1, value=f"STOCK LIST on {report_date}")
    header = ["Product", "Pack", "Grade", "Qty", "Dispatch", "Bal. Qty"] * 2 + ["Product", "Size", "Qty", "Dispatch", "Bal. Qty"]
    for i, h in enumerate(header, start=1):
        stock_ws.cell(row=3, column=i, value=h)
    stock_ws.cell(row=4, column=1, value="OMEGA")
    stock_ws.cell(row=5, column=1, value="77")
    stock_ws.cell(row=5, column=4, value=10)
    stock_ws.cell(row=5, column=6, value=7)

    dispatch_ws = wb.create_sheet("Billing & Dispatch 26-2027")
    for i, h in enumerate(EXPECTED_DISPATCH_COLUMNS, start=1):
        dispatch_ws.cell(row=1, column=i, value=h)
    wb.save(path)


def _build_bad_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.active.title = "NotStock"
    wb.save(path)


class FolderWatcherTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.watch_dir = self.tmp / "incoming"
        self.watch_dir.mkdir()
        self.state_file = self.tmp / "state.json"

        store_mod._STORE = StockReportStore(store_dir=self.tmp / "stores")
        dispatch_store_mod._STORE = DispatchStore(store_dir=self.tmp / "stores")
        self.addCleanup(store_mod.reset_stock_report_store)
        self.addCleanup(dispatch_store_mod.reset_dispatch_store)

        p1 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=_FakeTallyStore())
        p1.start()
        self.addCleanup(p1.stop)
        p2 = patch("agent_core.stock_manager_reports.ingestion.load_overrides", return_value={})
        p2.start()
        self.addCleanup(p2.stop)

    def test_ingests_a_new_valid_file(self):
        _build_valid_workbook(self.watch_dir / "report1.xlsx")
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(len(summary["ingested"]), 1)
        self.assertEqual(summary["ingested"][0]["report_date"], "2026-11-09")
        self.assertEqual(store_mod.get_stock_report_store().list_report_dates(), [date(2026, 11, 9)])

    def test_second_run_skips_unchanged_file(self):
        path = self.watch_dir / "report1.xlsx"
        _build_valid_workbook(path)
        watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(summary["ingested"], [])
        self.assertEqual(summary["skipped"], ["report1.xlsx"])

    def test_modified_file_is_reingested(self):
        path = self.watch_dir / "report1.xlsx"
        _build_valid_workbook(path, report_date="09-11-2026")
        watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)

        import time
        time.sleep(0.01)
        _build_valid_workbook(path, report_date="10-11-2026")  # same file name, new content/date
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(len(summary["ingested"]), 1)
        self.assertEqual(summary["ingested"][0]["report_date"], "2026-11-10")

    def test_rejected_file_recorded_with_reason_and_not_retried_until_changed(self):
        path = self.watch_dir / "bad.xlsx"
        _build_bad_workbook(path)
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(len(summary["failed"]), 1)
        self.assertIn("Stock", summary["failed"][0]["reason"])

        summary2 = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(summary2["failed"], [])
        self.assertEqual(summary2["skipped"], ["bad.xlsx"])  # same bad file not re-validated every run

    def test_never_mutates_or_deletes_the_source_file(self):
        path = self.watch_dir / "report1.xlsx"
        _build_valid_workbook(path)
        original_bytes = path.read_bytes()
        watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertTrue(path.exists())
        self.assertEqual(path.read_bytes(), original_bytes)

    def test_excel_lock_file_is_ignored(self):
        _build_valid_workbook(self.watch_dir / "~$report1.xlsx")  # Excel's own open-file lock marker
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(summary["ingested"], [])
        self.assertEqual(summary["skipped"], [])
        self.assertEqual(summary["failed"], [])

    def test_empty_watch_dir_is_a_harmless_noop(self):
        summary = watcher.run_once(watch_dir=self.watch_dir, state_file=self.state_file)
        self.assertEqual(summary, {"ingested": [], "skipped": [], "failed": []})

    def test_missing_watch_dir_is_a_harmless_noop(self):
        summary = watcher.run_once(watch_dir=self.watch_dir / "does_not_exist", state_file=self.state_file)
        self.assertEqual(summary, {"ingested": [], "skipped": [], "failed": []})


class _FakeTallyStore:
    def list_all(self, entity_type=None):
        return [{"data": {"name": "OMEGA 77", "parent": "OMEGA"}}]


if __name__ == "__main__":
    unittest.main()
