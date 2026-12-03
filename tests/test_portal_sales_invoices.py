"""Sales Invoices — Mani's 21 May 2026 email, PART 4 (reworked 2026-12-03).

Hermetic: every test points PortalPaths at a tmpdir and patches
record_decision, so data/sales_invoices.json and the real hash-chained
audit log are never touched. Stock deduction is patched out too — these
tests must never write data/stock_transactions.json.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

AWARD = {
    "offer_no": "Q-360/12/2026",
    "category": "Product",
    "client_name": "JA Engineering",
    "address": "Peenya Industrial Area",
    "state": "Maharashtra",
    "po_no": "PO-7788",
    "po_date": "2026-11-30",
    "product_type": "OMEGA 51",
    "awarded_value": 118000,
}

QUOTE = {
    "quote_no": "Q-360/12/2026",
    "date": "2026-12-01",
    "client_name": "JA Engineering",
    "client_addr": "Peenya Industrial Area",
    "client_state": "Maharashtra",
    "grand_total": 118000,
    "saved_by": "desk2",
}


class InvoiceCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

        from agent_core.portal.config import PortalPaths

        self.paths = PortalPaths.under(self.root)
        for target in ("agent_core.portal.config.DEFAULT_PATHS", "agent_core.portal.linking.DEFAULT_PATHS"):
            patcher = patch(target, self.paths)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target in (
            "agent_core.integrations.audit_log.record_decision",
            "routers.invoices.invalidate",
            "routers.invoices._deduct_stock",
        ):
            patcher = patch(target)
            setattr(self, target.rsplit(".", 1)[-1].lstrip("_") or "patched", patcher.start())
            self.addCleanup(patcher.stop)

    def write(self, path, records):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(records), encoding="utf-8")

    def stored(self):
        return json.loads(Path(self.paths.sales_invoices).read_text(encoding="utf-8"))

    def body(self, **over):
        from routers.invoices import InvoiceRequest

        defaults = dict(
            invoice_no="PWL/INV/2026/001",
            invoice_date="2026-12-03",
            client_name="JA Engineering",
            state="Karnataka",
            items=[{"desc": "OMEGA 51", "qty": 2, "rate": 1000, "unit": "KG"}],
            acting_role="desk1",
            actor="lijo (desk1)",
        )
        defaults.update(over)
        return InvoiceRequest(**defaults)


class TestGstOnTheInvoice(InvoiceCase):
    def test_karnataka_billing_is_cgst_plus_sgst(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(state="Karnataka", gst_rate=18))
        self.assertEqual(result["gst_type"], "CGST+SGST")
        self.assertEqual((result["cgst_amount"], result["sgst_amount"]), (180.0, 180.0))
        self.assertEqual(result["igst_amount"], 0.0)
        self.assertEqual(result["gst_amount"], 360.0)
        self.assertEqual(result["grand_total"], 2360.0)

    def test_another_state_is_igst(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(state="Maharashtra", gst_rate=18))
        self.assertEqual(result["gst_type"], "IGST")
        self.assertEqual(result["igst_amount"], 360.0)
        self.assertEqual((result["cgst_amount"], result["sgst_amount"]), (0.0, 0.0))
        self.assertEqual(result["grand_total"], 2360.0)

    def test_apply_gst_off_means_no_tax_at_all(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(apply_gst=False))
        self.assertEqual(result["gst_type"], "NONE")
        self.assertEqual(result["gst_amount"], 0.0)
        self.assertEqual(result["grand_total"], result["subtotal"])
        self.assertEqual(result["grand_total"], 2000.0)

    def test_every_rate_in_the_dropdown_is_accepted(self):
        from routers.invoices import create_invoice

        for i, rate in enumerate((0, 5, 12, 18, 28)):
            result = create_invoice(self.body(invoice_no=f"INV-{i}", gst_rate=rate))
            self.assertEqual(result["gst_rate"], float(rate), rate)

    def test_an_off_list_rate_is_refused_in_plain_english(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        with self.assertRaises(HTTPException) as ctx:
            create_invoice(self.body(gst_rate=17.5))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("must be one of", ctx.exception.detail)

    def test_totals_are_rounded_to_two_decimals(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(items=[{"desc": "X", "qty": 3, "rate": 33.333}], gst_rate=18))
        self.assertEqual(result["subtotal"], 100.0)
        self.assertEqual(result["grand_total"], 118.0)
        # Every stored money figure must be 2dp, never a raw float.
        for field in ("subtotal", "gst_amount", "grand_total", "cgst_amount", "sgst_amount"):
            self.assertEqual(round(result[field], 2), result[field], field)

    def test_cgst_plus_sgst_always_equals_the_gst_amount(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(items=[{"desc": "X", "qty": 1, "rate": 333.33}], gst_rate=5))
        self.assertEqual(round(result["cgst_amount"] + result["sgst_amount"], 2), result["gst_amount"])

    def test_the_grand_total_in_words_is_stored(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(items=[{"desc": "X", "qty": 1, "rate": 100000}], apply_gst=False))
        self.assertEqual(result["grand_total_in_words"], "Rupees One Lakh Only")

    def test_a_client_sent_line_total_is_recomputed_never_trusted(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(items=[{"desc": "X", "qty": 2, "rate": 1000, "total_price": 999999}]))
        self.assertEqual(result["items"][0]["total_price"], 2000.0)
        self.assertEqual(result["subtotal"], 2000.0)

    def test_an_unrecognised_state_falls_to_igst_not_karnataka(self):
        from routers.invoices import create_invoice

        self.assertEqual(create_invoice(self.body(state="Atlantis"))["gst_type"], "IGST")


class TestInvoiceFieldsManiAskedFor(InvoiceCase):
    def test_every_new_header_field_is_stored(self):
        from routers.invoices import create_invoice

        create_invoice(self.body(
            address="Peenya Industrial Area", city="Bengaluru", pincode="560058",
            client_gstin="29AADCP6488R1Z9", po_no="PO-7788", po_date="2026-11-30",
            type_of_supply="OMEGA 51", offer_no="Q-360/12/2026",
        ))
        row = self.stored()[0]
        self.assertEqual(row["address"], "Peenya Industrial Area")
        self.assertEqual(row["city"], "Bengaluru")
        self.assertEqual(row["pincode"], "560058")
        self.assertEqual(row["client_gstin"], "29AADCP6488R1Z9")
        self.assertEqual(row["po_no"], "PO-7788")
        self.assertEqual(row["po_date"], "2026-11-30")
        self.assertEqual(row["type_of_supply"], "OMEGA 51")
        self.assertEqual(row["offer_no"], "Q-360/12/2026")

    def test_the_state_code_is_derived_not_taken_from_the_client(self):
        """A client-supplied state_code must never contradict the state."""
        from routers.invoices import create_invoice

        result = create_invoice(self.body(state="Tamil Nadu", state_code="99"))
        self.assertEqual(result["state_code"], "33")

    def test_hsn_is_kept_per_line_and_stays_optional(self):
        from routers.invoices import create_invoice

        result = create_invoice(self.body(items=[
            {"desc": "A", "qty": 1, "rate": 100, "hsn": "34031900"},
            {"desc": "B", "qty": 1, "rate": 100},
        ]))
        self.assertEqual(result["items"][0]["hsn"], "34031900")
        self.assertEqual(result["items"][1]["hsn"], "")

    def test_a_bad_gstin_is_refused_in_plain_english(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        with self.assertRaises(HTTPException) as ctx:
            create_invoice(self.body(client_gstin="29AADCP6488R1Z0"))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("check digit", ctx.exception.detail)

    def test_a_blank_gstin_is_fine(self):
        from routers.invoices import create_invoice

        self.assertEqual(create_invoice(self.body(client_gstin=""))["client_gstin"], "")

    def test_a_gstin_from_another_state_warns_but_still_saves(self):
        """A customer can legitimately be billed at a branch elsewhere."""
        from routers.invoices import create_invoice

        result = create_invoice(self.body(state="Karnataka", client_gstin="27AADCP6488R1ZD"))
        self.assertIn("gstin_warning", result)
        self.assertIn("Saved as entered", result["gstin_warning"])
        self.assertEqual(len(self.stored()), 1)

    def test_payment_status_defaults_to_unpaid_and_is_validated(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        self.assertEqual(create_invoice(self.body())["payment_status"], "Unpaid")
        with self.assertRaises(HTTPException) as ctx:
            create_invoice(self.body(invoice_no="INV-X", payment_status="Maybe"))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("Unpaid", ctx.exception.detail)

    def test_payment_can_be_updated_without_resubmitting_the_invoice(self):
        from routers.invoices import PaymentUpdate, create_invoice, update_payment

        create_invoice(self.body())
        updated = update_payment(
            "PWL/INV/2026/001",
            PaymentUpdate(payment_status="Partly paid", paid_amount=1000, paid_date="2026-12-10",
                          acting_role="desk1", actor="lijo (desk1)"),
        )
        self.assertEqual(updated["payment_status"], "Partly paid")
        self.assertEqual(updated["paid_amount"], 1000)
        # The invoice's own figures are untouched by a payment update.
        self.assertEqual(updated["grand_total"], 2360.0)


class TestUniqueInvoiceNumber(InvoiceCase):
    def test_a_duplicate_is_refused_with_the_existing_details(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        create_invoice(self.body())
        with self.assertRaises(HTTPException) as ctx:
            create_invoice(self.body(client_name="Someone Else"))

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("PWL/INV/2026/001 already exists", ctx.exception.detail)
        self.assertIn("confirm_duplicate=true", ctx.exception.detail)
        self.assertEqual(len(self.stored()), 1)
        self.assertEqual(self.stored()[0]["client_name"], "JA Engineering")

    def test_a_confirmed_overwrite_never_re_deducts_stock_even_with_the_flag_on(self):
        from unittest.mock import patch

        from routers.invoices import create_invoice

        with patch("agent_core.portal.stock_deduction_gate.is_stock_deduction_enabled", return_value=True):
            create_invoice(self.body())
            result = create_invoice(self.body(client_name="Corrected Name", confirm_duplicate=True))

        self.assertEqual(len(self.stored()), 1)
        self.assertEqual(self.stored()[0]["client_name"], "Corrected Name")
        self.assertTrue(result["stock_deduction_skipped"])
        # Deducted once for the original, never again for the overwrite —
        # this guard is independent of the enable flag.
        self.deduct_stock.assert_called_once()

    def test_stock_is_not_deducted_by_default(self):
        """Urgent fix, 2026-12-03: Tally is the real source of truth for
        stock, and these invoices are also entered in Tally, so deducting
        here too would double-count. Checked on inspection: this had
        never fired on a real invoice (0 entries in
        data/stock_transactions.json are marked auto_deducted) — disabled
        here before it could, rather than after."""
        from routers.invoices import create_invoice

        result = create_invoice(self.body())
        self.deduct_stock.assert_not_called()
        self.assertFalse(result["stock_deduction_applied"])

    def test_stock_is_deducted_when_the_flag_is_explicitly_enabled(self):
        from unittest.mock import patch

        from routers.invoices import create_invoice

        with patch("agent_core.portal.stock_deduction_gate.is_stock_deduction_enabled", return_value=True):
            result = create_invoice(self.body())

        self.deduct_stock.assert_called_once()
        self.assertTrue(result["stock_deduction_applied"])

    def test_the_flag_defaults_off_when_the_env_var_is_unset(self):
        import os
        from unittest.mock import patch

        from agent_core.portal.stock_deduction_gate import is_stock_deduction_enabled

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PORTAL_STOCK_DEDUCTION_ENABLED", None)
            self.assertFalse(is_stock_deduction_enabled())

    def test_the_flag_requires_the_exact_string_true(self):
        import os
        from unittest.mock import patch

        from agent_core.portal.stock_deduction_gate import is_stock_deduction_enabled

        for value, expected in (("true", True), ("TRUE", True), ("  True  ".strip(), True),
                                 ("false", False), ("1", False), ("yes", False), ("", False)):
            with patch.dict(os.environ, {"PORTAL_STOCK_DEDUCTION_ENABLED": value}):
                self.assertEqual(is_stock_deduction_enabled(), expected, value)

    def test_a_blank_number_falls_back_to_the_auto_one(self):
        from routers.invoices import create_invoice

        with patch("modules_data.get_next_invoice_no", return_value="PWL/INV/2026/042"):
            result = create_invoice(self.body(invoice_no=""))
        self.assertEqual(result["invoice_no"], "PWL/INV/2026/042")

    def test_items_must_have_a_real_price(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        for items in ([{"desc": "X", "qty": 1, "rate": 0}], [{"desc": "X", "qty": 0, "rate": 100}]):
            with self.assertRaises(HTTPException) as ctx:
                create_invoice(self.body(items=items))
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("greater than zero", ctx.exception.detail)


class TestOwnershipAndAudit(InvoiceCase):
    def test_the_owner_comes_from_the_session(self):
        from routers.invoices import create_invoice

        create_invoice(self.body(acting_role="desk1", actor="lijo (desk1)"))
        row = self.stored()[0]
        self.assertEqual(row["created_by"], "lijo (desk1)")
        self.assertEqual(row["created_by_role"], "desk1")
        self.assertEqual(row["owning_desk"], "desk1")

    def test_an_audit_entry_is_written_without_customer_data(self):
        from routers.invoices import create_invoice

        create_invoice(self.body(
            client_name="Jindal Aluminium Limited", address="Tumkur Road",
            client_gstin="29AADCP6488R1Z9",
        ))
        module, item_id, decision, actor = self.record_decision.call_args[0]
        self.assertEqual((module, item_id, decision), ("sales", "PWL/INV/2026/001", "created"))
        self.assertEqual(actor, "lijo (desk1)")

        blob = repr(self.record_decision.call_args_list).lower()
        for leaked in ("jindal", "tumkur", "29aadcp"):
            self.assertNotIn(leaked, blob, leaked)

    def test_the_grand_total_is_in_the_audit_entry(self):
        from routers.invoices import create_invoice

        create_invoice(self.body())
        extra = self.record_decision.call_args[1]["extra"]
        self.assertEqual(extra["new_grand_total"], 2360.0)


class TestInvoicePermissions(InvoiceCase):
    def test_desk1_sales_can_create(self):
        from routers.invoices import create_invoice

        self.assertEqual(create_invoice(self.body(acting_role="desk1"))["invoice_no"], "PWL/INV/2026/001")

    def test_md_can_create(self):
        from routers.invoices import create_invoice

        self.assertEqual(create_invoice(self.body(acting_role="md", actor="md"))["invoice_no"], "PWL/INV/2026/001")

    def test_desk2_tender_CAN_create_an_invoice(self):
        """Bug 1, urgent fix 2026-12-03: Mani (desk2) saving an invoice
        used to 403 here — desk2 now has full write on Sales, same as
        desk1."""
        from routers.invoices import create_invoice

        result = create_invoice(self.body(acting_role="desk2", actor="mani (desk2)"))
        self.assertEqual(result["invoice_no"], "PWL/INV/2026/001")
        self.assertEqual(self.stored()[0]["created_by"], "mani (desk2)")

    def test_desk3_accounts_cannot_create_an_invoice(self):
        from fastapi import HTTPException

        from routers.invoices import create_invoice

        with self.assertRaises(HTTPException) as ctx:
            create_invoice(self.body(acting_role="desk3", actor="accounts"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_desk4_stock_cannot_even_list_invoices(self):
        from fastapi import HTTPException

        from routers.invoices import list_invoices

        with self.assertRaises(HTTPException) as ctx:
            list_invoices(role="desk4")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_desk3_accounts_can_read_every_invoice(self):
        from routers.invoices import create_invoice, list_invoices

        create_invoice(self.body())
        self.assertEqual(len(list_invoices(role="desk3")["invoices"]), 1)

    def test_desk2_sees_every_invoice_now_not_just_their_own_chain(self):
        """Retired scoping, urgent fix 2026-12-03: desk2 has full write on
        Sales now (same as desk1), so there is no more "own chain only"
        view — a write role sees the whole list like every other write
        role. (The old scoped-read behaviour, when desk2 was read-only,
        is still unit-tested directly on agent_core.portal.permissions.
        sales_visible_to() — it is simply no longer invoked here.)"""
        from routers.invoices import create_invoice, list_invoices

        self.write(self.paths.quote_log, [QUOTE])  # saved_by desk2
        create_invoice(self.body(invoice_no="INV-OWNED", offer_no="Q-360/12/2026"))
        create_invoice(self.body(invoice_no="INV-OTHER", offer_no="Q-111/01/2026"))
        create_invoice(self.body(invoice_no="INV-UNLINKED"))

        for role in ("desk2", "desk1", "md"):
            self.assertEqual(len(list_invoices(role=role)["invoices"]), 3, role)

    def test_desk2_CAN_open_any_invoice_now(self):
        from routers.invoices import create_invoice, get_invoice

        self.write(self.paths.quote_log, [QUOTE])
        create_invoice(self.body(invoice_no="INV-OTHER", offer_no="Q-111/01/2026"))
        self.assertEqual(get_invoice("INV-OTHER", role="desk2")["invoice_no"], "INV-OTHER")

    def test_desk2_CAN_change_a_payment_status_now(self):
        from routers.invoices import PaymentUpdate, create_invoice, update_payment

        create_invoice(self.body())
        updated = update_payment("PWL/INV/2026/001", PaymentUpdate(payment_status="Paid", acting_role="desk2", actor="mani (desk2)"))
        self.assertEqual(updated["payment_status"], "Paid")


class TestAwardedPickerData(InvoiceCase):
    def test_it_carries_what_the_invoice_auto_fills(self):
        from routers.invoices import awarded

        self.write(self.paths.awarded, [AWARD])
        self.write(self.paths.quote_log, [QUOTE])
        row = awarded(role="desk1")["rows"][0]

        self.assertEqual(row["offer_no"], "Q-360/12/2026")
        self.assertEqual(row["client_name"], "JA Engineering")
        self.assertEqual(row["address"], "Peenya Industrial Area")
        self.assertEqual(row["state"], "Maharashtra")
        self.assertEqual(row["state_code"], "27")  # derived
        self.assertEqual(row["type_of_supply"], "OMEGA 51")
        self.assertEqual(row["awarded_value"], 118000.0)

    def test_it_reports_how_much_has_already_been_invoiced(self):
        from routers.invoices import awarded, create_invoice

        self.write(self.paths.awarded, [AWARD])
        create_invoice(self.body(offer_no="Q-360/12/2026"))
        row = awarded(role="desk1")["rows"][0]
        self.assertEqual(row["invoiced_count"], 1)
        self.assertEqual(row["invoiced_total"], 2360.0)

    def test_an_award_with_no_po_is_still_offered(self):
        """The old screen filtered these out, so they could never be
        invoiced at all."""
        from routers.invoices import awarded

        self.write(self.paths.awarded, [{**AWARD, "po_no": ""}])
        self.assertEqual(len(awarded(role="desk1")["rows"]), 1)

    def test_desk4_cannot_read_the_awarded_list(self):
        from fastapi import HTTPException

        from routers.invoices import awarded

        with self.assertRaises(HTTPException) as ctx:
            awarded(role="desk4")
        self.assertEqual(ctx.exception.status_code, 403)


class TestInvoiceMeta(InvoiceCase):
    def test_it_serves_every_dropdown_the_form_needs(self):
        from routers.invoices import meta

        payload = meta()
        self.assertEqual(len(payload["states"]), 37)
        self.assertEqual(payload["state_codes"]["Karnataka"], "29")
        self.assertEqual(payload["gst_rates"], [0, 5, 12, 18, 28])
        self.assertEqual(payload["default_gst_rate"], 18.0)
        self.assertEqual(payload["payment_statuses"], ["Unpaid", "Partly paid", "Paid"])


if __name__ == "__main__":
    unittest.main()
