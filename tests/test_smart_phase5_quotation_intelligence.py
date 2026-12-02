"""Regression tests for Smart Features Phase 5 — Smart Quotation
Intelligence & Automation (SMART_PHASE5_IMPLEMENTATION_REPORT.md,
SMART_QUOTATION_ARCHITECTURE.md, QUOTATION_CALCULATION_RULES.md,
SMART_QUOTATION_DUPLICATE_DETECTION.md).

Duplicate-check and intelligence-summary logic is tested against a
synthetic, monkeypatched quote log (never the real data/quotations/
quote_log.json, and never written to) — quotation.py's _load_log() reads a
hardcoded absolute path with no injectable directory parameter (a
pre-existing architectural constraint, not something this phase changes),
so isolation is achieved by patching the function itself rather than by
pointing it at a temp directory (the pattern Phase 2-4's own stores use).
One additional real-data smoke test (skipped if the log file doesn't
exist) confirms both endpoints run cleanly against whatever real data is
present, read-only.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

QUOTE_LOG_PATH = REPO_ROOT / "data" / "quotations" / "quote_log.json"

SAMPLE_LOG = [
    {"quote_no": "Q-100/01/2026", "client_name": "ACME LTD", "client": "ACME LTD", "date": "2026-01-05", "grand_total": 118000, "created_at": "2026-01-05 10:00"},
    {"quote_no": "Q-101/01/2026", "client_name": "ACME LTD", "client": "ACME LTD", "date": "2026-01-05", "grand_total": 250000, "created_at": "2026-01-05 15:00"},
    {"quote_no": "Q-102/02/2026", "client_name": "BETA CORP", "client": "BETA CORP", "date": "2026-02-10", "grand_total": 118000, "created_at": "2026-02-10 09:00"},
]


class TestQuotationDuplicateCheck(unittest.TestCase):
    def test_no_match_returns_not_found(self):
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = check_duplicate_quotation(client_name="GAMMA INC", entry_date="2026-03-01", grand_total=0)
            self.assertFalse(result["found"])
            self.assertEqual(result["messages"], [])

    def test_same_client_same_date_is_flagged(self):
        """ACME LTD already has 2 quotations on 2026-01-05 — a same-day
        duplicate signal, mirroring the existing sales/billing/tender
        same-day check exactly."""
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = check_duplicate_quotation(client_name="ACME LTD", entry_date="2026-01-05", grand_total=0)
            self.assertTrue(result["found"])
            self.assertIn("2 quotation(s)", result["messages"][0])

    def test_same_client_same_amount_is_flagged(self):
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = check_duplicate_quotation(client_name="ACME LTD", entry_date="2026-06-01", grand_total=118000)
            self.assertTrue(result["found"])
            self.assertIn("matching amount", result["messages"][0])
            self.assertIn("Q-100/01/2026", result["messages"][0])

    def test_different_client_same_amount_is_not_flagged(self):
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = check_duplicate_quotation(client_name="GAMMA INC", entry_date="", grand_total=118000)
            self.assertFalse(result["found"])

    def test_never_blocks_never_modifies_the_log(self):
        """Advisory only — the function has no write path at all."""
        from routers.data_entry import check_duplicate_quotation

        log_copy = list(SAMPLE_LOG)
        with patch("routers.quotation._load_log", return_value=log_copy):
            check_duplicate_quotation(client_name="ACME LTD", entry_date="2026-01-05", grand_total=118000)
            self.assertEqual(log_copy, SAMPLE_LOG)

    def test_fails_open_on_any_error(self):
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", side_effect=RuntimeError("boom")):
            result = check_duplicate_quotation(client_name="ACME LTD", entry_date="2026-01-05")
            self.assertEqual(result, {"found": False, "messages": []})

    def test_empty_log_returns_not_found(self):
        from routers.data_entry import check_duplicate_quotation

        with patch("routers.quotation._load_log", return_value=[]):
            result = check_duplicate_quotation(client_name="ACME LTD", entry_date="2026-01-05")
            self.assertFalse(result["found"])

    @unittest.skipUnless(QUOTE_LOG_PATH.exists(), "real quote_log.json not present in this environment")
    def test_real_log_smoke_test(self):
        from routers.data_entry import check_duplicate_quotation

        result = check_duplicate_quotation(client_name="A Client That Should Not Exist Anywhere", entry_date="1999-01-01")
        self.assertEqual(result, {"found": False, "messages": []})


class TestQuotationIntelligenceSummary(unittest.TestCase):
    def test_total_and_recent_quotations(self):
        from routers.quotation import intelligence_summary

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = intelligence_summary()
            self.assertEqual(result["total_quotations"], 3)
            self.assertEqual(result["recent_quotations"][0]["quote_no"], "Q-102/02/2026")  # most recent created_at

    def test_draft_quotations_count_is_real_now_that_drafts_exist(self):
        """This phase adds a genuine draft-save step (POST /save, PUT
        /{quote_no}/save) — the old "DATA_NOT_AVAILABLE" honesty claim
        would now be a lie, since a real status field exists. SAMPLE_LOG
        predates that field entirely, so every entry here counts as 0
        drafts (not a draft, not fabricated either)."""
        from routers.quotation import intelligence_summary

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = intelligence_summary()
            self.assertEqual(result["draft_quotations"]["count"], 0)

    def test_draft_quotations_count_reflects_real_draft_status(self):
        from routers.quotation import intelligence_summary

        log_with_a_draft = [dict(e) for e in SAMPLE_LOG]
        log_with_a_draft[0]["status"] = "draft"
        with patch("routers.quotation._load_log", return_value=log_with_a_draft):
            result = intelligence_summary()
            self.assertEqual(result["draft_quotations"]["count"], 1)

    def test_possible_duplicate_groups_detected(self):
        from routers.quotation import intelligence_summary

        with patch("routers.quotation._load_log", return_value=SAMPLE_LOG):
            result = intelligence_summary()
            self.assertEqual(result["possible_duplicates"]["count"], 1)
            group = result["possible_duplicates"]["groups"][0]
            self.assertEqual(group["client"], "acme ltd")
            self.assertEqual(group["count"], 2)

    def test_no_duplicates_when_all_client_dates_are_unique(self):
        from routers.quotation import intelligence_summary

        unique_log = [
            {"quote_no": "Q-1", "client_name": "A", "date": "2026-01-01", "grand_total": 100, "created_at": "2026-01-01 10:00"},
            {"quote_no": "Q-2", "client_name": "B", "date": "2026-01-02", "grand_total": 200, "created_at": "2026-01-02 10:00"},
        ]
        with patch("routers.quotation._load_log", return_value=unique_log):
            result = intelligence_summary()
            self.assertEqual(result["possible_duplicates"]["count"], 0)

    def test_empty_log(self):
        from routers.quotation import intelligence_summary

        with patch("routers.quotation._load_log", return_value=[]):
            result = intelligence_summary()
            self.assertEqual(result["total_quotations"], 0)
            self.assertEqual(result["recent_quotations"], [])
            self.assertEqual(result["possible_duplicates"]["count"], 0)

    @unittest.skipUnless(QUOTE_LOG_PATH.exists(), "real quote_log.json not present in this environment")
    def test_real_log_smoke_test(self):
        from routers.quotation import intelligence_summary

        result = intelligence_summary()
        self.assertIsInstance(result["total_quotations"], int)
        self.assertGreaterEqual(result["total_quotations"], 0)


class TestDataAuthority(unittest.TestCase):
    def test_duplicate_check_reuses_load_log_not_a_second_store(self):
        """Structural guard: the duplicate-check function must call
        quotation.py's own _load_log, never open quote_log.json itself or
        maintain a parallel quotation index."""
        import inspect

        from routers.data_entry import check_duplicate_quotation

        source = inspect.getsource(check_duplicate_quotation)
        self.assertIn("_load_log", source)
        self.assertNotIn("open(", source)

    def test_intelligence_summary_reuses_load_log_not_a_second_store(self):
        import inspect

        from routers.quotation import intelligence_summary

        source = inspect.getsource(intelligence_summary)
        self.assertIn("_load_log()", source)


if __name__ == "__main__":
    unittest.main()
