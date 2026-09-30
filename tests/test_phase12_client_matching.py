"""Phase 12 regression test: client.py's customer-name matching must be an
exact, normalized match — never a substring match. A substring match was
confirmed live in this environment to silently over-merge distinct real
entities (e.g. "Demo Customer 18" merged with "Demo Customer 51
Technopack Limited - Unit II", overstating sales revenue by 2x). See
PHASE12_CUSTOMER_MATCHING_REVIEW.md for the full investigation.

Run with:
    python -m unittest tests.test_phase12_client_matching -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (REPO_ROOT, REPO_ROOT / "fastapi_service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import pandas as pd

from routers.client import _exact_match


class TestExactClientMatch(unittest.TestCase):
    def test_does_not_merge_a_name_that_is_a_substring_of_another(self):
        """The real, confirmed-live bug this fix closes."""
        series = pd.Series(["Demo Customer 18", "Demo Customer 04"])
        mask = _exact_match(series, "Demo Customer 18")
        self.assertEqual(mask.sum(), 1)
        self.assertTrue(mask.iloc[0])
        self.assertFalse(mask.iloc[1])

    def test_matches_the_longer_name_only_when_selected(self):
        series = pd.Series(["Demo Customer 18", "Demo Customer 04"])
        mask = _exact_match(series, "Demo Customer 04")
        self.assertEqual(mask.sum(), 1)
        self.assertTrue(mask.iloc[1])

    def test_is_case_insensitive(self):
        series = pd.Series(["Demo Customer 25"])
        mask = _exact_match(series, "Demo Customer 55 india pvt. ltd.,")
        self.assertTrue(mask.iloc[0])

    def test_ignores_leading_and_trailing_whitespace(self):
        series = pd.Series(["  Demo Customer 46  "])
        mask = _exact_match(series, "Demo Customer 46")
        self.assertTrue(mask.iloc[0])

    def test_does_not_match_a_real_branch_variant(self):
        """Confirmed live real data: 'Demo Customer 46' must not sweep in
        'Demo Customer 31' or 'Demo Customer 27'."""
        series = pd.Series(["Demo Customer 46", "Demo Customer 31", "Demo Customer 27"])
        mask = _exact_match(series, "Demo Customer 46")
        self.assertEqual(mask.sum(), 1)

    def test_no_match_returns_all_false(self):
        series = pd.Series(["Some Other Company"])
        mask = _exact_match(series, "Nonexistent Company")
        self.assertFalse(mask.any())

    def test_empty_series(self):
        series = pd.Series([], dtype=object)
        mask = _exact_match(series, "Anything")
        self.assertEqual(len(mask), 0)


class TestClientProfileIntegration(unittest.TestCase):
    """Exercises client_profile() against the real live data files (read-only)
    to confirm the fix holds end-to-end, not just at the helper-function level."""

    def test_manjushree_variants_are_no_longer_merged_in_real_data(self):
        from routers.client import client_profile

        base = client_profile("Demo Customer 18")
        unit2 = client_profile("Demo Customer 04")
        # Robust to future data changes: every sales_history row returned
        # for a query must carry exactly that queried client_name — not a
        # sibling variant. This is what "no over-merge" actually means,
        # independent of whatever the real rupee figures happen to be today.
        base_names = {row.get("client_name") for row in base["sales_history"]}
        unit2_names = {row.get("client_name") for row in unit2["sales_history"]}
        if base_names:
            self.assertEqual(base_names, {"Demo Customer 18"})
        if unit2_names:
            self.assertEqual(unit2_names, {"Demo Customer 04"})


if __name__ == "__main__":
    unittest.main()
