"""Phase 7 — grading logic for the accuracy-benchmark evaluation runner.

Pure classification (classify_question) touches nothing and is safe to
call for every one of the 1,000 questions with zero side effects.
Execution (evaluate_question) only runs for the two tiers that are
genuinely deterministic and safe: RBAC_CHECK (calls the real, live
is_tool_allowed() registry — no business data involved at all) and
TOOL_LAYER_CHECK (calls a real tool executor under a synthetic,
mocked-data fixture from fixtures.py — never a real file).

Everything else is honestly NOT_EVALUATED or UNSUPPORTED — see each
tier's docstring below for exactly why. This module never upgrades a
NOT_EVALUATED/UNSUPPORTED question to PASS by assuming anything; it
only PASSes a question whose real, executed tool output was actually
checked against a concrete expectation.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import fixtures


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNSUPPORTED = "UNSUPPORTED"
    NOT_EVALUATED = "NOT_EVALUATED"


class Tier(str, Enum):
    RBAC_CHECK = "RBAC_CHECK"
    TOOL_LAYER_CHECK = "TOOL_LAYER_CHECK"
    CAPABILITY_GAP = "CAPABILITY_GAP"
    NOT_EVALUATED = "NOT_EVALUATED"


@dataclass
class EvalResult:
    question_id: str
    category: str
    tier: str
    verdict: str
    reason: str


# -----------------------------------------------------------------------
# Which (tool, expected_result_type) combinations this runner has an
# actual, deliberately-modeled synthetic scenario for. Anything NOT
# listed here is NOT_EVALUATED, even if the tool itself has a fixture —
# "a fixture exists for this tool" is not the same claim as "we modeled
# THIS specific result-type scenario for it correctly", and guessing
# would risk a false FAIL against an incomplete fixture rather than an
# honest NOT_EVALUATED.
# -----------------------------------------------------------------------
RESULT_TYPE_TO_SCENARIO: dict[str, dict[str, str]] = {
    "get_inventory_intelligence": {
        "deterministic_value": "normal",
        "deterministic_status": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "not_available": "empty",
        "comparison": "normal",
    },
    "get_outstanding_intelligence": {
        "deterministic_value": "normal",
        "deterministic_status": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "not_available": "empty",
        "comparison": "normal",
    },
    "get_financial_summary": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "not_available": "empty",
        "comparison": "normal",
    },
    "get_forecast": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "not_available": "empty",
    },
    "get_sales_intelligence": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "not_available": "empty",
        "comparison": "normal",
    },
    "get_customer_360": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "clarifying_question_required": "ambiguous",
        "not_available": "unmatched",
    },
    "get_purchase_history": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
        "clarifying_question_required": "ambiguous",
        "not_available": "empty",
    },
    "get_automation_status": {
        "deterministic_value": "normal",
        "deterministic_status": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    "get_business_intelligence": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    # Unify-the-assistant, Step 5 — fixtures.py scenarios for the 6 new
    # Step 2 tools. get_dispatch_info is the only one of these six with a
    # genuine not_available branch reachable from the no-customer-name
    # args this runner always passes (see fixtures.py's own docstrings
    # for why the other five only model "normal").
    "get_dispatch_info": {
        "deterministic_value": "normal",
        "not_available": "empty",
    },
    "get_tender_status": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    "get_visit_schedule": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    "get_data_accuracy_report": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    "get_pending_approvals": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
    "get_alerts": {
        "deterministic_value": "normal",
        "qualitative_judgment_with_caveat": "normal",
    },
}

SUCCESS_STATUSES = {"OBSERVED"}
# DATA_NOT_AVAILABLE is the unify-the-assistant Step 2 tools' own spelling
# (get_dispatch_info, get_visit_schedule) for the same "no data" case the
# older tools spell NOT_AVAILABLE — both are genuinely empty/unavailable
# statuses, just named independently by different phases of the codebase.
EMPTY_STATUSES = {"NOT_AVAILABLE", "DATA_NOT_AVAILABLE", "NOT_FOUND", "UNMATCHED", "INSUFFICIENT_DATA"}
AMBIGUOUS_STATUSES = {"MATCH_REVIEW_REQUIRED", "CONFLICT"}


def classify_question(q: dict) -> tuple[Tier, str]:
    """Pure function — decides which evaluation tier a question falls
    into using only its own static fields. Returns (tier, reason) where
    `reason` explains CAPABILITY_GAP/NOT_EVALUATED classifications (it
    is recomputed, more specifically, after execution for the other two
    tiers)."""
    tool_path = q["expected_tool_path"]
    result_type = q["expected_result_type"]

    if result_type == "unauthorized" and tool_path:
        return Tier.RBAC_CHECK, ""

    if not q["currently_supported"]:
        return Tier.CAPABILITY_GAP, q["support_notes"] or "flagged currently_supported=False in the benchmark"

    if len(tool_path) == 1:
        tool_name = tool_path[0]
        scenario = RESULT_TYPE_TO_SCENARIO.get(tool_name, {}).get(result_type)
        if scenario is not None:
            return Tier.TOOL_LAYER_CHECK, ""
        if tool_name in fixtures.SCENARIO_BUILDERS:
            return (
                Tier.NOT_EVALUATED,
                f"a fixture exists for {tool_name} but not for expected_result_type={result_type!r} — "
                "not deliberately modeled, never guessed at",
            )
        return Tier.NOT_EVALUATED, f"no synthetic fixture built yet for tool {tool_name!r}"

    if len(tool_path) > 1:
        return (
            Tier.NOT_EVALUATED,
            f"requires a {len(tool_path)}-tool sequence ({', '.join(tool_path)}) — this runner checks one real "
            "tool call at a time, not multi-step sequencing or cross-call reasoning, which is Claude's job",
        )

    return (
        Tier.NOT_EVALUATED,
        "no tool call is expected for this question (ambiguity resolution, follow-up continuation, hypothetical "
        "labeling, or similar free-text/NL reasoning) — requires live LLM reasoning via the real Claude API, which "
        "this deterministic runner deliberately never calls (see README.md)",
    )


def _grade_tool_output(tool_name: str, expected_result_type: str, output: dict) -> tuple[bool, str]:
    status = output.get("status")
    if expected_result_type in ("deterministic_value", "deterministic_status", "qualitative_judgment_with_caveat", "comparison"):
        if status in SUCCESS_STATUSES:
            return True, f"real tool call under the 'normal' synthetic fixture returned status={status!r} as expected"
        return False, f"expected a successful status (one of {sorted(SUCCESS_STATUSES)}) under the 'normal' fixture but got status={status!r}"
    if expected_result_type == "not_available":
        if status in EMPTY_STATUSES:
            return True, f"real tool call under the 'empty' synthetic fixture correctly reported status={status!r}"
        return False, f"expected an unavailable status (one of {sorted(EMPTY_STATUSES)}) under the 'empty' fixture but got status={status!r}"
    if expected_result_type == "clarifying_question_required":
        if status in AMBIGUOUS_STATUSES:
            return True, f"real identity-resolution code correctly signaled status={status!r} for an ambiguous name"
        return False, f"expected an ambiguous-match status (one of {sorted(AMBIGUOUS_STATUSES)}) but got status={status!r}"
    raise AssertionError(f"_grade_tool_output called with an ungraded result_type {expected_result_type!r}")


def evaluate_question(q: dict) -> EvalResult:
    """Run the full, deterministic, synthetic-fixture evaluation for one
    question. Never touches real business data, never calls an LLM."""
    tier, static_reason = classify_question(q)

    if tier == Tier.CAPABILITY_GAP:
        return EvalResult(q["id"], q["category"], tier.value, Verdict.UNSUPPORTED.value, static_reason)

    if tier == Tier.NOT_EVALUATED:
        return EvalResult(q["id"], q["category"], tier.value, Verdict.NOT_EVALUATED.value, static_reason)

    if tier == Tier.RBAC_CHECK:
        from agent_core.llm.tools import is_tool_allowed

        tool_path = q["expected_tool_path"]
        role = q["role"]
        denied = [t for t in tool_path if not is_tool_allowed(t, role)]
        if len(denied) == len(tool_path):
            reason = f"role {role!r} is correctly denied by the live is_tool_allowed() registry for {tool_path}"
            return EvalResult(q["id"], q["category"], tier.value, Verdict.PASS.value, reason)
        allowed = [t for t in tool_path if t not in denied]
        reason = (
            f"benchmark expects role {role!r} to be denied for {tool_path}, but the LIVE registry currently "
            f"allows it for {allowed} — either a real RBAC regression or a stale benchmark expectation; needs "
            "human review, never silently accepted"
        )
        return EvalResult(q["id"], q["category"], tier.value, Verdict.FAIL.value, reason)

    if tier == Tier.TOOL_LAYER_CHECK:
        tool_name = q["expected_tool_path"][0]
        result_type = q["expected_result_type"]
        scenario = RESULT_TYPE_TO_SCENARIO[tool_name][result_type]
        # Identity-resolution tools short-circuit to MISSING_INPUT before
        # ever reaching the mocked matcher if no name/id is supplied
        # (agent_core/llm/tools.py:103-104) — a placeholder name is
        # enough since match_customer() itself is mocked and ignores it.
        tool_args = {"customer_name": "Synthetic Fixture Customer"} if tool_name in ("get_customer_360", "get_purchase_history") else {}
        try:
            output = fixtures.run_tool_with_scenario(tool_name, scenario, q["role"], args=tool_args)
        except Exception as exc:  # noqa: BLE001 — a real exception from production code IS the finding
            reason = f"the real {tool_name} executor raised {type(exc).__name__}: {exc} under the {scenario!r} synthetic fixture"
            return EvalResult(q["id"], q["category"], tier.value, Verdict.FAIL.value, reason)
        passed, reason = _grade_tool_output(tool_name, result_type, output)
        verdict = Verdict.PASS if passed else Verdict.FAIL
        return EvalResult(q["id"], q["category"], tier.value, verdict.value, reason)

    raise AssertionError(f"unhandled tier {tier!r}")
