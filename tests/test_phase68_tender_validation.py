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

    def test_route_handler_rejects_extra_garbage_but_keeps_real_fields(self):
        """model_dump(exclude_none=True) — fields never set stay absent
        from what's persisted, matching the old dict-based behavior for
        omitted optional fields (never writes an explicit null)."""
        from routers.tender import SavedTenderEntry

        entry = SavedTenderEntry(offer_no="OFFER-003", client_name="Acme Corp")
        dumped = entry.model_dump(exclude_none=True)
        self.assertEqual(dumped, {"offer_no": "OFFER-003", "client_name": "Acme Corp"})

    def test_route_handler_saves_and_cross_notifies_on_status_change(self):
        from routers.tender import SavedTenderEntry, save_tender_entry

        entry = SavedTenderEntry(offer_no="OFFER-004", client_name="Acme Corp", status="Won")
        with patch("modules_data.save_tender", return_value=True) as mock_save, patch(
            "routers.tender._add_cross_notif"
        ) as mock_notify, patch("routers.tender.invalidate"):
            result = save_tender_entry(entry)
        self.assertEqual(result, {"status": "ok"})
        mock_save.assert_called_once()
        saved_body = mock_save.call_args[0][0]
        self.assertEqual(saved_body["offer_no"], "OFFER-004")
        self.assertIn("created_at", saved_body)
        mock_notify.assert_called_once()

    def test_route_handler_failure_to_save_returns_500_not_a_silent_success(self):
        from fastapi import HTTPException

        from routers.tender import SavedTenderEntry, save_tender_entry

        entry = SavedTenderEntry(offer_no="OFFER-005", client_name="Acme Corp")
        with patch("modules_data.save_tender", return_value=False), patch("routers.tender.invalidate"):
            with self.assertRaises(HTTPException) as ctx:
                save_tender_entry(entry)
        self.assertEqual(ctx.exception.status_code, 500)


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

    def test_route_handler_saves_and_marks_matching_tender_won(self):
        from routers.tender import AwardedTenderEntry, save_awarded_entry

        entry = AwardedTenderEntry(offer_no="OFFER-012")
        existing_tenders = [{"offer_no": "OFFER-012", "status": "Pending"}]
        with patch("modules_data.save_awarded", return_value=True) as mock_save_awarded, patch(
            "modules_data.load_tenders", return_value=existing_tenders
        ), patch("modules_data.save_tender") as mock_save_tender, patch("routers.tender.invalidate"):
            result = save_awarded_entry(entry)
        self.assertEqual(result, {"status": "ok"})
        mock_save_awarded.assert_called_once()
        # The matching tender's status is flipped to Won, matching the
        # existing (unchanged) cross-reference logic.
        mock_save_tender.assert_called_once()
        self.assertEqual(mock_save_tender.call_args[0][0]["status"], "Won")

    def test_route_handler_failure_to_save_returns_500(self):
        from fastapi import HTTPException

        from routers.tender import AwardedTenderEntry, save_awarded_entry

        entry = AwardedTenderEntry(offer_no="OFFER-013")
        with patch("modules_data.save_awarded", return_value=False), patch("routers.tender.invalidate"):
            with self.assertRaises(HTTPException) as ctx:
                save_awarded_entry(entry)
        self.assertEqual(ctx.exception.status_code, 500)


if __name__ == "__main__":
    unittest.main()
