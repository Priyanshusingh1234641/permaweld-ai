"""MASTER TASK v3, Part 8 — Tender & Quotation Agent follow-up drafts.

Pure-function tests only.
agent_core/quotation_followup/followup_draft.py never performs I/O or
sends anything — no import of test_mode_outbox or any sender.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.quotation_followup.followup_draft import (
    build_quotation_followup_draft,
    build_quotation_followup_drafts,
)


class TestBuildQuotationFollowupDraft(unittest.TestCase):
    def test_renders_the_real_quote_no_and_client(self):
        draft = build_quotation_followup_draft("PWL/QT/2026/014", "Tamilnadu Newsprint", date(2026, 9, 1))
        self.assertIn("PWL/QT/2026/014", draft["subject"])
        self.assertIn("Tamilnadu Newsprint", draft["body"])
        self.assertIn("2026-09-01", draft["body"])

    def test_no_date_omits_the_date_clause(self):
        draft = build_quotation_followup_draft("PWL/QT/2026/014", "Acme Co")
        self.assertNotIn("dated", draft["body"])


class TestBuildQuotationFollowupDrafts(unittest.TestCase):
    def _parse_date(self, s):
        return date.fromisoformat(s) if s else None

    def test_only_pending_quotations_past_the_window_get_a_draft(self):
        quotations = [
            {"quote_no": "Q1", "client_name": "A", "date": "2026-09-01"},  # pending, old enough
            {"quote_no": "Q2", "client_name": "B", "date": "2026-11-05"},  # pending, too recent
            {"quote_no": "Q3", "client_name": "C", "date": "2026-09-01"},  # not pending
        ]
        pending = {"Q1", "Q2"}
        drafts = build_quotation_followup_drafts(
            quotations, self._parse_date, today=date(2026, 11, 9), min_days_since_sent=7, is_pending_fn=lambda q: q in pending
        )
        self.assertEqual([d["quote_no"] for d in drafts], ["Q1"])

    def test_missing_quote_no_or_client_is_skipped_never_crashes(self):
        quotations = [{"quote_no": "", "client_name": "A", "date": "2026-09-01"}, {"quote_no": "Q4", "client_name": "", "date": "2026-09-01"}]
        drafts = build_quotation_followup_drafts(
            quotations, self._parse_date, today=date(2026, 11, 9), min_days_since_sent=7, is_pending_fn=lambda q: True
        )
        self.assertEqual(drafts, [])

    def test_unparseable_date_is_skipped_never_guessed(self):
        quotations = [{"quote_no": "Q5", "client_name": "A", "date": "not a date"}]
        drafts = build_quotation_followup_drafts(
            quotations, lambda s: None, today=date(2026, 11, 9), min_days_since_sent=7, is_pending_fn=lambda q: True
        )
        self.assertEqual(drafts, [])

    def test_empty_list_returns_empty_drafts(self):
        drafts = build_quotation_followup_drafts([], self._parse_date, today=date(2026, 11, 9), min_days_since_sent=7, is_pending_fn=lambda q: True)
        self.assertEqual(drafts, [])


if __name__ == "__main__":
    unittest.main()
