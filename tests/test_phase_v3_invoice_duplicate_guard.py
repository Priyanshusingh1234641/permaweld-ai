"""MASTER TASK v3, Part 7 — the /invoices duplicate-invoice / double-
stock-deduction fix (fastapi_service/routers/invoices.py).

Real risk, confirmed by reading the code before this fix: modules_data.
save_sales_invoice() silently overwrites by invoice_no, and stock was
always re-deducted unconditionally afterward — a retried/re-submitted
request for the same invoice_no would double-deduct stock for the same
real-world dispatch.

Updated 2026-12-03: the write path moved from modules_data.
save_sales_invoice() onto agent_core.portal's PortalStore, so the stores
are isolated with PortalPaths.under(tmpdir) instead of by patching
modules_data, and the real GST calculation now runs rather than a stub.
The guarantees asserted below are unchanged — which is the point of
keeping this file rather than folding it into the newer suite.
"""
from __future__ import annotations

import json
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

from fastapi import HTTPException

EXISTING_INVOICE = {
    "invoice_no": "PWL/INV/2026/001",
    "client_name": "Old Client",
    "grand_total": 1000,
    "created_at": "2026-10-01 10:00",
}


class TestInvoiceDuplicateGuard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._stock_file = str(Path(self._tmp.name) / "stock_transactions.json")

        from agent_core.portal.config import PortalPaths

        self.paths = PortalPaths.under(Path(self._tmp.name))
        for target in ("agent_core.portal.config.DEFAULT_PATHS", "agent_core.portal.linking.DEFAULT_PATHS"):
            patcher = patch(target, self.paths)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("agent_core.integrations.audit_log.record_decision")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _seed(self, *records):
        self.paths.sales_invoices.parent.mkdir(parents=True, exist_ok=True)
        self.paths.sales_invoices.write_text(json.dumps(list(records)), encoding="utf-8")

    def _stored(self):
        if not self.paths.sales_invoices.exists():
            return []
        return json.loads(self.paths.sales_invoices.read_text(encoding="utf-8"))

    def _make_body(self, invoice_no="PWL/INV/2026/001", confirm_duplicate=False):
        from routers.invoices import InvoiceItem, InvoiceRequest

        return InvoiceRequest(
            invoice_no=invoice_no,
            invoice_date="2026-10-09",
            client_name="Tamilnadu Newsprint",
            items=[InvoiceItem(desc="Omega 77", qty=5, rate=500)],
            confirm_duplicate=confirm_duplicate,
            # The store enforces the desk matrix now, so the real session
            # identity has to be present.
            acting_role="desk1",
            actor="lijo (desk1)",
        )

    def _run(self, body):
        from routers.invoices import create_invoice

        # Stock deduction is OFF by default as of the 2026-12-03 urgent
        # fix (Tally is the real source of truth; see
        # agent_core/portal/stock_deduction_gate.py and
        # tests/test_portal_sales_invoices.py for that behaviour). This
        # file's own real subject — the duplicate-invoice guard never
        # double-deducting — is independent of that flag, so it is forced
        # ON here to keep testing exactly what it always tested.
        with patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("agent_core.portal.stock_deduction_gate.is_stock_deduction_enabled", return_value=True), \
             patch("routers.invoices.invalidate"):
            return create_invoice(body), mock_deduct

    def test_fresh_invoice_no_saves_and_deducts_stock_unaffected(self):
        result, mock_deduct = self._run(self._make_body())

        self.assertEqual(len(self._stored()), 1)
        mock_deduct.assert_called_once()
        self.assertNotIn("stock_deduction_skipped", result)

    def test_real_duplicate_without_confirmation_is_rejected_with_409_never_saved(self):
        self._seed(EXISTING_INVOICE)

        with self.assertRaises(HTTPException) as ctx:
            self._run(self._make_body())

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("already exists", ctx.exception.detail)
        # The original survives untouched.
        stored = self._stored()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["client_name"], "Old Client")

    def test_real_duplicate_rejection_never_deducts_stock(self):
        self._seed(EXISTING_INVOICE)

        from routers.invoices import create_invoice

        with patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("routers.invoices.invalidate"):
            with self.assertRaises(HTTPException):
                create_invoice(self._make_body())

        mock_deduct.assert_not_called()

    def test_confirmed_duplicate_overwrites_but_never_re_deducts_stock(self):
        self._seed(EXISTING_INVOICE)
        result, mock_deduct = self._run(self._make_body(confirm_duplicate=True))

        stored = self._stored()
        self.assertEqual(len(stored), 1)  # replaced, never appended
        self.assertEqual(stored[0]["client_name"], "Tamilnadu Newsprint")
        mock_deduct.assert_not_called()  # the one real guarantee this fix makes
        self.assertTrue(result["stock_deduction_skipped"])
        self.assertIn("NOT", result["stock_deduction_note"])

    def test_a_different_invoice_no_is_never_treated_as_a_duplicate(self):
        self._seed(EXISTING_INVOICE)
        result, mock_deduct = self._run(self._make_body(invoice_no="PWL/INV/2026/002"))

        self.assertEqual(len(self._stored()), 2)
        mock_deduct.assert_called_once()
        self.assertNotIn("stock_deduction_skipped", result)


if __name__ == "__main__":
    unittest.main()
