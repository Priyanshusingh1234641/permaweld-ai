"""MASTER TASK v3, Part 3 — agent_core/analytics_store/feedback.py."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.analytics_store.feedback import list_feedback, record_feedback


class TestRecordFeedback(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._path = Path(self._tmp.name) / "analyst_feedback.json"

    def test_invalid_rating_raises(self):
        with self.assertRaises(ValueError):
            record_feedback("q", "sideways", "md_user", path=self._path)

    def test_record_and_list_round_trips(self):
        record_feedback(
            "Omega Magna sales year-wise", "up", "md_user",
            tool_name="query_metric", tool_args={"metric": "sales_amount"},
            path=self._path,
        )
        results = list_feedback(path=self._path)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["rating"], "up")
        self.assertEqual(results[0]["username"], "md_user")
        self.assertEqual(results[0]["tool_name"], "query_metric")
        self.assertIn("id", results[0])
        self.assertIn("recorded_at", results[0])

    def test_list_is_most_recent_first(self):
        record_feedback("q1", "up", "md_user", path=self._path)
        record_feedback("q2", "down", "md_user", path=self._path)
        results = list_feedback(path=self._path)
        self.assertEqual([r["question"] for r in results], ["q2", "q1"])

    def test_list_respects_limit(self):
        for i in range(5):
            record_feedback(f"q{i}", "up", "md_user", path=self._path)
        self.assertEqual(len(list_feedback(limit=2, path=self._path)), 2)

    def test_list_on_missing_file_returns_empty_never_raises(self):
        self.assertEqual(list_feedback(path=self._path), [])

    def test_comment_is_optional(self):
        record_feedback("q", "down", "md_user", comment="wrong product group", path=self._path)
        results = list_feedback(path=self._path)
        self.assertEqual(results[0]["comment"], "wrong product group")

    def test_multiple_records_all_persisted(self):
        for i in range(10):
            record_feedback(f"q{i}", "up" if i % 2 else "down", "md_user", path=self._path)
        self.assertEqual(len(list_feedback(limit=100, path=self._path)), 10)

    # Multi-person accounts — a shared login like "md" can be several
    # real people; person_name records WHICH one, alongside the account
    # username (unchanged).
    def test_person_name_is_recorded_alongside_username(self):
        record_feedback("q", "up", "md", person_name="Demo Person 02", path=self._path)
        results = list_feedback(path=self._path)
        self.assertEqual(results[0]["username"], "md")
        self.assertEqual(results[0]["person_name"], "Demo Person 02")

    def test_person_name_is_optional_and_defaults_to_none(self):
        record_feedback("q", "up", "md_user", path=self._path)
        results = list_feedback(path=self._path)
        self.assertIsNone(results[0]["person_name"])


if __name__ == "__main__":
    unittest.main()
