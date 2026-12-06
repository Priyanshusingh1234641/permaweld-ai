"""Guard: nothing may read a spreadsheet except the stock manager's report.

Owner instruction, 2026-12-06:

    Allowed data sources from now on, nothing else:
      (1) live Tally sync, (2) Manju's daily stock/dispatch Excel email report.
    ...
    Guard test: a test that fails if any code path reads an Excel/CSV file
    other than Manju's report.

HOW THIS GUARDS, and why it is a RUNTIME guard rather than a grep.

A grep over the source finds a string; it cannot tell a live read from a
comment, a dead legacy script, or a path built at runtime. So this patches
the four functions that are the ONLY ways a spreadsheet gets opened in
this codebase — `pandas.read_excel`, `pandas.ExcelFile`, `pandas.read_csv`
and `openpyxl.load_workbook` — to raise on any path outside the allowlist,
then actually EXERCISES the real business code paths. A read from anywhere
unexpected fails the test with the offending path named, whether it came
from a module this file knows about or not.

WHAT IS ALLOWED, and nothing else:
  * the stock manager's daily report — the workbook itself under
    data/incoming/stock_manager/, and the audit copies the ingestion keeps
    under data/stock_manager_reports/raw/;
  * the desk INPUT surfaces the owner explicitly chose to keep on
    2026-12-06, because they hold data Tally does not have and Manju's
    report does not either: the tender register and tender submissions,
    the Data Entry stock-entry book, and desk3's payment-update book;
  * anything inside a pytest temp directory, so a test may build its own
    fixture workbook.

WHAT IS NOT, and is the point of this test: the old sales / billing /
accounts / outstanding / stock registers and the manual Tally exports.
Those were archived out of the repository on 2026-12-06 (see
reference/EXCEL_REMOVAL_INVENTORY.md for the path), and this test is what
stops a future change quietly reintroducing a read of one.

HERMETIC: no network, no Tally, no Claude, no live service. The business
code is exercised against whatever local data exists; several paths
legitimately return "not available" on a machine with no synced data, and
that is fine — the assertion is about WHICH FILES were read, not about the
figures.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import openpyxl  # noqa: E402
import pandas as pd  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

# Populate the environment from .env, additively.
#
# This is NOT a convenience. TALLY_COMPANIES only reaches os.environ when
# some module whose import calls load_dotenv() happens to be imported
# first, so `utils.tally_company.get_target_companies()` returns the real
# three companies or an empty list purely as a function of import order.
# That fragility predates this file, but this file perturbs the order and
# would otherwise leave later test files worse off — reproduced on
# 2026-12-06, where test_smart_phase9_alert_lifecycle passed alone and
# failed after this one, because its outstanding observer silently saw no
# configured company.
#
# load_dotenv() only ADDS variables and never overrides one already set,
# so this can only make the environment more complete, never less. Two
# earlier attempts that scoped it per-test (patch.dict, and reading .env
# without applying it) both made things worse — patch.dict actively
# DELETED TALLY_COMPANIES on exit whenever it had not been set at setUp.
load_dotenv(REPO_ROOT / ".env")

class RealConfigMixin:
    """Resets smart_accounts' process-wide caches around every test here.

    This file exercises the REAL code paths, which populates module-level
    caches that outlive it. Two earlier attempts to ALSO pin the real
    Tally company configuration here were both withdrawn because each
    leaked into other test files, and the leak was worse than the gap:

      * patch.dict(os.environ, ...) restores os.environ to its state at
        setUp, so it DELETED TALLY_COMPANIES whenever the module whose
        import calls load_dotenv had not run yet — permanently, since
        load_dotenv does not run twice;
      * reading .env here and skipping without it made the suite's result
        depend on a developer's local file.

    Both were caught the same way: test_smart_phase9_alert_lifecycle
    passed alone and failed after this file.

    The company configuration is not needed for what this file asserts.
    Without it the bill lookups return "not available" early, which is
    itself a correct path worth exercising, and every other code path
    here (the analytics loaders, the SQL tool, smart_accounts, the
    outstanding intelligence service, collections, OutstandingAgent)
    still runs in full and would still catch a stray spreadsheet read.
    The real-company behaviour is verified instead by the golden eval and
    by the live verification, both of which run with the real config."""

    def setUp(self):
        import smart_accounts

        smart_accounts.reset_outstanding_cache()
        self.addCleanup(smart_accounts.reset_outstanding_cache)
        try:
            from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
                reset_outstanding_intelligence_cache,
            )

            reset_outstanding_intelligence_cache()
            self.addCleanup(reset_outstanding_intelligence_cache)
        except Exception:  # noqa: BLE001 — the cache is an optimisation, not a dependency
            pass


# ---------------------------------------------------------------------------
# The allowlist
# ---------------------------------------------------------------------------
STOCK_MANAGER_DIRS: tuple[Path, ...] = (
    REPO_ROOT / "data" / "incoming" / "stock_manager",
    REPO_ROOT / "data" / "stock_manager_reports",
)

# Desk input surfaces the owner chose to KEEP (2026-12-06). Each holds
# data that exists in neither Tally nor the stock manager's report, so
# removing it would delete the only copy. Listed file by file rather than
# by directory, so a NEW spreadsheet appearing beside one of them still
# trips this test and forces a deliberate decision.
KEPT_DESK_INPUT_FILES: tuple[Path, ...] = (
    REPO_ROOT / "data" / "desk2_tender" / "tender_data.xlsx",
    REPO_ROOT / "data" / "desk2_tender" / "tender_data2024-25.xlsx",
    REPO_ROOT / "data" / "desk2_tender" / "tender_submissions.xlsx",
    REPO_ROOT / "data" / "stock" / "stock_entries.xlsx",
    REPO_ROOT / "data" / "desk3_accounts" / "outstanding_entries.xlsx",
)

# Files that must NOT exist in the repository any more. Archived, never
# deleted — see reference/EXCEL_REMOVAL_INVENTORY.md.
ARCHIVED_FILES: tuple[Path, ...] = (
    REPO_ROOT / "data" / "desk1_sales" / "sales_data.xlsx",
    REPO_ROOT / "data" / "desk3_accounts" / "billing_data.xlsx",
    REPO_ROOT / "data" / "desk3_accounts" / "billing_data2024-25.xlsx",
    REPO_ROOT / "data" / "desk3_accounts" / "accounts_data.xlsx",
    REPO_ROOT / "data" / "desk3_accounts" / "outstanding_data.xlsx",
    REPO_ROOT / "data" / "stock" / "stock_data.xlsx",
    REPO_ROOT / "data" / "tally_exports" / "tally_sales.xlsx",
    REPO_ROOT / "stock_debug.csv",
)


class DisallowedSpreadsheetRead(AssertionError):
    """Raised the moment a code path opens a spreadsheet it may not."""


def _is_allowed(path_like: object) -> bool:
    """A non-path argument (a file handle, a BytesIO of an upload the user
    just posted, a URL) is allowed: this guard is about reading FILES ON
    DISK that are supposed to be gone. An uploaded workbook never touches
    the archived registers."""
    if not isinstance(path_like, (str, Path)):
        return True
    try:
        resolved = Path(path_like).resolve()
    except (OSError, ValueError):
        return True
    text = str(resolved).replace("\\", "/").lower()
    # A test's own temp fixture.
    if "/temp/" in text or "/tmp/" in text or "pytest-" in text:
        return True
    for allowed_dir in STOCK_MANAGER_DIRS:
        try:
            resolved.relative_to(allowed_dir.resolve())
            return True
        except ValueError:
            continue
    return any(resolved == kept.resolve() for kept in KEPT_DESK_INPUT_FILES)


class SpreadsheetReadGuard:
    """Context manager that records and blocks disallowed reads."""

    def __init__(self) -> None:
        self.violations: list[str] = []
        self._patches: list = []

    def _wrap(self, original, label: str):
        def guarded(path_like=None, *args, **kwargs):
            target = path_like if path_like is not None else kwargs.get("io") or kwargs.get("filename")
            if not _is_allowed(target):
                self.violations.append(f"{label}({target!r})")
                raise DisallowedSpreadsheetRead(
                    f"{label} tried to read {target!r}, which is not the stock manager's report "
                    "and not a kept desk input file. Allowed sources are the live Tally sync and "
                    "Manju's daily stock/dispatch report only."
                )
            return original(path_like, *args, **kwargs) if path_like is not None else original(*args, **kwargs)

        return guarded

    def __enter__(self) -> "SpreadsheetReadGuard":
        targets = [
            ("pandas.read_excel", pd.read_excel, "pandas.read_excel"),
            ("pandas.ExcelFile", pd.ExcelFile, "pandas.ExcelFile"),
            ("pandas.read_csv", pd.read_csv, "pandas.read_csv"),
            ("openpyxl.load_workbook", openpyxl.load_workbook, "openpyxl.load_workbook"),
        ]
        for dotted, original, label in targets:
            p = patch(dotted, self._wrap(original, label))
            p.start()
            self._patches.append(p)
        # openpyxl.reader.excel.load_workbook is what `from openpyxl import
        # load_workbook` resolves to in a module that imported it directly,
        # so patching only the package attribute would miss those callers.
        import openpyxl.reader.excel as _reader

        p = patch.object(_reader, "load_workbook", self._wrap(_reader.load_workbook, "openpyxl.load_workbook"))
        p.start()
        self._patches.append(p)
        return self

    def __exit__(self, *exc_info) -> None:
        for p in reversed(self._patches):
            p.stop()


class TestArchivedFilesAreGone(unittest.TestCase):
    def test_the_old_registers_are_no_longer_in_the_repository(self):
        """Archived, not deleted — but they must not be readable from
        here, or a forgotten code path would silently keep working off
        month-old data (exactly what happened with outstanding_data.xlsx,
        which was archived on 2026-11-05 and still being 'read' — and
        silently returning empty — for a month afterwards)."""
        still_present = [str(p.relative_to(REPO_ROOT)) for p in ARCHIVED_FILES if p.exists()]
        self.assertEqual(
            still_present, [],
            "These should have been moved to the dated archive outside data/ "
            f"(see reference/EXCEL_REMOVAL_INVENTORY.md): {still_present}",
        )

    def test_the_archive_directory_inside_data_is_gone_too(self):
        """data/_archive_excel/ was the old in-tree archive. Moved out on
        2026-12-06 so nothing under data/ can reach an old register."""
        self.assertFalse((REPO_ROOT / "data" / "_archive_excel").exists())


class TestOutstandingReadsNoSpreadsheet(RealConfigMixin, unittest.TestCase):
    """The headline requirement: outstanding, everywhere, from Tally only.

    These exercise the REAL code paths against whatever local data
    exists, which means they populate smart_accounts' module-level
    caches. Those caches are process-wide and outlive this file, so they
    are reset around every test here — without that, this file leaves
    the real 84-bill Tally snapshot cached and a later file's alert test
    silently sees different data than it did running alone (reproduced
    exactly that way on 2026-12-06:
    test_smart_phase9_alert_lifecycle passed alone and failed after
    this file)."""


    def test_the_bill_snapshot_reads_no_spreadsheet(self):
        from agent_core.tally_history.bills_current import current_payables, current_receivables

        with SpreadsheetReadGuard() as guard:
            current_receivables()
            current_payables()
        self.assertEqual(guard.violations, [])

    def test_smart_accounts_outstanding_reads_no_spreadsheet(self):
        import smart_accounts

        smart_accounts.reset_outstanding_cache()
        with SpreadsheetReadGuard() as guard:
            smart_accounts.load_outstanding()
            smart_accounts.calculate_outstanding_analysis()
        self.assertEqual(guard.violations, [])

    def test_the_excel_outstanding_loader_no_longer_exists(self):
        import smart_accounts

        self.assertFalse(
            hasattr(smart_accounts, "_load_outstanding_from_excel"),
            "smart_accounts._load_outstanding_from_excel() was deleted on 2026-12-06; "
            "re-adding it would reintroduce the Excel fallback the owner removed.",
        )

    def test_outstanding_freshness_cites_tally_never_a_file(self):
        from agent_core.llm.tools import _outstanding_freshness

        with SpreadsheetReadGuard() as guard:
            freshness = _outstanding_freshness()
        self.assertEqual(guard.violations, [])
        self.assertEqual(freshness["source_id"], "tally_bills_receivable")
        self.assertIn(freshness["status"], {"TALLY", "NOT_AVAILABLE"})

    def test_outstanding_intelligence_reads_no_spreadsheet(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
            get_current_outstanding_intelligence,
            reset_outstanding_intelligence_cache,
        )

        reset_outstanding_intelligence_cache()
        with SpreadsheetReadGuard() as guard:
            get_current_outstanding_intelligence("md")
        self.assertEqual(guard.violations, [])

    def test_collections_cash_visibility_reads_no_spreadsheet(self):
        from agent_core.collection_intelligence.cash_visibility import compute_near_term_cash_visibility
        from agent_core.quotation_followup.report_date import today_ist

        with SpreadsheetReadGuard() as guard:
            compute_near_term_cash_visibility(today_ist())
        self.assertEqual(guard.violations, [])

    def test_the_outstanding_agent_reads_no_spreadsheet(self):
        import smart_accounts
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        smart_accounts.reset_outstanding_cache()
        with SpreadsheetReadGuard() as guard:
            OutstandingAgent().run(AgentContext(trigger="test", user_role="md", input_data={}))
        self.assertEqual(guard.violations, [])

    def test_the_not_available_path_reports_honestly_instead_of_crashing(self):
        """Owner requirement 3 — when Tally has nothing, say so. Found by
        this very guard on 2026-12-06: OutstandingAgent._build_summary()
        formatted total_outstanding unconditionally and raised TypeError
        on None, so the honest "not available" state crashed the agent."""
        import smart_accounts
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        unavailable = {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "Tally has no bill-wise outstanding data for the current company.",
            "total_outstanding": None, "od_limit": 0, "od_pct": None, "od_free": None,
            "critical_amount": None, "critical_count": None, "overdue_count": None,
            "top_outstanding": [], "aging": {}, "ageing_available": False,
        }
        smart_accounts.reset_outstanding_cache()
        with patch("smart_accounts.calculate_outstanding_analysis", return_value=unavailable), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()):
            result = OutstandingAgent().run(AgentContext(trigger="test", user_role="md", input_data={}))
        summary = result.summary if hasattr(result, "summary") else result["summary"]
        self.assertIn("not available", summary.lower())
        self.assertNotIn("Rs None", summary)


class TestPermabotOutstandingReadsNoSpreadsheet(RealConfigMixin, unittest.TestCase):

    def test_the_analytics_store_rebuild_loaders_read_no_spreadsheet(self):
        """Every loader behind the outstanding/payable tables. The tender
        loader is deliberately NOT exercised here — it reads the kept
        tender register, which the guard allows."""
        from agent_core.analytics_store import loaders

        with SpreadsheetReadGuard() as guard:
            loaders.load_outstanding()
            loaders.load_payable()
            loaders.load_ledger_outstanding()
            loaders.load_customers()
            loaders.load_suppliers()
            loaders.load_products()
        self.assertEqual(guard.violations, [])

    def test_the_sql_tool_reads_no_spreadsheet(self):
        from agent_core.analytics_store.sql_tool import run_analytics_sql

        with SpreadsheetReadGuard() as guard:
            result = run_analytics_sql(
                "SELECT SUM(amount_pending) AS total FROM v_outstanding_bills", purpose="guard test"
            )
        self.assertEqual(guard.violations, [])
        self.assertIn(result["status"], {"success", "query_error"})


class TestStockAndSalesCiteNoArchivedFile(RealConfigMixin, unittest.TestCase):

    def test_stock_freshness_cites_an_allowed_source(self):
        from agent_core.llm.tools import _stock_freshness

        freshness = _stock_freshness()
        self.assertIn(freshness["source_id"], {"stock_manager_report", "tally_stock"})

    def test_sales_freshness_cites_tally_or_reports_unavailable(self):
        from agent_core.llm.tools import _sales_freshness

        freshness = _sales_freshness()
        self.assertEqual(freshness["source_id"], "tally_sales")
        self.assertIn(freshness["status"], {"TALLY", "NOT_AVAILABLE"})


class TestTheGuardItselfWorks(unittest.TestCase):
    """A guard that cannot fail is not a guard. These prove it catches a
    disallowed read and permits an allowed one."""

    def test_a_disallowed_read_is_caught(self):
        with SpreadsheetReadGuard() as guard:
            with self.assertRaises(DisallowedSpreadsheetRead):
                pd.read_excel(str(REPO_ROOT / "data" / "desk1_sales" / "sales_data.xlsx"))
        self.assertEqual(len(guard.violations), 1)
        self.assertIn("sales_data.xlsx", guard.violations[0])

    def test_a_disallowed_csv_read_is_caught(self):
        with SpreadsheetReadGuard() as guard:
            with self.assertRaises(DisallowedSpreadsheetRead):
                pd.read_csv(str(REPO_ROOT / "stock_debug.csv"))
        self.assertEqual(len(guard.violations), 1)

    def test_the_stock_manager_report_is_allowed(self):
        self.assertTrue(_is_allowed(str(REPO_ROOT / "data" / "stock_manager_reports" / "raw" / "2026-12-04.xlsx")))
        self.assertTrue(_is_allowed(str(REPO_ROOT / "data" / "incoming" / "stock_manager" / "anything.xlsx")))

    def test_the_kept_desk_input_files_are_allowed(self):
        for kept in KEPT_DESK_INPUT_FILES:
            with self.subTest(file=kept.name):
                self.assertTrue(_is_allowed(str(kept)))

    def test_an_archived_register_is_not_allowed(self):
        for archived in ARCHIVED_FILES:
            with self.subTest(file=archived.name):
                self.assertFalse(_is_allowed(str(archived)))

    def test_a_new_spreadsheet_beside_a_kept_file_is_not_allowed(self):
        """The kept list is file-by-file on purpose — a new workbook
        appearing in the same folder must force a deliberate decision,
        not inherit permission from its neighbour."""
        self.assertFalse(_is_allowed(str(REPO_ROOT / "data" / "desk2_tender" / "some_new_register.xlsx")))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
