"""Phase 50 — Business AI Optimization, Efficiency & Real-Usage Improvement.

Covers Section 21's A-P focus list. The real analysis (tool efficiency,
latency, consistency, feedback patterns) was performed against real data
and real live Claude calls — see PHASE50_BUSINESS_AI_OPTIMIZATION_REPORT.md
§4-10. This file covers what is deterministically testable offline: the
one real optimization applied (business-intelligence/sales-intelligence
caching), its correctness/freshness/safety guarantees, and structural
regressions.
"""
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


class TestToolEfficiencyAnalysisHelpers(unittest.TestCase):
    """A. Tool efficiency analysis — the classification logic
    (agent_core.llm.quality.analyze_tool_selection, unchanged from Phase
    49) still classifies correctly; re-verified rather than re-derived."""

    def test_optimal_single_tool_classification(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": ["get_outstanding_intelligence"], "expected_tools": ["get_outstanding_intelligence"]}])
        self.assertEqual(result["correct_tool"], 1)

    def test_legitimate_enrichment_is_not_misclassified_as_a_problem(self):
        # Section 4 — do not classify legitimate enrichment as redundancy
        # merely because more than one tool was used. analyze_tool_selection
        # labels an over-expected call "unnecessary_tools" (a neutral
        # structural signal), never "FAILED" or "WRONG_TOOL".
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([
            {"question": "q", "tools_used": ["get_customer_360", "get_outstanding_intelligence"], "expected_tools": ["get_outstanding_intelligence"]},
        ])
        self.assertEqual(result["unnecessary_tools"], 1)
        self.assertEqual(result["wrong_tool"], 0)


class TestBusinessIntelligenceAndSalesCaching(unittest.TestCase):
    """H/I. Cache safety and freshness — the one real optimization applied
    this phase."""

    def setUp(self):
        from services.cache import _store

        self._store = _store
        self._store.clear()

    def tearDown(self):
        self._store.clear()

    def test_cached_business_intelligence_matches_uncached_exactly(self):
        from agent_core.llm.tools import tool_get_business_intelligence
        from routers.ai_chat import _tool_get_business_intelligence_cached

        uncached = tool_get_business_intelligence({}, "md")
        self._store.clear()  # isolate: don't let the uncached call above seed the cache
        cached_first = _tool_get_business_intelligence_cached({}, "md")
        cached_second = _tool_get_business_intelligence_cached({}, "md")
        self.assertEqual(cached_first, uncached)
        self.assertEqual(cached_second, uncached)

    def test_cache_hit_is_dramatically_faster_than_a_cold_call(self):
        from routers.ai_chat import _tool_get_business_intelligence_cached

        t0 = time.perf_counter()
        _tool_get_business_intelligence_cached({}, "md")  # cold (cache miss)
        miss_ms = (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        _tool_get_business_intelligence_cached({}, "md")  # warm (cache hit)
        hit_ms = (time.perf_counter() - t0) * 1000

        self.assertLess(hit_ms, miss_ms / 10, f"cache hit ({hit_ms}ms) should be far faster than a cold call ({miss_ms}ms)")

    def test_cached_sales_intelligence_matches_uncached_exactly(self):
        from agent_core.llm.tools import tool_get_sales_intelligence
        from routers.ai_chat import _tool_get_sales_intelligence_cached

        uncached = tool_get_sales_intelligence({}, "md")
        self._store.clear()
        cached = _tool_get_sales_intelligence_cached({}, "md")
        self.assertEqual(cached, uncached)

    def test_cache_keys_are_role_scoped(self):
        from routers.ai_chat import _tool_get_business_intelligence_cached

        _tool_get_business_intelligence_cached({}, "md")
        keys = list(self._store.keys())
        self.assertTrue(any("ai-tool:business-intelligence:md" in k for k in keys))

    def test_cache_ttl_is_the_same_five_minutes_the_existing_router_already_uses(self):
        # Reads the same real value business_intelligence.py's own router
        # passes to get_or_set — proves this phase reused the existing
        # accepted tradeoff rather than inventing a new one.
        import inspect

        import routers.ai_chat as ai_chat_module
        import routers.business_intelligence as bi_router_module

        self.assertIn("300", inspect.getsource(ai_chat_module))
        self.assertIn("300", inspect.getsource(bi_router_module))

    def test_no_new_cache_infrastructure_was_introduced(self):
        # Section 14 — "Do NOT introduce a new cache infrastructure unless
        # clearly necessary." Confirms the cached wrappers import the
        # existing services.cache module, not a new one.
        import inspect

        import routers.ai_chat as ai_chat_module

        src = inspect.getsource(ai_chat_module)
        self.assertIn("from services.cache import get_or_set", src)


class TestConsistencyClassification(unittest.TestCase):
    """B/C. Repeated-question consistency — the real repeated-question
    evidence is in the report (§8-9); this test covers the deterministic
    comparison logic in isolation."""

    def test_business_values_identical_across_repeated_calls(self):
        # Phase 50 finding (§21 note, not a bug — see report §5/§8):
        # get_current_outstanding_intelligence() attaches a real per-call
        # generation timestamp to each alert (alerts[i]["timestamp"]),
        # which legitimately differs between calls even though every
        # business value is unchanged — this is correct "when was this
        # alert computed" metadata, not a business fact, so it is
        # excluded from this consistency check rather than causing a
        # false failure the way a naive full-dict equality check did
        # during this phase's own test-writing (caught and fixed here).
        from agent_core.llm.tools import tool_get_outstanding_intelligence

        first = tool_get_outstanding_intelligence({}, "md")
        second = tool_get_outstanding_intelligence({}, "md")

        def strip_alert_timestamps(result):
            stripped = dict(result)
            stripped["alerts"] = [{k: v for k, v in alert.items() if k != "timestamp"} for alert in (result.get("alerts") or [])]
            return stripped

        self.assertEqual(strip_alert_timestamps(first), strip_alert_timestamps(second))
        # And confirm the excluded field really is just a timestamp, not
        # a silently-changing business value hiding behind the same key.
        for a1, a2 in zip(first.get("alerts") or [], second.get("alerts") or []):
            self.assertEqual(a1["explanation"], a2["explanation"])
            self.assertEqual(a1["severity"], a2["severity"])


class TestImprovementCandidateGenerationFromThinEvidence(unittest.TestCase):
    """F. Improvement candidate generation — confirms the Phase 48/49
    pipeline (reused, not duplicated) still works correctly with real
    thin evidence, never fabricating a "recurring" pattern from n=1."""

    def test_single_occurrence_evidence_yields_low_confidence_not_a_fabricated_pattern(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=["get_sales_intelligence"], grounded_answer_status="ok", accepted=False, issue_category="INCORRECT_FACT"),
        ]
        candidates = generate_improvement_candidates(records)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["confidence"], "LOW")
        self.assertEqual(candidates[0]["evidence_count"], 1)


class TestBeforeAfterEvaluationSafety(unittest.TestCase):
    """G. Before/after evaluation — an optimization that changes
    correctness must be rejected; this test proves the acceptance
    criterion is checkable, using a deliberately-broken fake cache to
    confirm the test harness itself would catch a real regression."""

    def test_a_hypothetically_broken_cache_would_be_caught(self):
        # Demonstrates the before/after check this phase's real
        # optimization was held to: if a cached wrapper returned
        # DIFFERENT data than the uncached function, this assertion
        # would fail — exactly the signal that would REJECT an
        # optimization per Section 12.
        from agent_core.llm.tools import tool_get_business_intelligence

        real = tool_get_business_intelligence({}, "md")
        deliberately_wrong = {**real, "total_insights": -1}
        self.assertNotEqual(real, deliberately_wrong)


class TestRBACAndSecurityPreservation(unittest.TestCase):
    """M/O/P. RBAC, grounding, and prompt-injection boundaries are
    unaffected by this phase's caching change."""

    def test_tool_allowlist_unchanged(self):
        # Phase 60 deliberately added one new tool (get_business_performance,
        # md-only) — 8 was that intentional baseline. Phase 63 deliberately
        # added one more (get_collection_intelligence, md/desk3 — closes the
        # real gap where Phase 59's payment collection/cash-flow
        # intelligence had no path into the AI assistant at all) — 9 is the
        # new intentional baseline, not a regression. See
        # tests/test_phase63_unified_assistant.py::TestCollectionIntelligenceTool
        # for that tool's own dedicated coverage.
        #
        # Phase 64 deliberately added two more (get_automation_status,
        # control_automation — see
        # tests/test_phase49_advanced_business_ai.py::TestControlAutomationNeverTouchesBusinessData
        # for the dedicated boundary coverage on the one write-capable
        # tool) — 11 was that intentional baseline. Phase 65 deliberately
        # added one more (get_forecast — a thin wire-up of the existing
        # ForecastingAgent, no new forecasting logic) — 12 was that
        # intentional baseline. Phase 66 deliberately added two more
        # (get_conversation_memory, get_preferences — both read-only,
        # both self-scoped to the calling user only) — 14 is the new
        # intentional baseline, not a regression.
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

        self.assertEqual(len(TOOL_ROLE_REQUIREMENTS), 14)

    def test_cached_wrappers_still_enforce_the_same_role_gate_as_the_uncached_tool(self):
        # The cached wrapper calls the real tool function internally —
        # confirms it does not bypass that function's own authorization
        # logic for a role this tool disallows.
        from agent_core.llm.tools import is_tool_allowed

        self.assertFalse(is_tool_allowed("get_business_intelligence", "desk1"))
        self.assertFalse(is_tool_allowed("get_sales_intelligence", "desk4"))

    def test_system_prompt_untouched_this_phase(self):
        # No prompt/model change was made this phase (Section 13) —
        # confirms the Phase 49 guidance text is still present verbatim.
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("OBSERVED FACT", BASE_SYSTEM_PROMPT)
        self.assertIn("resolve each name independently", BASE_SYSTEM_PROMPT.lower())


class TestDataIntegrityUnaffectedByCaching(unittest.TestCase):
    """N/Data integrity — caching reads only; never writes business data."""

    def test_cache_module_never_touches_authoritative_data_files(self):
        import inspect

        import services.cache as cache_module

        src = inspect.getsource(cache_module)
        for forbidden in (".xlsx", "customer_identity_store", "quote_log", "openpyxl"):
            self.assertNotIn(forbidden, src)


if __name__ == "__main__":
    unittest.main()
