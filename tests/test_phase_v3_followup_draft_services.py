"""MASTER TASK v3, Part 8 — the service-layer orchestration for the
Collections Agent and the Tender & Quotation Agent (draft_followups() /
queue_followup_drafts() in collection_intelligence_service.py and
quotation_followup_service.py). Every real dependency is mocked; this
proves the orchestration + TEST-MODE-only queuing, not the pure
draft-builder logic (already covered) or the real data sources.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


class TestCollectionDraftFollowups(unittest.TestCase):
    def test_non_allowed_role_raises_before_touching_any_data(self):
        from services.collection_intelligence_service import draft_followups

        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence") as mock_get:
            with self.assertRaises(PermissionError):
                draft_followups("desk1")
            mock_get.assert_not_called()

    def test_drafts_are_built_from_the_real_customer_list(self):
        from services.collection_intelligence_service import draft_followups

        fake_intel = {"customers": [{"client": "VALV Technologies", "risk": "CRITICAL", "total_outstanding": 500000}]}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_intel):
            result = draft_followups("desk3")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(len(result["drafts"]), 1)
        self.assertEqual(result["drafts"][0]["client_name"], "VALV Technologies")

    def test_queue_sends_only_to_the_test_mode_outbox_never_a_real_sender(self):
        from services.collection_intelligence_service import queue_followup_drafts

        fake_intel = {"customers": [{"client": "VALV Technologies", "risk": "CRITICAL", "total_outstanding": 500000}]}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_intel), \
             patch("agent_core.notifications.test_mode_outbox.send_test_mode") as mock_send:
            mock_send.return_value = {"id": "abc123", "mode": "TEST_MODE"}
            result = queue_followup_drafts("md")

        mock_send.assert_called_once()
        call_kwargs = mock_send.call_args.kwargs
        self.assertEqual(call_kwargs["channel"], "email")
        self.assertEqual(call_kwargs["to"], ["VALV Technologies"])
        self.assertEqual(result["queued"][0]["outbox_id"], "abc123")

    def test_queue_re_checks_the_role_gate_never_bypasses_it(self):
        from services.collection_intelligence_service import queue_followup_drafts

        with patch("agent_core.notifications.test_mode_outbox.send_test_mode") as mock_send:
            with self.assertRaises(PermissionError):
                queue_followup_drafts("desk1")
            mock_send.assert_not_called()


class TestQuotationDraftFollowups(unittest.TestCase):
    def _patch_quotation_followup(self, quotations, pending_quote_nos, today):
        mock_config = MagicMock()
        mock_config.auto_task_days_after_send = 7
        mock_status_store = MagicMock()
        mock_status_store.get.side_effect = lambda q: None if q in pending_quote_nos else MagicMock(status="ACCEPTED")

        return (
            patch("agent_core.quotation_followup.quotation_source.load_quotations", return_value=quotations),
            patch("agent_core.quotation_followup.quotation_source.duplicate_quote_nos", return_value=set()),
            patch("agent_core.quotation_followup.quotation_source.parse_date", side_effect=lambda s: date.fromisoformat(s) if s else None),
            patch("agent_core.quotation_followup.followup_config_store.get_followup_config_store", return_value=MagicMock(get=lambda: mock_config)),
            patch("agent_core.quotation_followup.quotation_status_store.get_quotation_status_store", return_value=mock_status_store),
            patch("agent_core.quotation_followup.report_date.today_ist", return_value=today),
        )

    def test_non_allowed_role_raises_before_touching_any_data(self):
        from services.quotation_followup_service import draft_followups

        patches = self._patch_quotation_followup([], set(), date(2026, 11, 9))
        with patches[0] as mock_load:
            with self.assertRaises(PermissionError):
                draft_followups("desk4")
            mock_load.assert_not_called()

    def test_drafts_are_built_from_real_pending_stale_quotations(self):
        from services.quotation_followup_service import draft_followups

        quotations = [{"quote_no": "Q1", "client_name": "Acme Co", "date": "2026-10-01"}]
        patches = self._patch_quotation_followup(quotations, {"Q1"}, date(2026, 11, 9))
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
            result = draft_followups("desk1")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(len(result["drafts"]), 1)
        self.assertEqual(result["drafts"][0]["quote_no"], "Q1")

    def test_queue_sends_only_to_the_test_mode_outbox(self):
        from services.quotation_followup_service import queue_followup_drafts

        quotations = [{"quote_no": "Q1", "client_name": "Acme Co", "date": "2026-10-01"}]
        patches = self._patch_quotation_followup(quotations, {"Q1"}, date(2026, 11, 9))
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], \
             patch("agent_core.notifications.test_mode_outbox.send_test_mode") as mock_send:
            mock_send.return_value = {"id": "xyz789", "mode": "TEST_MODE"}
            result = queue_followup_drafts("md")

        mock_send.assert_called_once()
        self.assertEqual(mock_send.call_args.kwargs["to"], ["Acme Co"])
        self.assertEqual(result["queued"][0]["outbox_id"], "xyz789")


if __name__ == "__main__":
    unittest.main()
