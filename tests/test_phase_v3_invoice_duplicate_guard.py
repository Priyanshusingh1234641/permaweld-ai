"""MASTER TASK v3, Part 7 — the /invoices duplicate-invoice / double-
stock-deduction fix (fastapi_service/routers/invoices.py).

Real risk, confirmed by reading the code before this fix: modules_data.
save_sales_invoice() silently overwrites by invoice_no, and stock was
always re-deducted unconditionally afterward — a retried/re-submitted
request for the same invoice_no would double-deduct stock for the same
real-world dispatch. Every real dependency (modules_data, utils.
stock_loader) is mocked here; this proves the router's own guard logic,
not those modules' real behavior.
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

from fastapi import HTTPException


def _gst_calc(subtotal, rate, state):
    return {"type": "IGST", "cgst_amount": 0.0, "sgst_amount": 0.0, "igst_amount": subtotal * rate / 100, "gst_amount": subtotal * rate / 100, "grand_total": subtotal * (1 + rate / 100)}


class TestInvoiceDuplicateGuard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._stock_file = str(Path(self._tmp.name) / "stock_transactions.json")

    def _make_body(self, invoice_no="PWL/INV/2026/001", confirm_duplicate=False):
        from routers.invoices import InvoiceItem, InvoiceRequest

        return InvoiceRequest(
            invoice_no=invoice_no,
            invoice_date="2026-10-09",
            client_name="Tamilnadu Newsprint",
            items=[InvoiceItem(desc="Omega 77", qty=5, rate=500)],
            confirm_duplicate=confirm_duplicate,
        )

    def test_fresh_invoice_no_saves_and_deducts_stock_unaffected(self):
        from routers.invoices import create_invoice

        with patch("modules_data.load_sales_invoices", return_value=[]), \
             patch("modules_data.save_sales_invoice", return_value=True) as mock_save, \
             patch("modules_data.calculate_gst", side_effect=_gst_calc), \
             patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("services.cache.invalidate"):
            result = create_invoice(self._make_body())

        mock_save.assert_called_once()
        mock_deduct.assert_called_once()
        self.assertNotIn("stock_deduction_skipped", result)

    def test_real_duplicate_without_confirmation_is_rejected_with_409_never_saved(self):
        from routers.invoices import create_invoice

        existing = {"invoice_no": "PWL/INV/2026/001", "client_name": "Old Client", "grand_total": 1000, "created_at": "2026-10-01 10:00"}
        with patch("modules_data.load_sales_invoices", return_value=[existing]), \
             patch("modules_data.save_sales_invoice") as mock_save, \
             patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("services.cache.invalidate"):
            with self.assertRaises(HTTPException) as ctx:
                create_invoice(self._make_body())

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("already exists", ctx.exception.detail)
        mock_save.assert_not_called()
        mock_deduct.assert_not_called()

    def test_confirmed_duplicate_overwrites_but_never_re_deducts_stock(self):
        from routers.invoices import create_invoice

        existing = {"invoice_no": "PWL/INV/2026/001", "client_name": "Old Client", "grand_total": 1000, "created_at": "2026-10-01 10:00"}
        with patch("modules_data.load_sales_invoices", return_value=[existing]), \
             patch("modules_data.save_sales_invoice", return_value=True) as mock_save, \
             patch("modules_data.calculate_gst", side_effect=_gst_calc), \
             patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("services.cache.invalidate"):
            result = create_invoice(self._make_body(confirm_duplicate=True))

        mock_save.assert_called_once()
        mock_deduct.assert_not_called()  # the one real guarantee this fix makes
        self.assertTrue(result["stock_deduction_skipped"])
        self.assertIn("NOT", result["stock_deduction_note"])

    def test_a_different_invoice_no_is_never_treated_as_a_duplicate(self):
        from routers.invoices import create_invoice

        existing = {"invoice_no": "PWL/INV/2026/001", "client_name": "Old Client", "grand_total": 1000, "created_at": "2026-10-01 10:00"}
        with patch("modules_data.load_sales_invoices", return_value=[existing]), \
             patch("modules_data.save_sales_invoice", return_value=True) as mock_save, \
             patch("modules_data.calculate_gst", side_effect=_gst_calc), \
             patch("utils.stock_loader.update_stock_dispatch") as mock_deduct, \
             patch("routers.invoices.STOCK_TRANSACTIONS_FILE", self._stock_file), \
             patch("services.cache.invalidate"):
            result = create_invoice(self._make_body(invoice_no="PWL/INV/2026/002"))

        mock_save.assert_called_once()
        mock_deduct.assert_called_once()
        self.assertNotIn("stock_deduction_skipped", result)


if __name__ == "__main__":
    unittest.main()
