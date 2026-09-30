"""Phase 28 (customer history enrichment pass) — focused tests for the two
additive changes made on top of the already-built Phase 28-31 canonical
identity / customer history / learning stack:

1. INVOICE events honestly surface the one REAL billing field
   (payment_status) without fabricating a separate dated COLLECTION event
   from the derived, non-observed payment_received formula.
2. Customer 360 exposes available_categories, unresolved_reviews (possible-
   match candidates still pending MD review against this specific
   canonical customer), and total_records.

All fixtures are synthetic TEST DATA, isolated from production stores.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_history.keys import compute_customer_key
from agent_core.customer_history.timeline import build_customer_timeline
from agent_core.customer_identity.customer_360 import build_customer_360
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore


class TestInvoicePaymentStatusHonesty(unittest.TestCase):
    def test_invoice_event_carries_real_payment_status_not_a_fabricated_collection(self):
        key = compute_customer_key("Acme Industries")
        billing_df = pd.DataFrame([
            {"client_name": "Acme Industries", "invoice_date": pd.Timestamp("2026-04-01"), "invoice_amount": 1000.0, "payment_status": "paid"},
        ])
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=billing_df),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            events = build_customer_timeline(key)

        invoice_events = [e for e in events if e["event_type"] == "INVOICE"]
        self.assertEqual(len(invoice_events), 1)
        self.assertEqual(invoice_events[0]["payment_status"], "paid")
        # No separate, fabricated COLLECTION event type exists anywhere.
        self.assertFalse(any(e["event_type"] == "COLLECTION" for e in events))

    def test_missing_payment_status_is_none_not_fabricated(self):
        key = compute_customer_key("Acme Industries")
        billing_df = pd.DataFrame([
            {"client_name": "Acme Industries", "invoice_date": pd.Timestamp("2026-04-01"), "invoice_amount": 1000.0},
        ])
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=billing_df),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            events = build_customer_timeline(key)
        self.assertIsNone(events[0]["payment_status"])


class TestCustomer360Enrichment(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.identity_store = CustomerIdentityStore(store_dir=tmp.name)

    def test_available_categories_reflects_only_real_event_types_present(self):
        result = resolve_or_create_canonical_customer("Gamma Industries", "sales", self.identity_store)
        sales_df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "client_name": "Gamma Industries", "gross_total": 1000.0, "voucher_no": "S-1"},
        ])
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=sales_df),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            c360 = build_customer_360(result["canonical_customer_id"], self.identity_store)

        self.assertEqual(c360["available_categories"], ["SALE"])
        self.assertEqual(c360["total_records"], 1)

    def test_no_events_reports_not_available_categories(self):
        result = resolve_or_create_canonical_customer("Delta Traders", "sales", self.identity_store)
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            c360 = build_customer_360(result["canonical_customer_id"], self.identity_store)
        self.assertEqual(c360["available_categories"], "NOT_AVAILABLE")
        self.assertEqual(c360["total_records"], 0)

    def test_unresolved_reviews_lists_pending_candidates_pointing_at_this_customer(self):
        original = resolve_or_create_canonical_customer("Epsilon Works", "sales", self.identity_store)
        resolve_or_create_canonical_customer("Epsilon Workss", "outstanding", self.identity_store)  # fuzzy candidate

        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            c360 = build_customer_360(original["canonical_customer_id"], self.identity_store)

        self.assertEqual(c360["unresolved_reviews"]["count"], 1)
        self.assertEqual(c360["unresolved_reviews"]["candidates"][0]["candidate_display_name"], "Epsilon Workss")

    def test_unresolved_reviews_empty_when_no_pending_candidates(self):
        result = resolve_or_create_canonical_customer("Zeta Corp", "sales", self.identity_store)
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            c360 = build_customer_360(result["canonical_customer_id"], self.identity_store)
        self.assertEqual(c360["unresolved_reviews"], {"count": 0, "candidates": []})


if __name__ == "__main__":
    unittest.main()
