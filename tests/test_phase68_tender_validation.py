"""Phase 68 — Final Production Readiness & Security Audit.

Covers the one fix made during this audit (S4 from PRODUCTION_READINESS_AUDIT.md):
POST /tender/saved and POST /tender/awarded previously had zero schema
validation at either layer (Express passed req.body straight through;
FastAPI took a bare `dict`, persisting whatever fields were submitted).
This file tests the new Pydantic models directly — no real business data
file is ever touched: `modules_data.save_tender`/`save_awarded`/
`load_tenders` are patched in every test that reaches the route handler.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


class TestSavedTenderEntryValidation(unittest.TestCase):
    def test_missing_offer_no_rejected(self):
        from pydantic import ValidationError

        from routers.tender import SavedTenderEntry

        with self.assertRaises(ValidationError):
            SavedTenderEntry(client_name="Acme Corp")

    def test_missing_client_name_rejected(self):
        from pydantic import ValidationError

        from routers.tender import SavedTenderEntry

        with self.assertRaises(ValidationError):
            SavedTenderEntry(offer_no="OFFER-001")

    def test_minimal_valid_entry_accepted(self):
        from routers.tender import SavedTenderEntry

        entry = SavedTenderEntry(offer_no="OFFER-001", client_name="Acme Corp")
        self.assertEqual(entry.offer_no, "OFFER-001")
        self.assertIsNone(entry.tender_value)

    def test_real_shaped_entry_accepted(self):
        """Matches next-app/types/tender.ts's TenderRecord exactly — the
        real shape the one existing frontend caller sends."""
        from routers.tender import SavedTenderEntry

        entry = SavedTenderEntry(
            offer_no="OFFER-002",
            date="2026-10-05",
            category="Product",
            client_name="Acme Corp",
            address="123 Main St",
            state="Karnataka",
            tender_value=50000,
            status="Pending",
            validity="30",
            remarks="",
            product_type="Valve",
            quantity="10",
            unit="KG",
            service_type="",
            audit_type="",
            no_audits="",
        )
        self.assertEqual(entry.tender_value, 50000)

    def test_optional_fields_never_set_stay_absent_from_what_is_persisted(self):
        """model_dump(exclude_none=True) — an omitted optional field is
        never written as an explicit null. acting_role/actor/is_update DO
        appear: they have non-None defaults because the server always
        stamps them (2026-12-03 ownership rework)."""
        from routers.tender import SavedTenderEntry

        entry = SavedTenderEntry(offer_no="OFFER-003", client_name="Acme Corp")
        self.assertEqual(
            entry.model_dump(exclude_none=True),
            {"offer_no": "OFFER-003", "client_name": "Acme Corp",
             "acting_role": "", "actor": "", "is_update": False},
        )

    def _tender_env(self):
        """A throwaway tenders.json + patched audit log."""
        import tempfile
        from pathlib import Path

        from agent_core.portal.config import PortalPaths

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        paths = PortalPaths.under(Path(tmp.name))
        for target in ("agent_core.portal.config.DEFAULT_PATHS", "agent_core.portal.linking.DEFAULT_PATHS"):
            patcher = patch(target, paths)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target in ("agent_core.integrations.audit_log.record_decision", "routers.tender.invalidate"):
            patcher = patch(target)
            patcher.start()
            self.addCleanup(patcher.stop)
        return paths

    def test_route_handler_saves_and_cross_notifies_on_status_change(self):
        import json

        from routers.tender import SavedTenderEntry, save_tender_entry

        paths = self._tender_env()
        entry = SavedTenderEntry(
            offer_no="OFFER-004", client_name="Acme Corp", status="Won",
            acting_role="desk2", actor="mani (desk2)",
        )
        with patch("routers.tender._add_cross_notif") as mock_notify:
            result = save_tender_entry(entry)

        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["updated"])
        mock_notify.assert_called_once()

        stored = json.loads(paths.tenders.read_text(encoding="utf-8"))
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["offer_no"], "OFFER-004")
        self.assertIn("created_at", stored[0])
        # Ownership, which this store never recorded before.
        self.assertEqual(stored[0]["created_by"], "mani (desk2)")
        self.assertEqual(stored[0]["created_by_role"], "desk2")

    def test_saving_a_NEW_entry_on_a_taken_offer_no_is_refused_not_overwritten(self):
        """The real bug this replaces: modules_data.save_tender() matched
        on offer_no and overwrote the existing record without a word."""
        import json

        from fastapi import HTTPException

        from routers.tender import SavedTenderEntry, save_tender_entry

        paths = self._tender_env()
        save_tender_entry(SavedTenderEntry(
            offer_no="OFFER-005", client_name="First Co", tender_value=100,
            acting_role="desk2", actor="mani",
        ))
        with self.assertRaises(HTTPException) as ctx:
            save_tender_entry(SavedTenderEntry(
                offer_no="OFFER-005", client_name="Second Co", tender_value=999,
                acting_role="desk2", actor="mani",
            ))

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail, "Offer number OFFER-005 already exists")
        stored = json.loads(paths.tenders.read_text(encoding="utf-8"))
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["client_name"], "First Co")  # original survived
        self.assertEqual(stored[0]["tender_value"], 100)

    def test_an_explicit_update_edits_the_existing_entry_in_place(self):
        import json

        from routers.tender import SavedTenderEntry, save_tender_entry

        paths = self._tender_env()
        save_tender_entry(SavedTenderEntry(
            offer_no="OFFER-006", client_name="Acme Corp", tender_value=100,
            acting_role="desk2", actor="mani",
        ))
        result = save_tender_entry(SavedTenderEntry(
            offer_no="OFFER-006", client_name="Acme Corp Renamed", tender_value=250,
            acting_role="desk2", actor="mani", is_update=True,
        ))

        self.assertTrue(result["updated"])
        stored = json.loads(paths.tenders.read_text(encoding="utf-8"))
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["tender_value"], 250)
        self.assertEqual(stored[0]["created_by"], "mani")  # ownership never transfers

    def test_a_desk_without_write_access_cannot_save_a_tender(self):
        from fastapi import HTTPException

        from routers.tender import SavedTenderEntry, save_tender_entry

        self._tender_env()
        with self.assertRaises(HTTPException) as ctx:
            save_tender_entry(SavedTenderEntry(
                offer_no="OFFER-007", client_name="Acme Corp",
                acting_role="desk1", actor="lijo (desk1)",
            ))
        self.assertEqual(ctx.exception.status_code, 403)


class TestAwardedTenderEntryValidation(unittest.TestCase):
    def test_missing_offer_no_rejected(self):
        from pydantic import ValidationError

        from routers.tender import AwardedTenderEntry

        with self.assertRaises(ValidationError):
            AwardedTenderEntry(client_name="Acme Corp")

    def test_minimal_valid_entry_accepted(self):
        from routers.tender import AwardedTenderEntry

        entry = AwardedTenderEntry(offer_no="OFFER-010")
        self.assertEqual(entry.offer_no, "OFFER-010")

    def test_real_shaped_entry_accepted(self):
        """Matches next-app/types/tender.ts's AwardedRecord exactly."""
        from routers.tender import AwardedTenderEntry

        entry = AwardedTenderEntry(
            offer_no="OFFER-011",
            category="Product",
            client_name="Acme Corp",
            address="123 Main St",
            awarded_value=75000,
            po_no="PO-99",
            po_date="2026-10-05",
            service_type="",
            type_of_audit="",
            no_of_audits="",
            po_validity="12",
            frequency="Monthly",
            scope="",
            location="",
            remarks="",
        )
        self.assertEqual(entry.awarded_value, 75000)

    # The two tests that used to live here asserted the OLD
    # implementation's internals — modules_data.save_awarded() returning a
    # bool, and the "Won" flip on tenders.json. Both were deliberately
    # replaced (2026-12-03, Mani's 21 May email): the Awarded module now
    # runs on agent_core.portal, so it refuses a duplicate award instead of
    # silently overwriting, records an owner and an audit entry, and pushes
    # "Awarded" onto the linked QUOTATION as well — which is the half Mani
    # actually asked for and the old code never did.
    #
    # The replacements below are hermetic (tmpdir stores), unlike the
    # originals which patched module-level functions on the real stores.

    def _portal_env(self):
        """A throwaway store set + patched audit log."""
        import tempfile
        from pathlib import Path

        from agent_core.portal.config import PortalPaths

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        paths = PortalPaths.under(Path(tmp.name))
        patches = [
            patch("agent_core.portal.config.DEFAULT_PATHS", paths),
            patch("agent_core.portal.linking.DEFAULT_PATHS", paths),
            patch("agent_core.integrations.audit_log.record_decision"),
            patch("routers.tender.invalidate"),
        ]
        started = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        return paths, started[2]

    def test_route_handler_saves_and_marks_the_linked_quotation_awarded(self):
        import json

        from routers.tender import AwardedTenderEntry, save_awarded_entry

        paths, _ = self._portal_env()
        paths.quote_log.parent.mkdir(parents=True, exist_ok=True)
        paths.quote_log.write_text(
            json.dumps([{"quote_no": "OFFER-012", "status": "final", "saved_by": "desk2"}]), encoding="utf-8"
        )

        entry = AwardedTenderEntry(offer_no="OFFER-012", acting_role="desk2", actor="mani (desk2)")
        with patch("routers.tender._awarded_store") as mock_store_factory:
            from agent_core.portal import MODULE_AWARDED, PortalStore

            mock_store_factory.return_value = PortalStore(
                str(paths.awarded), module=MODULE_AWARDED, key_field="offer_no", label="Offer number"
            )
            result = save_awarded_entry(entry)

        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["replaced"])
        # The quotation — not just a tender — is now Awarded.
        self.assertEqual(result["linked_status_updated"], ["quotation"])
        self.assertEqual(json.loads(paths.quote_log.read_text(encoding="utf-8"))[0]["status"], "Awarded")

    def test_a_second_award_on_the_same_offer_is_refused_for_a_desk(self):
        """Mani's email: one quotation, one Awarded entry. The old code
        overwrote the first one without a word."""
        import json

        from fastapi import HTTPException

        from routers.tender import AwardedTenderEntry, save_awarded_entry

        paths, _ = self._portal_env()
        paths.awarded.parent.mkdir(parents=True, exist_ok=True)
        paths.awarded.write_text(json.dumps([{"offer_no": "OFFER-012", "po_no": "PO-1", "awarded_value": 500}]), encoding="utf-8")

        entry = AwardedTenderEntry(offer_no="OFFER-012", acting_role="desk2", actor="mani (desk2)")
        with self.assertRaises(HTTPException) as ctx:
            save_awarded_entry(entry)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("already awarded", ctx.exception.detail)
        self.assertIn("Only MD can replace", ctx.exception.detail)

    def test_md_can_replace_an_existing_award_but_must_confirm(self):
        import json

        from fastapi import HTTPException

        from routers.tender import AwardedTenderEntry, save_awarded_entry

        paths, _ = self._portal_env()
        paths.awarded.parent.mkdir(parents=True, exist_ok=True)
        paths.awarded.write_text(json.dumps([{"offer_no": "OFFER-012", "po_no": "PO-1"}]), encoding="utf-8")

        # Without the confirmation flag: still refused, but with a path forward.
        with self.assertRaises(HTTPException) as ctx:
            save_awarded_entry(AwardedTenderEntry(offer_no="OFFER-012", acting_role="md", actor="priyanshu (md)"))
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("confirm_replace=true", ctx.exception.detail)

        with patch("routers.tender._awarded_store") as mock_store_factory:
            from agent_core.portal import MODULE_AWARDED, PortalStore

            mock_store_factory.return_value = PortalStore(
                str(paths.awarded), module=MODULE_AWARDED, key_field="offer_no", label="Offer number"
            )
            result = save_awarded_entry(
                AwardedTenderEntry(offer_no="OFFER-012", po_no="PO-2", acting_role="md", actor="priyanshu (md)", confirm_replace=True)
            )
        self.assertTrue(result["replaced"])
        self.assertEqual(json.loads(paths.awarded.read_text(encoding="utf-8"))[0]["po_no"], "PO-2")

    def test_a_desk_without_write_access_cannot_create_an_award(self):
        from fastapi import HTTPException

        from routers.tender import AwardedTenderEntry, save_awarded_entry

        self._portal_env()
        with self.assertRaises(HTTPException) as ctx:
            save_awarded_entry(AwardedTenderEntry(offer_no="OFFER-014", acting_role="desk1", actor="lijo (desk1)"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_an_award_on_an_unlinked_number_reports_no_link_rather_than_claiming_one(self):
        from routers.tender import AwardedTenderEntry, save_awarded_entry

        paths, _ = self._portal_env()
        with patch("routers.tender._awarded_store") as mock_store_factory:
            from agent_core.portal import MODULE_AWARDED, PortalStore

            mock_store_factory.return_value = PortalStore(
                str(paths.awarded), module=MODULE_AWARDED, key_field="offer_no", label="Offer number"
            )
            result = save_awarded_entry(
                AwardedTenderEntry(offer_no="NOT-A-REAL-OFFER", acting_role="desk2", actor="mani (desk2)")
            )
        self.assertEqual(result["linked_status_updated"], [])


if __name__ == "__main__":
    unittest.main()
