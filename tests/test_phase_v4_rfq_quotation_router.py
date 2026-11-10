"""MASTER TASK v4, Phase 1 — the thin FastAPI RFQ endpoints added to
fastapi_service/routers/quotation.py.

Mounts ONLY this router on a fresh FastAPI() app (never
fastapi_service.main.app). Every real file path (QUOTE_DIR/
COUNTER_FILE/QUOTE_LOG) and the RFQ draft store are pointed at a
tmp_path directory — never the real data/quotations/.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import quotation as quotation_module


def _fake_draft(needs_review: bool = False, rate: float | None = 100.0):
    return {
        "status": "OK",
        "customer_name": "ABC Corp",
        "customer_canonical_id": "cust-1",
        "customer_match_status": "VERIFIED",
        "delivery_place": "Mumbai",
        "line_items": [{
            "description_raw": "OMEGA 77 5KG STD",
            "qty": 10.0,
            "unit": "KG",
            "tally_item_name": "OMEGA 77 5KG STD",
            "item_match_confidence": "high",
            "rate": None if needs_review else rate,
            "price_source": None if needs_review else "last_price_to_this_customer",
            "price_date": None if needs_review else "2026-10-01",
            "gst_rate_percent": None,
            "gst_source": "DATA_NOT_AVAILABLE",
            "stock_available_qty": None,
            "stock_report_date": None,
            "needs_review": needs_review,
        }],
        "any_line_needs_review": needs_review,
    }


class RfqRouterTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp_path = Path(self._tmp.name)

        self._patchers = [
            patch.object(quotation_module, "QUOTE_DIR", str(tmp_path)),
            patch.object(quotation_module, "COUNTER_FILE", str(tmp_path / "counter.json")),
            patch.object(quotation_module, "QUOTE_LOG", str(tmp_path / "quote_log.json")),
        ]
        for p in self._patchers:
            p.start()
            self.addCleanup(p.stop)

        from agent_core.quotation.rfq_draft_store import RfqDraftStore
        import agent_core.quotation.rfq_draft_store as rfq_draft_store_mod

        rfq_draft_store_mod._STORE = RfqDraftStore(store_dir=tmp_path / "rfq_drafts")
        self.addCleanup(rfq_draft_store_mod.reset_rfq_draft_store)

        app = FastAPI()
        app.include_router(quotation_module.router, prefix="/quotation")
        self.client = TestClient(app)

    def test_create_draft_rejects_a_bad_extraction_with_400(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value={"status": "ERROR", "reason": "model unreachable"}):
            resp = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "quote me 5 widgets"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("model unreachable", resp.json()["detail"])

    def test_create_draft_persists_and_returns_it(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            resp = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "quote ABC Corp"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "draft")
        self.assertEqual(body["draft"]["customer_name"], "ABC Corp")

        listed = self.client.get("/quotation/rfq/drafts").json()["drafts"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["draft_id"], body["draft_id"])

    def test_get_draft_by_id(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.get(f"/quotation/rfq/drafts/{created['draft_id']}")
        self.assertEqual(resp.status_code, 200)

    def test_get_draft_missing_is_404(self):
        resp = self.client.get("/quotation/rfq/drafts/does-not-exist")
        self.assertEqual(resp.status_code, 404)

    def test_approve_rejects_non_md_role(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(f"/quotation/rfq/drafts/{created['draft_id']}/approve", json={"role": "desk1", "client": {"name": "ABC Corp"}})
        self.assertEqual(resp.status_code, 403)

    def test_approve_requires_client_details(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(f"/quotation/rfq/drafts/{created['draft_id']}/approve", json={"role": "md"})
        self.assertEqual(resp.status_code, 400)

    def test_approve_without_an_override_for_a_priceless_line_is_rejected(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft(needs_review=True)):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(
            f"/quotation/rfq/drafts/{created['draft_id']}/approve",
            json={"role": "md", "client": {"name": "ABC Corp"}},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("still has no price", resp.json()["detail"])

    def test_approve_with_an_override_generates_a_real_pdf_and_marks_approved(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft(needs_review=True)):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(
            f"/quotation/rfq/drafts/{created['draft_id']}/approve",
            json={"role": "md", "client": {"name": "ABC Corp"}, "overrides": {"OMEGA 77 5KG STD": 150.0}},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers["content-type"], "application/pdf")
        self.assertIn("X-Quote-No", resp.headers)

        drafts = self.client.get("/quotation/rfq/drafts?status=approved").json()["drafts"]
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["quote_no"], resp.headers["X-Quote-No"])

    def test_approve_already_decided_draft_is_409(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        self.client.post(f"/quotation/rfq/drafts/{created['draft_id']}/reject", json={"role": "md"})
        resp = self.client.post(
            f"/quotation/rfq/drafts/{created['draft_id']}/approve",
            json={"role": "md", "client": {"name": "ABC Corp"}},
        )
        self.assertEqual(resp.status_code, 409)

    def test_reject_marks_rejected(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(f"/quotation/rfq/drafts/{created['draft_id']}/reject", json={"role": "md", "decided_by": "md_user"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "rejected")
        self.assertEqual(resp.json()["decided_by"], "md_user")

    def test_reject_rejects_non_md_role(self):
        with patch("agent_core.quotation.rfq_agent.build_rfq_draft", return_value=_fake_draft()):
            created = self.client.post("/quotation/rfq/draft", json={"role": "md", "rfq_text": "x"}).json()
        resp = self.client.post(f"/quotation/rfq/drafts/{created['draft_id']}/reject", json={"role": "desk1"})
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
