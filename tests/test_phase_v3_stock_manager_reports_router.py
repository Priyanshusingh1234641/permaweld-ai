"""MASTER TASK v3 — Stock Manager Excel ingestion STEP 2: the thin
FastAPI router (fastapi_service/routers/stock_manager_reports.py).

Mounts ONLY this one router on a fresh FastAPI() app (never
fastapi_service.main.app, which would pull in every other router's
import graph and the x-internal-secret middleware that's irrelevant to
testing this router's own logic — RBAC for /upload is enforced at the
Express layer per the module's own docstring, matching
stock.routes.ts's dispatch-ledger precedent, and is already covered by
server/tests/routes.stockManagerReports.test.ts). Every store this
code touches is pointed at a tmp_path directory, never the real
data/stock_manager_reports/.
"""
from __future__ import annotations

import io
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import openpyxl
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.stock_manager_reports import dispatch_store as dispatch_store_mod
from agent_core.stock_manager_reports import store as store_mod
from agent_core.stock_manager_reports.dispatch_store import DispatchStore
from agent_core.stock_manager_reports.store import StockReportStore
from agent_core.stock_manager_reports.validation import EXPECTED_DISPATCH_COLUMNS
from routers import stock_manager_reports as router_module


def _build_minimal_valid_workbook() -> bytes:
    wb = openpyxl.Workbook()
    stock_ws = wb.active
    stock_ws.title = "Stock"
    stock_ws.cell(row=2, column=1, value="STOCK LIST on 09-11-2026")
    header = ["Product", "Pack", "Grade", "Qty", "Dispatch", "Bal. Qty"] * 2 + ["Product", "Size", "Qty", "Dispatch", "Bal. Qty"]
    for i, h in enumerate(header, start=1):
        stock_ws.cell(row=3, column=i, value=h)
    stock_ws.cell(row=4, column=1, value="OMEGA")
    stock_ws.cell(row=5, column=1, value="77")
    stock_ws.cell(row=5, column=4, value=10)
    stock_ws.cell(row=5, column=6, value=7)

    dispatch_ws = wb.create_sheet("Billing & Dispatch 26-2027")
    for i, h in enumerate(EXPECTED_DISPATCH_COLUMNS, start=1):
        dispatch_ws.cell(row=1, column=i, value=h)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_bad_workbook() -> bytes:
    wb = openpyxl.Workbook()
    wb.active.title = "NotStock"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class StockManagerReportsRouterTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp_dir = Path(self._tmp.name)

        store_mod._STORE = StockReportStore(store_dir=tmp_dir)
        dispatch_store_mod._STORE = DispatchStore(store_dir=tmp_dir)
        self.addCleanup(store_mod.reset_stock_report_store)
        self.addCleanup(dispatch_store_mod.reset_dispatch_store)

        p1 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=_FakeTallyStore())
        p1.start()
        self.addCleanup(p1.stop)
        p2 = patch("agent_core.stock_manager_reports.ingestion.load_overrides", return_value={})
        p2.start()
        self.addCleanup(p2.stop)

        app = FastAPI()
        app.include_router(router_module.router, prefix="/stock-manager-reports")
        self.client = TestClient(app)

    def test_latest_when_no_report_ever_received(self):
        resp = self.client.get("/stock-manager-reports/latest")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertFalse(body["available"])
        self.assertEqual(body["freshness"]["status"], "unavailable")

    def test_upload_then_latest_reflects_it(self):
        xlsx_bytes = _build_minimal_valid_workbook()
        resp = self.client.post(
            "/stock-manager-reports/upload",
            files={"file": ("report.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"uploaded_by": "demo_person04_desk4"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["status"], "OK")
        self.assertEqual(body["report_date"], "2026-11-09")
        self.assertEqual(body["stock_item_count"], 1)

        latest = self.client.get("/stock-manager-reports/latest").json()
        self.assertTrue(latest["available"])
        self.assertEqual(latest["report"]["report_date"], "2026-11-09")
        self.assertEqual(latest["report"]["uploaded_by"], "demo_person04_desk4")
        self.assertIn(latest["freshness"]["status"], ("ok", "amber", "red"))

    def test_upload_rejects_bad_format_with_400_and_specific_detail(self):
        resp = self.client.post(
            "/stock-manager-reports/upload",
            files={"file": ("bad.xlsx", _build_bad_workbook(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Stock", resp.json()["detail"])
        # a rejected upload must never have written anything to either store
        self.assertIsNone(store_mod.get_stock_report_store().get_latest_report())

    def test_dispatch_endpoint_filters_by_needs_review(self):
        get_dispatch_store = dispatch_store_mod.get_dispatch_store()
        get_dispatch_store.ingest_rows(
            [
                {"inv_date": "2026-11-05", "inv_no": "1", "needs_review": False},
                {"inv_date": "2026-11-05", "inv_no": "2", "needs_review": True},
            ],
            source_report_date="2026-11-09",
        )
        resp_all = self.client.get("/stock-manager-reports/dispatch")
        self.assertEqual(resp_all.json()["count"], 2)

        resp_flagged = self.client.get("/stock-manager-reports/dispatch?needs_review=true")
        self.assertEqual(resp_flagged.json()["count"], 1)
        self.assertEqual(resp_flagged.json()["rows"][0]["inv_no"], "2")

    def test_dispatch_endpoint_confirms_tally_link_against_real_sales_vouchers(self):
        dispatch_store_mod.get_dispatch_store().ingest_rows(
            [
                {"inv_date": "2026-11-05", "inv_no": "1234", "needs_review": False, "tally_voucher_no": "PMB/2026-27/1234"},
                {"inv_date": "2026-11-05", "inv_no": "9999", "needs_review": False, "tally_voucher_no": "PMB/2026-27/9999"},
            ],
            source_report_date="2026-11-09",
        )
        resp = self.client.get("/stock-manager-reports/dispatch")
        rows_by_inv = {r["inv_no"]: r for r in resp.json()["rows"]}
        self.assertTrue(rows_by_inv["1234"]["tally_link_confirmed"])  # matches a real ingested voucher
        self.assertFalse(rows_by_inv["9999"]["tally_link_confirmed"])  # derivable string, but never actually ingested


class EmailFetchEndpointTests(unittest.TestCase):
    """MASTER TASK v4, Phase 0 — POST /email-fetch, the app scheduler's
    trigger. Thin wrapper only: real logic (and its own extensive mocked
    test suite) lives in agent_core.stock_manager_reports.email_ingest."""

    def setUp(self):
        app = FastAPI()
        app.include_router(router_module.router, prefix="/stock-manager-reports")
        self.client = TestClient(app)

    def test_non_md_role_is_rejected(self):
        resp = self.client.post("/stock-manager-reports/email-fetch?role=desk4")
        self.assertEqual(resp.status_code, 403)

    def test_md_role_calls_run_scheduled_fetch_and_returns_its_result(self):
        with patch("agent_core.stock_manager_reports.email_ingest.run_scheduled_fetch", return_value={"status": "disabled", "reason": "EMAIL_INGEST_ENABLED is not 'true'"}) as mock_run:
            resp = self.client.post("/stock-manager-reports/email-fetch?role=md")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "disabled")
        mock_run.assert_called_once_with()

    def test_default_role_is_md(self):
        with patch("agent_core.stock_manager_reports.email_ingest.run_scheduled_fetch", return_value={"status": "OK"}):
            resp = self.client.post("/stock-manager-reports/email-fetch")
        self.assertEqual(resp.status_code, 200)


class _FakeTallyStore:
    def list_all(self, entity_type=None):
        if entity_type == "sales":
            return [{"data": {"voucher_no": "PMB/2026-27/1234"}}]
        return [{"data": {"name": "OMEGA 77", "parent": "OMEGA"}}]


if __name__ == "__main__":
    unittest.main()
