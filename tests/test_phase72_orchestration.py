"""Phase 72 — PHASE72_ORCHESTRATION_TESTS.

Phase 72 deliberately does NOT build a new orchestration engine — the
brief's own Section 9/31 instruction ("do not duplicate the entire
reasoning layer... only extend the existing pipeline where required") is
honored by reusing agent_core/llm/client.py's EXISTING bounded tool-
calling loop (Phase 42, config.max_tool_calls — already 6, already
tested by test_phase42_claude_reasoning_layer.py's own
TestMaxToolCallLimit) as the multi-step orchestrator. These tests prove
that reuse actually works for a real multi-step customer→outstanding→PDF
style request, and that the ui_action wiring added to get_customer_360/
get_quotation_by_reference/get_invoice_by_reference this phase correctly
chains through a SINGLE turn when Claude requests more than one tool.

No real Anthropic API call anywhere in this file.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.llm import client as llm_client
from agent_core.llm import tools as llm_tools

from _phase72_fakes import ScriptedFakeClient, config, multi_tool_use_response, text_response, tool_use_response


class TestMultiStepWithinTheExistingBudget(unittest.TestCase):
    """"ABC Engineers ka outstanding check karo aur uska customer history
    PDF bana do" — resolve customer -> fetch outstanding -> generate PDF,
    all within one turn, bounded by the SAME existing tool_call_budget
    (never a new, separately-counted step limit)."""

    def test_three_chained_tool_calls_across_three_turns_all_fit_inside_the_default_budget_of_six(self):
        fake_identity = {"resolved": True, "canonical_customer_id": "cust_1", "display_name": "ABC Engineers", "match_names": {"abc engineers"}}

        def get_customer_360(args, role, username):
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity), \
                 patch("agent_core.customer_identity.customer_360.build_customer_360", return_value={"status": "OBSERVED", "canonical_customer_id": "cust_1"}):
                return llm_tools.tool_get_customer_360(args, role, username)

        def get_outstanding(args, role, username):
            return {"status": "OBSERVED", "customer": {"total_outstanding": 500000}}

        def generate_pdf(args, role, username):
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity):
                return llm_tools.tool_generate_customer_history_pdf(args, role, username)

        client = ScriptedFakeClient([
            tool_use_response("get_customer_360", tool_id="t1", args={"customer_name": "ABC Engineers"}),
            tool_use_response("get_outstanding_intelligence", tool_id="t2", args={"customer_name": "ABC Engineers"}),
            tool_use_response("generate_customer_history_pdf", tool_id="t3", args={"customer_name": "ABC Engineers"}),
            text_response("Sir, outstanding is Rs 5,00,000 and the history PDF is ready."),
        ])
        result = llm_client.run_chat(
            message="ABC Engineers ka outstanding check karo aur uska customer history PDF bana do.",
            system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_customer_360": get_customer_360, "get_outstanding_intelligence": get_outstanding, "generate_customer_history_pdf": generate_pdf},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )

        self.assertEqual(result.status, "ok")
        self.assertEqual(len(result.tool_calls), 3)
        self.assertEqual([t.status for t in result.tool_calls], ["executed", "executed", "executed"])
        # Every step is visible/auditable (Section 9's own requirement) —
        # the caller gets the full ordered record, not just the final answer.
        self.assertEqual([t.tool_name for t in result.tool_calls], ["get_customer_360", "get_outstanding_intelligence", "generate_customer_history_pdf"])
        action_types = {a["type"] for a in result.ui_actions}
        self.assertIn("OPEN_CUSTOMER", action_types)
        self.assertIn("GENERATE_CUSTOMER_HISTORY_PDF", action_types)

    def test_a_single_turn_requesting_two_tools_at_once_still_counts_both_against_the_one_shared_budget(self):
        client = ScriptedFakeClient([
            multi_tool_use_response([("get_outstanding_intelligence", "t1", {}), ("get_sales_intelligence", "t2", {})]),
            text_response("Both done."),
        ])
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": lambda a, r, u: {"status": "OBSERVED"}, "get_sales_intelligence": lambda a, r, u: {"status": "OBSERVED"}},
            is_tool_allowed=lambda n, r: True, config=config(max_tool_calls=2), anthropic_client=client,
        )
        self.assertEqual(len(result.tool_calls), 2)
        self.assertEqual(result.status, "ok")


class TestStepLimitExceeded(unittest.TestCase):
    """Section 10 — MAX_STEPS. Reuses the EXISTING, already-tested budget
    mechanism; this test confirms the honest stop message a user actually
    sees matches the "I can continue step-by-step" spirit the brief asks
    for, not merely that SOME non-crash response comes back."""

    def test_exceeding_the_budget_stops_safely_with_an_honest_continue_message(self):
        # Distinct args per call (Phase 91 — run_chat() now dedupes an
        # EXACT repeat of an already-successful call for free; this test
        # needs genuinely distinct calls to still exercise real budget
        # exhaustion).
        responses = [tool_use_response("get_outstanding_intelligence", tool_id=f"id{i}", args={"i": i}) for i in range(10)]
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="do many things", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": lambda a, r, u: {"status": "OBSERVED"}},
            is_tool_allowed=lambda n, r: True, config=config(max_tool_calls=3), anthropic_client=client,
        )
        self.assertEqual(result.status, "limited")
        self.assertEqual(len(result.tool_calls), 3)
        self.assertIn("ask again", result.answer.lower())
        # Never fabricates a final business answer once the budget is hit.
        self.assertNotIn("Rs", result.answer)
        self.assertNotIn("₹", result.answer)


class TestFailureHandlingMidChain(unittest.TestCase):
    """Section 11 — if an earlier step resolves but a later one fails, the
    loop must not silently fabricate the missing piece; the EXISTING error
    envelope (ToolCallRecord.status == "error") already carries this
    honestly through to Claude, which is expected to say so rather than
    guess — covered here at the mechanical level (the tool_result Claude
    receives is the honest ERROR envelope, never the earlier step's data
    repurposed as if it answered the later question)."""

    def test_customer_resolves_but_outstanding_tool_errors_the_error_is_reported_not_swallowed(self):
        fake_identity = {"resolved": True, "canonical_customer_id": "cust_1", "display_name": "ABC Engineers", "match_names": {"abc engineers"}}

        def get_customer_360(args, role, username):
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity), \
                 patch("agent_core.customer_identity.customer_360.build_customer_360", return_value={"status": "OBSERVED", "canonical_customer_id": "cust_1"}):
                return llm_tools.tool_get_customer_360(args, role, username)

        def broken_outstanding_tool(args, role, username):
            raise RuntimeError("outstanding source unavailable")

        client = ScriptedFakeClient([
            tool_use_response("get_customer_360", tool_id="t1"),
            tool_use_response("get_outstanding_intelligence", tool_id="t2"),
            text_response("Sir, customer mil gaya, but current outstanding data is unavailable. I haven't generated the financial report."),
        ])
        result = llm_client.run_chat(
            message="ABC ka outstanding batao", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_customer_360": get_customer_360, "get_outstanding_intelligence": broken_outstanding_tool},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )
        self.assertEqual(result.tool_calls[0].status, "executed")
        self.assertEqual(result.tool_calls[1].status, "error")
        # The customer WAS resolved — its ui_action still correctly appears
        # even though the later step failed (partial, honest progress).
        self.assertEqual([a["type"] for a in result.ui_actions], ["OPEN_CUSTOMER"])
        self.assertIn("unavailable", result.answer.lower())


if __name__ == "__main__":
    unittest.main()
