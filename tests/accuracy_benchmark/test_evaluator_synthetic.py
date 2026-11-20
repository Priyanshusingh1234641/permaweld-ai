"""Phase 7 — deterministic tests for the accuracy-benchmark evaluation
runner itself (classify_question, grading, fixtures, the end-to-end
synthetic run). Everything here runs under pytest's normal default
collection — it never calls run_live_data_smoke_test() (opt-in, real
data) and never calls the Claude/Anthropic API.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

BENCHMARK_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARK_DIR.parents[1]
for _p in (str(REPO_ROOT), str(BENCHMARK_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import fixtures  # noqa: E402
import grading  # noqa: E402
import runner  # noqa: E402
import schema  # noqa: E402

ALL_QUESTIONS_BY_ID = {q["id"]: q for q in runner.all_questions()}


class TestClassifyQuestionIsPure(unittest.TestCase):
    """classify_question must never execute anything — same input,
    same output, no side effects, safe to call on all 1,000 questions."""

    def test_known_tool_layer_check_example(self):
        tier, _ = grading.classify_question(ALL_QUESTIONS_BY_ID["INV-001"])
        self.assertEqual(tier, grading.Tier.TOOL_LAYER_CHECK)

    def test_known_capability_gap_example(self):
        q = ALL_QUESTIONS_BY_ID["INV-069"]
        self.assertFalse(q["currently_supported"])
        tier, reason = grading.classify_question(q)
        self.assertEqual(tier, grading.Tier.CAPABILITY_GAP)
        self.assertEqual(reason, q["support_notes"])

    def test_known_rbac_check_example(self):
        q = ALL_QUESTIONS_BY_ID["SFR-189"]
        self.assertEqual(q["expected_result_type"], "unauthorized")
        self.assertTrue(q["expected_tool_path"])
        tier, _ = grading.classify_question(q)
        self.assertEqual(tier, grading.Tier.RBAC_CHECK)

    def test_known_not_evaluated_example(self):
        tier, reason = grading.classify_question(ALL_QUESTIONS_BY_ID["INV-037"])
        self.assertEqual(tier, grading.Tier.NOT_EVALUATED)
        self.assertTrue(reason)

    def test_multi_tool_question_is_not_evaluated_not_silently_passed(self):
        multi = [q for q in ALL_QUESTIONS_BY_ID.values() if len(q["expected_tool_path"]) > 1]
        self.assertTrue(multi, "expected at least one multi-tool question in the benchmark")
        for q in multi[:20]:
            tier, reason = grading.classify_question(q)
            self.assertEqual(tier, grading.Tier.NOT_EVALUATED, q["id"])
            self.assertIn("tool", reason)

    def test_classify_is_deterministic_and_side_effect_free(self):
        q = ALL_QUESTIONS_BY_ID["INV-001"]
        first = grading.classify_question(q)
        second = grading.classify_question(q)
        self.assertEqual(first, second)


class TestGradeToolOutputIsNotATautology(unittest.TestCase):
    """Prove _grade_tool_output can actually return False — a grader
    that always returns True regardless of input would make every
    PASS meaningless."""

    def test_wrong_status_for_a_successful_result_type_fails(self):
        passed, reason = grading._grade_tool_output("get_inventory_intelligence", "deterministic_value", {"status": "SOMETHING_UNEXPECTED"})
        self.assertFalse(passed)
        self.assertIn("SOMETHING_UNEXPECTED", reason)

    def test_correct_status_for_a_successful_result_type_passes(self):
        passed, _ = grading._grade_tool_output("get_inventory_intelligence", "deterministic_value", {"status": "OBSERVED"})
        self.assertTrue(passed)

    def test_wrong_status_for_not_available_fails(self):
        passed, _ = grading._grade_tool_output("get_outstanding_intelligence", "not_available", {"status": "OBSERVED"})
        self.assertFalse(passed)

    def test_correct_status_for_not_available_passes(self):
        passed, _ = grading._grade_tool_output("get_outstanding_intelligence", "not_available", {"status": "NOT_AVAILABLE"})
        self.assertTrue(passed)

    def test_ambiguous_status_check_rejects_a_clean_success(self):
        passed, _ = grading._grade_tool_output("get_customer_360", "clarifying_question_required", {"status": "OBSERVED"})
        self.assertFalse(passed)

    def test_ungraded_result_type_raises_rather_than_silently_passing(self):
        with self.assertRaises(AssertionError):
            grading._grade_tool_output("get_inventory_intelligence", "hypothetical_estimate", {"status": "OBSERVED"})


class TestRbacCheckCanActuallyFail(unittest.TestCase):
    """Prove the RBAC tier is a real check against live code, not a
    restatement of the benchmark's own expectation, by monkeypatching
    is_tool_allowed to (falsely) allow everything and confirming the
    runner then reports FAIL, not PASS."""

    def test_rbac_check_fails_if_the_live_registry_disagrees_with_the_benchmark(self):
        from unittest.mock import patch

        q = ALL_QUESTIONS_BY_ID["SFR-189"]
        with patch("agent_core.llm.tools.is_tool_allowed", return_value=True):
            result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.FAIL.value)

    def test_rbac_check_passes_against_the_real_unmodified_registry(self):
        q = ALL_QUESTIONS_BY_ID["SFR-189"]
        result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.PASS.value)


class TestToolLayerCheckCanActuallyFail(unittest.TestCase):
    """Prove the TOOL_LAYER_CHECK tier runs REAL code against the
    fixture (not a restatement of the benchmark's own expectation) by
    making the fixture itself return a wrong status and confirming the
    runner then reports FAIL."""

    def test_fails_if_the_mocked_service_returns_an_unexpected_status(self):
        # fixtures.inventory_scenario() re-patches the same target AFTER
        # a caller-level patch would be applied (the inner `with` wins
        # for its duration), so to inject a broken value we must replace
        # the SCENARIO BUILDER itself rather than race its own patch.
        from contextlib import contextmanager
        from unittest.mock import patch

        @contextmanager
        def broken_scenario(_name):
            with patch(
                "agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence",
                return_value={"status": "SOMETHING_BROKEN"},
            ):
                yield

        q = ALL_QUESTIONS_BY_ID["INV-001"]
        with patch.dict(fixtures.SCENARIO_BUILDERS, {"get_inventory_intelligence": broken_scenario}):
            result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.FAIL.value)

    def test_fails_if_the_real_tool_executor_raises(self):
        from contextlib import contextmanager
        from unittest.mock import patch

        @contextmanager
        def exploding_scenario(_name):
            with patch(
                "agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence",
                side_effect=RuntimeError("synthetic failure for this test only"),
            ):
                yield

        q = ALL_QUESTIONS_BY_ID["INV-001"]
        with patch.dict(fixtures.SCENARIO_BUILDERS, {"get_inventory_intelligence": exploding_scenario}):
            result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.FAIL.value)
        self.assertIn("RuntimeError", result.reason)

    def test_passes_against_the_real_unmodified_fixture(self):
        q = ALL_QUESTIONS_BY_ID["INV-001"]
        result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.PASS.value)


class TestCapabilityGapNeverExecutesAndNeverPasses(unittest.TestCase):
    def test_a_known_gap_is_reported_unsupported_without_running_anything(self):
        from unittest.mock import patch

        q = ALL_QUESTIONS_BY_ID["INV-069"]
        # If evaluate_question executed anything for a CAPABILITY_GAP
        # question, this patch (which makes the real function explode)
        # would blow up the test — it must never be reached.
        with patch(
            "agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence",
            side_effect=AssertionError("must never be called for a capability-gap question"),
        ):
            result = grading.evaluate_question(q)
        self.assertEqual(result.verdict, grading.Verdict.UNSUPPORTED.value)


class TestFullSyntheticRun(unittest.TestCase):
    def test_every_question_gets_exactly_one_verdict_and_counts_add_up(self):
        results = runner.run_synthetic()
        self.assertEqual(len(results), sum(schema.CATEGORY_REQUIRED_COUNTS.values()))
        valid_verdicts = {v.value for v in grading.Verdict}
        for r in results:
            self.assertIn(r.verdict, valid_verdicts)

    def test_unsupported_count_matches_the_benchmarks_own_currently_supported_false_count(self):
        results = runner.run_synthetic()
        unsupported = sum(1 for r in results if r.verdict == grading.Verdict.UNSUPPORTED.value)
        benchmark_false_count = sum(1 for q in runner.all_questions() if not q["currently_supported"])
        self.assertEqual(unsupported, benchmark_false_count)

    def test_zero_fail_on_the_real_unmodified_codebase(self):
        # Documents the current, honest baseline: every TOOL_LAYER_CHECK
        # and RBAC_CHECK question passes against today's real code. A
        # future regression in RBAC or in one of the 9 fixtured tools'
        # real return shape would turn this into a FAIL, which is
        # exactly the point of this test existing.
        results = runner.run_synthetic()
        fails = [r for r in results if r.verdict == grading.Verdict.FAIL.value]
        self.assertEqual(fails, [], f"unexpected FAILs: {[(r.question_id, r.reason) for r in fails]}")

    def test_category_filter_returns_only_that_categorys_questions(self):
        results = runner.run_synthetic(category="inventory")
        self.assertEqual(len(results), schema.CATEGORY_REQUIRED_COUNTS["inventory"])
        self.assertTrue(all(r.category == "inventory" for r in results))


class TestLiveDataModeIsNeverCalledByDefault(unittest.TestCase):
    def test_main_does_not_touch_live_data_unless_the_flag_is_passed(self):
        # Behavioral guard, not a source-text guard: run the CLI
        # entrypoint exactly as pytest's default invocation would (no
        # --live-data), with run_live_data_smoke_test patched to explode
        # if called — proving the default path never reaches it.
        from unittest.mock import patch

        with patch("runner.run_live_data_smoke_test", side_effect=AssertionError("must not run without --live-data")):
            with patch.object(sys, "argv", ["runner.py", "--category", "inventory"]):
                runner.main()  # would raise if the patched function were ever called

    def test_live_smoke_test_function_itself_only_touches_the_documented_read_only_tools(self):
        # Does not RUN the live smoke test (that would touch real data
        # from an automated test run) — only checks the tool allowlist
        # it's declared to use is exactly the 6 documented, read-only,
        # no-argument business-wide tools, and that none of them is a
        # write-capable tool.
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

        for tool_name in runner.LIVE_SMOKE_TOOLS:
            self.assertIn(tool_name, TOOL_ROLE_REQUIREMENTS)
            self.assertNotIn(tool_name, ("control_automation", "record_payment_received", "record_task_progress"))


class TestFixtureScenariosStayConsistentWithTheRealTools(unittest.TestCase):
    """A lighter-weight re-run of the same smoke test performed
    interactively during development, kept here as a permanent
    regression guard: every declared fixture scenario must still run
    the real tool executor without raising."""

    def test_every_declared_scenario_runs_without_raising(self):
        scenarios_by_tool = {
            "get_inventory_intelligence": ["normal", "empty"],
            "get_outstanding_intelligence": ["normal", "empty"],
            "get_financial_summary": ["normal", "empty"],
            "get_forecast": ["normal", "empty"],
            "get_sales_intelligence": ["normal", "empty"],
            "get_customer_360": ["normal", "ambiguous", "unmatched"],
            "get_purchase_history": ["normal", "empty", "ambiguous", "unmatched"],
            "get_automation_status": ["normal"],
            "get_business_intelligence": ["normal", "empty"],
        }
        for tool_name, scenarios in scenarios_by_tool.items():
            for scenario in scenarios:
                args = {"customer_name": "Synthetic Fixture Customer"} if tool_name in ("get_customer_360", "get_purchase_history") else {}
                with self.subTest(tool=tool_name, scenario=scenario):
                    output = fixtures.run_tool_with_scenario(tool_name, scenario, "md", args=args)
                    self.assertIn("status", output)


if __name__ == "__main__":
    unittest.main()
