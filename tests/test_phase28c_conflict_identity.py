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
        # Verified via difflib.SequenceMatcher: sim(A,B)=0.824 (below the
        # review threshold, so both get created as independent canonical
        # customers), sim(Q,A)=0.920, sim(Q,B)=0.902 — both above the
        # review threshold and within CONFLICT_MARGIN of each other.
        resolve_or_create_canonical_customer("Anand Traders And Company", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Company", "sales", self.store)
        result = match_customer("Anand Tragies And Company", self.store)
        self.assertEqual(result.status, CONFLICT)
        self.assertIsNotNone(result.candidate_canonical_id)
        self.assertIsNotNone(result.conflicting_candidate_id)
        self.assertNotEqual(result.candidate_canonical_id, result.conflicting_candidate_id)

    def test_single_clear_candidate_remains_plain_review_required(self):
        resolve_or_create_canonical_customer("Zeta Traders Private Limited", "sales", self.store)
        result = match_customer("Zeta Traders Private Limitedd", self.store)
        self.assertEqual(result.status, REVIEW_REQUIRED)

    def test_conflict_never_auto_attaches_to_either_candidate(self):
        resolve_or_create_canonical_customer("Anand Traders And Company", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Company", "sales", self.store)
        result = resolve_or_create_canonical_customer("Anand Tragies And Company", "outstanding", self.store)
        self.assertEqual(result["status"], CONFLICT)
        self.assertEqual(len(self.store.list_all_canonical()), 2)  # still exactly the original two


class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)
        self.a = resolve_or_create_canonical_customer("Anand Traders And Company", "sales", self.store)
        self.b = resolve_or_create_canonical_customer("Anand Agencies And Company", "sales", self.store)
        resolve_or_create_canonical_customer("Anand Tragies And Company", "outstanding", self.store)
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
        self.assertIn("anand tragies and company", b_canonical.aliases)
        # The OTHER candidate must remain completely untouched.
        a_canonical = self.store.get_canonical(self.a["canonical_customer_id"])
        self.assertNotIn("anand tragies and company", a_canonical.aliases)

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
