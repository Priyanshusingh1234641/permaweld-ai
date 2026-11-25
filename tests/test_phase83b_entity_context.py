"""Phase 83B — JARVIS Entity & Conversation Context Resolution.

Covers the NEW lightweight structured conversation context
(agent_core/llm/conversation_context.py), the deterministic reference
classifier (agent_core/llm/context_resolution.py), the additive
"_context_update" plumbing through agent_core/llm/client.py's run_chat()
(the exact same pop-before-send pattern Phase 72's "ui_action" already
established), and agent_core/llm/service.py's orchestration around it
(short-circuit, context injection, context-update application).

No test here makes a real Anthropic API call — run_chat() tests use the
SAME ScriptedFakeClient test double test_phase42_claude_reasoning_layer.py
already established; ask_business_question() orchestration tests patch
run_chat() directly, since what is under test here is OUR OWN plumbing
around it (short-circuit, prompt injection, context-store updates), not
Claude's own tool-selection judgment — that is verified separately, for
real, in this phase's live-verification report.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

# Token-security fix, 2026-11-25 — ask_business_question() now always
# computes a CUST_xxx token for an active-customer context snapshot,
# which requires MASKING_TOKEN_SECRET (fails closed when unset, see
# agent_core/llm/masking.py's _require_token_secret()). A fixed,
# isolated test-only value — never a real secret. setdefault() so a
# real value already in the environment is never overridden.
os.environ.setdefault("MASKING_TOKEN_SECRET", "test-only-secret-never-use-in-production")

from agent_core.customer_identity.matcher import EXACT
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.llm import tools as llm_tools
from agent_core.llm.client import ChatResult, ToolCallRecord, run_chat
from agent_core.llm.context_resolution import classify_reference
from agent_core.llm.conversation_context import (
    ActiveCustomer,
    ActiveDocument,
    ConversationContextStore,
    get_conversation_context_store,
)
from agent_core.llm.masking import _customer_token

from tests.test_phase42_claude_reasoning_layer import ScriptedFakeClient, _config, _text_response, _tool_use_response


def _conv_id() -> str:
    """A fresh, random conversation_id per test — real test isolation,
    never relying on store.clear()."""
    return f"test_{uuid.uuid4().hex}"


# ===========================================================================
# A. ConversationContextStore — pure, no mocking
# ===========================================================================
class TestConversationContextStore(unittest.TestCase):
    def setUp(self):
        self.store = ConversationContextStore()
        self.username = "alice"
        self.conv_id = _conv_id()

    def test_get_returns_none_for_a_brand_new_conversation(self):
        self.assertIsNone(self.store.get(self.username, self.conv_id))

    def test_get_returns_none_when_conversation_id_is_missing(self):
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_1"}})
        self.assertIsNone(self.store.get(self.username, None))

    def test_apply_update_sets_active_customer(self):
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc", "confidence": "VERIFIED", "source": "get_customer_360"}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertIsNotNone(ctx)
        self.assertEqual(ctx.active_customer.customer_name, "ABC Engineers")
        self.assertEqual(ctx.active_customer.canonical_customer_id, "cid_abc")

    def test_apply_update_sets_active_document(self):
        self.store.apply_update(self.username, self.conv_id, {"active_document": {"document_type": "invoice", "document_reference": "INV-1", "customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertEqual(ctx.active_document.document_type, "invoice")
        self.assertEqual(ctx.active_document.document_reference, "INV-1")

    def test_customer_update_never_erases_an_unrelated_existing_document(self):
        self.store.apply_update(self.username, self.conv_id, {"active_document": {"document_type": "invoice", "document_reference": "INV-1"}})
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertIsNotNone(ctx.active_document)
        self.assertIsNotNone(ctx.active_customer)

    def test_explicitly_naming_a_new_customer_replaces_the_old_one(self):
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "XYZ Traders", "canonical_customer_id": "cid_xyz"}})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "XYZ Traders")
        self.assertEqual(ctx.active_customer.canonical_customer_id, "cid_xyz")

    def test_an_update_with_no_customer_key_at_all_leaves_existing_customer_untouched(self):
        # Simulates a failed/ambiguous resolution: the tool call never
        # attaches an active_customer key at all (see tool-level tests
        # below) — apply_update must never interpret "absent" as "clear".
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        self.store.apply_update(self.username, self.conv_id, {"active_view": "sales_intelligence"})
        ctx = self.store.get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "ABC Engineers")
        self.assertEqual(ctx.active_view, "sales_intelligence")

    def test_two_different_usernames_with_the_same_conversation_id_never_collide(self):
        shared_conv_id = _conv_id()
        self.store.apply_update("alice", shared_conv_id, {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}})
        self.store.apply_update("bob", shared_conv_id, {"active_customer": {"customer_name": "XYZ", "canonical_customer_id": "cid_xyz"}})
        alice_ctx = self.store.get("alice", shared_conv_id)
        bob_ctx = self.store.get("bob", shared_conv_id)
        self.assertEqual(alice_ctx.active_customer.customer_name, "ABC")
        self.assertEqual(bob_ctx.active_customer.customer_name, "XYZ")

    def test_two_different_conversation_ids_for_the_same_user_never_share_context(self):
        self.store.apply_update(self.username, "conv-A", {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}})
        other_conv = self.store.get(self.username, "conv-B")
        self.assertIsNone(other_conv)

    def test_malformed_update_values_are_ignored_not_crashed_on(self):
        self.store.apply_update(self.username, self.conv_id, {"active_customer": "not-a-dict"})
        self.store.apply_update(self.username, self.conv_id, "not-a-dict-at-all")  # type: ignore[arg-type]
        # A garbage value is ignored (never raises) — it may still create
        # an empty context entry, but active_customer/active_document must
        # stay None, which is what every actual consumer checks.
        ctx = self.store.get(self.username, self.conv_id)
        if ctx is not None:
            self.assertIsNone(ctx.active_customer)
            self.assertIsNone(ctx.active_document)

    def test_context_expires_after_its_ttl(self):
        import agent_core.llm.conversation_context as cc

        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}})
        key = self.store._key(self.username, self.conv_id)
        self.store._contexts[key].touched_at -= cc.CONTEXT_TTL_SECONDS + 1
        self.assertIsNone(self.store.get(self.username, self.conv_id))

    def test_snapshot_contains_only_ids_and_references_never_a_full_record(self):
        self.store.apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        snap = self.store.get(self.username, self.conv_id).snapshot()
        # Phase 92 — adds "task_progress" (always None here, nothing set it).
        self.assertEqual(set(snap.keys()), {"active_customer", "active_document", "active_view", "task_progress"})
        self.assertEqual(set(snap["active_customer"].keys()), {"customer_name", "canonical_customer_id", "confidence", "source"})
        self.assertIsNone(snap["task_progress"])

    def test_singleton_accessor_returns_the_same_instance(self):
        self.assertIs(get_conversation_context_store(), get_conversation_context_store())


# ===========================================================================
# B. classify_reference — pure function
# ===========================================================================
class TestClassifyReference(unittest.TestCase):
    def test_bare_its_is_a_customer_pronoun(self):
        self.assertTrue(classify_reference("Show its sales history.")["has_customer_pronoun"])

    def test_his_her_this_that_same_customer_client_phrases_are_detected(self):
        for phrase in [
            "What about his outstanding?",
            "Show her sales.",
            "Show this customer's sales.",
            "Show that customer's outstanding.",
            "Show the same customer's quotations.",
            "Open this client's invoice.",
            "Open that client's quotation.",
            "Show the same client's history.",
        ]:
            with self.subTest(phrase=phrase):
                self.assertTrue(classify_reference(phrase)["has_customer_pronoun"], phrase)

    def test_an_explicit_customer_name_alone_is_not_a_pronoun_reference(self):
        result = classify_reference("Show ABC Engineers outstanding.")
        self.assertFalse(result["has_customer_pronoun"])

    def test_latest_last_previous_invoice_detected_as_informational_hint(self):
        for phrase in ["Open ABC Engineers' latest invoice.", "Show the last invoice.", "What was the previous invoice?"]:
            with self.subTest(phrase=phrase):
                self.assertEqual(classify_reference(phrase)["mentions_latest_document"], "invoice")

    def test_latest_last_previous_quotation_detected(self):
        for phrase in ["Open ABC Engineers' latest quotation.", "Show the last quote.", "What was the previous quotation?"]:
            with self.subTest(phrase=phrase):
                self.assertEqual(classify_reference(phrase)["mentions_latest_document"], "quotation")

    def test_latest_invoice_mention_does_not_itself_set_has_customer_pronoun(self):
        # "ABC Engineers' latest invoice" names the customer explicitly in
        # the same sentence — this must NOT be treated as an unresolvable
        # pronoun reference requiring existing context.
        result = classify_reference("Open ABC Engineers' latest invoice.")
        self.assertFalse(result["has_customer_pronoun"])
        self.assertEqual(result["mentions_latest_document"], "invoice")

    def test_unrelated_message_classifies_as_no_reference_at_all(self):
        result = classify_reference("What is the current stock level for Omega 99?")
        self.assertFalse(result["has_customer_pronoun"])
        self.assertIsNone(result["mentions_latest_document"])

    def test_empty_or_none_message_never_raises(self):
        self.assertEqual(classify_reference("")["has_customer_pronoun"], False)
        self.assertEqual(classify_reference(None)["has_customer_pronoun"], False)  # type: ignore[arg-type]


# ===========================================================================
# C. Tool-level _context_update correctness
# ===========================================================================
class _IdentityMixin:
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = CustomerIdentityStore(store_dir=Path(self._tmp.name))
        import agent_core.customer_identity.store as identity_store_module

        original_store = identity_store_module._STORE
        self.addCleanup(setattr, identity_store_module, "_STORE", original_store)
        identity_store_module._STORE = self.store
        self.store.save_canonical(CanonicalCustomerRecord(canonical_customer_id="cid_abc", display_name="ABC Engineers", normalized_customer_name="abc engineers", match_method=EXACT))


class TestCustomer360ContextUpdate(_IdentityMixin, unittest.TestCase):
    def test_resolved_customer_emits_active_customer_context_update(self):
        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]):
            result = llm_tools.tool_get_customer_360({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")
        self.assertEqual(result["_context_update"]["active_customer"]["customer_name"], "ABC Engineers")
        self.assertEqual(result["_context_update"]["active_customer"]["confidence"], "VERIFIED")

    def test_unresolved_customer_emits_no_context_update_at_all(self):
        result = llm_tools.tool_get_customer_360({"customer_name": "Totally Unknown Co"}, "md")
        self.assertNotIn("_context_update", result)


class TestOutstandingIntelligenceContextUpdate(_IdentityMixin, unittest.TestCase):
    def test_customer_scoped_call_emits_active_customer(self):
        fake_result = {"status": "OBSERVED", "customers": [{"client": "ABC Engineers", "total_outstanding": 1000}]}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_outstanding_intelligence({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")

    def test_business_wide_call_emits_no_context_update(self):
        fake_result = {"status": "OBSERVED", "customers": []}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_outstanding_intelligence({}, "md")
        self.assertNotIn("_context_update", result)

    def test_resolved_customer_with_zero_matching_outstanding_still_emits_active_customer(self):
        # A real, VERIFIED customer who simply has no outstanding right
        # now is still a valid active customer for a later "show its
        # sales" follow-up.
        fake_result = {"status": "OBSERVED", "customers": []}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_outstanding_intelligence({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")


class TestCollectionIntelligenceContextUpdate(_IdentityMixin, unittest.TestCase):
    def test_customer_scoped_call_emits_active_customer(self):
        import sys as _sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))
        from routers.ai_chat import _tool_get_collection_intelligence

        fake_dashboard = {"collection_priorities": [{"client": "ABC Engineers", "total_outstanding": 500}]}
        with patch("services.collection_intelligence_service.get_dashboard", return_value=fake_dashboard), \
             patch("services.collection_intelligence_service.get_customer_receipts", return_value=[]):
            result = _tool_get_collection_intelligence({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")

    def test_business_wide_call_emits_no_context_update(self):
        from routers.ai_chat import _tool_get_collection_intelligence

        fake_dashboard = {"collection_priorities": []}
        with patch("services.collection_intelligence_service.get_dashboard", return_value=fake_dashboard):
            result = _tool_get_collection_intelligence({}, "md")
        self.assertNotIn("_context_update", result)


class TestByReferenceContextUpdate(unittest.TestCase):
    def test_quotation_single_match_emits_active_document_with_customer_hint(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        fake_log = [{"quote_no": "Q-99", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00"}]
        with patch("routers.quotation._load_log", return_value=fake_log):
            result = _tool_get_quotation_by_reference({"reference": "Q-99"}, "md")
        self.assertEqual(result["_context_update"]["active_document"]["document_type"], "quotation")
        self.assertEqual(result["_context_update"]["active_document"]["document_reference"], "Q-99")
        self.assertEqual(result["_context_update"]["active_document"]["customer_name"], "ABC Engineers")

    def test_quotation_ambiguous_match_emits_no_context_update(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        fake_log = [{"quote_no": "Q-99", "client_name": "ABC"}, {"quote_no": "Q-991", "client_name": "XYZ"}]
        with patch("routers.quotation._load_log", return_value=fake_log):
            result = _tool_get_quotation_by_reference({"reference": "Q-99"}, "md")
        self.assertNotIn("_context_update", result)

    def test_invoice_single_match_emits_active_document(self):
        from routers.ai_chat import _tool_get_invoice_by_reference

        fake_invoices = [{"invoice_no": "INV-1", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00"}]
        with patch("modules_data.load_sales_invoices", return_value=fake_invoices):
            result = _tool_get_invoice_by_reference({"reference": "INV-1"}, "md")
        self.assertEqual(result["_context_update"]["active_document"]["document_reference"], "INV-1")
        self.assertEqual(result["_context_update"]["active_document"]["document_type"], "invoice")

    def test_invoice_no_match_emits_no_context_update(self):
        from routers.ai_chat import _tool_get_invoice_by_reference

        with patch("modules_data.load_sales_invoices", return_value=[]):
            result = _tool_get_invoice_by_reference({"reference": "INV-404"}, "md")
        self.assertNotIn("_context_update", result)


class TestLatestDocumentForCustomer(_IdentityMixin, unittest.TestCase):
    def test_latest_invoice_resolves_customer_and_document_together(self):
        from routers.ai_chat import _tool_get_latest_invoice_for_customer

        invoices = [
            {"invoice_no": "INV-1", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00", "invoice_date": "2026-01-01"},
            {"invoice_no": "INV-2", "client_name": "ABC Engineers", "created_at": "2026-03-01 10:00", "invoice_date": "2026-03-01"},
        ]
        with patch("modules_data.load_sales_invoices", return_value=invoices):
            result = _tool_get_latest_invoice_for_customer({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["invoice_no"], "INV-2")  # the later created_at
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")
        self.assertEqual(result["_context_update"]["active_document"]["document_reference"], "INV-2")
        self.assertEqual(result["_context_update"]["active_document"]["canonical_customer_id"], "cid_abc")
        self.assertEqual(result["ui_action"], {"type": "OPEN_INVOICE", "parameters": {"invoice_no": "INV-2"}, "risk_level": "READ_ONLY"})

    def test_ordering_is_deterministic_never_random_on_a_tie(self):
        from routers.ai_chat import _tool_get_latest_invoice_for_customer

        # Identical created_at — the tie MUST break on the reference
        # string itself (Section 7: "never randomly choose"), and must
        # produce the SAME winner every time, not vary by run.
        invoices = [
            {"invoice_no": "INV-A", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00"},
            {"invoice_no": "INV-B", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00"},
        ]
        winners = set()
        for _ in range(5):
            with patch("modules_data.load_sales_invoices", return_value=list(invoices)):
                result = _tool_get_latest_invoice_for_customer({"customer_name": "ABC Engineers"}, "md")
            winners.add(result["invoice_no"])
        self.assertEqual(winners, {"INV-B"})  # "INV-B" > "INV-A" lexicographically — always the same

    def test_no_invoice_for_a_real_customer_is_an_honest_not_found(self):
        from routers.ai_chat import _tool_get_latest_invoice_for_customer

        with patch("modules_data.load_sales_invoices", return_value=[]):
            result = _tool_get_latest_invoice_for_customer({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertNotIn("_context_update", result)
        self.assertNotIn("ui_action", result)

    def test_unresolved_customer_is_honest_never_fabricates_a_document(self):
        from routers.ai_chat import _tool_get_latest_invoice_for_customer

        result = _tool_get_latest_invoice_for_customer({"customer_name": "Totally Unknown Co"}, "md")
        self.assertEqual(result["status"], "UNMATCHED")
        self.assertNotIn("_context_update", result)

    def test_latest_quotation_resolves_customer_and_document_together(self):
        from routers.ai_chat import _tool_get_latest_quotation_for_customer

        quotes = [
            {"quote_no": "Q-1", "client_name": "ABC Engineers", "created_at": "2026-01-01 10:00"},
            {"quote_no": "Q-2", "client_name": "ABC Engineers", "created_at": "2026-02-01 10:00"},
        ]
        with patch("routers.quotation._load_log", return_value=quotes):
            result = _tool_get_latest_quotation_for_customer({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["quote_no"], "Q-2")
        self.assertEqual(result["_context_update"]["active_customer"]["canonical_customer_id"], "cid_abc")
        self.assertEqual(result["_context_update"]["active_document"]["document_type"], "quotation")

    def test_quotation_client_field_fallback_matches_existing_intelligence_summary_convention(self):
        from routers.ai_chat import _tool_get_latest_quotation_for_customer

        # Some real records only have "client", not "client_name" — see
        # routers/quotation.py::intelligence_summary()'s own identical
        # q.get("client_name", q.get("client", "")) fallback.
        quotes = [{"quote_no": "Q-1", "client": "ABC Engineers", "created_at": "2026-01-01 10:00"}]
        with patch("routers.quotation._load_log", return_value=quotes):
            result = _tool_get_latest_quotation_for_customer({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["quote_no"], "Q-1")

    def test_rbac_matches_the_existing_by_reference_tools_exactly(self):
        self.assertEqual(llm_tools.TOOL_ROLE_REQUIREMENTS["get_latest_invoice_for_customer"], llm_tools.TOOL_ROLE_REQUIREMENTS["get_invoice_by_reference"])
        self.assertEqual(llm_tools.TOOL_ROLE_REQUIREMENTS["get_latest_quotation_for_customer"], llm_tools.TOOL_ROLE_REQUIREMENTS["get_quotation_by_reference"])


# ===========================================================================
# D. run_chat() — _context_update plumbing (ScriptedFakeClient, no real API)
# ===========================================================================
class TestRunChatContextUpdatePlumbing(unittest.TestCase):
    def test_context_update_is_collected_from_a_tool_payload(self):
        def fake_tool(args, role, username=""):
            return {"status": "OBSERVED", "_context_update": {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}}}

        client = ScriptedFakeClient([_tool_use_response("fake_tool"), _text_response("Done.")])
        result = run_chat(
            message="Show ABC outstanding",
            system_prompt="sp",
            role="md",
            tool_schemas=[{"name": "fake_tool", "input_schema": {"type": "object", "properties": {}}}],
            tool_executors={"fake_tool": fake_tool},
            is_tool_allowed=lambda name, role: True,
            config=_config(),
            anthropic_client=client,
        )
        self.assertEqual(result.context_updates, [{"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}}])

    def test_context_update_is_never_sent_to_claude(self):
        def fake_tool(args, role, username=""):
            return {"status": "OBSERVED", "visible_field": "x", "_context_update": {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}}}

        client = ScriptedFakeClient([_tool_use_response("fake_tool"), _text_response("Done.")])
        run_chat(
            message="Show ABC outstanding",
            system_prompt="sp",
            role="md",
            tool_schemas=[{"name": "fake_tool", "input_schema": {"type": "object", "properties": {}}}],
            tool_executors={"fake_tool": fake_tool},
            is_tool_allowed=lambda name, role: True,
            config=_config(),
            anthropic_client=client,
        )
        second_call_messages = client.calls[1]["messages"]
        tool_result_content = second_call_messages[-1]["content"][0]["content"]
        self.assertIn("visible_field", tool_result_content)
        self.assertNotIn("_context_update", tool_result_content)
        self.assertNotIn("canonical_customer_id", tool_result_content)

    def test_a_non_dict_context_update_is_silently_dropped(self):
        def fake_tool(args, role, username=""):
            return {"status": "OBSERVED", "_context_update": "not-a-dict"}

        client = ScriptedFakeClient([_tool_use_response("fake_tool"), _text_response("Done.")])
        result = run_chat(
            message="x",
            system_prompt="sp",
            role="md",
            tool_schemas=[{"name": "fake_tool", "input_schema": {"type": "object", "properties": {}}}],
            tool_executors={"fake_tool": fake_tool},
            is_tool_allowed=lambda name, role: True,
            config=_config(),
            anthropic_client=client,
        )
        self.assertEqual(result.context_updates, [])

    def test_no_tool_call_at_all_means_empty_context_updates(self):
        client = ScriptedFakeClient([_text_response("Just an answer.")])
        result = run_chat(
            message="x", system_prompt="sp", role="md", tool_schemas=[], tool_executors={}, is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
        )
        self.assertEqual(result.context_updates, [])

    def test_unauthorized_tool_call_never_produces_a_context_update(self):
        def fake_tool(args, role, username=""):
            return {"status": "OBSERVED", "_context_update": {"active_customer": {"customer_name": "ABC", "canonical_customer_id": "cid_abc"}}}

        client = ScriptedFakeClient([_tool_use_response("fake_tool"), _text_response("Done.")])
        result = run_chat(
            message="x",
            system_prompt="sp",
            role="desk1",
            tool_schemas=[{"name": "fake_tool", "input_schema": {"type": "object", "properties": {}}}],
            tool_executors={"fake_tool": fake_tool},
            is_tool_allowed=lambda name, role: False,
            config=_config(),
            anthropic_client=client,
        )
        self.assertEqual(result.context_updates, [])


# ===========================================================================
# E. ask_business_question() orchestration — run_chat() patched directly,
# since what is under test here is OUR plumbing, not Claude's judgment.
# ===========================================================================
class TestAskBusinessQuestionContextOrchestration(unittest.TestCase):
    def setUp(self):
        import agent_core.llm.conversation_context as cc

        # Isolate from any other test/process state touching the real
        # singleton — same addCleanup-restore convention _IdentityMixin
        # above uses for the customer identity store global.
        self._original_store = cc._store
        self.addCleanup(setattr, cc, "_store", self._original_store)
        cc._store = ConversationContextStore()
        self.username = "alice"
        self.conv_id = _conv_id()

    def _fake_ok_chat_result(self, context_updates=None, ui_actions=None):
        return ChatResult(
            answer="Here is the answer.",
            status="ok",
            tool_calls=[ToolCallRecord(tool_name="some_tool", status="executed", duration_ms=1.0)],
            model="claude-sonnet-5",
            context_updates=context_updates or [],
            ui_actions=ui_actions or [],
        )

    def test_pronoun_with_no_context_short_circuits_without_calling_run_chat(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", side_effect=AssertionError("run_chat must not be called")):
            result = ask_business_question("Show its sales history.", "md", self.username, conversation_id=self.conv_id)
        self.assertEqual(result["status"], "ok")
        self.assertIn("customer name", result["answer"].lower())
        self.assertEqual(result["tool_calls"], [])

    def test_explicit_customer_name_never_short_circuits(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        mock_run.assert_called_once()

    def test_pronoun_with_an_existing_active_customer_does_not_short_circuit(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("Show its sales history.", "md", self.username, conversation_id=self.conv_id)
        mock_run.assert_called_once()

    def test_active_customer_context_is_injected_into_the_system_prompt(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("Show its sales history.", "md", self.username, conversation_id=self.conv_id)
        sent_prompt = mock_run.call_args.kwargs["system_prompt"]
        # Owner request, 2026-11-25 — PII masking (Path A): the active-
        # customer note's own real name AND real canonical_customer_id
        # (itself derived from the name, see masking.py's token-security
        # fix) are both masked before the system prompt is built,
        # replaced by the SAME stable CUST_xxx token — Claude is still
        # told to reuse this exact (now-masked) identifier verbatim, and
        # client.py unmasks it back to the real id on a tool argument, so
        # the context-injection guarantee this test exists for is
        # unchanged in effect, just no longer a literal real value.
        self.assertNotIn("ABC Engineers", sent_prompt)
        self.assertNotIn("cid_abc", sent_prompt)
        self.assertIn(_customer_token("cid_abc"), sent_prompt)

    def test_no_context_note_is_added_when_nothing_is_active(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        sent_prompt = mock_run.call_args.kwargs["system_prompt"]
        self.assertNotIn("Active customer context", sent_prompt)

    def test_a_successful_turns_context_update_is_applied_to_the_store(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        update = {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc", "confidence": "VERIFIED", "source": "get_customer_360"}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[update])):
            result = ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "ABC Engineers")
        self.assertEqual(result["active_context"]["active_customer"]["customer_name"], "ABC Engineers")

    def test_a_turn_with_no_context_update_never_erases_prior_valid_context(self):
        # Simulates Section 6/16: "Now show XYZ..." where XYZ fails to
        # resolve — the tool returns no _context_update at all, and the
        # previously-valid ABC context must survive untouched.
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[])):
            ask_business_question("Show XYZ Traders outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "ABC Engineers")

    def test_a_new_resolved_customer_replaces_the_old_one(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        get_conversation_context_store().apply_update(self.username, self.conv_id, {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}})
        xyz_update = {"active_customer": {"customer_name": "XYZ Traders", "canonical_customer_id": "cid_xyz", "confidence": "VERIFIED", "source": "get_outstanding_intelligence"}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[xyz_update])):
            ask_business_question("Now show XYZ Traders outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.active_customer.customer_name, "XYZ Traders")

    def test_active_view_is_derived_from_the_last_ui_action(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        ui_action = {"type": "OPEN_OUTSTANDING", "parameters": {}, "risk_level": "READ_ONLY"}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(ui_actions=[ui_action])):
            ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.active_view, "outstanding")
        self.assertEqual(ctx.last_action["type"], "OPEN_OUTSTANDING")

    def test_last_tool_result_is_derived_from_the_last_tool_call(self):
        from agent_core.llm.service import ask_business_question
        from agent_core.llm.conversation_context import get_conversation_context_store

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()):
            ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        ctx = get_conversation_context_store().get(self.username, self.conv_id)
        self.assertEqual(ctx.last_tool_result, {"tool_name": "some_tool", "status": "executed"})

    def test_no_conversation_id_means_no_context_applied_and_none_returned(self):
        from agent_core.llm.service import ask_business_question

        update = {"active_customer": {"customer_name": "ABC Engineers", "canonical_customer_id": "cid_abc"}}
        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result(context_updates=[update])):
            result = ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=None)
        self.assertIsNone(result["active_context"])

    def test_response_always_carries_an_active_context_key_even_when_none(self):
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()):
            result = ask_business_question("Show ABC Engineers outstanding.", "md", self.username, conversation_id=self.conv_id)
        self.assertIn("active_context", result)

    def test_rbac_is_entirely_unaffected_context_never_bypasses_is_tool_allowed(self):
        # Context can tell Claude WHO "its" means; it grants no permission
        # of its own — is_tool_allowed() is untouched by this phase and
        # still the sole gate (verified directly, not through a live call).
        from agent_core.llm.tools import is_tool_allowed

        self.assertFalse(is_tool_allowed("get_business_intelligence", "desk1"))
        self.assertTrue(is_tool_allowed("get_business_intelligence", "md"))

    def test_existing_non_context_query_behavior_is_byte_identical_when_no_conversation_id(self):
        # The exact pre-Phase-83B call shape (no conversation_id at all)
        # must behave identically: no short-circuit, no context note, a
        # normal run_chat() call.
        from agent_core.llm.service import ask_business_question

        with patch("agent_core.llm.service.run_chat", return_value=self._fake_ok_chat_result()) as mock_run:
            result = ask_business_question("Show ABC Engineers outstanding.", "md", self.username)
        mock_run.assert_called_once()
        self.assertNotIn("Active customer context", mock_run.call_args.kwargs["system_prompt"])
        self.assertEqual(result["answer"], "Here is the answer.")


if __name__ == "__main__":
    unittest.main()
