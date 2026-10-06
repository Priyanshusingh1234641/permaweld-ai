"""Phase 72 — PHASE72_CONTEXT_TESTS.

Section 12 (context resolution) and Section 13 (ambiguity handling).
Phase 72 builds NO new context/memory mechanism — it reuses the EXISTING,
already-tested bounded conversation history (Phase 63,
agent_core/llm/service.py::_sanitize_history() /
tests/test_phase63_unified_assistant.py already covers truncation/
sanitization directly, not duplicated here). These tests instead prove
two things specific to THIS phase's own changes: (1) that history
actually reaches Claude correctly in a realistic customer -> pronoun
follow-up -> PDF scenario exercising Phase 71/72's own new tools, and
(2) that every entity-resolution tool this phase touches (customer,
quotation, invoice) asks rather than guesses on a genuine ambiguity —
consolidating the matrix the Phase 72 brief's Section 33 asks for
(H. ambiguous customer, I. ambiguous invoice) in one place.

No real Anthropic API call anywhere in this file.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import client as llm_client  # noqa: E402
from agent_core.llm import tools as llm_tools  # noqa: E402

from _phase72_fakes import ScriptedFakeClient, config, text_response, tool_use_response  # noqa: E402


class TestConversationHistoryReachesClaudeForAFollowUp(unittest.TestCase):
    """"ABC Engineers ka outstanding batao." then "Uska last invoice bhi
    dikhao." — this test does not (and cannot, without a real LLM) prove
    Claude correctly resolves "uska"; it proves the EXISTING history
    mechanism actually delivers the prior turn's real text to the model,
    which is the one thing a deterministic test CAN verify and the one
    precondition pronoun resolution depends on."""

    def test_prior_turn_text_is_present_verbatim_in_the_second_api_call(self):
        history = [
            {"role": "user", "content": "ABC Engineers ka outstanding batao."},
            {"role": "assistant", "content": "Sir, ABC Engineers ka outstanding Rs 5,00,000 hai."},
        ]
        client = ScriptedFakeClient([tool_use_response("get_invoice_by_reference"), text_response("Sir, last invoice yeh hai.")])
        llm_client.run_chat(
            message="Uska last invoice bhi dikhao.", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_invoice_by_reference": lambda a, r, u: {"status": "NOT_AVAILABLE"}},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client, history=history,
        )
        first_call_messages = client.calls[0]["messages"]
        self.assertEqual(first_call_messages[0]["content"], "ABC Engineers ka outstanding batao.")
        self.assertEqual(first_call_messages[1]["content"], "Sir, ABC Engineers ka outstanding Rs 5,00,000 hai.")
        self.assertEqual(first_call_messages[2]["content"], "Uska last invoice bhi dikhao.")

    def test_a_later_turn_correctly_resolves_a_customer_the_tool_itself_was_never_told_by_name(self):
        # Simulates: the user's FIRST message named the customer; the
        # SECOND message ("iska PDF bana do") never repeats it — Claude is
        # expected to supply customer_name from what it read in history.
        # This test only confirms the tool executor receives whatever
        # Claude actually requests (mechanical plumbing); it is not a
        # substitute for the real, already-live-verified behavior (Phase
        # 71A's own live API tests already showed this working end-to-end
        # against the real model).
        received_args = {}

        def spy_tool(args, role, username):
            received_args.update(args)
            fake_identity = {"resolved": True, "canonical_customer_id": "cust_1", "display_name": "ABC Engineers", "match_names": {"abc engineers"}}
            with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity):
                return llm_tools.tool_generate_customer_history_pdf(args, role, username)

        client = ScriptedFakeClient([tool_use_response("generate_customer_history_pdf", args={"customer_name": "ABC Engineers"}), text_response("PDF ready.")])
        result = llm_client.run_chat(
            message="Iska PDF bana do.", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"generate_customer_history_pdf": spy_tool},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
            history=[{"role": "user", "content": "ABC Engineers ka outstanding batao."}, {"role": "assistant", "content": "Rs 5,00,000."}],
        )
        self.assertEqual(received_args.get("customer_name"), "ABC Engineers")
        self.assertEqual(result.ui_actions[0]["type"], "GENERATE_CUSTOMER_HISTORY_PDF")


class TestAmbiguityHandlingNeverGuesses(unittest.TestCase):
    """Section 13 — the consolidated matrix: customer, quotation, invoice.
    Every one of these must return every real match (or a real
    not-verified status) and attach NO ui_action — never silently pick one."""

    def test_ambiguous_customer_name_returns_conflict_never_a_guessed_identity(self):
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value={"resolved": False, "status": "CONFLICT", "reason": "matches more than one plausible existing customer"}):
            result = llm_tools.tool_get_customer_360({"customer_name": "ABC"}, "md")
        self.assertEqual(result["status"], "CONFLICT")
        self.assertNotIn("ui_action", result)

    def test_ambiguous_quotation_reference_returns_every_match_no_ui_action(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        quotes = [{"quote_no": "QP-01", "client": "A"}, {"quote_no": "QP-02", "client": "B"}]
        with patch("routers.quotation._load_log", return_value=quotes):
            result = _tool_get_quotation_by_reference({"reference": "QP-0"}, "md")
        self.assertEqual(result["match_count"], 2)
        self.assertIsNone(result["ui_action"])

    def test_ambiguous_invoice_reference_returns_every_match_no_ui_action(self):
        from routers.ai_chat import _tool_get_invoice_by_reference

        invoices = [{"invoice_no": "INV-100", "client_name": "A"}, {"invoice_no": "INV-101", "client_name": "B"}]
        with patch("modules_data.load_sales_invoices", return_value=invoices):
            result = _tool_get_invoice_by_reference({"reference": "INV-10"}, "md")
        self.assertEqual(result["match_count"], 2)
        self.assertIsNone(result["ui_action"])


if __name__ == "__main__":
    unittest.main()
