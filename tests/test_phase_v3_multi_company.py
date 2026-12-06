"""MASTER TASK v3 — multi-company support (owner decision, 2026-11-04).

TALLY_COMPANIES (an ordered JSON list) replaces the single TALLY_COMPANY
string as the preferred config; TALLY_COMPANY stays as an automatic
single-entry fallback (see tests/test_phase_v3_company_guard.py, every
one of which keeps passing unchanged against this file's own module).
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

from utils.tally_company import (
    CompanyMismatchError,
    get_company_period,
    get_default_target_company,
    get_target_company,
    get_target_companies,
    verify_target_company,
)

_TWO_COMPANIES = json.dumps([
    {"name": "Permaweld Private Limited (from 1-Apr-24)", "from": "2024-04-01", "to": "2025-07-23"},
    {"name": "Permaweld Private Limited 2025-2026", "from": "2025-04-01", "to": "2027-03-31"},
])


class TestGetTargetCompanies(unittest.TestCase):
    def test_parses_the_ordered_json_list(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            companies = get_target_companies()
        self.assertEqual(len(companies), 2)
        self.assertEqual(companies[0]["name"], "Permaweld Private Limited (from 1-Apr-24)")
        self.assertEqual(companies[1]["name"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(companies[0]["from"], "2024-04-01")
        self.assertEqual(companies[0]["to"], "2025-07-23")

    def test_falls_back_to_single_tally_company_as_a_one_entry_list(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Solo Co"}, clear=False):
            with patch.dict("os.environ", {}, clear=False):
                import os
                os.environ.pop("TALLY_COMPANIES", None)
                companies = get_target_companies()
        self.assertEqual(companies, [{"name": "Solo Co", "from": None, "to": None}])

    def test_invalid_json_is_treated_as_unconfigured_not_a_crash(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": "not valid json {{{"}, clear=False):
            companies = get_target_companies()
        self.assertEqual(companies, [])

    def test_a_non_list_json_value_is_treated_as_unconfigured(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": '{"name": "X"}'}, clear=False):
            companies = get_target_companies()
        self.assertEqual(companies, [])

    def test_nothing_configured_returns_empty_list(self):
        import os
        with patch.dict("os.environ", {}, clear=False):
            os.environ.pop("TALLY_COMPANIES", None)
            os.environ.pop("TALLY_COMPANY", None)
            companies = get_target_companies()
        self.assertEqual(companies, [])


class TestGetDefaultTargetCompany(unittest.TestCase):
    def test_default_is_the_last_entry_in_the_ordered_list(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            self.assertEqual(get_default_target_company(), "Permaweld Private Limited 2025-2026")

    def test_get_target_company_is_an_alias_for_the_default(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            self.assertEqual(get_target_company(), get_default_target_company())

    def test_none_when_nothing_configured(self):
        import os
        with patch.dict("os.environ", {}, clear=False):
            os.environ.pop("TALLY_COMPANIES", None)
            os.environ.pop("TALLY_COMPANY", None)
            self.assertIsNone(get_default_target_company())


class TestGetCompanyPeriod(unittest.TestCase):
    def test_returns_the_configured_period_for_a_known_company(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            frm, to = get_company_period("Permaweld Private Limited (from 1-Apr-24)")
        self.assertEqual(frm, "2024-04-01")
        self.assertEqual(to, "2025-07-23")

    def test_matching_is_whitespace_and_case_insensitive(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            frm, to = get_company_period("  permaweld private limited 2025-2026  ")
        self.assertEqual(frm, "2025-04-01")

    def test_unknown_company_returns_none_none(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            frm, to = get_company_period("Some Other Co")
        self.assertIsNone(frm)
        self.assertIsNone(to)


class TestVerifyTargetCompanyAcceptsAnyConfiguredCompany(unittest.TestCase):
    def test_matches_the_first_configured_company(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            actual = verify_target_company(lambda: "Permaweld Private Limited (from 1-Apr-24)")
        self.assertEqual(actual, "Permaweld Private Limited (from 1-Apr-24)")

    def test_matches_the_second_default_configured_company(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            actual = verify_target_company(lambda: "Permaweld Private Limited 2025-2026")
        self.assertEqual(actual, "Permaweld Private Limited 2025-2026")

    def test_a_company_not_in_the_list_still_raises(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: "Some Unrelated Company")
        self.assertEqual(ctx.exception.actual, "Some Unrelated Company")
        self.assertEqual(
            set(ctx.exception.configured_companies),
            {"Permaweld Private Limited (from 1-Apr-24)", "Permaweld Private Limited 2025-2026"},
        )

    def test_configured_back_compat_field_joins_multiple_names(self):
        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: "Nope")
        self.assertIn("Permaweld Private Limited (from 1-Apr-24)", ctx.exception.configured)
        self.assertIn("Permaweld Private Limited 2025-2026", ctx.exception.configured)


class TestTargetCompanyContext(unittest.TestCase):
    """Real bug fix, 2026-12-06 — run_ingestion()/run_master_sync()/
    run_stock_and_outstanding_sync() each verify which company Tally is
    actually open as, but every individual fetch_*_live() call used to
    independently default back to .env's configured company regardless
    — confirmed live: a genuinely-open, still-valid, non-default
    company caused every fetch to silently return zero records (Tally
    rejected the mis-scoped request; the connector's own try/except
    turned that into an empty result, not a raised error).
    target_company_context() closes this gap without needing to thread
    a `company` parameter through every one of the ~15 fetch_*_live()
    functions."""

    def test_override_is_used_by_inject_current_company_when_active(self):
        from utils.tally_company import inject_current_company, target_company_context

        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Default Co"}, clear=False):
            with target_company_context("Some Other Open Co"):
                result = inject_current_company(xml)
        self.assertIn("Some Other Open Co", result)
        self.assertNotIn("Configured Default Co", result)

    def test_falls_back_to_the_configured_default_once_the_context_exits(self):
        from utils.tally_company import inject_current_company, target_company_context

        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Default Co"}, clear=False):
            with target_company_context("Some Other Open Co"):
                pass
            result = inject_current_company(xml)
        self.assertIn("Configured Default Co", result)
        self.assertNotIn("Some Other Open Co", result)

    def test_none_override_is_a_harmless_no_op(self):
        from utils.tally_company import inject_current_company, target_company_context

        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Default Co"}, clear=False):
            with target_company_context(None):
                result = inject_current_company(xml)
        self.assertIn("Configured Default Co", result)

    def test_an_explicit_company_argument_still_wins_over_the_active_context(self):
        """inject_current_company()'s own `company` parameter (e.g. a
        deliberate one-off historical-backfill call) must still take
        precedence over an ambient context override — never silently
        overridden by it."""
        from utils.tally_company import inject_current_company, target_company_context

        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with target_company_context("Context Co"):
            result = inject_current_company(xml, company="Explicit Co")
        self.assertIn("Explicit Co", result)
        self.assertNotIn("Context Co", result)

    def test_exception_inside_the_context_still_resets_the_override(self):
        from utils.tally_company import inject_current_company, target_company_context

        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Default Co"}, clear=False):
            with self.assertRaises(ValueError):
                with target_company_context("Some Other Open Co"):
                    raise ValueError("boom")
            result = inject_current_company(xml)
        self.assertIn("Configured Default Co", result)


class TestNonDefaultCompanyWarning(unittest.TestCase):
    def test_none_when_actual_matches_the_configured_default(self):
        from utils.tally_company import non_default_company_warning

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2026-27"}, clear=False):
            self.assertIsNone(non_default_company_warning("Permaweld Private Limited 2026-27"))

    def test_none_when_actual_matches_case_and_whitespace_insensitively(self):
        from utils.tally_company import non_default_company_warning

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2026-27"}, clear=False):
            self.assertIsNone(non_default_company_warning("  permaweld private limited   2026-27  "))

    def test_warning_when_actual_differs_from_the_configured_default(self):
        from utils.tally_company import non_default_company_warning

        with patch.dict("os.environ", {"TALLY_COMPANIES": _TWO_COMPANIES}, clear=False):
            warning = non_default_company_warning("Permaweld Private Limited (from 1-Apr-24)")
        self.assertIsNotNone(warning)
        self.assertIn("Permaweld Private Limited (from 1-Apr-24)", warning)
        self.assertIn("Permaweld Private Limited 2025-2026", warning)  # the configured default
        self.assertIn("NON_DEFAULT_COMPANY_OPEN", warning)

    def test_none_when_nothing_is_configured(self):
        from utils.tally_company import non_default_company_warning

        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(non_default_company_warning("Anything"))

    def test_none_when_actual_is_empty(self):
        from utils.tally_company import non_default_company_warning

        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Co"}, clear=False):
            self.assertIsNone(non_default_company_warning(None))
            self.assertIsNone(non_default_company_warning(""))


class TestIngestMasterBatchOverride(unittest.TestCase):
    """_ingest_master_batch()'s override_existing — master data is
    name-keyed, so a second company's version of a same-named ledger/
    group/stock-item would otherwise be silently discarded at insert
    time (never even transiently stored) rather than left as a
    resolvable duplicate."""

    def setUp(self):
        import tempfile
        from agent_core.tally_history.store import TallyHistoricalStore

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        patcher = patch("agent_core.tally_history.master_sync.get_tally_historical_store", return_value=self._store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_without_override_a_same_named_row_from_a_new_company_is_discarded(self):
        from agent_core.tally_history.master_sync import _ingest_master_batch

        _ingest_master_batch("ledger_master", [{"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "100.00"}], "Old Co")
        _ingest_master_batch("ledger_master", [{"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "999.00"}], "New Co")

        records = self._store.list_all("ledger_master")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["data"]["source_company"], "Old Co")
        self.assertEqual(records[0]["data"]["closing_balance"], "100.00")

    def test_with_override_the_new_companys_row_replaces_the_old_one(self):
        from agent_core.tally_history.master_sync import _ingest_master_batch

        _ingest_master_batch("ledger_master", [{"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "100.00"}], "Old Co")
        result = _ingest_master_batch(
            "ledger_master", [{"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "999.00"}], "New Co",
            override_existing=True,
        )

        records = self._store.list_all("ledger_master")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["data"]["source_company"], "New Co")
        self.assertEqual(records[0]["data"]["closing_balance"], "999.00")
        self.assertEqual(result["overridden"], 1)

    def test_override_never_touches_a_name_unique_to_the_old_company(self):
        from agent_core.tally_history.master_sync import _ingest_master_batch

        _ingest_master_batch("ledger_master", [
            {"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "100.00"},
            {"name": "OldOnly", "parent": "Sundry Debtors", "closing_balance": "50.00"},
        ], "Old Co")
        _ingest_master_batch(
            "ledger_master", [{"name": "Acme", "parent": "Sundry Debtors", "closing_balance": "999.00"}], "New Co",
            override_existing=True,
        )

        records = {r["data"]["name"]: r["data"] for r in self._store.list_all("ledger_master")}
        self.assertEqual(records["Acme"]["source_company"], "New Co")
        self.assertEqual(records["OldOnly"]["source_company"], "Old Co")

    def test_override_with_no_prior_conflict_reports_zero_overridden(self):
        from agent_core.tally_history.master_sync import _ingest_master_batch

        result = _ingest_master_batch(
            "ledger_master", [{"name": "Brand New", "parent": "Sundry Debtors", "closing_balance": "10.00"}], "New Co",
            override_existing=True,
        )
        self.assertEqual(result["overridden"], 0)
        self.assertEqual(result["records_added"], 1)


if __name__ == "__main__":
    unittest.main()
