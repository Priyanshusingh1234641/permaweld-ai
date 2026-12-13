"""Phase 28 (matching-policy CONFLICT pass) — focused tests for the new
CONFLICT classification: when two existing canonical customers are both
plausible matches for an incoming name (not just one), the system must
report CONFLICT and let a human choose, never guess automatically.

All fixtures are synthetic TEST DATA, isolated from production stores.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_identity.matcher import CONFLICT, EXACT, REVIEW_REQUIRED, match_customer
from agent_core.customer_identity.review import resolve_review
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore


def _store():
    tmp = tempfile.TemporaryDirectory()
    return CustomerIdentityStore(store_dir=tmp.name), tmp


class TestConflictDetection(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_two_near_tied_candidates_produce_conflict_not_a_guess(self):
        # Fixture RE-CALIBRATED 2026-12-13. These three names are
        # synthetic and exist only to produce a specific similarity
        # structure; the numbers they produce moved when
        # normalize_customer_name() began canonicalising legal-form
        # spellings, because "... And Company" now normalizes to the
        # shorter "... and co" and a shorter string changes every
        # SequenceMatcher ratio computed from it. sim(Q,B) fell from
        # 0.902 to 0.878, under the review threshold, so the pair stopped
        # being a near-tie and the case stopped exercising CONFLICT at
        # all. The BEHAVIOUR under test is unchanged — only the strings
        # were re-chosen to restore the structure the test needs.
        #
        # Verified via difflib.SequenceMatcher on the NORMALIZED names:
        # sim(A,B)=0.842 (below the review threshold, so both get created
        # as independent canonical customers), sim(Q,A)=0.929,
        # sim(Q,B)=0.912 — both above the review threshold and within
        # CONFLICT_MARGIN (0.016 apart) of each other.
        resolve_or_create_canonical_customer("Anand Traders And Associates", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Associates", "sales", self.store)
        result = match_customer("Anand Tragies And Associates", self.store)
        self.assertEqual(result.status, CONFLICT)
        self.assertIsNotNone(result.candidate_canonical_id)
        self.assertIsNotNone(result.conflicting_candidate_id)
        self.assertNotEqual(result.candidate_canonical_id, result.conflicting_candidate_id)

    def test_single_clear_candidate_remains_plain_review_required(self):
        # Fixture RE-CALIBRATED 2026-12-13, same reason as above: the old
        # near-miss was "Zeta Traders Private Limitedd", a doubled final
        # letter on the legal form. Once "Private Limited" canonicalises
        # to "pvt ltd" but "Limitedd" does not, the two strings diverge
        # much more than one character and the similarity fell from above
        # the threshold to 0.889 — UNMATCHED, not REVIEW_REQUIRED. The
        # typo is now in the NAME rather than the legal form, which is
        # both more realistic and stable under normalization:
        # "zeta traders pvt ltd" vs "zeta tradars pvt ltd" = 0.950.
        resolve_or_create_canonical_customer("Zeta Traders Private Limited", "sales", self.store)
        result = match_customer("Zeta Tradars Private Limited", self.store)
        self.assertEqual(result.status, REVIEW_REQUIRED)

    def test_conflict_never_auto_attaches_to_either_candidate(self):
        resolve_or_create_canonical_customer("Anand Traders And Associates", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Associates", "sales", self.store)
        result = resolve_or_create_canonical_customer("Anand Tragies And Associates", "outstanding", self.store)
        self.assertEqual(result["status"], CONFLICT)
        # CONTRACT CHANGE, 2026-12-13. This used to assert that NO record
        # was created ("still exactly the original two"). An ambiguous
        # party now does get a canonical identity — its OWN, created
        # deterministically from its own name — because leaving it with
        # none is what cost 557 sales vouchers (33%, Rs 9.5 crore) their
        # customer entirely. See service.py's own comment for the full
        # reasoning.
        #
        # What this test was really protecting is unchanged and is what
        # is asserted now: the ambiguous name is NEVER absorbed into
        # either candidate. Both originals keep their own identity, the
        # newcomer gets a third, and no alias is silently attached.
        self.assertEqual(len(self.store.list_all_canonical()), 3)
        self.assertIsNotNone(result["canonical_customer_id"])
        self.assertNotEqual(result["canonical_customer_id"], result["candidate_canonical_id"])
        self.assertNotEqual(result["canonical_customer_id"], result["conflicting_candidate_id"])
        for candidate_id in (result["candidate_canonical_id"], result["conflicting_candidate_id"]):
            candidate = self.store.get_canonical(candidate_id)
            self.assertEqual(candidate.aliases, [], "an ambiguous name must never be auto-attached as an alias")


class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)
        self.a = resolve_or_create_canonical_customer("Anand Traders And Associates", "sales", self.store)
        self.b = resolve_or_create_canonical_customer("Anand Agencies And Associates", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Tragies And Associates", "outstanding", self.store)
        self.review_id = self.store.list_pending_reviews()[0].review_id

    def test_md_must_pick_one_of_the_two_real_candidates(self):
        with self.assertRaises(ValueError):
            resolve_review(self.review_id, "VERIFIED", "md_user", "md", store=self.store, target_canonical_customer_id="cust_not_a_real_option")

    def test_md_can_verify_against_the_second_conflicting_candidate(self):
        result = resolve_review(
            self.review_id, "VERIFIED", "md_user", "md", store=self.store,
            target_canonical_customer_id=self.b["canonical_customer_id"],
        )
        self.assertEqual(result["resolution_canonical_id"], self.b["canonical_customer_id"])
        b_canonical = self.store.get_canonical(self.b["canonical_customer_id"])
        self.assertIn("anand tragies and associates", b_canonical.aliases)
        # The OTHER candidate must remain completely untouched.
        a_canonical = self.store.get_canonical(self.a["canonical_customer_id"])
        self.assertNotIn("anand tragies and associates", a_canonical.aliases)

    def test_omitting_target_defaults_to_the_top_scored_candidate(self):
        result = resolve_review(self.review_id, "VERIFIED", "md_user", "md", store=self.store)
        self.assertEqual(result["resolution_canonical_id"], self.a["canonical_customer_id"])

    def test_reject_still_creates_a_genuinely_independent_third_customer(self):
        resolve_review(self.review_id, "REJECTED", "md_user", "md", store=self.store)
        self.assertEqual(len(self.store.list_all_canonical()), 3)


class TestConflictBackwardCompatibility(unittest.TestCase):
    def test_ordinary_single_candidate_review_still_defaults_correctly_without_target_param(self):
        store, tmp = _store()
        try:
            original = resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", store)
            resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", store)
            review_id = store.list_pending_reviews()[0].review_id
            result = resolve_review(review_id, "VERIFIED", "md_user", "md", store=store)
            self.assertEqual(result["resolution_canonical_id"], original["canonical_customer_id"])
        finally:
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
