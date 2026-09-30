"""Phase 29 — Customer 360 PRODUCT RELATIONSHIP (Part 3) and Global Search
customer-context wiring (Part 8). Focused tests for the new/changed code
only; Phase 28-30's existing suites already cover everything else and are
run as this phase's regression, not duplicated here.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (REPO_ROOT, REPO_ROOT / "fastapi_service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from agent_core.customer_history.keys import compute_customer_key
from agent_core.customer_history.profile import build_customer_profile, compute_product_relationship
from agent_core.customer_identity.customer_360 import build_customer_360
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore
from routers.search import _detect_customer_name, _format_customer_context


class TestProductRelationship(unittest.TestCase):
    def test_aggregates_count_quantity_amount_per_product(self):
        timeline = [
            {"event_type": "SALE", "product": "OMEGA 95", "quantity": 2.0, "amount": 1000.0},
            {"event_type": "SALE", "product": "OMEGA 95", "quantity": 3.0, "amount": 1500.0},
            {"event_type": "INVOICE", "product": "MAGNA", "quantity": None, "amount": 500.0},
        ]
        result = compute_product_relationship(timeline)
        by_name = {r["product"]: r for r in result}
        self.assertEqual(by_name["OMEGA 95"]["purchase_count"], 2)
        self.assertEqual(by_name["OMEGA 95"]["total_quantity"], 5.0)
        self.assertEqual(by_name["OMEGA 95"]["total_amount"], 2500.0)
        self.assertEqual(by_name["MAGNA"]["purchase_count"], 1)

    def test_non_sale_non_invoice_events_never_contribute(self):
        timeline = [{"event_type": "QUOTATION", "product": "OMEGA 95", "amount": 999.0}]
        self.assertEqual(compute_product_relationship(timeline), [])

    def test_events_without_a_product_field_are_skipped_not_fabricated(self):
        timeline = [{"event_type": "SALE", "amount": 100.0}]
        self.assertEqual(compute_product_relationship(timeline), [])

    def test_profile_includes_products_purchased_from_real_sales_rows(self):
        key = compute_customer_key("Acme Industries")
        sales_df = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-01"), "client_name": "Acme Industries", "gross_total": 1000.0,
             "voucher_no": "S-1", "product": "OMEGA 95", "quantity": 4.0},
        ])
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=sales_df),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            profile = build_customer_profile(key)

        self.assertEqual(len(profile["products_purchased"]), 1)
        self.assertEqual(profile["products_purchased"][0]["product"], "OMEGA 95")
        self.assertEqual(profile["products_purchased"][0]["total_quantity"], 4.0)

    def test_unknown_customer_has_no_fabricated_products(self):
        profile = build_customer_profile(None)
        self.assertEqual(profile["products_purchased"], [])


class TestCustomer360KeepsDistinctLineItemsOnSameVoucher(unittest.TestCase):
    """Regression for a dedup bug this phase's own live verification
    surfaced: two real sales rows sharing one voucher_no + date (multiple
    products on the same invoice — a completely normal real shape) were
    being collapsed into one event by customer_360's cross-alias dedup,
    silently dropping real sales history. Fixed by widening the dedup key
    to also require product/amount/quantity to match."""

    def setUp(self):
        import tempfile

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.identity_store = CustomerIdentityStore(store_dir=tmp.name)

    def test_two_products_on_the_same_voucher_both_survive(self):
        result = resolve_or_create_canonical_customer("Gamma Industries", "sales", self.identity_store)
        sales_df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "client_name": "Gamma Industries", "gross_total": 1000.0,
             "voucher_no": "S-1", "product": "OMEGA 95", "quantity": 10.0},
            {"date": pd.Timestamp("2026-04-01"), "client_name": "Gamma Industries", "gross_total": 500.0,
             "voucher_no": "S-1", "product": "OMEGA 85", "quantity": 5.0},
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

        self.assertEqual(c360["total_records"], 2)
        self.assertEqual(c360["sales_history"]["total_sales"], 1500.0)
        products = {p["product"] for p in c360["products_purchased"]}
        self.assertEqual(products, {"OMEGA 95", "OMEGA 85"})


class TestSearchCustomerDetection(unittest.TestCase):
    def _df(self, names):
        return pd.DataFrame({"client_name": names})

    def test_detects_a_real_client_name_mentioned_in_the_query(self):
        df = self._df(["ABC Industries Pvt Ltd", "Other Company"])
        detected = _detect_customer_name("tell me everything about abc industries pvt ltd", df)
        self.assertEqual(detected, "ABC Industries Pvt Ltd")

    def test_short_query_never_matches_to_avoid_false_positives(self):
        df = self._df(["ABC"])
        self.assertIsNone(_detect_customer_name("hi", df))

    def test_no_match_returns_none_never_a_guess(self):
        df = self._df(["Totally Different Co"])
        self.assertIsNone(_detect_customer_name("stock levels this month", df))

    def test_empty_or_missing_dataframe_handled_safely(self):
        self.assertIsNone(_detect_customer_name("any customer query here", None, pd.DataFrame()))

    def test_format_customer_context_empty_when_no_customer_key(self):
        self.assertEqual(_format_customer_context({"customer_key": None}), "")

    def test_format_customer_context_includes_completeness_note(self):
        context = {
            "customer_key": "acme industries",
            "display_name": "Acme Industries",
            "known_since": "2026-01-01",
            "last_interaction": "2026-02-01",
            "metrics": {"total_sales": 1000.0},
            "recent_events": [{"event_date": "2026-02-01", "event_type": "SALE", "source": "sales_data.xlsx", "amount": 1000.0}],
            "prior_recommendations": [],
            "data_completeness_note": "All connected sources returned at least one record.",
        }
        formatted = _format_customer_context(context)
        self.assertIn("Acme Industries", formatted)
        self.assertIn("All connected sources returned at least one record.", formatted)


if __name__ == "__main__":
    unittest.main()
