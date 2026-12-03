"""Ownership, uniqueness and audit for the three Portal modules.

Hermetic: every PortalStore here is built on a fresh tempfile, so nothing
touches data/tenders.json, data/awarded.json or data/sales_invoices.json.
The audit log is always patched — record_decision appends to a real
hash-chained file and must never be written by a test.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal import (  # noqa: E402
    MODULE_AWARDED,
    MODULE_QUOTATION,
    MODULE_SALES,
    DuplicateKeyError,
    PortalPermissionError,
    PortalStore,
    RecordNotFoundError,
    can_read,
    can_write,
    require_write,
    sales_visible_to,
)

FIXED_NOW = datetime(2026, 12, 3, 9, 30)


class StoreCase(unittest.TestCase):
    """Base: a throwaway store plus a patched audit log."""

    module = MODULE_AWARDED
    key_field = "offer_no"
    label = "Offer number"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = str(Path(self._tmp.name) / "records.json")
        self.store = PortalStore(
            self.path, module=self.module, key_field=self.key_field, label=self.label, now=lambda: FIXED_NOW
        )
        patcher = patch("agent_core.integrations.audit_log.record_decision")
        self.audit = patcher.start()
        self.addCleanup(patcher.stop)

    def on_disk(self) -> list[dict]:
        return json.loads(Path(self.path).read_text(encoding="utf-8"))

    def seed(self, *records: dict) -> None:
        Path(self.path).write_text(json.dumps(list(records)), encoding="utf-8")


class TestOwnershipIsStampedFromTheSession(StoreCase):
    def test_create_records_who_made_it_and_which_desk_owns_it(self):
        created = self.store.create({"offer_no": "PWL/OFF/2026/001"}, role="desk2", actor="mani (desk2)")
        self.assertEqual(created["created_by"], "mani (desk2)")
        self.assertEqual(created["created_by_role"], "desk2")
        self.assertEqual(created["owning_desk"], "desk2")
        self.assertEqual(created["created_at"], "2026-12-03 09:30")

    def test_a_client_supplied_owner_is_ignored_never_trusted(self):
        """The body may claim anything; the session decides."""
        created = self.store.create(
            {"offer_no": "A1", "created_by": "md", "created_by_role": "md", "owning_desk": "desk1"},
            role="desk2", actor="mani (desk2)",
        )
        self.assertEqual(created["created_by"], "mani (desk2)")
        self.assertEqual(created["created_by_role"], "desk2")
        self.assertEqual(created["owning_desk"], "desk2")

    def test_an_edit_never_transfers_ownership(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani (desk2)")
        updated = self.store.update("A1", {"awarded_value": 500}, role="md", actor="priyanshu (md)")
        self.assertEqual(updated["created_by"], "mani (desk2)")
        self.assertEqual(updated["created_by_role"], "desk2")
        self.assertEqual(updated["last_edited_by"], "priyanshu (md)")
        self.assertEqual(updated["created_at"], "2026-12-03 09:30")


class TestUniqueness(StoreCase):
    def test_creating_a_duplicate_key_is_refused_not_silently_overwritten(self):
        """The real bug this replaces: save_awarded()/save_tender()
        overwrote the existing record, losing it without a word."""
        self.store.create({"offer_no": "A1", "awarded_value": 100}, role="desk2", actor="mani")
        with self.assertRaises(DuplicateKeyError) as ctx:
            self.store.create({"offer_no": "A1", "awarded_value": 999}, role="desk2", actor="mani")
        self.assertEqual(str(ctx.exception), "Offer number A1 already exists")
        records = self.on_disk()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["awarded_value"], 100)  # original survived

    def test_renaming_onto_a_taken_key_is_refused(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        self.store.create({"offer_no": "A2"}, role="desk2", actor="mani")
        with self.assertRaises(DuplicateKeyError):
            self.store.update("A1", {}, role="desk2", actor="mani", new_key="A2")
        self.assertEqual({r["offer_no"] for r in self.on_disk()}, {"A1", "A2"})

    def test_renaming_to_a_free_key_works(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        updated = self.store.update("A1", {}, role="desk2", actor="mani", new_key="A9")
        self.assertEqual(updated["offer_no"], "A9")
        self.assertEqual([r["offer_no"] for r in self.on_disk()], ["A9"])

    def test_re_saving_a_record_under_its_own_key_is_not_a_duplicate(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        self.store.update("A1", {"awarded_value": 7}, role="desk2", actor="mani", new_key="A1")
        self.assertEqual(self.on_disk()[0]["awarded_value"], 7)

    def test_a_blank_key_is_refused(self):
        for blank in ("", "   ", None):
            with self.assertRaises(ValueError):
                self.store.create({"offer_no": blank}, role="desk2", actor="mani")

    def test_an_unknown_key_404s_on_update_and_delete(self):
        for call in (
            lambda: self.store.update("NOPE", {}, role="desk2", actor="mani"),
            lambda: self.store.delete("NOPE", role="desk2", actor="mani"),
            lambda: self.store.set_status("NOPE", "Awarded", role="desk2", actor="mani"),
        ):
            with self.assertRaises(RecordNotFoundError):
                call()


class TestAuditNeverCarriesCustomerData(StoreCase):
    CUSTOMER = {
        "offer_no": "A1",
        "client_name": "Jindal Aluminium Limited",
        "address": "Tumkur Road, Bengaluru",
        "client_gstin": "29AADCP6488R1Z9",
        "phone": "9876543210",
        "email": "buyer@example.com",
        "contact_person": "Mr Buyer",
        "remarks": "discussed on call with the plant head",
        "awarded_value": 250000,
    }

    def _audit_blob(self) -> str:
        return repr(self.audit.call_args_list).lower()

    def test_create_is_audited_with_the_number_and_actor_only(self):
        self.store.create(dict(self.CUSTOMER), role="desk2", actor="mani (desk2)")
        source_type, item_id, decision, actor = self.audit.call_args[0]
        self.assertEqual((source_type, item_id, decision, actor), (MODULE_AWARDED, "A1", "created", "mani (desk2)"))

    def test_no_customer_identity_reaches_the_log_on_create(self):
        self.store.create(dict(self.CUSTOMER), role="desk2", actor="mani")
        blob = self._audit_blob()
        for leaked in ("jindal", "tumkur", "29aadcp", "9876543210", "buyer@example.com", "mr buyer", "plant head"):
            self.assertNotIn(leaked, blob, leaked)

    def test_an_edit_logs_changed_field_NAMES_not_their_values(self):
        self.store.create(dict(self.CUSTOMER), role="desk2", actor="mani")
        self.audit.reset_mock()
        self.store.update("A1", {"client_name": "Someone Else Entirely", "awarded_value": 300000}, role="desk2", actor="mani")

        extra = self.audit.call_args[1]["extra"]
        self.assertIn("client_name", extra["changed_fields"])  # the NAME is fine
        self.assertNotIn("someone else entirely", self._audit_blob())  # the VALUE is not
        # A total is a business number, not customer identity — old/new kept.
        self.assertEqual(extra["old_awarded_value"], 250000)
        self.assertEqual(extra["new_awarded_value"], 300000)

    def test_a_status_change_is_its_own_audited_action(self):
        self.store.create({"offer_no": "A1", "status": "Draft"}, role="desk2", actor="mani")
        self.audit.reset_mock()
        self.store.set_status("A1", "Awarded", role="desk2", actor="mani", status_date="2026-12-03")

        _, item_id, decision, _ = self.audit.call_args[0]
        self.assertEqual((item_id, decision), ("A1", "status_changed"))
        extra = self.audit.call_args[1]["extra"]
        self.assertEqual((extra["old_status"], extra["new_status"]), ("Draft", "Awarded"))

    def test_a_delete_is_audited(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        self.audit.reset_mock()
        self.store.delete("A1", role="desk2", actor="mani")
        self.assertEqual(self.audit.call_args[0][2], "deleted")
        self.assertEqual(self.on_disk(), [])


class TestAtomicWrites(StoreCase):
    def test_a_failed_write_leaves_the_previous_store_intact(self):
        """The old helpers used a bare open(..., "w"), so an interrupted
        write truncated the whole file."""
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        before = Path(self.path).read_text(encoding="utf-8")

        with patch("json.dump", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.store.create({"offer_no": "A2"}, role="desk2", actor="mani")

        self.assertEqual(Path(self.path).read_text(encoding="utf-8"), before)

    def test_no_temp_files_are_left_behind(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        self.assertEqual([p.name for p in Path(self._tmp.name).glob("*.tmp")], [])

    def test_a_missing_store_reads_as_empty(self):
        fresh = PortalStore(str(Path(self._tmp.name) / "nope.json"), module=MODULE_AWARDED, key_field="offer_no", label="Offer number")
        self.assertEqual(fresh.all_records("md"), [])


class TestDeskPermissionMatrix(unittest.TestCase):
    """The owner's 2026-12-03 clarification, asserted directly."""

    def test_desk2_tender_owns_quotations_and_awarded(self):
        for module in (MODULE_QUOTATION, MODULE_AWARDED):
            self.assertTrue(can_write(module, "desk2"), module)

    def test_desk2_can_read_and_write_sales(self):
        """Widened 2026-12-03 (urgent fix, Bug 1): Mani (desk2) saving an
        invoice used to 403, because this module gave desk2 read-only
        access. desk2 now has full write, same as desk1."""
        self.assertTrue(can_read(MODULE_SALES, "desk2"))
        self.assertTrue(can_write(MODULE_SALES, "desk2"))

    def test_desk1_sales_owns_invoices_and_also_writes_quotations(self):
        """Owner decision, 2026-12-03: "KEEP desk1 in QUOTATION_ROLES, Lijo
        (Sales desk) also creates quotations." Within quotations the
        own-records-only rule still applies — that is the quotation
        router's own _require_ownership(saved_by) check, not this matrix."""
        self.assertTrue(can_write(MODULE_SALES, "desk1"))
        self.assertTrue(can_write(MODULE_QUOTATION, "desk1"))

    def test_the_tender_tracker_is_desk2s_even_though_desk1_writes_quotations(self):
        """Quotation documents (quote_log.json) and the tender TRACKER
        (tenders.json) are separate modules. Sharing one made the owner's
        "desk1 also creates quotations" decision leak into tender tracking,
        and left this layer disagreeing with Express, which had always
        gated /tender/saved to desk2+md."""
        from agent_core.portal import MODULE_TENDER

        self.assertTrue(can_write(MODULE_TENDER, "desk2"))
        self.assertTrue(can_read(MODULE_TENDER, "desk1"))
        self.assertFalse(can_write(MODULE_TENDER, "desk1"))
        self.assertFalse(can_read(MODULE_TENDER, "desk3"))
        self.assertFalse(can_read(MODULE_TENDER, "desk4"))
        self.assertTrue(can_write(MODULE_TENDER, "md"))

    def test_desk1_can_read_but_not_write_awarded(self):
        """The whole point of the owner's carve-out: Lijo must open Mani's
        Awarded entry to raise the invoice from it, but not change it."""
        self.assertTrue(can_read(MODULE_AWARDED, "desk1"))
        self.assertFalse(can_write(MODULE_AWARDED, "desk1"))

    def test_desk3_accounts_is_read_only_on_sales_and_nothing_else(self):
        self.assertTrue(can_read(MODULE_SALES, "desk3"))
        self.assertFalse(can_write(MODULE_SALES, "desk3"))
        self.assertFalse(can_read(MODULE_QUOTATION, "desk3"))
        self.assertFalse(can_read(MODULE_AWARDED, "desk3"))

    def test_desk4_stock_has_no_access_to_any_of_the_three(self):
        for module in (MODULE_QUOTATION, MODULE_AWARDED, MODULE_SALES):
            self.assertFalse(can_read(module, "desk4"), module)
            self.assertFalse(can_write(module, "desk4"), module)

    def test_md_reads_and_writes_everything(self):
        for module in (MODULE_QUOTATION, MODULE_AWARDED, MODULE_SALES):
            self.assertTrue(can_read(module, "md"), module)
            self.assertTrue(can_write(module, "md"), module)

    def test_an_unknown_role_gets_nothing(self):
        for module in (MODULE_QUOTATION, MODULE_AWARDED, MODULE_SALES):
            self.assertFalse(can_read(module, "desk9"), module)
            self.assertFalse(can_read(module, ""), module)

    def test_read_only_refusal_says_which_desk_owns_the_work(self):
        with self.assertRaises(PortalPermissionError) as ctx:
            require_write(MODULE_AWARDED, "desk1")
        message = str(ctx.exception)
        self.assertIn("view", message)
        self.assertIn("desk2", message)

    def test_no_access_refusal_is_a_plain_statement(self):
        with self.assertRaises(PortalPermissionError) as ctx:
            require_write(MODULE_QUOTATION, "desk4")
        self.assertIn("does not have access", str(ctx.exception))


class TestPermissionsAreEnforcedByTheStoreNotJustTheUI(StoreCase):
    module = MODULE_AWARDED

    def test_desk1_cannot_create_an_awarded_entry(self):
        with self.assertRaises(PortalPermissionError):
            self.store.create({"offer_no": "A1"}, role="desk1", actor="lijo")
        self.assertFalse(Path(self.path).exists())

    def test_desk1_cannot_edit_or_delete_or_restatus_an_awarded_entry(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        for call in (
            lambda: self.store.update("A1", {"awarded_value": 1}, role="desk1", actor="lijo"),
            lambda: self.store.delete("A1", role="desk1", actor="lijo"),
            lambda: self.store.set_status("A1", "Lost", role="desk1", actor="lijo"),
        ):
            with self.assertRaises(PortalPermissionError):
                call()
        self.assertEqual(len(self.on_disk()), 1)

    def test_desk1_CAN_read_an_awarded_entry(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        self.assertEqual(self.store.get("A1", "desk1")["offer_no"], "A1")
        self.assertEqual(len(self.store.all_records("desk1")), 1)

    def test_desk4_cannot_even_read(self):
        self.store.create({"offer_no": "A1"}, role="desk2", actor="mani")
        with self.assertRaises(PortalPermissionError):
            self.store.all_records("desk4")


class TestSalesVisibilityForTheTenderDesk(unittest.TestCase):
    INVOICES = [
        {"invoice_no": "I1", "offer_no": "OWNED-1"},
        {"invoice_no": "I2", "offer_no": "SOMEONE-ELSE"},
        {"invoice_no": "I3"},  # no link at all
    ]

    def test_desk2_sees_only_invoices_linked_to_their_own_quotations(self):
        visible = sales_visible_to("desk2", self.INVOICES, {"OWNED-1"})
        self.assertEqual([i["invoice_no"] for i in visible], ["I1"])

    def test_an_unlinked_invoice_is_not_shown_to_desk2(self):
        """It cannot be established as theirs, and guessing would leak
        another desk's invoice."""
        visible = sales_visible_to("desk2", self.INVOICES, {"OWNED-1"})
        self.assertNotIn("I3", [i["invoice_no"] for i in visible])

    def test_desk1_and_md_see_every_invoice(self):
        for role in ("desk1", "md", "desk3"):
            self.assertEqual(len(sales_visible_to(role, self.INVOICES, set())), 3, role)


if __name__ == "__main__":
    unittest.main()
