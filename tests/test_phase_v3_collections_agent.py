"""MASTER TASK v3, Part 8 — Collections Agent follow-up drafts.

Pure-function tests only. agent_core/collection_intelligence/followup_draft.py
never performs I/O or sends anything — that's proven structurally (no
import of test_mode_outbox or any sender in this module at all).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.collection_intelligence.followup_draft import (
    build_collection_followup_draft,
    build_collection_followup_drafts,
)


class TestBuildCollectionFollowupDraft(unittest.TestCase):
    def test_renders_the_real_client_and_amount(self):
        draft = build_collection_followup_draft("VALV Technologies", "CRITICAL", 4575096.54, overdue_days=95)
        self.assertIn("VALV Technologies", draft["subject"])
        self.assertIn("VALV Technologies", draft["body"])
        self.assertIn("Rs 45,75,096.54", draft["body"])
        self.assertIn("overdue by 95 day(s)", draft["body"])

    def test_no_overdue_days_omits_the_overdue_clause(self):
        draft = build_collection_followup_draft("Acme Co", "HIGH", 10000)
        self.assertNotIn("overdue by", draft["body"])


class TestBuildCollectionFollowupDrafts(unittest.TestCase):
    def test_filters_by_minimum_risk(self):
        customers = [
            {"client": "A", "risk": "LOW", "total_outstanding": 1000},
            {"client": "B", "risk": "MEDIUM", "total_outstanding": 2000},
            {"client": "C", "risk": "HIGH", "total_outstanding": 3000},
            {"client": "D", "risk": "CRITICAL", "total_outstanding": 4000},
        ]
        drafts = build_collection_followup_drafts(customers, min_risk="HIGH")
        names = [d["client_name"] for d in drafts]
        self.assertEqual(names, ["C", "D"])

    def test_skips_a_customer_with_no_real_amount_never_fabricates_zero(self):
        customers = [{"client": "X", "risk": "CRITICAL", "total_outstanding": None}]
        self.assertEqual(build_collection_followup_drafts(customers), [])

    def test_empty_customer_list_returns_empty_drafts(self):
        self.assertEqual(build_collection_followup_drafts([]), [])

    def test_each_draft_carries_the_real_source_fields_alongside_the_text(self):
        customers = [{"client": "VALV Technologies", "risk": "CRITICAL", "total_outstanding": 500000, "overdue_days": 10}]
        drafts = build_collection_followup_drafts(customers)
        self.assertEqual(drafts[0]["client_name"], "VALV Technologies")
        self.assertEqual(drafts[0]["risk"], "CRITICAL")
        self.assertEqual(drafts[0]["total_outstanding"], 500000)
        self.assertIn("subject", drafts[0])
        self.assertIn("body", drafts[0])


if __name__ == "__main__":
    unittest.main()
