"""MASTER TASK v3, Part 6 — fastapi_service/services/business_report_digest_service.py.

Every real dependency (daily_summary, tender_loader, the approval store,
query_metric) is mocked — this test proves the orchestration/queuing
logic, not those modules' own real behavior (already covered elsewhere).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

FAKE_SUMMARY = {
    "briefing": {"generated_by": "x", "sections": {"sales": ["Today's sales: Rs 1."]}},
    "outstanding": {"data": {"collection_priority": {"top_priority": [{"client": "X", "total_pending": 100, "risk": "HIGH"}]}}},
    "recommendation_feed": [{"recommendation": "Review X", "why": "HIGH risk"}],
}


class TestBuildTodaysDigest(unittest.TestCase):
    def test_non_md_role_raises_permission_error(self):
        from services.business_report_digest_service import build_todays_digest

        with self.assertRaises(PermissionError):
            build_todays_digest("desk1")

    def test_composes_the_digest_from_all_real_sources(self):
        from services.business_report_digest_service import build_todays_digest

        with patch("routers.agent_core_test.daily_summary", return_value=FAKE_SUMMARY), \
             patch("utils.tender_loader.get_tender_summary", return_value={"total_tenders": 10, "po_received": 1, "total_value": 1000, "top_client": "Y", "win_rate": 10.0}), \
             patch("agent_core.approval.approval_store.get_approval_record_store") as mock_store, \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store") as mock_dispatch_store:
            mock_store.return_value.list_all.return_value = []
            mock_dispatch_store.return_value.list_all.return_value = [
                {"inv_date": "2026-10-09", "destination": "Karnataka"},
            ]
            result = build_todays_digest("md")

        self.assertEqual(result["status"], "OK")
        self.assertIn("sales", result["report"]["sections"])
        self.assertIn("collections", result["report"]["sections"])
        self.assertIn("tenders", result["report"]["sections"])
        self.assertIn("kal_ke_3_kaam", result["report"]["sections"])
        self.assertIn("Review X", result["body_text"])
        self.assertIn("Karnataka", result["body_text"])

    def test_tender_loader_failure_never_crashes_the_whole_digest(self):
        from services.business_report_digest_service import build_todays_digest

        with patch("routers.agent_core_test.daily_summary", return_value=FAKE_SUMMARY), \
             patch("utils.tender_loader.get_tender_summary", side_effect=RuntimeError("boom")), \
             patch("agent_core.approval.approval_store.get_approval_record_store") as mock_store, \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store") as mock_dispatch_store:
            mock_store.return_value.list_all.return_value = []
            mock_dispatch_store.return_value.list_all.return_value = []
            result = build_todays_digest("md")

        self.assertEqual(result["status"], "OK")
        self.assertIn("DATA NOT AVAILABLE", "\n".join(result["report"]["sections"]["tenders"]))


class TestQueueTestSend(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_queues_to_the_test_mode_outbox_only_never_a_real_send(self):
        from services.business_report_digest_service import queue_test_send

        with patch("routers.agent_core_test.daily_summary", return_value=FAKE_SUMMARY), \
             patch("utils.tender_loader.get_tender_summary", return_value={"total_tenders": 0}), \
             patch("agent_core.approval.approval_store.get_approval_record_store") as mock_store, \
             patch("agent_core.stock_manager_reports.dispatch_store.get_dispatch_store") as mock_dispatch_store, \
             patch("agent_core.notifications.test_mode_outbox.send_test_mode") as mock_send:
            mock_store.return_value.list_all.return_value = []
            mock_dispatch_store.return_value.list_all.return_value = []
            mock_send.return_value = {"id": "abc123", "queued_at": "2026-10-09T13:30:00+00:00", "mode": "TEST_MODE"}

            result = queue_test_send("md")

        mock_send.assert_called_once()
        call_kwargs = mock_send.call_args.kwargs
        self.assertEqual(call_kwargs["channel"], "email")
        self.assertEqual(result["outbox_id"], "abc123")

    def test_non_md_role_raises_before_ever_touching_the_outbox(self):
        from services.business_report_digest_service import queue_test_send

        with patch("agent_core.notifications.test_mode_outbox.send_test_mode") as mock_send:
            with self.assertRaises(PermissionError):
                queue_test_send("desk1")
            mock_send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
