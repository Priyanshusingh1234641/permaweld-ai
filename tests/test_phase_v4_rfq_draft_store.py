"""MASTER TASK v4, Phase 1 — RFQ draft persistence
(agent_core/quotation/rfq_draft_store.py).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.quotation.rfq_draft_store import RfqDraftStore, STATUS_APPROVED, STATUS_DRAFT, STATUS_REJECTED


class RfqDraftStoreTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = RfqDraftStore(store_dir=self._tmp.name)

    def test_save_and_get(self):
        record = self.store.save_draft({"line_items": []}, "quote me 5 widgets", created_by="desk1")
        self.assertEqual(record["status"], STATUS_DRAFT)
        fetched = self.store.get(record["draft_id"])
        self.assertEqual(fetched["rfq_text"], "quote me 5 widgets")
        self.assertEqual(fetched["created_by"], "desk1")

    def test_get_missing_returns_none(self):
        self.assertIsNone(self.store.get("does-not-exist"))

    def test_list_all_sorted_newest_first(self):
        r1 = self.store.save_draft({}, "first", created_by="desk1")
        r2 = self.store.save_draft({}, "second", created_by="desk1")
        listed = self.store.list_all()
        self.assertEqual([r["draft_id"] for r in listed], [r2["draft_id"], r1["draft_id"]])

    def test_list_all_filters_by_status(self):
        r1 = self.store.save_draft({}, "first", created_by="desk1")
        self.store.save_draft({}, "second", created_by="desk1")
        self.store.decide(r1["draft_id"], STATUS_APPROVED, decided_by="md", quote_no="Q-1")
        approved = self.store.list_all(status=STATUS_APPROVED)
        drafts = self.store.list_all(status=STATUS_DRAFT)
        self.assertEqual(len(approved), 1)
        self.assertEqual(len(drafts), 1)

    def test_decide_approved_records_quote_no(self):
        record = self.store.save_draft({}, "x", created_by="desk1")
        decided = self.store.decide(record["draft_id"], STATUS_APPROVED, decided_by="md", quote_no="Q-170/11/2026")
        self.assertEqual(decided["status"], STATUS_APPROVED)
        self.assertEqual(decided["quote_no"], "Q-170/11/2026")
        self.assertEqual(decided["decided_by"], "md")
        self.assertIsNotNone(decided["decided_at"])

    def test_decide_rejected(self):
        record = self.store.save_draft({}, "x", created_by="desk1")
        decided = self.store.decide(record["draft_id"], STATUS_REJECTED, decided_by="md")
        self.assertEqual(decided["status"], STATUS_REJECTED)
        self.assertIsNone(decided["quote_no"])

    def test_decide_missing_draft_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.store.decide("nonexistent", STATUS_APPROVED, decided_by="md")

    def test_decide_twice_raises_value_error_never_silently_overwrites(self):
        record = self.store.save_draft({}, "x", created_by="desk1")
        self.store.decide(record["draft_id"], STATUS_APPROVED, decided_by="md")
        with self.assertRaises(ValueError):
            self.store.decide(record["draft_id"], STATUS_REJECTED, decided_by="md")
        # the original decision must still stand, untouched
        self.assertEqual(self.store.get(record["draft_id"])["status"], STATUS_APPROVED)

    def test_decide_invalid_status_raises_value_error(self):
        record = self.store.save_draft({}, "x", created_by="desk1")
        with self.assertRaises(ValueError):
            self.store.decide(record["draft_id"], STATUS_DRAFT, decided_by="md")

    def test_persists_to_disk_and_reloads(self):
        record = self.store.save_draft({"line_items": [{"a": 1}]}, "x", created_by="desk1")
        reloaded = RfqDraftStore(store_dir=self.store._store_dir)
        fetched = reloaded.get(record["draft_id"])
        self.assertEqual(fetched["draft"]["line_items"], [{"a": 1}])


if __name__ == "__main__":
    unittest.main()
