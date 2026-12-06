"""Regression tests for Smart Features Phase 1 — Daily Business Intelligence
(SMART_PHASE1_IMPLEMENTATION_REPORT.md).

Covers:
- fastapi_service/routers/agent_core_test.py::daily_summary (the new
  composed endpoint) — role gating, real data authority (outstanding total
  matches the authoritative smart_accounts pipeline exactly, no parallel
  calculation), JSON-serializability, and that BusinessMonitoringAgent's
  redundant "outstanding"/"inventory" signals are never requested (the
  deliberate design decision documented in
  DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md).
- fastapi_service/services/daily_summary.py::compute_most_recent_sales_day
  and build_daily_briefing — unavailable-data and stale-data paths, and that
  the briefing never fabricates a figure not already present in its inputs.

Read-only against real data files where real data is used; the honesty/edge
cases (DATA_NOT_AVAILABLE, "not today") are tested against synthetic
in-memory data so they don't depend on what today's date happens to be.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

DB_PATH = REPO_ROOT / "data" / "permaweld.db"
STOCK_DIR = REPO_ROOT / "data" / "stock"


class TestDailySummaryRoleGate(unittest.TestCase):
    def test_non_md_role_is_rejected(self):
        from fastapi import HTTPException
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.assertRaises(HTTPException) as ctx:
                daily_summary(DailySummaryRequest(role=role))
            self.assertEqual(ctx.exception.status_code, 403)


@unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
class TestDailySummaryDataAuthority(unittest.TestCase):
    def test_outstanding_total_matches_authoritative_source_exactly(self):
        """No parallel calculation — the composed summary's outstanding
        figure must be byte-for-byte the same call chain OutstandingAgent
        already uses, which is the authoritative smart_accounts pipeline."""
        from routers.agent_core_test import DailySummaryRequest, daily_summary
        from smart_accounts import calculate_outstanding_analysis

        result = daily_summary(DailySummaryRequest(role="md"))
        authoritative = calculate_outstanding_analysis()["total_outstanding"]

        composed = result["outstanding"]["data"]["total_outstanding"]["total_outstanding"]
        # Updated 2026-12-06 — same change as the daily snapshot's own
        # equivalent assertion. `total_outstanding` is legitimately None
        # when Tally has no bill-wise data for the current company
        # (owner requirement 3), and float(None) crashed the test rather
        # than checking what it exists to check: that the composed
        # summary matches the authoritative figure, "not available"
        # included.
        if authoritative is None:
            self.assertIsNone(composed, "the composed summary invented a figure the authoritative source lacks")
        else:
            self.assertEqual(float(composed), float(authoritative))

    def test_response_is_json_serializable(self):
        """Guards against numpy scalar / non-serializable leakage through
        the composed response, the same class of bug the outstanding agent
        itself had to guard against for numpy.bool_ (see
        outstanding_agent.py::_aging_analysis)."""
        import json
        from fastapi.encoders import jsonable_encoder
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        json.dumps(jsonable_encoder(result))  # must not raise

    def test_business_monitoring_never_asked_for_redundant_outstanding_or_inventory_signals(self):
        """Structural guard for the deliberate exclusion documented in
        DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md: BusinessMonitoringAgent's
        own "outstanding"/"inventory" signals read a different code path than
        OutstandingAgent/InventoryAgent and must never be surfaced alongside
        them on the same screen, even though they currently agree in value."""
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        risks_data = result["risks"].get("data", {})
        self.assertNotIn("outstanding", risks_data)
        self.assertNotIn("inventory", risks_data)

    def test_trend_analysis_is_honestly_unavailable_not_fabricated(self):
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        trend = result["outstanding"]["data"]["trend_analysis"]
        self.assertEqual(trend["status"], "DATA_NOT_AVAILABLE")

    def test_briefing_sections_present_and_traceable(self):
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        sections = result["briefing"]["sections"]
        for key in ("sales", "outstanding", "stock", "risks", "actions"):
            self.assertIn(key, sections)
            self.assertIsInstance(sections[key], list)
        # The briefing must self-identify as non-generative.
        self.assertIn("not an LLM call", result["briefing"]["generated_by"])

    def test_stock_value_freshness_label_is_scoped_to_sqlite_not_live_excel(self):
        """The one field name that could be misread as covering the live
        stock source must exist and must be the SQLite-scoped check only —
        see the SMART_STOCK_DATA_AUDIT.md §8 correction made this phase."""
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        self.assertIn("stock_value_sqlite_freshness_warning", result["stock"])


class TestMostRecentSalesDay(unittest.TestCase):
    def test_unavailable_when_no_date_column(self):
        import pandas as pd
        from unittest.mock import patch
        from services.daily_summary import compute_most_recent_sales_day

        with patch(
            "agent_core.agents._shared_sales_data.load_all_years_combined",
            return_value=pd.DataFrame({"gross_total": [100]}),
        ):
            result = compute_most_recent_sales_day()
            self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_labels_a_non_today_max_date_honestly(self):
        import pandas as pd
        from unittest.mock import patch
        from services.daily_summary import compute_most_recent_sales_day

        stale_df = pd.DataFrame({
            "date": ["2020-01-01", "2020-01-01", "2020-01-02"],
            "gross_total": [100, 200, 50],
        })
        with patch("agent_core.agents._shared_sales_data.load_all_years_combined", return_value=stale_df):
            result = compute_most_recent_sales_day()
            self.assertEqual(result["date"], "2020-01-02")
            self.assertFalse(result["is_today"])
            self.assertEqual(result["revenue"], 50.0)
            self.assertEqual(result["transaction_count"], 1)
            self.assertIsNotNone(result["note"])
            self.assertIn("2020-01-02", result["note"])


class TestBuildDailyBriefingNeverFabricates(unittest.TestCase):
    def test_missing_data_renders_as_data_not_available_not_a_default_number(self):
        from services.daily_summary import build_daily_briefing

        empty_agent_result = {"data": {}, "findings": [], "recommendations": []}
        briefing = build_daily_briefing(empty_agent_result, empty_agent_result, empty_agent_result, empty_agent_result)

        self.assertIn("DATA NOT AVAILABLE", briefing["sections"]["sales"][0])
        self.assertIn("DATA NOT AVAILABLE", briefing["sections"]["outstanding"][0])
        self.assertIn("DATA NOT AVAILABLE", briefing["sections"]["stock"][0])
        self.assertEqual(briefing["sections"]["risks"], ["No high-severity findings today."])
        self.assertEqual(briefing["sections"]["actions"], ["No specific actions recommended today."])

    def test_every_briefing_number_traces_to_input_data(self):
        """The core anti-fabrication guarantee: construct inputs with a
        single, distinctive real number and confirm it appears verbatim —
        nothing is recomputed or rounded to a different value."""
        from services.daily_summary import build_daily_briefing

        outstanding = {
            "data": {
                "total_outstanding": {"data_quality": "real", "total_outstanding": 1234567.0, "overdue_count": 3},
            },
            "findings": [],
            "recommendations": [],
        }
        empty = {"data": {}, "findings": [], "recommendations": []}
        briefing = build_daily_briefing(empty, outstanding, empty, empty)
        joined = " ".join(briefing["sections"]["outstanding"])
        self.assertIn("12,34,567", joined)  # Indian lakh grouping (real bug fix, 2026-11-20) — same real number, 1234567
        self.assertIn("3 overdue", joined)


class TestRecommendationFeed(unittest.TestCase):
    """Phase 12, Part 3 — Smart Business Recommendation Engine. Deterministic,
    built only from data these same 4 agents already computed elsewhere in
    this module — no LLM, no new business calculation, no invented figures."""

    def test_empty_input_produces_empty_feed_not_fabricated_items(self):
        from services.daily_summary import build_recommendation_feed

        empty = {"data": {}, "findings": [], "recommendations": []}
        feed = build_recommendation_feed(empty, empty, empty, empty)
        self.assertEqual(feed, [])

    def test_every_item_has_all_six_required_fields(self):
        from services.daily_summary import build_recommendation_feed

        outstanding = {
            "data": {
                "collection_priority": {
                    "data_quality": "derived",
                    "top_priority": [{"client": "Test Corp", "total_pending": 500000.0, "risk": "CRITICAL"}],
                }
            },
            "findings": [{"type": "clients_at_critical_risk", "severity": "high", "message": "1 client CRITICAL"}],
            "recommendations": ["Prioritize collection follow-up on CRITICAL-risk clients first."],
        }
        empty = {"data": {}, "findings": [], "recommendations": []}
        feed = build_recommendation_feed(empty, outstanding, empty, empty)

        self.assertTrue(len(feed) >= 2)  # the per-customer item + the agent-level recommendation item
        for item in feed:
            for field in ("recommendation", "why", "source", "data_quality", "severity", "related_page"):
                self.assertIn(field, item)
                self.assertTrue(item[field])

    def test_per_customer_item_uses_real_client_and_amount_not_invented(self):
        from services.daily_summary import build_recommendation_feed

        outstanding = {
            "data": {
                "collection_priority": {
                    "data_quality": "derived",
                    "top_priority": [{"client": "Acme Industries", "total_pending": 250000.0, "risk": "HIGH"}],
                }
            },
            "findings": [],
            "recommendations": [],
        }
        empty = {"data": {}, "findings": [], "recommendations": []}
        feed = build_recommendation_feed(empty, outstanding, empty, empty)

        customer_items = [f for f in feed if f["recommendation"] == "Review Acme Industries"]
        self.assertEqual(len(customer_items), 1)
        self.assertIn("2,50,000", customer_items[0]["why"])  # Indian lakh grouping (real bug fix, 2026-11-20) — same real number, 250000
        self.assertEqual(customer_items[0]["severity"], "high")
        self.assertEqual(customer_items[0]["related_page"], "/outstanding")

    def test_low_risk_customers_are_not_surfaced_as_actionable_items(self):
        """Only CRITICAL/HIGH risk customers become feed items — a LOW-risk
        customer being present in top_priority (which lists up to 15
        regardless of risk) must not be presented as needing review."""
        from services.daily_summary import build_recommendation_feed

        outstanding = {
            "data": {
                "collection_priority": {
                    "data_quality": "derived",
                    "top_priority": [{"client": "Quiet Client", "total_pending": 100.0, "risk": "LOW"}],
                }
            },
            "findings": [],
            "recommendations": [],
        }
        empty = {"data": {}, "findings": [], "recommendations": []}
        feed = build_recommendation_feed(empty, outstanding, empty, empty)
        self.assertFalse(any("Quiet Client" in f["recommendation"] for f in feed))

    def test_strong_reorder_candidates_become_stock_items(self):
        from services.daily_summary import build_recommendation_feed

        stock = {
            "data": {
                "reorder_recommendations": {
                    "data_quality": "derived",
                    "strong_candidates": ["Omega 22"],
                    "weak_candidates": ["CTRL Kit"],
                }
            },
            "findings": [],
            "recommendations": [],
        }
        empty = {"data": {}, "findings": [], "recommendations": []}
        feed = build_recommendation_feed(empty, empty, stock, empty)

        self.assertTrue(any(f["recommendation"] == "Review stock for Omega 22" for f in feed))
        # WEAK candidates are explicitly less certain and must not appear as an actionable item.
        self.assertFalse(any("CTRL Kit" in f["recommendation"] for f in feed))

    @unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
    def test_daily_summary_endpoint_includes_recommendation_feed(self):
        from routers.agent_core_test import DailySummaryRequest, daily_summary

        result = daily_summary(DailySummaryRequest(role="md"))
        self.assertIn("recommendation_feed", result)
        self.assertIsInstance(result["recommendation_feed"], list)
        for item in result["recommendation_feed"]:
            for field in ("recommendation", "why", "source", "data_quality", "severity", "related_page"):
                self.assertIn(field, item)


if __name__ == "__main__":
    unittest.main()
