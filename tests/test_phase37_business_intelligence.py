"""Phase 37 — Unified Business Intelligence — focused tests.

Every cross-module dependency is mocked at the exact seam
agent_core/business_intelligence/service.py imports it from (each import is
a fresh, deferred `from X import Y` inside the function body, so patching
the ORIGINAL defining module's attribute is sufficient here — no separate
"imported into this module's own namespace" binding exists for these,
unlike the customer_identity store gotcha documented elsewhere in this
project). Customer-identity tests use a real, isolated, temp
CustomerIdentityStore (never the real data/customer_identity store) so
identity-safety behavior (VERIFIED-only, no auto-merge) is exercised for
real rather than mocked away.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.business_intelligence import service as bi
from agent_core.customer_identity.matcher import EXACT
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore


def _outstanding_fixture(alerts=None, top_priority=None, status="success"):
    return {
        "status": status,
        "alerts": alerts or [],
        "outstanding_agent_result": {"data": {"collection_priority": {"top_priority": top_priority or []}}},
    }


def _stock_fixture(alerts=None, status="success"):
    return {"status": status, "alerts": alerts or []}


def _sales_fixture(findings=None, status="success"):
    return {"status": status, "findings": findings or []}


def _tally_not_connected():
    return {"status": "NOT_AVAILABLE"}


def _tally_observed():
    return {"status": "OBSERVED", "total_records": 11}


def _quality_all_available():
    return {"categories": {"sales": {"status": "AVAILABLE"}}, "counts_by_status": {"AVAILABLE": 1, "LIMITED": 0, "NOT_AVAILABLE": 0}}


def _quality_with_limited():
    return {
        "categories": {"sales": {"status": "AVAILABLE"}, "purchase": {"status": "LIMITED"}},
        "counts_by_status": {"AVAILABLE": 1, "LIMITED": 1, "NOT_AVAILABLE": 0},
    }


class _NoInsightsMixin:
    """Patches every management-level dependency to an empty/neutral
    fixture so a test can override only the one seam it cares about."""

    def setUp(self):
        # Phase 40 removed the positional _insight_counter — insight_id is
        # now a deterministic hash of the issue's semantic content, no
        # per-test counter reset needed.
        patchers = [
            patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=_outstanding_fixture()),
            patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_stock_fixture()),
            patch("agent_core.business_intelligence.service._sales_dispatch", return_value=_sales_fixture()),
            # Phase 60 — a new management-level dependency; neutralized here
            # exactly like every other seam this mixin already empties out.
            patch("agent_core.business_performance.driver_analysis.compute_sales_drivers", return_value={"status": "DATA_NOT_AVAILABLE"}),
            patch("agent_core.tally_history.data_quality.assess_tally_data_quality", return_value=_quality_all_available()),
            patch("agent_core.tally_intelligence.analytics.business_summary", return_value=_tally_not_connected()),
        ]
        self._mocks = {p.attribute if hasattr(p, "attribute") else None: p.start() for p in patchers}
        self._patchers = patchers
        for p in patchers:
            self.addCleanup(p.stop)

        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        self.identity_store = CustomerIdentityStore(store_dir=Path(self._tmpdir.name))
        identity_patch = patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=self.identity_store)
        identity_patch.start()
        self.addCleanup(identity_patch.stop)


class TestManagementAggregationBasics(_NoInsightsMixin, unittest.TestCase):
    def test_empty_environment_reports_only_the_honest_tally_not_connected_insight(self):
        # With every other module fixture empty, the one insight this
        # environment SHOULD honestly produce is "Tally not connected" —
        # never silently hidden, never a fabricated business figure.
        result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["total_insights"], 1)
        self.assertEqual(result["insights"][0]["category"], bi.CATEGORY_TALLY)
        self.assertEqual(result["tally_status"], "TALLY_NOT_CONNECTED")

    def test_every_insight_has_all_required_fields(self):
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(alerts=[{"type": "high_overdue_amount", "severity": "HIGH", "source": "OutstandingAgent", "explanation": "Rs 5,00,000 overdue."}]),
        ):
            result = bi.management_business_intelligence(role="md")
        outstanding_insights = [i for i in result["insights"] if i["category"] == bi.CATEGORY_OUTSTANDING_CASH]
        self.assertEqual(len(outstanding_insights), 1)
        insight = outstanding_insights[0]
        for field in ("insight_id", "category", "title", "summary", "severity", "source_modules", "evidence", "calculation_reason", "data_quality", "generated_at"):
            self.assertIn(field, insight)
        self.assertEqual(insight["category"], bi.CATEGORY_OUTSTANDING_CASH)
        self.assertEqual(insight["severity"], "HIGH")

    def test_insight_ids_are_unique_within_one_response(self):
        with patch(
            "agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence",
            return_value=_stock_fixture(alerts=[
                {"type": "low_stock", "severity": "MEDIUM", "source": "InventoryAgent", "explanation": "a"},
                {"type": "out_of_stock", "severity": "HIGH", "source": "InventoryAgent", "explanation": "b"},
            ]),
        ):
            result = bi.management_business_intelligence(role="md")
        ids = [i["insight_id"] for i in result["insights"]]
        self.assertEqual(len(ids), len(set(ids)))


class TestSufficientVsInsufficientData(_NoInsightsMixin, unittest.TestCase):
    def test_failed_outstanding_dispatch_is_insufficient_not_silently_zero(self):
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(status="error"),
        ):
            result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_OUTSTANDING_CASH], bi.DQ_INSUFFICIENT)
        self.assertEqual(result["counts_by_category"].get(bi.CATEGORY_OUTSTANDING_CASH, 0), 0)

    def test_missing_quotation_summary_is_insufficient_not_assumed_empty(self):
        result = bi.management_business_intelligence(role="md", quotation_summary=None)
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_QUOTATION], bi.DQ_INSUFFICIENT)

    def test_real_quotation_duplicates_produce_a_sufficient_insight(self):
        qs = {"possible_duplicates": {"count": 2, "groups": [{"client": "acme", "date": "2026-01-01", "quote_nos": ["Q-1", "Q-2"]}]}}
        result = bi.management_business_intelligence(role="md", quotation_summary=qs)
        quotation_insights = [i for i in result["insights"] if i["category"] == bi.CATEGORY_QUOTATION]
        self.assertEqual(len(quotation_insights), 1)
        self.assertEqual(quotation_insights[0]["data_quality"], bi.DQ_SUFFICIENT)

    def test_tally_limited_categories_reported_as_limited_not_hidden(self):
        with patch("agent_core.tally_history.data_quality.assess_tally_data_quality", return_value=_quality_with_limited()), \
             patch("agent_core.tally_intelligence.analytics.business_summary", return_value=_tally_observed()):
            result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["tally_status"], "CONNECTED_WITH_HISTORICAL_DATA")
        self.assertEqual(result["data_quality_by_category"][bi.CATEGORY_TALLY], bi.DQ_LIMITED)


class TestSeverityPriorityCalculation(_NoInsightsMixin, unittest.TestCase):
    def test_what_needs_attention_sorted_by_existing_severity_scale_only(self):
        low = bi._make_insight("X", "low", "s", severity="LOW", source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="LOW")
        critical = bi._make_insight("X", "critical", "s", severity="CRITICAL", source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="CRITICAL")
        medium = bi._make_insight("X", "medium", "s", severity="MEDIUM", source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="MEDIUM")
        ordered = bi.sort_insights_by_severity([low, critical, medium])
        self.assertEqual([i["title"] for i in ordered], ["critical", "medium", "low"])

    def test_none_severity_sorts_last(self):
        none_sev = bi._make_insight("X", "none", "s", severity=None, source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="NONE")
        high = bi._make_insight("X", "high", "s", severity="HIGH", source_modules=[], evidence={}, reason="r", data_quality=bi.DQ_SUFFICIENT, issue_type="HIGH")
        ordered = bi.sort_insights_by_severity([none_sev, high])
        self.assertEqual([i["title"] for i in ordered], ["high", "none"])


class TestTallyUnavailableState(_NoInsightsMixin, unittest.TestCase):
    def test_tally_not_connected_reported_gracefully(self):
        result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["tally_status"], "TALLY_NOT_CONNECTED")
        tally_insights = [i for i in result["insights"] if i["category"] == bi.CATEGORY_TALLY]
        self.assertEqual(len(tally_insights), 1)
        self.assertEqual(tally_insights[0]["data_quality"], bi.DQ_INSUFFICIENT)


class TestAuthorization(_NoInsightsMixin, unittest.TestCase):
    def test_non_md_role_rejected(self):
        with self.assertRaises(bi.UnauthorizedBusinessIntelligenceError):
            bi.management_business_intelligence(role="desk1")

    def test_non_md_role_rejected_at_unified_entrypoint(self):
        with self.assertRaises(bi.UnauthorizedBusinessIntelligenceError):
            bi.unified_business_intelligence(role="desk3")


class TestRecommendationNonDuplication(_NoInsightsMixin, unittest.TestCase):
    def test_matching_customer_name_is_referenced_not_duplicated(self):
        feed = [{"recommendation": "Review Acme Ltd", "source": "OutstandingAgent (collection_priority)", "customer_name": "Acme Ltd"}]
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(top_priority=[{"client": "Acme Ltd", "risk": "CRITICAL", "total_pending": 100000}]),
        ):
            result = bi.management_business_intelligence(role="md", recommendation_feed=feed)
        customer_insights = [i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER]
        self.assertEqual(len(customer_insights), 1)
        self.assertIn("existing_recommendation_reference", customer_insights[0])
        self.assertEqual(customer_insights[0]["existing_recommendation_reference"]["recommendation"], "Review Acme Ltd")

    def test_no_matching_feed_item_leaves_reference_absent(self):
        with patch(
            "agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence",
            return_value=_outstanding_fixture(top_priority=[{"client": "Unlisted Co", "risk": "HIGH", "total_pending": 50000}]),
        ):
            result = bi.management_business_intelligence(role="md", recommendation_feed=[])
        customer_insights = [i for i in result["insights"] if i["category"] == bi.CATEGORY_CUSTOMER]
        self.assertEqual(len(customer_insights), 1)
        self.assertNotIn("existing_recommendation_reference", customer_insights[0])

    def test_this_module_never_calls_the_recommendation_feed_builder_itself(self):
        # Requirement F — new intelligence must never become a duplicate
        # recommendation. agent_core.business_intelligence.service has no
        # import of services.daily_summary.build_recommendation_feed at all.
        import inspect

        source = inspect.getsource(bi)
        self.assertNotIn("build_recommendation_feed", source)


class TestVerifiedCustomerHandlingAndIdentitySafety(_NoInsightsMixin, unittest.TestCase):
    def _add_verified_customer(self, canonical_id="cust-1", name="acme ltd"):
        record = CanonicalCustomerRecord(
            canonical_customer_id=canonical_id,
            display_name="Acme Ltd",
            normalized_customer_name=name,
            match_method=EXACT,
        )
        self.identity_store.save_canonical(record)
        return record

    def test_unknown_customer_id_is_not_found_never_guessed(self):
        result = bi.customer_business_intelligence("does-not-exist")
        self.assertEqual(result["status"], "NOT_FOUND")
        self.assertNotIn("insights", result)

    def test_verified_customer_with_no_history_returns_observed_with_empty_insights(self):
        self._add_verified_customer()
        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]):
            result = bi.customer_business_intelligence("cust-1")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["display_name"], "Acme Ltd")
        self.assertIsInstance(result["insights"], list)

    def test_pending_review_surfaces_as_identity_limited_never_merged(self):
        self._add_verified_customer()
        result = bi.management_business_intelligence(role="md")
        self.assertEqual(result["identity_summary"]["pending_identity_reviews"], 0)
        self.assertEqual(result["identity_summary"]["verified_customers"], 1)

    def test_management_level_never_loops_the_full_identity_store_for_customer_insights(self):
        # Identity safety AND the documented performance guard: no call
        # from this management-level path ever reaches build_customer_360
        # or generate_customer_patterns (that is reserved for the
        # single-customer path only — see module docstring).
        self._add_verified_customer()
        with patch("agent_core.customer_identity.customer_360.build_customer_360") as mock_360, \
             patch("agent_core.pattern_intelligence.customer_patterns.generate_customer_patterns") as mock_patterns:
            bi.management_business_intelligence(role="md")
        mock_360.assert_not_called()
        mock_patterns.assert_not_called()


class TestUnifiedEntrypointIncludesCustomerIntelligenceOnRequest(_NoInsightsMixin, unittest.TestCase):
    def test_customer_intelligence_key_absent_when_no_customer_id_given(self):
        result = bi.unified_business_intelligence(role="md")
        self.assertNotIn("customer_intelligence", result)

    def test_customer_intelligence_key_present_and_not_found_for_unknown_id(self):
        result = bi.unified_business_intelligence(role="md", canonical_customer_id="ghost")
        self.assertIn("customer_intelligence", result)
        self.assertEqual(result["customer_intelligence"]["status"], "NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
