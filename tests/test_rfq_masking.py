"""PII masking applied to agent_core/quotation/rfq_agent.py::
extract_rfq_text() — owner request, 2026-11-25 (Phase 3, Path B).

Two layers of tests:
  - TestMaskingModule: pure unit tests of agent_core/llm/masking.py
    itself (no Anthropic call at all).
  - TestExtractRfqTextMasking: the real integration — mocks ONLY the
    Anthropic client (never masking.py) and inspects the EXACT text
    handed to client.messages.create(), proving no real customer name,
    email, phone, or GSTIN from the fixture ever reaches that call.

Every test uses an isolated, temporary customer identity store — never
the real data/customer_identity/customer_identity_store.json.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Token-security fix, 2026-11-25 — see test_chat_masking.py's own comment
# at this same spot for why this is needed and why setdefault() is safe.
os.environ.setdefault("MASKING_TOKEN_SECRET", "test-only-secret-never-use-in-production")

from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.llm import masking
from agent_core.quotation import rfq_agent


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


def _fake_anthropic_response(json_text: str):
    return SimpleNamespace(content=[SimpleNamespace(text=json_text)])


_EMPTY_KNOWN_PERSON_NAMES: set[str] = set()
"""Isolation convention, same reason as _store_with() above — person-
name masking (2026-11-25) defaults to the REAL users.json when this
isn't passed. Every test in this file that doesn't specifically mean
to exercise that default passes this instead."""


class TestMaskingModule(unittest.TestCase):
    def test_email_phone_gstin_pan_ifsc_are_each_masked_and_round_trip(self):
        text = (
            "Contact us at sales@acmecorp.in or 9876543210. "
            "GSTIN: 27AAAPL1234C1Z5. PAN: AAAPL1234C. IFSC: HDFC0001234."
        )
        result = masking.mask_text(text, store=_store_with(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertNotIn("sales@acmecorp.in", result.masked_text)
        self.assertNotIn("9876543210", result.masked_text)
        self.assertNotIn("27AAAPL1234C1Z5", result.masked_text)
        self.assertNotIn("HDFC0001234", result.masked_text)
        restored = masking.unmask_text(result.masked_text, result.token_map)
        self.assertEqual(restored, text)

    def test_gstin_is_masked_whole_not_left_with_a_residual_pan_shaped_fragment(self):
        """GSTIN embeds a PAN-shaped substring — must be masked as ONE
        GSTIN token, never partially masked leaving a PAN pattern behind
        for assert_fully_masked to (correctly) still catch."""
        text = "Our GSTIN is 27AAAPL1234C1Z5 for this order."
        result = masking.mask_text(text, store=_store_with(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        masking.assert_fully_masked(result.masked_text, result.token_map)  # must not raise
        self.assertNotIn("AAAPL1234C", result.masked_text)

    def test_customer_name_masked_via_fuzzy_significant_word_match(self):
        """'reliance wala' — a casual partial reference — must still be
        caught via the significant-word heuristic (never requires an
        exact full-name match)."""
        store = _store_with(_reliance_record())
        result = masking.mask_text("quote for reliance wala, usual terms", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertNotIn("reliance", result.masked_text.lower())
        self.assertEqual(len(result.token_map), 1)
        real_value = next(iter(result.token_map.values()))
        self.assertEqual(real_value, "Reliance Industries Ltd")

    def test_customer_token_is_stable_across_separate_calls(self):
        store = _store_with(_reliance_record())
        first = masking.mask_text("order for Reliance Industries Ltd", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        second = masking.mask_text("another order for reliance please", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        token1 = next(t for t, v in first.token_map.items() if v == "Reliance Industries Ltd")
        token2 = next(t for t, v in second.token_map.items() if v == "Reliance Industries Ltd")
        self.assertEqual(token1, token2)

    def test_generic_corporate_words_alone_never_trigger_a_false_match(self):
        """'limited'/'industries' alone are far too generic to safely
        mask against — only a customer's OWN distinctive word should."""
        store = _store_with(_reliance_record())
        result = masking.mask_text("Please deliver to the limited company industries area", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertEqual(result.token_map, {})

    def test_bank_account_number_masked_only_near_an_account_keyword(self):
        store = _store_with()
        near = masking.mask_text("Please pay to a/c 123456789012", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertNotIn("123456789012", near.masked_text)
        far = masking.mask_text("PO quantity 123456789012 units total", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertIn("123456789012", far.masked_text)  # not near any account keyword — left alone

    def test_assert_fully_masked_raises_on_a_real_leak(self):
        with self.assertRaises(masking.MaskingGuardError):
            masking.assert_fully_masked("contact sales@acmecorp.in please", {})

    def test_assert_fully_masked_passes_on_properly_masked_text(self):
        store = _store_with()
        result = masking.mask_text("contact sales@acmecorp.in please", store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        masking.assert_fully_masked(result.masked_text, result.token_map)  # must not raise

    def test_unmask_passes_through_none_unchanged(self):
        self.assertIsNone(masking.unmask_text(None, {"X": "y"}))

    def test_masking_enabled_defaults_to_true_with_no_env_var_set(self):
        with patch.dict("os.environ", {}, clear=False):
            import os

            os.environ.pop("MASKING_ENABLED", None)
            self.assertTrue(masking.is_masking_enabled())

    def test_masking_enabled_false_only_on_explicit_opt_out(self):
        with patch.dict("os.environ", {"MASKING_ENABLED": "false"}):
            self.assertFalse(masking.is_masking_enabled())
        with patch.dict("os.environ", {"MASKING_ENABLED": "true"}):
            self.assertTrue(masking.is_masking_enabled())

    def test_customer_token_is_hmac_keyed_not_a_plain_hash(self):
        """Token-security fix, 2026-11-25 — _customer_token() must use
        HMAC-SHA256 keyed by MASKING_TOKEN_SECRET, never a plain
        unsalted hash (which anyone could recompute offline for a
        guessed canonical_customer_id — itself a plain sha256(name))."""
        import hashlib

        canonical_id = "cust_reliance_test"
        real_token = masking._customer_token(canonical_id)
        plain_digest = hashlib.sha256(canonical_id.encode("utf-8")).hexdigest()[:6].upper()
        self.assertNotEqual(real_token, f"CUST_{plain_digest}")

    def test_customer_token_computation_fails_closed_without_the_secret(self):
        with patch.dict("os.environ", {}, clear=False):
            import os

            saved = os.environ.pop("MASKING_TOKEN_SECRET", None)
            try:
                with self.assertRaises(masking.MaskingSecretNotConfiguredError):
                    masking._customer_token("cust_reliance_test")
            finally:
                if saved is not None:
                    os.environ["MASKING_TOKEN_SECRET"] = saved

    def test_full_customer_name_masks_as_one_token_no_duplicated_tail_on_unmask(self):
        """Finding 1 fix — a customer's own FULL name (generic trailing
        words like "Industries Ltd" included) masks as ONE complete
        token, so unmasking restores it exactly rather than duplicating
        the trailing words."""
        store = _store_with(_reliance_record())
        session = masking.MaskingSession()
        text = "Reliance Industries Ltd"

        masked_text = session.mask_text(text, store=store, known_person_names=set())
        self.assertNotIn("Industries", masked_text)
        self.assertNotIn("Ltd", masked_text)
        self.assertEqual(session.unmask_text(masked_text), text)

    def test_known_person_name_is_masked_and_round_trips(self):
        """Item 3 — person-name masking must work on Path B (RFQ text)
        too, not just Path A (chat), using the SAME MaskingSession
        pipeline — a known name (e.g. from users.json) gets a PERSON_xxx
        token."""
        store = _store_with()
        text = "Please hand this RFQ to Rajesh Kumar for approval."
        result = masking.mask_text(text, store=store, known_person_names={"Rajesh Kumar"})
        self.assertNotIn("Rajesh Kumar", result.masked_text)
        token = next(t for t in result.token_map if t.startswith("PERSON_"))
        self.assertEqual(result.token_map[token], "Rajesh Kumar")
        restored = masking.unmask_text(result.masked_text, result.token_map)
        self.assertEqual(restored, text)

    def test_title_heuristic_masks_a_name_not_in_the_known_set(self):
        """A name the DB has never seen must still be masked when it
        follows a title/salutation like Attn: — no NER, just the
        heuristic."""
        text = "Attn: Suresh Patel — please expedite this quote."
        result = masking.mask_text(text, store=_store_with(), known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        self.assertNotIn("Suresh Patel", result.masked_text)
        token = next(t for t in result.token_map if t.startswith("PERSON_"))
        self.assertEqual(result.token_map[token], "Suresh Patel")

    def test_generic_single_word_after_title_is_not_over_masked_into_a_sentence(self):
        """Sanity check — the title heuristic only consumes the 1-3
        capitalized words right after the salutation, never the rest of
        the sentence."""
        result = masking.mask_text(
            "Contact: Meena Rao will call back tomorrow about the order.",
            store=_store_with(),
            known_person_names=_EMPTY_KNOWN_PERSON_NAMES,
        )
        self.assertIn("will call back tomorrow about the order", result.masked_text)


class TestExtractRfqTextMasking(unittest.TestCase):
    """The real guarantee the owner asked for: no real customer name,
    email, phone, or GSTIN from the DB/RFQ text ever reaches the actual
    outgoing Claude payload."""

    def _run_with_captured_call(self, rfq_text: str, claude_json: str, store: CustomerIdentityStore):
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response(claude_json)
        with patch("anthropic.Anthropic", return_value=mock_client):
            result = rfq_agent.extract_rfq_text(rfq_text, identity_store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        call_kwargs = mock_client.messages.create.call_args.kwargs
        outgoing_messages_text = str(call_kwargs.get("messages"))
        return result, outgoing_messages_text

    def test_no_real_customer_name_email_phone_or_gstin_reaches_the_outgoing_payload(self):
        store = _store_with(_reliance_record())
        rfq_text = (
            "Please quote 10 KG of OMEGA 77 grease, deliver to Mumbai. "
            "- Reliance Industries Ltd, contact sales@acmecorp.in, call 9876543210, "
            "GSTIN 27AAAPL1234C1Z5"
        )
        # Claude's real response would echo the tokens back verbatim (the
        # prompt explicitly instructs it to) — this fixture simulates
        # exactly that, proving unmasking on the way back works too.
        claude_json = (
            '{"customer_name": "CUST_TOKEN", "delivery_place": "Mumbai", '
            '"items": [{"description": "OMEGA 77 grease", "qty": 10, "unit": "KG"}]}'
        )

        # First call to discover the real token this fixture produces,
        # so the mocked Claude response can echo the real token shape.
        premask = masking.mask_text(rfq_text, store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        customer_token = next(t for t, v in premask.token_map.items() if v == "Reliance Industries Ltd")
        claude_json = claude_json.replace("CUST_TOKEN", customer_token)

        result, outgoing_text = self._run_with_captured_call(rfq_text, claude_json, store)

        # The real guarantee — none of these ever appear in what was
        # actually handed to the Anthropic client.
        self.assertNotIn("Reliance Industries Ltd", outgoing_text)
        self.assertNotIn("reliance", outgoing_text.lower())
        self.assertNotIn("sales@acmecorp.in", outgoing_text)
        self.assertNotIn("9876543210", outgoing_text)
        self.assertNotIn("27AAAPL1234C1Z5", outgoing_text)

        # And the final answer shown to the user is correctly unmasked.
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["customer_name"], "Reliance Industries Ltd")

    def test_item_description_tokens_are_also_unmasked(self):
        """A less common but real shape: a contact's name embedded
        inside the free-text item description itself, echoed back by
        Claude inside that same field."""
        store = _store_with(_reliance_record())
        rfq_text = "10 drums for reliance wala, attention contact at sales@acmecorp.in"
        premask = masking.mask_text(rfq_text, store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)
        email_token = next(t for t in premask.token_map if t.startswith("EMAIL_"))
        customer_token = next(t for t, v in premask.token_map.items() if v == "Reliance Industries Ltd")

        claude_json = (
            '{"customer_name": "%s", "delivery_place": null, '
            '"items": [{"description": "10 drums, attention %s", "qty": 10, "unit": null}]}'
        ) % (customer_token, email_token)

        result, outgoing_text = self._run_with_captured_call(rfq_text, claude_json, store)

        self.assertNotIn("sales@acmecorp.in", outgoing_text)
        self.assertEqual(result["items"][0]["description"], "10 drums, attention sales@acmecorp.in")

    def test_masking_failure_blocks_the_call_never_sends_raw_text(self):
        """If mask_text() itself raises, extract_rfq_text() must return
        an error WITHOUT ever calling the Anthropic client."""
        store = _store_with()
        mock_client = MagicMock()
        with patch("anthropic.Anthropic", return_value=mock_client), \
             patch("agent_core.llm.masking.mask_text", side_effect=RuntimeError("boom")):
            result = rfq_agent.extract_rfq_text("some real RFQ text", identity_store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)

        self.assertEqual(result["status"], "ERROR")
        self.assertIn("masking failed", result["reason"])
        mock_client.messages.create.assert_not_called()

    def test_guard_detecting_a_leak_blocks_the_call_never_sends_raw_text(self):
        """If assert_fully_masked() finds a residual leak, the call must
        be blocked too — not just a masking EXCEPTION, the explicit
        detection path."""
        store = _store_with()
        mock_client = MagicMock()
        with patch("anthropic.Anthropic", return_value=mock_client), \
             patch("agent_core.llm.masking.assert_fully_masked", side_effect=masking.MaskingGuardError("leak")):
            result = rfq_agent.extract_rfq_text("some real RFQ text", identity_store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)

        self.assertEqual(result["status"], "ERROR")
        self.assertIn("blocked before sending", result["reason"])
        mock_client.messages.create.assert_not_called()

    def test_masking_disabled_via_env_var_sends_raw_text_unchanged(self):
        """Documents the opt-out path exists and behaves as the pre-
        masking code did — never silently half-masks."""
        store = _store_with(_reliance_record())
        rfq_text = "quote for Reliance Industries Ltd, 10 KG grease"
        claude_json = '{"customer_name": "Reliance Industries Ltd", "delivery_place": null, "items": [{"description": "10 KG grease", "qty": 10, "unit": null}]}'
        mock_client = MagicMock()
        mock_client.messages.create.return_value = _fake_anthropic_response(claude_json)
        with patch("anthropic.Anthropic", return_value=mock_client), \
             patch.dict("os.environ", {"MASKING_ENABLED": "false"}):
            rfq_agent.extract_rfq_text(rfq_text, identity_store=store, known_person_names=_EMPTY_KNOWN_PERSON_NAMES)

        outgoing_text = str(mock_client.messages.create.call_args.kwargs.get("messages"))
        self.assertIn("Reliance Industries Ltd", outgoing_text)  # raw, by explicit opt-out


if __name__ == "__main__":
    unittest.main()
