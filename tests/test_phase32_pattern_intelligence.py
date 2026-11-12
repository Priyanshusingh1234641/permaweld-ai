"""Phase 32 — Business & Customer Pattern Intelligence tests.

Every customer_patterns.* function under test takes an already-built
`timeline`/`products_purchased` list as an explicit parameter (the exact
same objects agent_core.customer_identity.customer_360.build_customer_360()
already produces), so these unit tests construct small, obviously-synthetic
timeline fixtures by hand rather than mocking every Excel/JSON loader —
this exercises the real trend-classification math deterministically without
ever touching a real data source.

Identity-safety tests (VERIFIED / MATCH_REVIEW_REQUIRED / CONFLICT /
UNMATCHED) use an isolated temp CustomerIdentityStore and the REAL
resolve_or_create_canonical_customer() — never a second identity engine —
with obviously-synthetic ("ZZTEST PATTERN INTEL ...") names, the same
convention prior live verification of this pipeline established.

Nothing here writes to data/customer_identity/, data/tally_history/, or any
authoritative business file.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.pattern_intelligence import customer_patterns, trend
from agent_core.pattern_intelligence.models import (
    DATA_QUALITY_REAL,
    STATUS_INSUFFICIENT_DATA,
    STATUS_NO_DATA,
    STATUS_OBSERVED,
)
from agent_core.pattern_intelligence.service import (
    UnauthorizedPatternIntelligenceError,
    get_business_pattern_intelligence,
    get_customer_pattern_intelligence,
)


def _store():
    tmp = tempfile.TemporaryDirectory()
    return CustomerIdentityStore(store_dir=tmp.name, store_file="store.json"), tmp


def _sale(date, amount, product=None, source="sales_data.xlsx"):
    return {
        "event_type": "SALE", "event_date": date, "source": source, "amount": amount,
        "product": product, "quantity": 1.0, "source_reference": f"V-{date}",
    }


def _outstanding(date, amount):
    return {"event_type": "OUTSTANDING_OBSERVATION", "event_date": date, "source": "outstanding_data.xlsx", "amount": amount, "source_reference": None}


def _quotation(date, amount):
    return {"event_type": "QUOTATION", "event_date": date, "source": "quote_log.json", "amount": amount, "source_reference": f"Q-{date}"}


# Four dated events spanning >=14 days, split by trend.split_periods() at
# the date-range midpoint: 2024-01-01/01-05 (earlier) vs 2024-01-25/01-30
# (recent) — a deliberate, large, unambiguous increase.
INCREASING_SALES = [
    _sale("2024-01-01", 100.0, product="Product A"),
    _sale("2024-01-05", 100.0, product="Product A"),
    _sale("2024-01-25", 500.0, product="Product B"),
    _sale("2024-01-30", 500.0, product="Product A"),
]


class TestTrendMath(unittest.TestCase):
    def test_split_periods_none_when_too_few_events(self):
        self.assertIsNone(trend.split_periods([("2024-01-01", 1.0), ("2024-01-02", 1.0)]))

    def test_split_periods_none_when_span_too_short(self):
        # 4 events, all within a 3-day span — below MIN_SPAN_DAYS_FOR_TREND.
        values = [("2024-01-01", 1.0), ("2024-01-02", 1.0), ("2024-01-03", 1.0), ("2024-01-04", 1.0)]
        self.assertIsNone(trend.split_periods(values))

    def test_split_periods_is_time_ordering_independent(self):
        # Item 8 — Time ordering: shuffled input order must produce the
        # identical split as chronological input, since split_periods()
        # sorts internally rather than trusting caller order.
        chronological = [("2024-01-01", 100.0), ("2024-01-05", 100.0), ("2024-01-25", 500.0), ("2024-01-30", 500.0)]
        shuffled = [chronological[2], chronological[0], chronological[3], chronological[1]]
        self.assertEqual(trend.split_periods(chronological), trend.split_periods(shuffled))

    def test_classify_change_increasing(self):
        change = trend.classify_change(200.0, 1000.0)
        self.assertEqual(change["direction"], "INCREASING")
        self.assertEqual(change["pct_change"], 400.0)

    def test_classify_change_decreasing(self):
        change = trend.classify_change(1000.0, 200.0)
        self.assertEqual(change["direction"], "DECREASING")

    def test_classify_change_stable_within_engineering_default_threshold(self):
        change = trend.classify_change(1000.0, 1050.0)  # +5%, below the 15% ENGINEERING_DEFAULT
        self.assertEqual(change["direction"], "STABLE")

    def test_unusual_change_uses_separate_larger_threshold(self):
        # +20% clears the 15% trend threshold (INCREASING) but not the 40%
        # anomaly threshold.
        self.assertFalse(trend.is_unusual_change(20.0))
        self.assertTrue(trend.is_unusual_change(50.0))


class TestCustomerSalesTrend(unittest.TestCase):
    def test_correct_sales_trend_calculation(self):
        pattern = customer_patterns.sales_trend(INCREASING_SALES, "cust_test")
        self.assertEqual(pattern["status"], STATUS_OBSERVED)
        self.assertEqual(pattern["metrics"]["direction"], "INCREASING")
        self.assertEqual(pattern["period"]["period_1_total"], 200.0)
        self.assertEqual(pattern["period"]["period_2_total"], 1000.0)
        self.assertEqual(pattern["evidence_count"], 4)
        self.assertEqual(pattern["data_quality_status"], DATA_QUALITY_REAL)

    def test_insufficient_history(self):
        pattern = customer_patterns.sales_trend([INCREASING_SALES[0], INCREASING_SALES[1]], "cust_test")
        self.assertEqual(pattern["status"], STATUS_INSUFFICIENT_DATA)

    def test_empty_dataset(self):
        pattern = customer_patterns.sales_trend([], "cust_test")
        self.assertEqual(pattern["status"], STATUS_NO_DATA)

    def test_deterministic_repeated_execution(self):
        first = customer_patterns.sales_trend(INCREASING_SALES, "cust_test")
        second = customer_patterns.sales_trend(list(reversed(INCREASING_SALES)), "cust_test")
        self.assertEqual(first["pattern_id"], second["pattern_id"])
        self.assertEqual(first["metrics"], second["metrics"])

    def test_provenance_present_and_labeled_engineering_default(self):
        pattern = customer_patterns.sales_trend(INCREASING_SALES, "cust_test")
        self.assertIn("engineering_default_trend_threshold_pct", pattern["provenance"])
        self.assertEqual(pattern["provenance"]["engineering_default_trend_threshold_pct"], 15.0)

    def test_never_uses_forbidden_vocabulary(self):
        pattern = customer_patterns.sales_trend(INCREASING_SALES, "cust_test")
        blob = str(pattern).lower()
        for forbidden in ("churn", "risk_score", "propensity", "lifetime_value", "health_score", "probability"):
            self.assertNotIn(forbidden, blob)


class TestPurchaseFrequencyRecency(unittest.TestCase):
    def test_correct_calculation(self):
        pattern = customer_patterns.purchase_frequency_recency(INCREASING_SALES, "cust_test")
        self.assertEqual(pattern["status"], STATUS_OBSERVED)
        self.assertEqual(pattern["metrics"]["purchase_count"], 4)
        self.assertEqual(pattern["metrics"]["last_observed_purchase_date"], "2024-01-30")
        # intervals: 4, 20, 5 days -> average 9.666... -> 9.7
        self.assertEqual(pattern["metrics"]["average_interval_between_purchases_days"], 9.7)
        self.assertIsInstance(pattern["metrics"]["days_since_last_observed_purchase"], int)

    def test_no_data(self):
        pattern = customer_patterns.purchase_frequency_recency([], "cust_test")
        self.assertEqual(pattern["status"], STATUS_NO_DATA)

    def test_single_purchase_has_no_average_interval(self):
        pattern = customer_patterns.purchase_frequency_recency([INCREASING_SALES[0]], "cust_test")
        self.assertEqual(pattern["metrics"]["purchase_count"], 1)
        self.assertNotIn("average_interval_between_purchases_days", pattern["metrics"])


class TestProductAffinity(unittest.TestCase):
    def test_correct_product_relationship_aggregation(self):
        # Reuses agent_core.customer_history.profile.compute_product_relationship
        # directly — this exercises that real function, not a re-implementation.
        from agent_core.customer_history.profile import compute_product_relationship

        products = compute_product_relationship(INCREASING_SALES)
        pattern = customer_patterns.product_affinity(products, "cust_test")
        self.assertEqual(pattern["status"], STATUS_OBSERVED)
        top = pattern["metrics"]["products"][0]
        self.assertEqual(top["product"], "Product A")
        self.assertEqual(top["purchase_count"], 3)
        self.assertEqual(top["total_amount"], 700.0)

    def test_empty_products_is_no_data_not_fabricated(self):
        pattern = customer_patterns.product_affinity([], "cust_test")
        self.assertEqual(pattern["status"], STATUS_NO_DATA)
        self.assertEqual(pattern["metrics"], {})


class TestOutstandingTrend(unittest.TestCase):
    OBSERVATIONS = [
        _outstanding("2024-01-01", 100.0),
        _outstanding("2024-01-05", 100.0),
        _outstanding("2024-01-20", 500.0),
        _outstanding("2024-01-25", 500.0),
    ]

    def test_correct_outstanding_observation_trend(self):
        pattern = customer_patterns.outstanding_trend(self.OBSERVATIONS, "cust_test")
        self.assertEqual(pattern["status"], STATUS_OBSERVED)
        self.assertEqual(pattern["metrics"]["direction"], "INCREASING")
        self.assertEqual(pattern["metrics"]["latest_observed_outstanding_amount"], 500.0)
        self.assertEqual(pattern["metrics"]["observation_count"], 4)

    def test_never_claims_payment_behavior(self):
        # The pattern must explicitly DISCLAIM a payment-behavior
        # conclusion, never assert one — "not proof of payment behavior" is
        # the expected disclaimer text itself, not a forbidden phrase.
        pattern = customer_patterns.outstanding_trend(self.OBSERVATIONS, "cust_test")
        note = pattern["provenance"]["note"].lower()
        self.assertIn("not proof of payment behavior", note)
        self.assertNotIn("delayed payment", str(pattern).lower())
        self.assertNotIn("payment_behavior_conclusion", str(pattern).lower())

    def test_single_observation_is_insufficient_for_trend(self):
        pattern = customer_patterns.outstanding_trend([self.OBSERVATIONS[0]], "cust_test")
        self.assertEqual(pattern["status"], STATUS_INSUFFICIENT_DATA)


class TestQuotationActivity(unittest.TestCase):
    def test_correct_quotation_activity(self):
        quotations = [_quotation("2024-01-01", 1000.0), _quotation("2024-01-05", 1000.0), _quotation("2024-01-25", 5000.0), _quotation("2024-01-30", 5000.0)]
        pattern = customer_patterns.quotation_activity(quotations, "cust_test")
        self.assertEqual(pattern["status"], STATUS_OBSERVED)
        self.assertEqual(pattern["metrics"]["quotation_count"], 4)
        self.assertEqual(pattern["metrics"]["direction"], "INCREASING")

    def test_quotation_to_sale_linkage_marked_unavailable_not_invented(self):
        pattern = customer_patterns.quotation_activity([_quotation("2024-01-01", 100.0)], "cust_test")
        self.assertEqual(pattern["metrics"]["quotation_to_sale_linkage"], "UNAVAILABLE")


class TestGenerateCustomerPatternsIdentitySafety(unittest.TestCase):
    """Items 9-12 — identity safety is enforced structurally: only a real
    canonical_customer_id (VERIFIED) resolves to anything at all."""

    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_verified_customer_pattern_generation(self):
        result = resolve_or_create_canonical_customer("ZZTEST PATTERN INTEL VERIFIED CO", "sales", self.store)
        self.assertEqual(result["status"], "VERIFIED")
        patterns = customer_patterns.generate_customer_patterns(result["canonical_customer_id"], self.store)
        self.assertEqual(patterns["status"], "OK")
        self.assertEqual(len(patterns["patterns"]), 6)
        for p in patterns["patterns"]:
            self.assertEqual(p["identity_status"], "VERIFIED")
            self.assertEqual(p["canonical_customer_id"], result["canonical_customer_id"])

    def test_match_review_required_never_attaches_a_canonical_pattern(self):
        resolve_or_create_canonical_customer("ZZTEST PATTERN INTEL ALPHA CO", "sales", self.store)
        review_result = resolve_or_create_canonical_customer("ZZTEST PATTERN INTEL ALPHA COO", "sales", self.store)
        self.assertEqual(review_result["status"], "MATCH_REVIEW_REQUIRED")
        # The review_id (or the still-pending candidate_canonical_id) must
        # never resolve to a real, pattern-bearing canonical customer.
        result = customer_patterns.generate_customer_patterns(review_result["review_id"], self.store)
        self.assertEqual(result["status"], "NOT_FOUND")
        self.assertEqual(result["patterns"], [])

    def test_conflict_never_attaches_a_canonical_pattern(self):
        # Same fixture difflib has already confirmed produces CONFLICT
        # (test_phase28c_conflict_identity.py / test_phase31_tally_customer_history_linkage.py).
        resolve_or_create_canonical_customer("Anand Traders And Company", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Company", "sales", self.store)
        conflict_result = resolve_or_create_canonical_customer("Anand Tragies And Company", "sales", self.store)
        self.assertEqual(conflict_result["status"], "CONFLICT")
        result = customer_patterns.generate_customer_patterns(conflict_result["review_id"], self.store)
        self.assertEqual(result["status"], "NOT_FOUND")

    def test_unmatched_never_produces_an_id_to_attach_a_pattern_to(self):
        result = resolve_or_create_canonical_customer("   ", "sales", self.store)
        self.assertEqual(result["status"], "UNMATCHED")
        self.assertNotIn("canonical_customer_id", result)

    def test_unknown_id_is_not_found(self):
        result = customer_patterns.generate_customer_patterns("cust_does_not_exist", self.store)
        self.assertEqual(result["status"], "NOT_FOUND")


class TestServiceRoleGate(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_non_md_role_rejected_for_business_patterns(self):
        with self.assertRaises(UnauthorizedPatternIntelligenceError):
            get_business_pattern_intelligence(role="desk1", store=self.store)

    def test_non_md_role_rejected_for_customer_patterns(self):
        with self.assertRaises(UnauthorizedPatternIntelligenceError):
            get_customer_pattern_intelligence("cust_x", role="desk1", store=self.store)

    def test_md_role_allowed(self):
        result = get_business_pattern_intelligence(role="md", store=self.store)
        self.assertEqual(result["status"], "OK")


class TestBusinessPatternsNoSyntheticLeak(unittest.TestCase):
    """Item 14 — business-level patterns read the REAL trusted loaders;
    every emitted record's data_quality_status must be REAL_DATA, never a
    value implying test/synthetic origin."""

    def test_business_patterns_report_real_data_quality(self):
        result = get_business_pattern_intelligence(role="md")
        self.assertEqual(result["status"], "OK")
        for pattern in result["patterns"]:
            self.assertEqual(pattern["data_quality_status"], DATA_QUALITY_REAL)


class TestCustomerActivityConcentrationPerformance(unittest.TestCase):
    """Fix 2 (F1, 2026-11-12) — regression guard for GET /api/
    pattern-intelligence's 500/60s timeout: customer_activity_
    concentration() must compute total_sales from a single pass over
    the raw sales loader, never by calling build_customer_360() once
    per canonical customer (the actual root cause — hundreds of full
    per-customer timeline rebuilds in production)."""

    def test_never_calls_build_customer_360_and_totals_correctly(self):
        import pandas as pd
        from unittest.mock import patch

        from agent_core.pattern_intelligence import business_patterns

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        resolve_or_create_canonical_customer("ZZTEST PATTERN CONCENTRATION CO", "sales", store)

        fake_df = pd.DataFrame([
            {"client_name": "ZZTEST PATTERN CONCENTRATION CO", "gross_total": 1000.0},
            {"client_name": "  zztest pattern concentration co  ", "gross_total": 250.0},  # same customer, different casing/whitespace
            {"client_name": "Someone Else Entirely Unrelated", "gross_total": 500.0},
        ])
        with patch("agent_core.customer_identity.customer_360.build_customer_360") as mock_360, \
             patch("utils.sales_loader.load_all_years", return_value=fake_df):
            result = business_patterns.customer_activity_concentration(store)

        mock_360.assert_not_called()
        top = result["metrics"]["top_customers"]
        self.assertEqual(len(top), 1)
        self.assertEqual(top[0]["total_sales"], 1250.0)

    def test_no_canonical_customers_is_no_data_not_a_crash(self):
        from agent_core.pattern_intelligence import business_patterns

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        result = business_patterns.customer_activity_concentration(store)
        self.assertEqual(result["status"], STATUS_NO_DATA)


class TestCustomer360Regression(unittest.TestCase):
    """Item 18 — Pattern Intelligence must never mutate or duplicate
    Customer 360's own output; calling it before/after pattern generation
    must be side-effect-free."""

    def test_customer_360_unaffected_by_pattern_generation(self):
        from agent_core.customer_identity.customer_360 import build_customer_360

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        result = resolve_or_create_canonical_customer("ZZTEST PATTERN INTEL REGRESSION CO", "sales", store)
        before = build_customer_360(result["canonical_customer_id"], store)
        customer_patterns.generate_customer_patterns(result["canonical_customer_id"], store)
        after = build_customer_360(result["canonical_customer_id"], store)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
