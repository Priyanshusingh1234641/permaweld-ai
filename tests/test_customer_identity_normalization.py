"""Customer-identity mapping fix — the orthographic normalizer, the
pending-review identity, and the duplicate merge. 2026-12-13.

HERMETIC: no network, no Claude call, no live service, no Tally
connection. The store-level tests build their own CustomerIdentityStore
in a temp directory and never touch data/customer_identity/.

Background. normalize_customer_name() was strip+casefold only, so
"BHARAT PETROLEUM CORPORATION LTD." and "Bharat Petroleum Corporation
Ltd.," were different customers; the matcher scored them 0.985, parked
them in the review queue, and the ingestion caller wrote
canonical_customer_id=None onto the voucher. Measured before the fix:
89 of 372 party names, 557 of 1,678 sales vouchers (33.2%), Rs 9.5 crore
of sales — all with no customer identity at all.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent_core.customer_history.keys import compute_customer_key, normalize_customer_name, same_customer
from agent_core.customer_identity.matcher import EXACT, match_customer
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore


class TestOrthographicVariantsNowAgree(unittest.TestCase):
    """Every pair here is a REAL pair taken from this business's own
    Tally party names, and every one of them was a separate customer
    before the fix."""

    REAL_VARIANT_PAIRS = [
        # trailing punctuation — the single commonest cause
        ("BHARAT PETROLEUM CORPORATION LTD.", "Bharat Petroleum Corporation Ltd.,"),
        ("SENAPATHY WHITELEY PVT LTD", "SENAPATHY WHITELEY PVT LTD.,"),
        ("VALSPAR (INDIA) COATINGS CORP PVT LTD.", "VALSPAR (INDIA) COATINGS CORP PVT LTD"),
        ("Piramal Pharma Ltd.,", "Piramal Pharma Limited."),
        # LTD vs LIMITED
        ("APOLLO TYRES LIMITED", "APOLLO TYRES LTD."),
        ("NTPC LIMITED", "NTPC LTD"),
        ("GOA CARBON LIMITED", "GOA CARBON LTD."),
        # PVT vs PRIVATE vs (P)
        ("MAGTORQ PRIVATE LIMITED", "MAGTORQ PVT LTD"),
        ("SS COLOUR IMPRESSION P LTD", "SS COLOUR IMPRESSION PRIVATE LTD.,"),
        ("TOYOTA KIRLOSKAR AUTO PARTS P LTD", "TOYOTA KIRLOSKAR AUTO PARTS PRIVATE LIMITED"),
        ("INDIA GATEWAY TERMINAL (P) LTD", "INDIA GATEWAY TERMINAL PVT LTD.,"),
        # CO vs COMPANY, and a leading "The"
        ("THE METAL POWDER COMPANY LIMITED", "THE METAL POWDER CO. LTD."),
        ("THE HUTTI GOLD MINES CO  LTD", "THE HUTTI GOLD MINES COMPANY LTD"),
        # "&" is a spelling of "and", not punctuation to drop
        ("L & T", "L&T"),
        # initials, spaced or dotted or run together
        ("S R ENTERPRISES", "S.R. ENTERPRISES"),
        ("I O C L- GUJARAT", "IOCL Gujarat"),
        ("I O C L - MATHURA", "IOCL Mathura"),
        # brackets and double spaces
        ("RAIN CII CARBON (INDIA) LIMITED", "RAIN CII CARBON (INDIA)LTD."),
        ("AKZO NOBEL INDIA  LIMITED", "AKZO NOBEL INDIA LTD"),
        ("Bilagi Sugar  Mill Ltd", "BILAGI SUGAR MILL LIMITED."),
    ]

    def test_each_real_variant_pair_normalizes_to_one_key(self):
        for left, right in self.REAL_VARIANT_PAIRS:
            with self.subTest(pair=(left, right)):
                self.assertEqual(normalize_customer_name(left), normalize_customer_name(right))
                self.assertTrue(same_customer(left, right))


class TestGenuinelyDifferentCustomersStayDifferent(unittest.TestCase):
    """The other half, and the one that matters more: this must not
    become a merge engine. A location or branch suffix is a different
    ship-to entity and merging two of them would change who the biggest
    customer is."""

    MUST_STAY_DISTINCT = [
        # the exact case that triggered this work
        ("HINDALCO INDUSTRIES LTD.", "HINDALCO INDUSTRIES LIMITED-Kerala"),
        # four real Bharat Petroleum sites
        ("BHARAT PETROLEUM CORPORATION LTD.", "BHARAT PETROLEUM CORPORATION LTD.- Mumbai"),
        ("BHARAT PETROLEUM CORPORATION LTD.- Mumbai", "BHARAT PETROLEUM CORPORATION LIMITED - KERALA"),
        ("BHARAT PETROLEUM CORPORATION LIMITED - KERALA", "Bharat Petroleum Corp. Ltd- Uran LPG Plant"),
        # nine real Reliance plants
        ("RELIANCE INDUSTRIES LIMITED - VADODARA", "RELIANCE INDUSTRIES LIMITED - HAZIRA"),
        ("RELIANCE INDUSTRIES LTD", "RELIANCE INDUSTRIES LIMITED-C2"),
        ("Reliance Industries Limited - Patalaganga", "Reliance Industries Limited-Silvassa"),
        ("RELIANCE INDUSTRIES LTD", "Reliance Sibur Elastomers Pvt. Ltd"),
        # an abbreviation is NOT expanded into a guess
        ("CARBORUNDUM UNIVERSAL LTD-CHN", "Carborundum Universal Ltd- Chennai"),
        ("JOHN CRANE SEALING SYSTEMS I PVT LTD", "John Crane Sealing Systems India Pvt Ltd"),
        # a real typo difference is a real question, not a spelling rule
        ("PRAGATHI PACK INDIA PVT LTD", "PRAGATI PACK (INDIA) PVT LTD.,"),
        # plainly unrelated
        ("APOLLO TYRES LTD", "APOLLO HOSPITALS LTD"),
    ]

    def test_each_pair_keeps_its_own_identity(self):
        for left, right in self.MUST_STAY_DISTINCT:
            with self.subTest(pair=(left, right)):
                self.assertNotEqual(normalize_customer_name(left), normalize_customer_name(right))
                self.assertFalse(same_customer(left, right))


class TestNormalizerProperties(unittest.TestCase):
    def test_idempotent(self):
        """The migration re-normalizes stored keys, so normalizing an
        already-normalized name must be a no-op or the store would drift
        on every run."""
        for name in ["BHARAT PETROLEUM CORPORATION LTD.,", "L & T", "M/s Acme Pvt. Ltd.", "I O C L- GUJARAT"]:
            once = normalize_customer_name(name)
            self.assertEqual(normalize_customer_name(once), once, name)

    def test_blank_and_garbage_never_get_an_identity(self):
        for value in [None, "", "   ", "\t\n", "...", "---", "()", "$$$"]:
            self.assertIsNone(normalize_customer_name(value), repr(value))
            self.assertIsNone(compute_customer_key(value), repr(value))

    def test_a_name_that_is_only_a_noise_word_keeps_it(self):
        """Dropping the leading noise word must never empty a name out —
        a customer literally called "The" would otherwise lose its
        identity entirely."""
        self.assertEqual(normalize_customer_name("The"), "the")
        self.assertEqual(normalize_customer_name("MS"), "ms")

    def test_noise_words_only_dropped_in_leading_position(self):
        # "The" leading is an address formality; mid-name it is content.
        self.assertEqual(normalize_customer_name("The Metal Powder Co"), "metal powder co")
        self.assertNotEqual(
            normalize_customer_name("Bank of The West"),
            normalize_customer_name("Bank of West"),
        )

    def test_legal_form_is_canonicalised_not_deleted(self):
        """"Acme Ltd" and "Acme" are NOT the same customer — only the
        SPELLING of the legal form is normalized, never its presence."""
        self.assertNotEqual(normalize_customer_name("Acme Ltd"), normalize_customer_name("Acme"))
        self.assertNotEqual(normalize_customer_name("Acme Pvt Ltd"), normalize_customer_name("Acme Ltd"))


class _StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = CustomerIdentityStore(store_dir=Path(self._tmp.name))


class TestEveryPartyGetsAnIdentity(_StoreTest):
    """The second half of the fix. A party awaiting human review used to
    get canonical_customer_id=None, which is why the vouchers lost their
    customer. It must now get its OWN identity — never the candidate's."""

    def test_a_review_required_party_still_gets_its_own_id(self):
        first = resolve_or_create_canonical_customer("PRAGATI PACK (INDIA) PVT LTD.,", "tally_history", self.store)
        self.assertEqual(first["status"], "VERIFIED")

        # Close enough to raise a review, far enough not to normalize equal.
        second = resolve_or_create_canonical_customer("PRAGATHI PACK INDIA PVT LTD", "tally_history", self.store)
        self.assertIn(second["status"], ("MATCH_REVIEW_REQUIRED", "CONFLICT"))
        self.assertIsNotNone(second["canonical_customer_id"], "a real party must never be left without an identity")
        self.assertTrue(second["identity_pending_review"])
        # Its OWN id, never the candidate's — nothing is auto-merged.
        self.assertNotEqual(second["canonical_customer_id"], first["canonical_customer_id"])
        self.assertNotEqual(second["canonical_customer_id"], second["candidate_canonical_id"])

    def test_the_review_candidate_is_still_raised(self):
        resolve_or_create_canonical_customer("PRAGATI PACK (INDIA) PVT LTD.,", "tally_history", self.store)
        result = resolve_or_create_canonical_customer("PRAGATHI PACK INDIA PVT LTD", "tally_history", self.store)
        pending = self.store.list_pending_reviews()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].review_id, result["review_id"])

    def test_resolution_is_deterministic_and_idempotent(self):
        """Ingestion re-runs constantly. The same party must always land
        on the same id, and must not create a second record."""
        a = resolve_or_create_canonical_customer("Some New Customer Pvt Ltd", "tally_history", self.store)
        b = resolve_or_create_canonical_customer("Some New Customer Pvt Ltd", "tally_history", self.store)
        c = resolve_or_create_canonical_customer("SOME NEW CUSTOMER PVT. LTD.,", "tally_history", self.store)
        self.assertEqual(a["canonical_customer_id"], b["canonical_customer_id"])
        self.assertEqual(a["canonical_customer_id"], c["canonical_customer_id"],
                         "an orthographic variant must resolve to the SAME customer")
        self.assertEqual(len(self.store.list_all_canonical()), 1)

    def test_a_blank_party_still_gets_no_identity(self):
        """The one case where None is correct, and must stay correct."""
        for blank in ["", "   ", "..."]:
            result = resolve_or_create_canonical_customer(blank, "tally_history", self.store)
            self.assertEqual(result["status"], "UNMATCHED")
            self.assertIsNone(result.get("canonical_customer_id"))

    def test_variants_resolve_to_one_customer_not_three(self):
        """The acceptance criterion: the same customer spelled three ways
        is one customer, so a lost/gained-customer answer cannot depend
        on which spelling a voucher happened to use."""
        ids = {
            resolve_or_create_canonical_customer(name, "tally_history", self.store)["canonical_customer_id"]
            for name in ("APOLLO TYRES LTD.", "APOLLO TYRES LIMITED", "Apollo Tyres Ltd")
        }
        self.assertEqual(len(ids), 1, f"expected one identity, got {ids}")


class TestMergedRecordsLeaveTheLivePopulation(_StoreTest):
    """A record absorbed as an orthographic duplicate is kept for
    reference resolution but must stop behaving like a live customer."""

    def _record(self, cid, display, normalized, **kw):
        return CanonicalCustomerRecord(
            canonical_customer_id=cid, display_name=display,
            normalized_customer_name=normalized, first_seen="2026-01-01T00:00:00Z", **kw,
        )

    def test_a_merged_record_is_never_matched_again(self):
        survivor = self._record("cust_survivor", "APOLLO TYRES LTD.", "apollo tyres ltd",
                                aliases=["apollo tyres ltd old"])
        absorbed = self._record("cust_absorbed", "APOLLO TYRES LIMITED", "apollo tyres ltd old",
                                merged_into="cust_survivor")
        self.store.save_canonical(survivor)
        self.store.save_canonical(absorbed)

        # Looking up the absorbed name finds the SURVIVOR, via the alias.
        found = self.store.find_by_normalized_name_or_alias("apollo tyres ltd old")
        self.assertIsNotNone(found)
        self.assertEqual(found.canonical_customer_id, "cust_survivor")

        result = match_customer("APOLLO TYRES LIMITED!!", self.store)
        self.assertEqual(result.status, EXACT)
        self.assertEqual(result.canonical_customer_id, "cust_survivor")

    def test_a_merged_record_is_not_a_customer_in_listings(self):
        self.store.save_canonical(self._record("cust_survivor", "A Ltd", "a ltd"))
        self.store.save_canonical(self._record("cust_absorbed", "A Limited", "a limited", merged_into="cust_survivor"))
        listed = {r.canonical_customer_id for r in self.store.list_customers()}
        self.assertEqual(listed, {"cust_survivor"})
        # ...but it is still resolvable by id, so a stored voucher
        # reference to it never dangles.
        self.assertIsNotNone(self.store.get_canonical("cust_absorbed"))

    def test_merged_into_round_trips_and_defaults_to_none(self):
        plain = CanonicalCustomerRecord.from_dict({"canonical_customer_id": "x", "display_name": "X"})
        self.assertIsNone(plain.merged_into)
        merged = CanonicalCustomerRecord.from_dict(
            self._record("y", "Y", "y", merged_into="x").to_dict()
        )
        self.assertEqual(merged.merged_into, "x")


class TestReviewResolutionAfterTheFix(_StoreTest):
    """Giving a pending-review party its own provisional identity has
    consequences for what happens when a human finally resolves that
    review. Both are covered here because both would otherwise leave the
    store in exactly the inconsistent state this whole fix is about."""

    def _two_similar_parties(self):
        first = resolve_or_create_canonical_customer("PRAGATI PACK (INDIA) PVT LTD.,", "tally_history", self.store)
        second = resolve_or_create_canonical_customer("PRAGATHI PACK INDIA PVT LTD", "tally_history", self.store)
        review = self.store.list_pending_reviews()[0]
        return first, second, review

    def test_verifying_a_review_retires_the_provisional_identity(self):
        """Otherwise two live records would claim the same normalized
        name — the survivor via the newly-added alias, and the
        provisional via its own name — and lookups would be
        nondeterministic."""
        from agent_core.customer_identity.review import resolve_review

        first, second, review = self._two_similar_parties()
        self.assertEqual(len(self.store.list_customers()), 2)

        resolve_review(review.review_id, "VERIFIED", "priyanshu", "md", store=self.store)

        live = {r.canonical_customer_id for r in self.store.list_customers()}
        self.assertEqual(live, {first["canonical_customer_id"]},
                         "after a verified merge exactly one live customer must remain")
        retired = self.store.get_canonical(second["canonical_customer_id"])
        self.assertEqual(retired.merged_into, first["canonical_customer_id"])
        # The retired id still resolves, so a voucher filed under it
        # while the review was pending does not dangle.
        self.assertIsNotNone(retired)

        # And the merged-away spelling now finds the survivor.
        result = match_customer("PRAGATHI PACK INDIA PVT LTD", self.store)
        self.assertEqual(result.status, EXACT)
        self.assertEqual(result.canonical_customer_id, first["canonical_customer_id"])

    def test_rejecting_a_review_keeps_the_existing_record_and_its_history(self):
        """resolve_review's REJECTED branch used to build a brand-new
        record and save it over whatever was there. Since the party now
        already holds that exact id, an unconditional overwrite would
        discard its real accumulated source_records and history."""
        from agent_core.customer_identity.review import resolve_review

        _first, second, review = self._two_similar_parties()
        before = self.store.get_canonical(second["canonical_customer_id"])
        history_before = len(before.history)
        self.assertGreater(len(before.source_records), 0)

        resolve_review(review.review_id, "REJECTED", "priyanshu", "md", store=self.store)

        after = self.store.get_canonical(second["canonical_customer_id"])
        self.assertIsNone(after.merged_into, "a rejected review means it stays its own customer")
        self.assertGreater(len(after.history), history_before, "history is append-only, never replaced")
        self.assertGreater(len(after.source_records), 0, "source records must survive the rejection")
        self.assertEqual(len(self.store.list_customers()), 2, "both remain live customers")


class TestBackfillCoversEveryTaggedEntityType(unittest.TestCase):
    """The migration's backfill list and ingestion's tagging scope have to
    agree. They did not: `purchase_return` and `contra` were tagged at
    ingestion but absent from VOUCHER_ENTITY_TYPES, so the 2026-12-13
    backfill never re-resolved them and one real supplier (ADITYA
    INTERNATIONAL CO., already holding an id on its 12 `purchase`
    vouchers) kept a stale NULL on its debit note.

    Hermetic: reads the two module-level declarations, touches no store.
    """

    def test_every_ingestion_tagged_entity_type_is_in_the_backfill_list(self):
        import importlib.util
        import sys
        from pathlib import Path

        from agent_core.tally_history.ingestion import _VOUCHER_ENTITY_FETCHERS

        spec = importlib.util.spec_from_file_location(
            "_migrate_cin",
            Path(__file__).resolve().parents[1] / "scripts" / "migrate_customer_identity_normalization.py",
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["_migrate_cin"] = module
        spec.loader.exec_module(module)

        tagged = {entity for entity, _fetcher in _VOUCHER_ENTITY_FETCHERS}
        missing = sorted(tagged - set(module.VOUCHER_ENTITY_TYPES))
        self.assertEqual(
            missing,
            [],
            "these entity types get a canonical_customer_id at ingestion but the "
            f"migration would never re-resolve them: {missing}",
        )

    def test_stock_is_still_deliberately_excluded(self):
        """The one type that must NOT be in the list — it has no party."""
        import importlib.util
        import sys
        from pathlib import Path

        spec = importlib.util.spec_from_file_location(
            "_migrate_cin2",
            Path(__file__).resolve().parents[1] / "scripts" / "migrate_customer_identity_normalization.py",
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["_migrate_cin2"] = module
        spec.loader.exec_module(module)
        self.assertNotIn("stock", module.VOUCHER_ENTITY_TYPES)


if __name__ == "__main__":
    unittest.main()
