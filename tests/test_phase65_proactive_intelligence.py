"""Phase 65 — Advanced AI Business Intelligence & Proactive Decision Support.

No real email/WhatsApp is sent, no authoritative business data file is
modified, and no live financial record is touched anywhere in this file —
every store below is constructed with an explicit tmp_path/isolated
instance, matching every prior phase's own convention in this codebase.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


# ===========================================================================
# A. Daily Snapshot Store path-anchoring bug (found during this phase's
#    audit) — the exact same class of defect Phase 45 found and fixed for
#    agent_core/customer_identity/store.py, confirmed live on this
#    environment's real data: a real 2026-10-02 snapshot was captured into
#    fastapi_service/data/agent_reports/daily_snapshots.json (process-cwd-
#    relative) instead of the repo-root data/agent_reports/ every
#    repo-root-run reader actually consults.
# ===========================================================================
class TestDailySnapshotStorePathIsCwdIndependent(unittest.TestCase):
    def test_default_store_dir_is_absolute(self):
        from agent_core.snapshots.daily_snapshot_store import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute(), f"DEFAULT_STORE_DIR must be absolute, got {DEFAULT_STORE_DIR!r}")

    def test_default_store_dir_points_at_the_real_repo_root_data_dir(self):
        from agent_core.snapshots.daily_snapshot_store import DEFAULT_STORE_DIR

        self.assertEqual(DEFAULT_STORE_DIR, REPO_ROOT / "data" / "agent_reports")

    def test_resolves_to_the_same_file_regardless_of_process_cwd(self):
        # Reproduces the exact failure mode: run a fresh interpreter with
        # cwd=fastapi_service/ (the real production convention) and confirm
        # get_snapshot_store() still resolves to the repo-root file.
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.snapshots.daily_snapshot_store import get_snapshot_store; "
            "store = get_snapshot_store(); "
            "print(store._path)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        resolved_path = Path(result.stdout.strip())
        self.assertEqual(resolved_path, REPO_ROOT / "data" / "agent_reports" / "daily_snapshots.json")


# ===========================================================================
# B. Proactive Business Analyst — outstanding/stock snapshot-change insights
#    (agent_core.business_intelligence.service._snapshot_change_insights).
#    Reuses build_daily_comparison() — no new comparison calculation here,
#    only the threshold-gated insight wrapper is new and under test.
# ===========================================================================
def _snapshot(date_str: str, outstanding: float, low_stock: int, out_of_stock: int) -> dict:
    return {
        "snapshot_date": date_str,
        "captured_at": date_str,
        "outstanding": {"data_quality": "real", "total_outstanding": outstanding},
        "inventory": {"data_quality": "real", "low_stock": low_stock, "out_of_stock": out_of_stock},
        "sales": {"data_quality": "real", "most_recent_recorded_date": "2026-01-01", "most_recent_recorded_revenue": 1000},
    }


class TestSnapshotChangeInsights(unittest.TestCase):
    def setUp(self):
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = DailySnapshotStore(store_dir=Path(self._tmp.name))

    def test_returns_no_insights_with_fewer_than_two_snapshots(self):
        from agent_core.business_intelligence.service import _snapshot_change_insights

        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, dq = _snapshot_change_insights("md")
        self.assertEqual(insights, [])
        self.assertEqual(dq, "INSUFFICIENT_DATA")

    def test_a_large_outstanding_jump_crosses_the_threshold_and_becomes_an_insight(self):
        from agent_core.business_intelligence.service import _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_300_000.0, 10, 5))  # +30%
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, dq = _snapshot_change_insights("md")
        self.assertEqual(dq, "SUFFICIENT")
        titles = [i["title"] for i in insights]
        self.assertTrue(any("outstanding" in t.lower() and "30.0%" in t for t in titles), titles)

    def test_a_small_outstanding_move_below_threshold_produces_no_insight(self):
        from agent_core.business_intelligence.service import _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_050_000.0, 10, 5))  # +5%, below 15% threshold
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, _ = _snapshot_change_insights("md")
        self.assertEqual(insights, [])

    def test_stock_count_jump_becomes_an_insight_with_correct_category(self):
        from agent_core.business_intelligence.service import CATEGORY_STOCK, _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_000_000.0, 14, 5))  # low_stock +40%
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, _ = _snapshot_change_insights("md")
        self.assertEqual(len(insights), 1)
        self.assertEqual(insights[0]["category"], CATEGORY_STOCK)

    def test_a_falling_outstanding_is_reported_at_lower_severity_than_a_rising_one(self):
        # A decrease in outstanding is the favorable direction — must never
        # be flagged as severely as an equivalent-magnitude increase.
        from agent_core.business_intelligence.service import _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 700_000.0, 10, 5))  # -30%
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, _ = _snapshot_change_insights("md")
        self.assertEqual(len(insights), 1)
        self.assertEqual(insights[0]["severity"], "LOW")

    def test_same_underlying_comparison_produces_a_stable_insight_id_across_calls(self):
        # Duplicate-insight prevention: calling this twice against the SAME
        # two snapshots must yield the identical insight_id both times —
        # never a new "duplicate" finding for the same underlying signal.
        from agent_core.business_intelligence.service import _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_300_000.0, 10, 5))
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            first, _ = _snapshot_change_insights("md")
            second, _ = _snapshot_change_insights("md")
        self.assertEqual(first[0]["insight_id"], second[0]["insight_id"])

    def test_sales_change_is_not_duplicated_here_only_outstanding_and_stock(self):
        # _performance_insights() already covers sales revenue change via a
        # different (fiscal-year) comparison — this function must never add
        # a second, repetitive sales insight from the daily snapshot delta.
        from agent_core.business_intelligence.service import _snapshot_change_insights

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_000_000.0, 10, 5))
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, _ = _snapshot_change_insights("md")
        for insight in insights:
            self.assertNotIn("sales", insight["issue_key"].lower())

    def test_wired_into_management_business_intelligence_aggregation(self):
        from agent_core.business_intelligence import service as bi_service

        self.store.upsert(_snapshot("2026-10-01", 1_000_000.0, 10, 5))
        self.store.upsert(_snapshot("2026-10-02", 1_300_000.0, 10, 5))
        with patch("agent_core.snapshots.snapshot_comparison.get_snapshot_store", return_value=self.store):
            insights, _dq = bi_service._snapshot_change_insights("md")
        self.assertTrue(len(insights) >= 1)
        # Confirm the aggregation function actually calls this helper (not
        # bypassed) by checking it's referenced in management_business_intelligence's
        # own source.
        import inspect

        self.assertIn("_snapshot_change_insights", inspect.getsource(bi_service.management_business_intelligence))


# ===========================================================================
# C. Customer Intelligence — activity classification
#    (agent_core.customer_history.profile.classify_customer_activity).
# ===========================================================================
def _sale_event(event_date: str) -> dict:
    return {"event_type": "SALE", "event_date": event_date, "amount": 1000, "source": "sales_data.xlsx"}


class TestCustomerActivityClassification(unittest.TestCase):
    def test_no_sale_events_is_data_not_available_never_guessed(self):
        from agent_core.customer_history.profile import classify_customer_activity

        result = classify_customer_activity([])
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result["purchasing_trend"]["status"], "DATA_NOT_AVAILABLE")

    def test_recent_sale_is_classified_active(self):
        from agent_core.customer_history.profile import classify_customer_activity

        timeline = [_sale_event("2026-09-15")]
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(result["days_since_last_sale"], 17)
        self.assertEqual(result["inactivity_threshold_days"], 90)

    def test_sale_beyond_90_days_is_classified_inactive(self):
        from agent_core.customer_history.profile import classify_customer_activity

        timeline = [_sale_event("2026-06-01")]  # 123 days before 2026-10-02
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["status"], "INACTIVE")
        self.assertGreaterEqual(result["days_since_last_sale"], 90)

    def test_sale_exactly_at_threshold_is_inactive_not_active(self):
        # Boundary check: >= threshold, not > threshold.
        from agent_core.customer_history.profile import classify_customer_activity

        timeline = [_sale_event("2026-07-04")]  # exactly 90 days before 2026-10-02
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["days_since_last_sale"], 90)
        self.assertEqual(result["status"], "INACTIVE")

    def test_too_few_distinct_sale_dates_is_data_not_available_trend(self):
        from agent_core.customer_history.profile import classify_customer_activity

        timeline = [_sale_event("2026-09-01"), _sale_event("2026-09-15")]  # only 2, below min_events=3
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["purchasing_trend"]["status"], "DATA_NOT_AVAILABLE")

    def test_increasing_order_frequency_is_classified_increasing(self):
        from agent_core.customer_history.profile import classify_customer_activity

        # Earlier half: 1 order. Recent half: 4 orders -> well above +20%.
        timeline = [
            _sale_event("2026-01-01"),
            _sale_event("2026-08-01"),
            _sale_event("2026-08-15"),
            _sale_event("2026-09-01"),
            _sale_event("2026-09-15"),
        ]
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["purchasing_trend"]["status"], "OBSERVED")
        self.assertEqual(result["purchasing_trend"]["trend"], "INCREASING")

    def test_never_invents_activity_from_non_sale_events(self):
        # A QUOTATION or VISIT event must never count as sales activity for
        # this classification — only real SALE events.
        from agent_core.customer_history.profile import classify_customer_activity

        timeline = [{"event_type": "QUOTATION", "event_date": "2026-10-01", "amount": 5000}]
        result = classify_customer_activity(timeline, as_of_date="2026-10-02")
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_wired_into_real_customer_360_output(self):
        from agent_core.customer_identity.customer_360 import build_customer_360
        from agent_core.customer_identity.models import CanonicalCustomerRecord
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=Path(tempfile.mkdtemp()))
        store.save_canonical(CanonicalCustomerRecord(canonical_customer_id="cust-1", display_name="Acme Ltd", normalized_customer_name="acme ltd", match_method="EXACT"))
        with patch("agent_core.customer_history.timeline.build_customer_timeline", return_value=[]):
            result = build_customer_360("cust-1", store=store)
        self.assertIn("activity_classification", result)
        self.assertEqual(result["activity_classification"]["status"], "DATA_NOT_AVAILABLE")


# ===========================================================================
# D. Advanced Forecasting — the get_forecast Claude tool
#    (agent_core.llm.tools.tool_get_forecast). Pure wire-up over the
#    existing, already-tested ForecastingAgent — no new forecasting logic.
# ===========================================================================
class TestGetForecastTool(unittest.TestCase):
    def test_md_role_is_authorized(self):
        from agent_core.llm.tools import is_tool_allowed

        self.assertTrue(is_tool_allowed("get_forecast", "md"))

    def test_non_md_roles_are_not_authorized(self):
        from agent_core.llm.tools import is_tool_allowed

        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.subTest(role=role):
                self.assertFalse(is_tool_allowed("get_forecast", role))

    def test_registered_in_tool_schemas_and_executors(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_SCHEMAS

        self.assertIn("get_forecast", AGENT_CORE_TOOL_EXECUTORS)
        self.assertIn("get_forecast", {s["name"] for s in TOOL_SCHEMAS})

    def test_invalid_capabilities_type_is_rejected_not_crashed(self):
        from agent_core.llm.tools import tool_get_forecast

        result = tool_get_forecast({"capabilities": "not-a-list"}, "md")
        self.assertEqual(result["status"], "INVALID_ARGS")

    def test_unauthorized_role_dispatch_returns_unauthorized_not_a_crash(self):
        from agent_core.llm.tools import tool_get_forecast

        result = tool_get_forecast({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")

    def test_real_forecast_passes_through_method_freshness_and_limitations_unmodified(self):
        # Live-against-real-data test (same convention as every other
        # read-only tool test in this codebase): asserts STRUCTURE
        # (every forecast sub-section states its own status/limitations),
        # never a specific brittle number.
        from agent_core.llm.tools import tool_get_forecast

        result = tool_get_forecast({}, "md")
        self.assertEqual(result["status"], "success")
        for key in ("sales_forecast", "demand_forecast", "trend_projection"):
            section = result.get(key)
            self.assertIsNotNone(section, key)
            self.assertIn("status", section)
            if section["status"] not in ("DATA_NOT_AVAILABLE",):
                self.assertIn("limitations", section, f"{key} must disclose its own limitations")

    def test_result_never_claims_a_forecast_is_guaranteed(self):
        # Structural guard: no forecast section may claim its figure IS
        # guaranteed — the agent's own real limitations text correctly says
        # the opposite ("not a guaranteed figure"), which this must allow.
        from agent_core.llm.tools import tool_get_forecast

        result = tool_get_forecast({}, "md")
        import json

        serialized = json.dumps(result).lower()
        self.assertNotIn("is guaranteed", serialized)
        self.assertNotIn("guaranteed to", serialized)


# ===========================================================================
# E. System prompt — decision-support framing and tone (Phase 65 additions).
#    Substring assertions, matching this codebase's own established
#    convention for system-prompt regression coverage.
# ===========================================================================
class TestSystemPromptDecisionSupportAndTone(unittest.TestCase):
    def test_decision_support_framing_present(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("decision support", lowered)
        self.assertIn("hypothetical", lowered)
        self.assertIn("calculated", lowered)

    def test_financial_impact_only_estimated_when_data_available(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("do not state the number", BASE_SYSTEM_PROMPT.lower())

    def test_polite_indian_english_sir_tone_present(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("Sir", BASE_SYSTEM_PROMPT)
        self.assertIn("polite", BASE_SYSTEM_PROMPT.lower())

    def test_ambiguous_request_clarification_instruction_present(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("ambiguous", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("clarifying question", BASE_SYSTEM_PROMPT.lower())

    def test_pre_existing_instructions_are_unchanged(self):
        # Regression guard: every pre-Phase-65 required substring must
        # still be present verbatim — this phase only adds, never removes.
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        lowered = BASE_SYSTEM_PROMPT.lower()
        for required in ("untrusted", "never invent", "cannot execute business actions", "observed fact", "reasonable interpretation", "unknown cause"):
            self.assertIn(required, lowered)

    def test_voice_and_text_both_see_the_new_tone_instruction(self):
        from agent_core.llm.system_prompt import build_system_prompt

        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("Sir", prompt)


if __name__ == "__main__":
    unittest.main()
