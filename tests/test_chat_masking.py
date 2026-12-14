"""PII masking applied to the PermaBot chat/voice assistant (Path A) —
owner request, 2026-11-25. Covers agent_core/llm/client.py::run_chat()
(tool-result masking, tool-argument unmasking, final-answer unmasking,
streaming token-split unmasking, the per-tool-result fail-safe) and
agent_core/llm/service.py::_apply_input_masking() (message/history/
system-prompt masking, the whole-turn-block fail-safe, person-name
masking in a chat-shaped payload).

Every real dependency (Claude, customer identity store, users.json) is
faked/mocked or explicitly isolated with an empty/controlled override —
no real network call, no real data/customer_identity/ or users.json file
read in this file. Reuses the same scripted-fake-client pattern already
established by tests/test_phase42_claude_reasoning_layer.py and
tests/test_voice_phase2_streaming.py (each test file in this codebase
keeps its own small copy of these fakes rather than importing them
across files)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Token-security fix, 2026-11-25 — every CUST_xxx token now requires
# MASKING_TOKEN_SECRET (fails closed when unset, see masking.py's
# _require_token_secret()). A fixed, isolated test-only value — never a
# real secret — so every test below that computes a customer token can
# run without needing a real .env. setdefault() so a real value already
# in the environment (should one ever be) is never overridden.
os.environ.setdefault("MASKING_TOKEN_SECRET", "test-only-secret-never-use-in-production")

from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.llm import client as llm_client
from agent_core.llm import masking
from agent_core.llm.config import LlmConfig
from agent_core.llm.service import ask_business_question


# ---------------------------------------------------------------------------
# Fakes — no real Anthropic SDK network call anywhere in this file.
# ---------------------------------------------------------------------------
class FakeUsage:
    def __init__(self, input_tokens=10, output_tokens=5):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class FakeBlock:
    def __init__(self, type_, **kw):
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class FakeResponse:
    def __init__(self, stop_reason, content, usage=(10, 5)):
        self.stop_reason = stop_reason
        self.content = content
        self.usage = FakeUsage(*usage)


def _text_response(text: str) -> FakeResponse:
    return FakeResponse("end_turn", [FakeBlock("text", text=text)])


def _tool_use_response(tool_name: str, tool_id: str, args: dict) -> FakeResponse:
    return FakeResponse("tool_use", [FakeBlock("tool_use", id=tool_id, name=tool_name, input=args)])


class ScriptedFakeClient:
    """Same pattern as test_phase42_claude_reasoning_layer.py's own
    ScriptedFakeClient — returns each response in order, one per
    messages.create() call."""

    def __init__(self, responses: list):
        self._responses = list(responses)
        self.calls: list[dict] = []

    class _Messages:
        def __init__(self, outer):
            self._outer = outer

        def create(self, **kwargs):
            self._outer.calls.append(kwargs)
            if not self._outer._responses:
                raise AssertionError("ScriptedFakeClient ran out of scripted responses")
            item = self._outer._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    @property
    def messages(self):
        return self._Messages(self)


class FakeStreamContext:
    """Same pattern as test_voice_phase2_streaming.py's own
    FakeStreamContext — mimics `client.messages.stream(...)`."""

    def __init__(self, chunks: list[str], final_response: FakeResponse):
        self._chunks = chunks
        self._final_response = final_response

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    @property
    def text_stream(self):
        return iter(self._chunks)

    def get_final_message(self):
        return self._final_response


class ScriptedStreamingFakeClient:
    def __init__(self, responses: list):
        self._responses = list(responses)

    class _Messages:
        def __init__(self, outer):
            self._outer = outer

        def stream(self, **kwargs):
            if not self._outer._responses:
                raise AssertionError("ScriptedStreamingFakeClient ran out of scripted responses")
            chunks, final_response = self._outer._responses.pop(0)
            return FakeStreamContext(chunks, final_response)

    @property
    def messages(self):
        return self._Messages(self)


def _config(**overrides) -> LlmConfig:
    base = dict(api_key="fake-key", model="claude-sonnet-5", max_tokens=1000, max_tool_calls=6, timeout_seconds=5.0, max_retries=1)
    base.update(overrides)
    return LlmConfig(**base)


def _store_with(*records: CanonicalCustomerRecord) -> CustomerIdentityStore:
    tmp = tempfile.TemporaryDirectory()
    store = CustomerIdentityStore(store_dir=tmp.name)
    for record in records:
        store.save_canonical(record)
    return store


def _reliance_record() -> CanonicalCustomerRecord:
    return CanonicalCustomerRecord(
        canonical_customer_id="cust_reliance_test",
        display_name="Reliance Industries Ltd",
        normalized_customer_name="reliance industries ltd",
    )


# ===========================================================================
# A. client.py::run_chat() — tool-result masking + tool-arg unmasking
# ===========================================================================
class TestRunChatToolMasking(unittest.TestCase):
    def test_tool_result_masked_before_it_ever_reaches_a_later_claude_call(self):
        """A tool returns a real customer name/email in its payload — the
        NEXT messages.create() call (which embeds that tool_result) must
        never carry the real value."""
        session = masking.MaskingSession()
        tool_call = _tool_use_response("get_customer_360", "t1", {})
        final = _text_response("Here is the summary.")
        client = ScriptedFakeClient([tool_call, final])

        def executor(args, role, username):
            return {"status": "ok", "customer_name": "Reliance Industries Ltd", "contact_email": "sales@acmecorp.in"}

        result = llm_client.run_chat(
            message="tell me about this customer", system_prompt="sys", role="md",
            tool_schemas=[{"name": "get_customer_360"}], tool_executors={"get_customer_360": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            masking_session=session,
        )

        self.assertEqual(result.status, "ok")
        second_call_text = str(client.calls[1])
        self.assertNotIn("Reliance Industries Ltd", second_call_text)
        self.assertNotIn("sales@acmecorp.in", second_call_text)

    def test_tool_argument_token_is_unmasked_before_reaching_the_real_executor(self):
        """The system prompt tells Claude to copy a token verbatim — if it
        echoes CUST_xxx back as a tool argument, the REAL executor must
        receive the real name, never the token (otherwise the real lookup
        would fail to resolve it)."""
        session = masking.MaskingSession()
        token = session.token_for_known_customer("cust_reliance_test", "Reliance Industries Ltd")
        tool_call = _tool_use_response("get_customer_360", "t1", {"customer_name": token})
        final = _text_response("Done.")
        client = ScriptedFakeClient([tool_call, final])

        received_args = {}

        def executor(args, role, username):
            received_args.update(args)
            return {"status": "ok"}

        llm_client.run_chat(
            message="hi", system_prompt="sys", role="md",
            tool_schemas=[{"name": "get_customer_360"}], tool_executors={"get_customer_360": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            masking_session=session,
        )

        self.assertEqual(received_args["customer_name"], "Reliance Industries Ltd")

    def test_canonical_customer_id_tool_argument_unmasks_to_the_real_id_not_the_display_name(self):
        """Token-security fix 1b — canonical_customer_id is now ALSO
        masked (to the same token customer_name gets), so a tool
        argument carrying this exact key back must unmask to the REAL
        canonical_customer_id, never the display name unmask_text()
        would otherwise substitute for an ordinary text field — a
        real identity lookup by id would silently fail (or worse, match
        the wrong customer) if it received a display name instead."""
        session = masking.MaskingSession()
        token = session.token_for_known_customer("cust_reliance_test", "Reliance Industries Ltd")
        tool_call = _tool_use_response("get_customer_360", "t1", {"canonical_customer_id": token})
        final = _text_response("Done.")
        client = ScriptedFakeClient([tool_call, final])

        received_args = {}

        def executor(args, role, username):
            received_args.update(args)
            return {"status": "ok"}

        llm_client.run_chat(
            message="hi", system_prompt="sys", role="md",
            tool_schemas=[{"name": "get_customer_360"}], tool_executors={"get_customer_360": executor},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            masking_session=session,
        )

        self.assertEqual(received_args["canonical_customer_id"], "cust_reliance_test")

    def test_final_answer_token_is_unmasked_for_the_caller(self):
        session = masking.MaskingSession()
        token = session.token_for_known_customer("cust_reliance_test", "Reliance Industries Ltd")
        client = ScriptedFakeClient([_text_response(f"Your customer {token} has no dues.")])

        result = llm_client.run_chat(
            message="hi", system_prompt="sys", role="md", tool_schemas=[], tool_executors={},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            masking_session=session,
        )

        self.assertEqual(result.answer, "Your customer Reliance Industries Ltd has no dues.")

    def test_a_single_tool_result_masking_failure_is_withheld_the_turn_continues(self):
        """Item 4's tiered fail-safe — a masking failure on ONE tool
        result must withhold ONLY that result (a safe marker, not the
        real data) and let the conversation continue; it must NOT raise
        or block the whole turn."""
        session = masking.MaskingSession()
        tool_call = _tool_use_response("get_customer_360", "t1", {})
        final = _text_response("Still answered.")
        client = ScriptedFakeClient([tool_call, final])

        def executor(args, role, username):
            return {"status": "ok", "customer_name": "Reliance Industries Ltd"}

        with patch("agent_core.llm.masking.MaskingSession.mask_value", side_effect=RuntimeError("boom")):
            result = llm_client.run_chat(
                message="tell me about this customer", system_prompt="sys", role="md",
                tool_schemas=[{"name": "get_customer_360"}], tool_executors={"get_customer_360": executor},
                is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
                masking_session=session,
            )

        self.assertEqual(result.status, "ok")
        self.assertEqual(result.answer, "Still answered.")
        second_call_text = str(client.calls[1])
        self.assertIn(masking.WITHHELD_REASON, second_call_text)
        self.assertNotIn("Reliance Industries Ltd", second_call_text)


# ===========================================================================
# B. client.py::run_chat() — streaming, including a token split across
#    several delta chunks (item 5's explicit requirement)
# ===========================================================================
class TestRunChatStreamingUnmasking(unittest.TestCase):
    def test_token_split_across_stream_chunks_is_unmasked_correctly(self):
        session = masking.MaskingSession()
        token = session.token_for_known_customer("cust_reliance_test", "Reliance Industries Ltd")
        # Split the token itself across chunk boundaries.
        midpoint = len(token) // 2
        chunks = ["Your customer ", token[:midpoint], token[midpoint:], " has no dues."]
        final = _text_response("".join(chunks))
        client = ScriptedStreamingFakeClient([(chunks, final)])
        received: list[str] = []

        llm_client.run_chat(
            message="hi", system_prompt="sys", role="md", tool_schemas=[], tool_executors={},
            is_tool_allowed=lambda n, r: True, config=_config(), anthropic_client=client,
            on_text_delta=received.append, masking_session=session,
        )

        self.assertEqual("".join(received), "Your customer Reliance Industries Ltd has no dues.")
        self.assertNotIn(token, "".join(received))


# ===========================================================================
# C. masking.py — StreamingUnmasker direct unit tests
# ===========================================================================
class TestStreamingUnmasker(unittest.TestCase):
    def test_feed_holds_back_a_partial_token_tail_until_it_completes(self):
        session = masking.MaskingSession()
        token = session.token_for_known_customer("cust_reliance_test", "Reliance Industries Ltd")
        received: list[str] = []
        unmasker = masking.StreamingUnmasker(session, received.append)

        unmasker.feed("Hello ")
        unmasker.feed(token[:3])
        unmasker.feed(token[3:])
        unmasker.feed(", how are you?")
        unmasker.flush()

        self.assertEqual("".join(received), "Hello Reliance Industries Ltd, how are you?")

    def test_flush_with_no_pending_buffer_is_a_safe_no_op(self):
        session = masking.MaskingSession()
        received: list[str] = []
        unmasker = masking.StreamingUnmasker(session, received.append)
        unmasker.feed("plain text, no tokens")
        unmasker.flush()
        self.assertEqual("".join(received), "plain text, no tokens")


# ===========================================================================
# D. service.py::_apply_input_masking() / ask_business_question() —
#    item 8's required categories, exercised through the real entrypoint
# ===========================================================================
class TestAskBusinessQuestionMasking(unittest.TestCase):
    def test_no_real_name_email_phone_or_gstin_reaches_the_outgoing_payload(self):
        """Item 8(1) — across a sample question carrying a customer name,
        a person name, an email, a phone number, and a GSTIN (in the
        message AND in a tool result), none of it ever reaches the actual
        Anthropic payload."""
        store = _store_with(_reliance_record())
        tool_call = _tool_use_response("get_customer_360", "t1", {})
        final = _text_response("Here is the summary.")
        client = ScriptedFakeClient([tool_call, final])

        def executor(args, role, username):
            return {"status": "ok", "contact_person": "Rajesh Kumar"}

        message = (
            "For Reliance Industries Ltd, contact Rajesh Kumar at sales@acmecorp.in or 9876543210, "
            "GSTIN 27AAAPL1234C1Z5 — what is outstanding?"
        )

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value={"Rajesh Kumar"}), \
             patch("agent_core.llm.service.AGENT_CORE_TOOL_EXECUTORS", {"get_customer_360": executor}), \
             patch("agent_core.llm.service.tool_schemas_for_channel", return_value=[{"name": "get_customer_360"}]):
            result = ask_business_question(message, "md", "priya")

        self.assertEqual(result["status"], "ok")
        outgoing_text = str([c for c in client.calls])
        # The real guarantee, asserted at the grain masking actually
        # works at: the customer's own name, and the identifying word
        # PAIR that masking.py's _bigram_patterns() exists to catch.
        #
        # The bare word "reliance" was asserted here until 2026-12-15, and
        # that was over-broad in two ways. It is not what masking
        # promises - a single word shared by several real customers is
        # deliberately NOT masked solo (see _word_candidate_counts(), the
        # 2026-11-26 false-match fix), so the assertion held only by
        # accident of this fixture having one candidate. And the string it
        # searched is the WHOLE outgoing payload, system prompt included,
        # so an ordinary English word appearing anywhere in the prompt
        # would fail a test about customer-name leakage. It asserted
        # something stronger than the design, over a surface wider than
        # the one under test.
        self.assertNotIn("Reliance Industries Ltd", outgoing_text)
        self.assertNotIn("reliance industries", outgoing_text.lower())
        self.assertNotIn("Rajesh Kumar", outgoing_text)
        self.assertNotIn("sales@acmecorp.in", outgoing_text)
        self.assertNotIn("9876543210", outgoing_text)
        self.assertNotIn("27AAAPL1234C1Z5", outgoing_text)

    def test_generic_corporate_words_alone_are_never_masked_in_a_chat_message(self):
        store = _store_with(_reliance_record())
        client = ScriptedFakeClient([_text_response("Noted.")])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value=set()):
            ask_business_question("Please check the limited company industries area for deliveries", "md", "priya")

        outgoing_text = str(client.calls[0])
        self.assertIn("limited company industries area", outgoing_text)

    def test_person_name_heuristic_masks_a_title_prefixed_name_in_the_message(self):
        store = _store_with()
        client = ScriptedFakeClient([_text_response("Noted.")])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value=set()):
            ask_business_question("Attn: Suresh Patel, please expedite this order", "md", "priya")

        outgoing_text = str(client.calls[0])
        self.assertNotIn("Suresh Patel", outgoing_text)

    def test_whole_turn_is_blocked_when_input_masking_fails_never_sends_raw_text(self):
        """Item 4's tiered fail-safe — a masking failure on the message/
        history/system-prompt tier blocks the WHOLE turn, never a partial
        send, and the real Anthropic client is never called at all."""
        store = _store_with(_reliance_record())
        client = ScriptedFakeClient([])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value=set()), \
             patch("agent_core.llm.masking.MaskingSession.mask_text", side_effect=RuntimeError("boom")):
            result = ask_business_question("quote for Reliance Industries Ltd", "md", "priya")

        self.assertEqual(result["status"], "unavailable")
        self.assertIn("masking failed", result["reason"])
        self.assertEqual(client.calls, [])

    def test_masking_disabled_via_env_var_sends_raw_text_unchanged(self):
        store = _store_with(_reliance_record())
        client = ScriptedFakeClient([_text_response("Noted.")])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value=set()), \
             patch.dict("os.environ", {"MASKING_ENABLED": "false"}):
            ask_business_question("quote for Reliance Industries Ltd", "md", "priya")

        outgoing_text = str(client.calls[0])
        self.assertIn("Reliance Industries Ltd", outgoing_text)


# ===========================================================================
# E. masking.py — MaskedPayloadDebugLog (admin debug view's data source)
# ===========================================================================
class TestAProductNameIsNeverRenamedIntoACustomer(unittest.TestCase):
    """Found live, 2026-12-15, running the MD's own questions against the
    real pipeline.

    There is a real customer named "ALLIED SPARES". The word "spares" was
    carried by exactly that one customer, so it cleared the
    distinctiveness bar and matched SOLO - inside a PRODUCT name. The
    stock item "VALVE SPARES - SEAL BODY" left as "VALVE <token> - SEAL
    BODY" and came back as "VALVE ALLIED SPARES - SEAL BODY": a product
    that does not exist, printed to the owner in a contribution ranking
    with a correct figure beside it.

    Worse than a missed mask, and unfixable in the prompt, because the
    model never saw the real name.
    """

    def _allied_spares_store(self):
        return _store_with(CanonicalCustomerRecord(
            canonical_customer_id="cust_allied_spares_test",
            display_name="ALLIED SPARES",
            normalized_customer_name="allied spares",
        ))

    def test_the_real_product_name_survives_a_round_trip_unchanged(self):
        store = self._allied_spares_store()
        text = "VALVE SPARES - SEAL BODY sold 3 units this quarter."
        masked = masking.mask_text(text, store=store)
        restored = masking.unmask_text(masked.masked_text, masked.token_map)
        self.assertIn("VALVE SPARES - SEAL BODY", masked.masked_text)
        self.assertIn("VALVE SPARES - SEAL BODY", restored)
        self.assertNotIn("ALLIED SPARES", restored.replace("VALVE SPARES", ""))

    def test_the_bare_product_word_is_not_a_customer_match(self):
        spans = masking.find_customer_name_spans(
            "VALVE SPARES - SEAL BODY", self._allied_spares_store()
        )
        self.assertEqual(spans, [])

    def test_the_customer_itself_still_masks_through_its_full_name(self):
        """Blocking the solo word must not stop the real customer being
        masked - that is what the bigram/full-name path is for."""
        spans = masking.find_customer_name_spans(
            "What is outstanding for ALLIED SPARES?", self._allied_spares_store()
        )
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0][3], "ALLIED SPARES")

    def test_the_catalogue_vocabulary_is_blocked_from_solo_matching(self):
        """Every word here really appears in the Tally stock item master,
        so any of them could have produced the same corruption."""
        for word in ("spares", "valve", "trap", "steam", "packing", "seal", "body", "gasket"):
            self.assertIn(word, masking._SOLO_BLOCKED_BUSINESS_WORDS, word)

    def test_the_whole_collision_set_is_closed_not_just_the_word_that_was_caught(self):
        """The 19 words of 5+ letters that appear in BOTH a real stock
        item name and a real customer name were enumerated against the
        real store on 2026-12-15. These are the generic ones; each could
        have produced the same corruption as "spares" did."""
        for word in ("hydrocarbon", "audit", "condition", "control", "glass",
                     "inspection", "spring", "thermal", "ultrasound",
                     "monitoring", "maintenance"):
            self.assertTrue(masking._solo_blocked(word), word)

    def test_a_real_company_identity_in_that_set_is_still_solo_eligible(self):
        """The two identity words from the same collision list stay
        maskable on their own - blocking them would weaken masking of the
        very thing it protects."""
        for word in ("reliance", "digboi"):
            self.assertFalse(masking._solo_blocked(word), word)

    def test_the_second_live_corruption_cannot_recur(self):
        """Real item name vs real customer name, both from 2026-12-15."""
        store = _store_with(CanonicalCustomerRecord(
            canonical_customer_id="cust_lt_hydrocarbon_test",
            display_name="Larsen & Toubro Limited-Hydrocarbon",
            normalized_customer_name="larsen and toubro limited-hydrocarbon",
        ))
        item = "Carrying Out Inert Gases N2 & Hydrocarbon Leak Survey"
        self.assertEqual(masking.find_customer_name_spans(item, store), [])

    def test_that_customer_still_masks_by_its_own_name(self):
        store = _store_with(CanonicalCustomerRecord(
            canonical_customer_id="cust_lt_hydrocarbon_test",
            display_name="Larsen & Toubro Limited-Hydrocarbon",
            normalized_customer_name="larsen and toubro limited-hydrocarbon",
        ))
        spans = masking.find_customer_name_spans(
            "What is outstanding for Larsen & Toubro Limited-Hydrocarbon?", store
        )
        self.assertTrue(spans)


# ===========================================================================
class TestMaskedPayloadDebugLog(unittest.TestCase):
    def test_records_and_lists_most_recent_first_bounded_to_twenty(self):
        log = masking.MaskedPayloadDebugLog()
        for i in range(25):
            log.record(f"system {i}", [{"role": "user", "content": f"msg {i}"}], "text")
        entries = log.list_recent()
        self.assertEqual(len(entries), masking.MAX_STORED_DEBUG_PAYLOADS)
        self.assertEqual(entries[0]["system_prompt"], "system 24")


# ===========================================================================
# F. Token-security fix (2026-11-25) — HMAC-keyed tokens, masked
#    canonical_customer_id, fail-closed on a missing secret
# ===========================================================================
class TestTokenSecurityFix(unittest.TestCase):
    def test_canonical_customer_id_and_its_plain_hash_never_reach_the_outgoing_payload(self):
        """Item 1 — the real canonical_customer_id (itself derived from
        the customer's name — see masking.py's _require_token_secret()
        docstring) must never appear in what is sent to Claude, and the
        token that replaces it must NOT be a plain, unkeyed sha256 of
        that id (proving HMAC, not a guessable plain hash, is what is
        actually in use)."""
        import hashlib

        import agent_core.llm.conversation_context as cc

        store = _store_with(_reliance_record())
        canonical_id = "cust_reliance_test"
        client = ScriptedFakeClient([_text_response("Noted.")])

        original_store = cc._store
        cc._store = cc.ConversationContextStore()
        try:
            cc.get_conversation_context_store().apply_update(
                "priya", "conv_token_sec",
                {"active_customer": {"customer_name": "Reliance Industries Ltd", "canonical_customer_id": canonical_id}},
            )
            with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
                 patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
                 patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
                 patch("agent_core.llm.service.load_known_person_names", return_value=set()):
                result = ask_business_question("Show its sales history.", "md", "priya", conversation_id="conv_token_sec")
        finally:
            cc._store = original_store

        self.assertEqual(result["status"], "ok")
        outgoing_text = str(client.calls[0])
        self.assertNotIn(canonical_id, outgoing_text)
        plain_digest = hashlib.sha256(canonical_id.encode("utf-8")).hexdigest()[:6].upper()
        self.assertNotIn(f"CUST_{plain_digest}", outgoing_text)
        self.assertIn(masking._customer_token(canonical_id), outgoing_text)

    def test_missing_masking_token_secret_blocks_the_call_with_a_clear_error(self):
        """Fail-closed — with MASKING_ENABLED on (the default) and
        MASKING_TOKEN_SECRET unset, the whole turn is blocked rather
        than silently sending an insecurely-tokenized (or raw) payload."""
        store = _store_with(_reliance_record())
        client = ScriptedFakeClient([])

        with patch("agent_core.llm.service.get_llm_config", return_value=_config()), \
             patch("agent_core.llm.client._get_anthropic_client", return_value=client), \
             patch("agent_core.customer_identity.store.get_customer_identity_store", return_value=store), \
             patch("agent_core.llm.service.load_known_person_names", return_value=set()), \
             patch.dict("os.environ", {}, clear=False):
            del_secret = __import__("os").environ.pop("MASKING_TOKEN_SECRET", None)
            try:
                result = ask_business_question("quote for Reliance Industries Ltd", "md", "priya")
            finally:
                if del_secret is not None:
                    __import__("os").environ["MASKING_TOKEN_SECRET"] = del_secret

        self.assertEqual(result["status"], "unavailable")
        self.assertIn("MaskingSecretNotConfiguredError", result["reason"])
        self.assertEqual(client.calls, [])

    def test_full_customer_name_masks_as_one_token_no_duplicated_tail_on_unmask(self):
        """Finding 1 fix — a customer's own FULL name (generic trailing
        words like "Industries Ltd" included) masks as ONE complete
        token, so unmasking restores it exactly rather than duplicating
        the trailing words (the old bug: "Reliance Industries Ltd"
        masked only "Reliance", leaving "Industries Ltd" literal next to
        the token, which then unmasked to "Reliance Industries Ltd
        Industries Ltd")."""
        store = _store_with(_reliance_record())
        session = masking.MaskingSession()
        text = "Reliance Industries Ltd"

        masked_text = session.mask_text(text, store=store, known_person_names=set())
        self.assertNotIn("Industries", masked_text)
        self.assertNotIn("Ltd", masked_text)

        unmasked = session.unmask_text(masked_text)
        self.assertEqual(unmasked, text)


if __name__ == "__main__":
    unittest.main()
