"""MASTER TASK v3, Part 6 — agent_core/daily_reporting/business_report_digest.py.

Pure-function tests only. Every expected string is checked for the real
substance it must carry (figures, honest DATA NOT AVAILABLE labeling,
the proxy disclosure for dispatch location) — not brittle exact-string
matches against the whole rendered email.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.daily_reporting.business_report_digest import (
    build_approvals_section,
    build_collections_section,
    build_dispatch_where_section,
    build_extended_daily_report,
    build_tenders_section,
    build_top_3_tasks_section,
    format_extended_daily_report_email,
)


class TestBuildCollectionsSection(unittest.TestCase):
    def test_lists_top_priority_clients_with_real_figures(self):
        outstanding_data = {"collection_priority": {"top_priority": [{"client": "VALV Technologies", "total_pending": 4575096.54, "risk": "CRITICAL"}]}}
        lines = build_collections_section(outstanding_data)
        self.assertIn("VALV Technologies", lines[1])
        self.assertIn("Rs 45,75,097", lines[1])  # _fmt_inr's own Indian lakh/crore-grouping format, rounded to the rupee (real bug fix, 2026-11-20)
        self.assertIn("CRITICAL", lines[1])

    def test_no_data_is_honest_not_hidden(self):
        self.assertEqual(build_collections_section({}), ["Collections: DATA NOT AVAILABLE."])

    def test_missing_total_pending_is_data_not_available_not_zero(self):
        outstanding_data = {"collection_priority": {"top_priority": [{"client": "X", "risk": "HIGH"}]}}
        lines = build_collections_section(outstanding_data)
        self.assertIn("DATA NOT AVAILABLE", lines[1])


class TestBuildTendersSection(unittest.TestCase):
    def test_summarizes_real_tender_summary_figures(self):
        summary = {"total_tenders": 194, "total_value": 5_000_000, "po_received": 6, "top_client": "Tamilnadu Newsprint", "win_rate": 3.1}
        lines = build_tenders_section(summary)
        self.assertIn("194", lines[0])
        self.assertIn("6", lines[0])
        self.assertIn("Tamilnadu Newsprint", lines[0])

    def test_zero_tenders_is_data_not_available(self):
        self.assertEqual(build_tenders_section({"total_tenders": 0}), ["Tenders: DATA NOT AVAILABLE."])


class TestBuildApprovalsSection(unittest.TestCase):
    def test_lists_real_pending_reasons(self):
        lines = build_approvals_section(["A data-source warning attached — see insight.warnings"])
        self.assertIn("1 approval(s)", lines[0])
        self.assertIn("A data-source warning attached", lines[1])

    def test_zero_pending_says_so_plainly(self):
        self.assertEqual(build_approvals_section([]), ["No pending approvals."])


class TestBuildDispatchWhereSection(unittest.TestCase):
    def test_no_as_of_date_is_honest(self):
        lines = build_dispatch_where_section([], None)
        self.assertIn("DATA NOT AVAILABLE", lines[0])

    def test_reports_real_destination_counts_for_the_as_of_date(self):
        rows = [
            {"inv_date": "2026-11-09", "destination": "Mumbai"},
            {"inv_date": "2026-11-09", "destination": "Mumbai"},
            {"inv_date": "2026-11-09", "destination": "Pune"},
            {"inv_date": "2026-11-06", "destination": "Delhi"},  # a different date, must not be counted
        ]
        lines = build_dispatch_where_section(rows, "2026-11-09")
        self.assertIn("2026-11-09", lines[0])
        self.assertIn("3 dispatch", lines[0])
        self.assertIn("Mumbai: 2 dispatch", lines[1])
        self.assertIn("Pune: 1 dispatch", lines[2])
        self.assertNotIn("Delhi", " ".join(lines))

    def test_missing_destination_is_labeled_unknown_not_dropped(self):
        lines = build_dispatch_where_section([{"inv_date": "2026-11-09", "destination": None}], "2026-11-09")
        self.assertIn("Unknown: 1 dispatch", lines[1])

    def test_a_real_date_with_no_rows_is_distinct_from_no_date_at_all(self):
        lines = build_dispatch_where_section([], "2026-10-09")
        self.assertIn("2026-10-09", lines[0])
        self.assertIn("no dispatch recorded", lines[0])


class TestBuildTop3TasksSection(unittest.TestCase):
    def test_takes_exactly_the_top_3_never_more(self):
        feed = [{"recommendation": f"Task {i}", "why": "because"} for i in range(10)]
        lines = build_top_3_tasks_section(feed)
        self.assertEqual(len(lines), 3)
        self.assertIn("Task 0", lines[0])

    def test_empty_feed_says_so_plainly(self):
        self.assertEqual(build_top_3_tasks_section([]), ["No specific tasks recommended for tomorrow."])


class TestBuildExtendedDailyReportAndFormat(unittest.TestCase):
    def test_combines_original_and_new_sections(self):
        briefing = {"generated_by": "x", "sections": {"sales": ["Today's sales: Rs 1."]}}
        report = build_extended_daily_report(
            briefing,
            outstanding_data={},
            tender_summary={"total_tenders": 0},
            pending_approval_reasons=[],
            dispatch_rows=[],
            dispatch_as_of_date=None,
            recommendation_feed=[],
        )
        self.assertIn("sales", report["sections"])
        self.assertIn("collections", report["sections"])
        self.assertIn("tenders", report["sections"])
        self.assertIn("approvals", report["sections"])
        self.assertIn("dispatch_where", report["sections"])
        self.assertIn("kal_ke_3_kaam", report["sections"])

    def test_format_email_includes_every_nonempty_section_and_the_kal_ke_3_kaam_heading(self):
        report = {
            "generated_by": "x",
            "sections": {
                "sales": ["Today's sales: Rs 1."],
                "kal_ke_3_kaam": ["Review VALV Technologies — CRITICAL risk."],
                "collections": [],  # empty sections must be omitted, never an empty heading
            },
        }
        subject, body = format_extended_daily_report_email(report, "2026-10-09T19:00:00+05:30", "9 Oct 2026")
        self.assertIn("9 Oct 2026", subject)
        self.assertIn("SALES", body)
        self.assertIn("KAL KE 3 KAAM", body)
        self.assertIn("Review VALV Technologies", body)
        self.assertNotIn("COLLECTIONS", body)  # empty section omitted


if __name__ == "__main__":
    unittest.main()
