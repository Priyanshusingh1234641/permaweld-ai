"""MASTER TASK v3, Part 6 — MD Morning Briefing.

Covers the pure spoken-text builder, the date-keyed cache store
(tmp_path-isolated), and the service's idempotent generate-or-cache
behavior (daily_summary mocked — never a real agent dispatch).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.daily_reporting.morning_briefing import build_spoken_morning_briefing
from agent_core.daily_reporting.morning_briefing_store import MorningBriefingStore


class TestBuildSpokenMorningBriefing(unittest.TestCase):
    def test_includes_a_sentence_per_present_section(self):
        briefing = {
            "sections": {
                "sales": ["Today's sales: Rs 50,000 across 3 transaction(s)."],
                "outstanding": ["Total outstanding (authoritative): Rs 9,00,000 across 5 overdue account(s)."],
                "stock": ["100 products tracked; 10 low stock, 2 out of stock.", "Low-stock threshold is a flat cutoff..."],
                "risks": ["2 client(s) classified CRITICAL risk."],
                "actions": ["Review VALV Technologies."],
            }
        }
        text = build_spoken_morning_briefing(briefing)
        self.assertIn("Good morning", text)
        self.assertIn("Rs 50,000", text)
        self.assertIn("Rs 9,00,000", text)
        self.assertIn("100 products tracked", text)
        self.assertNotIn("Low-stock threshold", text)  # the heuristic-disclaimer line is skipped, not spoken
        self.assertIn("Top risk:", text)
        self.assertIn("Top recommended action:", text)

    def test_no_findings_no_actions_never_fabricates_a_risk_or_action(self):
        briefing = {
            "sections": {
                "sales": ["Today's sales: DATA NOT AVAILABLE."],
                "outstanding": ["Total outstanding: DATA NOT AVAILABLE."],
                "stock": ["Stock summary: DATA NOT AVAILABLE."],
                "risks": ["No high-severity findings today."],
                "actions": ["No specific actions recommended today."],
            }
        }
        text = build_spoken_morning_briefing(briefing)
        self.assertNotIn("Top risk:", text)
        self.assertNotIn("Top recommended action:", text)

    def test_empty_sections_does_not_crash(self):
        text = build_spoken_morning_briefing({"sections": {}})
        self.assertIn("Good morning", text)


class TestMorningBriefingStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._store = MorningBriefingStore(store_dir=Path(self._tmp.name))

    def test_upsert_then_get_round_trips(self):
        self._store.upsert("2026-10-09", {"spoken_text": "hi", "sections": {}, "generated_at": "x"})
        self.assertEqual(self._store.get("2026-10-09")["spoken_text"], "hi")

    def test_missing_date_returns_none(self):
        self.assertIsNone(self._store.get("2099-01-01"))

    def test_persists_to_a_real_file_and_a_fresh_instance_reads_it_back(self):
        self._store.upsert("2026-10-09", {"spoken_text": "hi", "sections": {}, "generated_at": "x"})
        fresh = MorningBriefingStore(store_dir=Path(self._tmp.name))
        self.assertEqual(fresh.get("2026-10-09")["spoken_text"], "hi")


class TestMorningBriefingService(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._store = MorningBriefingStore(store_dir=Path(self._tmp.name))
        patcher = patch("agent_core.daily_reporting.morning_briefing_store.get_morning_briefing_store", return_value=self._store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_non_md_role_raises_permission_error(self):
        from services.morning_briefing_service import get_or_generate_morning_briefing

        with self.assertRaises(PermissionError):
            get_or_generate_morning_briefing("desk1")

    def test_generates_once_then_serves_the_cached_copy(self):
        from services.morning_briefing_service import get_or_generate_morning_briefing

        fake_summary = {
            "briefing": {"sections": {"sales": ["Today's sales: Rs 1."], "outstanding": [], "stock": [], "risks": [], "actions": []}},
            "generated_at": "2026-10-09T08:30:00+05:30",
        }
        with patch("routers.agent_core_test.daily_summary", return_value=fake_summary) as mock_summary:
            result1 = get_or_generate_morning_briefing("md")
            result2 = get_or_generate_morning_briefing("md")

        self.assertEqual(result1["status"], "OK")
        self.assertEqual(result1["spoken_text"], result2["spoken_text"])
        self.assertEqual(result1["date"], result2["date"])
        mock_summary.assert_called_once()  # the second call served the cache, never re-dispatched


if __name__ == "__main__":
    unittest.main()
