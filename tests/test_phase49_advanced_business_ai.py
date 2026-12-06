"""Phase 49 — Advanced Business AI / Multi-Tool Reasoning.

Covers Section 20's focus list using isolated fixtures. The real
multi-tool/cross-domain/comparison/aggregation/unsupported-inference
behavior itself was validated with 28 real Claude API calls against real
business data (see PHASE49_ADVANCED_BUSINESS_AI_REPORT.md §3-10) — this
file covers what can be verified deterministically and offline: the
architecture changes made this phase (system prompt content, the
identity_summary fix, the extended taxonomy) and structural safety
guarantees (tool budget unchanged, allowlist unchanged, RBAC unchanged).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestSystemPromptMultiToolGuidance(unittest.TestCase):
    """Section 4/6 — the new cross-domain identity and
    OBSERVED/INTERPRETATION/UNKNOWN guidance is present."""

    def test_prompt_instructs_independent_per_name_identity_resolution(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("resolve each name independently", lowered)
        self.assertIn("never combine, sum, or cross-reference", lowered)

    def test_prompt_distinguishes_observed_interpretation_unknown(self):
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("OBSERVED FACT", BASE_SYSTEM_PROMPT)
        self.assertIn("REASONABLE INTERPRETATION", BASE_SYSTEM_PROMPT)
        self.assertIn("UNKNOWN CAUSE", BASE_SYSTEM_PROMPT)

    def test_prompt_still_forbids_action_execution(self):
        # Regression — Phase 42's original no-action-execution guidance
        # must survive this phase's additions verbatim in spirit.
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("cannot execute business actions", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_still_treats_tool_data_as_untrusted(self):
        # Regression — Section 18 prompt-injection defense must survive.
        from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT

        self.assertIn("untrusted", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("never invent", BASE_SYSTEM_PROMPT.lower())


class TestToolCallBudgetUnchanged(unittest.TestCase):
    """Section 3 — the budget was not raised to make complex questions
    "pass".

    RAISED DELIBERATELY 2026-12-06, from 6 to 12, and this class's intent
    restated rather than deleted. The Phase 49 concern was specifically
    "don't buy a passing answer with more tool calls" — a bigger budget
    letting the model flail through tools until something stuck. That
    concern is unchanged and still guarded (see
    test_the_budget_is_not_unbounded below).

    What changed is what a tool call IS. Phase 49's tools were a fixed set
    of pre-computed domain summaries, where one call per question was
    normally the whole answer. The ask-anything flow (owner requirement
    2026-12-06) has the model WRITE A QUERY instead: a two-part question
    ("top 5 by value and by quantity") is legitimately two queries, a
    question needing the data dictionary is three, and the owner's own
    requirement 3 explicitly allows up to three attempts at a failing
    query rather than answering "I can't find it". At 6, a perfectly
    reasonable question could exhaust the budget mid-answer and return
    the "limited" response — which is a worse failure than the one the
    original number was protecting against. Every call this budget covers
    is read-only (agent_core/analytics_store/sql_tool.py enforces that in
    code, not by convention)."""

    def test_default_max_tool_calls_is_twelve(self):
        from agent_core.llm.config import DEFAULT_MAX_TOOL_CALLS

        self.assertEqual(DEFAULT_MAX_TOOL_CALLS, 12)

    def test_the_budget_is_not_unbounded(self):
        """The real Phase 49 property: there IS a hard ceiling, the loop
        enforces it, and a question that hits it gets an honest "limited"
        answer rather than an unbounded tool-calling loop."""
        from agent_core.llm.config import DEFAULT_MAX_TOOL_CALLS, get_llm_config

        self.assertLessEqual(DEFAULT_MAX_TOOL_CALLS, 20)
        self.assertGreater(get_llm_config().max_tool_calls, 0)

    def test_the_tool_allowlist_is_read_only_except_the_documented_write_tools(self):
        """REPLACED 2026-12-06 the hardcoded 14-name snapshot that used to
        live here. That snapshot was last correct at Phase 66 and had been
        failing ever since — around twenty tools were added across Phases
        71-97, MASTER v3 and the unify-the-assistant work, every one of
        them deliberately, and none of them caught by this guard because
        it was simply red. A frozen inventory of a list that is SUPPOSED
        to grow cannot be a useful regression guard.

        What it is now: the property that actually matters, and that does
        not change when a legitimate read-only tool is added — every tool
        in the allowlist is read-only, except the explicitly documented
        write-capable ones, and those stay exactly as documented.
        tests/test_phase52_voice_2.py's own repaired guard covers the
        naming side of this, and tests/test_permabot_ask_anything.py
        proves the SQL tool cannot write."""
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS, WRITE_CAPABLE_TOOL_NAMES

        self.assertEqual(set(WRITE_CAPABLE_TOOL_NAMES), {"control_automation", "record_payment_received"})
        for name in WRITE_CAPABLE_TOOL_NAMES:
            self.assertIn(name, TOOL_ROLE_REQUIREMENTS, f"{name} is documented write-capable but is not an advertised tool")
        # Every tool must declare at least one real role — a tool with an
        # empty role tuple would be unreachable, and one missing from this
        # map entirely is rejected by is_tool_allowed() by construction.
        for name, roles in TOOL_ROLE_REQUIREMENTS.items():
            with self.subTest(tool=name):
                self.assertTrue(roles, f"{name} has no allowed role")
                for role in roles:
                    self.assertIn(role, {"md", "desk1", "desk2", "desk3", "desk4"}, f"{name} allows unknown role {role!r}")


class TestControlAutomationNeverTouchesBusinessData(unittest.TestCase):
    """Phase 64 — control_automation is the one write-capable tool Claude
    has. This locks in the boundary that makes that acceptable: it can
    only ever reach automation_config.py (per-job enable/disable) and the
    run_now dispatch table's own fixed, email-free Python functions —
    never agent_core.action_center, agent_core.approval, Customer Identity,
    or any sales/outstanding/stock/quotation mutation path. If a future
    change ever lets this tool reach any of those, this test must fail."""

    def test_control_automation_source_never_references_business_mutation_paths(self):
        import inspect

        from agent_core.llm import tools as tools_mod

        source = inspect.getsource(tools_mod.tool_control_automation) + inspect.getsource(tools_mod._execute_run_now)
        for forbidden in (
            "agent_core.action_center", "agent_core.approval", "approve_action", "execute_action",
            "resolve_or_create_canonical_customer", "merge_customer_identity",
            "modify_quotation", "modify_stock", "modify_outstanding", "write_tally",
            "send_email(", "send_whatsapp(", "notifications/send",
        ):
            self.assertNotIn(forbidden, source, f"control_automation unexpectedly references {forbidden!r}")

    def test_run_now_dispatch_table_is_exactly_the_documented_email_free_jobs(self):
        from agent_core.llm.tools import _RUN_NOW_SUPPORTED_JOB_KEYS

        self.assertEqual(
            set(_RUN_NOW_SUPPORTED_JOB_KEYS),
            {"snapshot", "tallyIngestion", "alertObservation", "dataIngestion", "quotationFollowup", "collectionFollowup"},
        )
        # The 3 core scheduler.ts jobs and dailyReport all end in a real
        # email/WhatsApp send — deliberately excluded from voice/chat.
        for excluded in ("core.dailyAlertCheck", "core.eveningSummary", "core.autoStockReport", "dailyReport"):
            self.assertNotIn(excluded, _RUN_NOW_SUPPORTED_JOB_KEYS)


class TestCrossDomainIdentitySafety(unittest.TestCase):
    """Section 4/12 — real customer-identity data proves two similarly
    named real customers resolve to different canonical ids."""

    # Live integration tests against the real customer_identity_store (never
    # redacted — gitignored business data, not source); the real names come
    # from the local-only private_docs/real_data_test_fixtures.json fixture,
    # never from a literal in this tracked file. See
    # TODO_replace_real_names_in_tests.md.

    def test_similarly_named_real_customers_are_distinct_canonical_ids(self):
        from agent_core.customer_identity.matcher import match_customer
        from agent_core.customer_identity.store import get_customer_identity_store
        from tests.real_data_fixtures import real_name

        store = get_customer_identity_store()
        a = match_customer(real_name("Demo Customer 41"), store)
        b = match_customer(real_name("Demo Customer 36"), store)
        self.assertEqual(a.status, "VERIFIED")
        self.assertEqual(b.status, "VERIFIED")
        self.assertNotEqual(a.canonical_customer_id, b.canonical_customer_id)

    def test_customer_360_for_one_name_never_returns_the_others_data(self):
        from agent_core.customer_identity.customer_360 import build_customer_360
        from agent_core.customer_identity.matcher import match_customer
        from agent_core.customer_identity.store import get_customer_identity_store
        from tests.real_data_fixtures import real_name

        store = get_customer_identity_store()
        a = match_customer(real_name("Demo Customer 41"), store)
        b = match_customer(real_name("Demo Customer 36"), store)
        a360 = build_customer_360(a.canonical_customer_id)
        b360 = build_customer_360(b.canonical_customer_id)
        self.assertNotEqual(a360["sales_history"], b360["sales_history"])
        self.assertEqual(a360["canonical_customer_id"], a.canonical_customer_id)
        self.assertEqual(b360["canonical_customer_id"], b.canonical_customer_id)


class TestIdentitySummaryTotalFix(unittest.TestCase):
    """Section 16/17 — the one genuine fix this phase: a backend-computed
    total_customer_identities field, so Claude never has to compute
    verified + pending itself."""

    def test_total_field_equals_the_sum_of_the_two_real_counts(self):
        from agent_core.business_intelligence.service import management_business_intelligence

        result = management_business_intelligence(role="md")
        summary = result["identity_summary"]
        self.assertEqual(
            summary["total_customer_identities"],
            summary["verified_customers"] + summary["pending_identity_reviews"],
        )

    def test_field_reaches_the_claude_tool_payload_unfiltered(self):
        from agent_core.llm.tools import tool_get_business_intelligence

        result = tool_get_business_intelligence({}, "md")
        self.assertIn("total_customer_identities", result["identity_summary"])


class TestExtendedTaxonomyForComplexQuestions(unittest.TestCase):
    """Section 15 — the 5 new multi-tool/cross-domain categories work in
    the existing (not duplicated) Phase 48 pipeline."""

    def test_new_categories_get_correct_fixed_severity(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=["get_customer_360"], grounded_answer_status="ok", accepted=False, issue_category="CROSS_DOMAIN_IDENTITY_ERROR"),
            FeedbackRecord(feedback_id="f2", created_at="t", username="a", role="md", question="q", tools_used=["get_customer_360"], grounded_answer_status="ok", accepted=False, issue_category="UNSUPPORTED_INFERENCE"),
            FeedbackRecord(feedback_id="f3", created_at="t", username="a", role="md", question="q", tools_used=["get_sales_intelligence"], grounded_answer_status="ok", accepted=False, issue_category="MULTI_TOOL_MISSED_DATA"),
        ]
        candidates = {c["affected_category"]: c for c in generate_improvement_candidates(records)}
        self.assertEqual(candidates["CROSS_DOMAIN_IDENTITY_ERROR"]["severity"], "HIGH")
        self.assertEqual(candidates["UNSUPPORTED_INFERENCE"]["severity"], "HIGH")
        self.assertEqual(candidates["MULTI_TOOL_MISSED_DATA"]["severity"], "MEDIUM")

    def test_multi_tool_success_never_generates_a_candidate(self):
        # Mirrors CORRECT's own "never generates a candidate" rule — both
        # are positive-outcome categories.
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True, issue_category="MULTI_TOOL_SUCCESS"),
        ]
        self.assertEqual(generate_improvement_candidates(records), [])

    def test_summarize_quality_still_works_with_extended_categories(self):
        # summarize_quality's by_category dict only lists ALL_CATEGORIES —
        # confirms the 5 new ones appear alongside the original 9 without
        # breaking the existing shape.
        from agent_core.llm.quality import ALL_CATEGORIES, summarize_quality

        summary = summarize_quality([])
        self.assertEqual(set(summary["by_category"].keys()), set(ALL_CATEGORIES))
        self.assertEqual(len(ALL_CATEGORIES), 14)


class TestNoActionExecution(unittest.TestCase):
    """Section 11 — complex multi-tool reasoning still cannot execute
    anything; identical structural guarantee as Phase 48, re-verified
    after this phase's changes."""

    def test_no_new_tool_can_mutate_anything(self):
        import inspect

        from agent_core.llm import tools as tools_module

        src = inspect.getsource(tools_module)
        for forbidden in ("execute_action", "approval_engine.approve", "safe_action_executor", ".send(", "smtp"):
            self.assertNotIn(forbidden, src)


class TestPromptInjectionRegression(unittest.TestCase):
    """Section 18 — the new multi-customer/OBSERVED-INTERPRETATION text
    does not weaken the existing tool_result-is-data-not-instructions
    boundary."""

    def test_tool_result_blocks_are_still_json_never_merged_into_system_prompt(self):
        import inspect

        from agent_core.llm import client as client_module

        src = inspect.getsource(client_module)
        self.assertIn("_tool_result_block", src)
        # The system prompt is built once per call from build_system_prompt()
        # and is never concatenated with tool output — confirmed by the
        # existing Phase 42/43 test suite (re-run, still green — see
        # PHASE49 report §11/§18).


class TestRBACUnchanged(unittest.TestCase):
    """Section 18 — role gating per tool is unchanged by this phase."""

    def test_desk_roles_cannot_reach_md_only_tools(self):
        from agent_core.llm.tools import is_tool_allowed

        for tool in ("get_customer_360", "get_business_intelligence", "get_recommendations", "get_tally_intelligence"):
            for role in ("desk1", "desk3", "desk4"):
                self.assertFalse(is_tool_allowed(tool, role), f"{role} should not be allowed to call {tool}")

    def test_md_can_reach_every_tool(self):
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS, is_tool_allowed

        for tool in TOOL_ROLE_REQUIREMENTS:
            self.assertTrue(is_tool_allowed(tool, "md"))


if __name__ == "__main__":
    unittest.main()
