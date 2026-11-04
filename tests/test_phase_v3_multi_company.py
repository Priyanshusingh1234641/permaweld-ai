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


if __name__ == "__main__":
    unittest.main()
