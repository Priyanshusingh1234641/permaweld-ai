"""Phase 28 — Canonical Customer Identity + Customer 360 tests.

Every test uses a temporary store directory (never data/customer_identity/)
via CustomerIdentityStore(store_dir=tmp) passed explicitly, or via
unittest.mock.patch on get_customer_identity_store — the same isolation
convention every prior-phase store test already uses. All names used are
fictional/synthetic except where explicitly reproducing a documented real
prior finding (e.g. the Demo Customer 51 Phase 13 case), which uses only the
company name, never real transaction figures.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_identity.customer_360 import NOT_AVAILABLE, build_customer_360
from agent_core.customer_identity.matcher import EXACT, REVIEW_REQUIRED, UNMATCHED, match_customer
from agent_core.customer_identity.review import UnauthorizedIdentityReviewError, list_pending_reviews, resolve_review
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore


def _store() -> CustomerIdentityStore:
    tmp = tempfile.TemporaryDirectory()
    return CustomerIdentityStore(store_dir=tmp.name), tmp


class TestMatchingTiers(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_unmatched_for_genuinely_new_customer(self):
        result = match_customer("Zeta Traders Pvt Ltd", self.store)
        self.assertEqual(result.status, UNMATCHED)
        self.assertIsNone(result.canonical_customer_id)

    def test_tier1_exact_match_after_creation(self):
        first = resolve_or_create_canonical_customer("Zeta Traders Pvt Ltd", "sales", self.store)
        result = match_customer("  zeta traders pvt ltd  ", self.store)
        self.assertEqual(result.status, EXACT)
        self.assertEqual(result.tier, 1)
        self.assertEqual(result.canonical_customer_id, first["canonical_customer_id"])

    def test_tier4_fuzzy_candidate_never_auto_merges(self):
        resolve_or_create_canonical_customer("Zeta Traders Private Limited", "sales", self.store)
        # Fixture RE-CALIBRATED 2026-12-13. The near-miss used to be a
        # doubled letter on the legal form ("Limitedd"); once "Private
        # Limited" canonicalises to "pvt ltd" and "Limitedd" does not,
        # the two strings diverge far more than one character and the
        # similarity fell to 0.889 — below the review threshold, so the
        # case silently stopped exercising tier 4 at all. The typo now
        # sits in the NAME, which is both more realistic and stable
        # under normalization (0.950). Behaviour under test unchanged.
        result = match_customer("Zeta Tradars Private Limited", self.store)
        self.assertEqual(result.status, REVIEW_REQUIRED)
        self.assertIsNotNone(result.candidate_canonical_id)
        # Critically: no VERIFIED status and no silent canonical_customer_id assignment.
        self.assertIsNone(result.canonical_customer_id)

    def test_dissimilar_name_is_unmatched_not_review(self):
        resolve_or_create_canonical_customer("Zeta Traders Private Limited", "sales", self.store)
        result = match_customer("Completely Different Company Name", self.store)
        self.assertEqual(result.status, UNMATCHED)

    def test_parent_vs_branch_stays_separate_real_case_shape(self):
        # Phase 13's own confirmed real over-merge risk, reproduced safely.
        resolve_or_create_canonical_customer("Demo Customer 51 Technopack Limited", "sales", self.store)
        result = match_customer("Demo Customer 04", self.store)
        # Similarity is high but must NOT be silently treated as identical;
        # either REVIEW_REQUIRED or UNMATCHED is safe — VERIFIED is not.
        self.assertNotEqual(result.status, EXACT)


class TestNoSilentMerge(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_review_required_gets_its_own_identity_and_is_never_merged_in(self):
        """CONTRACT CHANGE, 2026-12-13 — renamed from
        test_review_required_does_not_create_a_canonical_record.

        It used to assert that an uncertain name produced NO canonical
        record at all. That was the stated safety property, but its real
        effect was that the party's vouchers were written with
        canonical_customer_id=None and vanished from every
        customer-level answer: 557 of 1,678 sales vouchers (33.2%),
        Rs 9.5 crore, with HINDALCO INDUSTRIES LTD. reported as a lost
        customer while actively buying.

        The genuine safety property — an uncertain name is NEVER
        absorbed into the candidate it resembles — is unchanged and is
        what this asserts now. The newcomer gets its OWN separate
        identity, and the candidate is left completely untouched.
        """
        original = resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        result = resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        self.assertEqual(result["status"], "MATCH_REVIEW_REQUIRED")

        # Two separate customers, not one merged one.
        self.assertEqual(len(self.store.list_all_canonical()), 2)
        self.assertIsNotNone(result["canonical_customer_id"])
        self.assertNotEqual(result["canonical_customer_id"], original["canonical_customer_id"])

        # Nothing was merged IN: the candidate gained no alias and no
        # extra source record from the uncertain name.
        candidate = self.store.get_canonical(original["canonical_customer_id"])
        self.assertEqual(candidate.aliases, [])
        self.assertEqual([s.source_system for s in candidate.source_records], ["sales"])

        # And a human still has the decision to make.
        self.assertEqual(len(self.store.list_pending_reviews()), 1)

    def test_repeated_uncertain_ingestion_does_not_create_duplicate_reviews(self):
        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        self.assertEqual(len(self.store.list_all_reviews()), 1)


class TestHumanVerification(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_non_md_role_rejected(self):
        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        review_id = self.store.list_pending_reviews()[0].review_id
        with self.assertRaises(UnauthorizedIdentityReviewError):
            resolve_review(review_id, "VERIFIED", "desk1_user", "desk1", store=self.store)

    def test_md_can_verify_review_creates_alias(self):
        original = resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        review_id = self.store.list_pending_reviews()[0].review_id

        result = resolve_review(review_id, "VERIFIED", "md_user", "md", note="confirmed same GST", store=self.store)

        self.assertEqual(result["status"], "VERIFIED")
        canonical = self.store.get_canonical(original["canonical_customer_id"])
        self.assertIn("alpha engineering workss", canonical.aliases)

    def test_md_can_reject_review_creates_new_independent_customer(self):
        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        review_id = self.store.list_pending_reviews()[0].review_id

        result = resolve_review(review_id, "REJECTED", "md_user", "md", store=self.store)

        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(len(self.store.list_all_canonical()), 2)  # genuinely separate now

    def test_resolution_is_permanent_and_auditable(self):
        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        review_id = self.store.list_pending_reviews()[0].review_id
        resolve_review(review_id, "VERIFIED", "md_user", "md", store=self.store)

        review = self.store.get_review(review_id)
        self.assertEqual(review.status, "VERIFIED")
        self.assertEqual(review.resolved_by, "md_user")
        self.assertTrue(any(h["event"] == "resolved" for h in review.history))
        with self.assertRaises(ValueError):
            resolve_review(review_id, "REJECTED", "md_user", "md", store=self.store)  # cannot re-resolve

    def test_list_pending_reviews_excludes_resolved(self):
        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.store)
        resolve_or_create_canonical_customer("Alpha Engineering Workss", "outstanding", self.store)
        review_id = self.store.list_pending_reviews()[0].review_id
        resolve_review(review_id, "VERIFIED", "md_user", "md", store=self.store)
        self.assertEqual(list_pending_reviews(self.store), [])


class TestCanonicalIdPersistenceAndDeduplication(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_same_normalized_name_always_yields_same_canonical_id(self):
        first = resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)
        second = resolve_or_create_canonical_customer("BETA TRADERS", "outstanding", self.store)
        self.assertEqual(first["canonical_customer_id"], second["canonical_customer_id"])
        self.assertFalse(second["newly_created"])

    def test_duplicate_ingestion_does_not_duplicate_source_records(self):
        resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)
        resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)
        canonical = self.store.list_all_canonical()[0]
        self.assertEqual(len(canonical.source_records), 1)  # same source_system, not duplicated

    def test_canonical_record_survives_reload_from_disk(self):
        result = resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)
        reloaded_store = CustomerIdentityStore(store_dir=self.store._store_dir)
        record = reloaded_store.get_canonical(result["canonical_customer_id"])
        self.assertIsNotNone(record)
        self.assertEqual(record.display_name, "Beta Traders")


class TestCustomer360(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_not_found_for_unknown_canonical_id(self):
        result = build_customer_360("cust_doesnotexist", self.store)
        self.assertEqual(result["status"], "NOT_FOUND")

    def test_missing_metrics_report_not_available_not_fabricated(self):
        result = resolve_or_create_canonical_customer("Gamma Industries", "sales", self.store)
        with (
            patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]),
        ):
            c360 = build_customer_360(result["canonical_customer_id"], self.store)
        self.assertEqual(c360["sales_history"], NOT_AVAILABLE)
        self.assertEqual(c360["outstanding_history"], NOT_AVAILABLE)
        self.assertEqual(c360["quotation_history"], NOT_AVAILABLE)

    def test_identity_section_reflects_canonical_record(self):
        result = resolve_or_create_canonical_customer("Gamma Industries", "sales", self.store)
        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=[]):
            c360 = build_customer_360(result["canonical_customer_id"], self.store)
        self.assertEqual(c360["identity"]["display_name"], "Gamma Industries")
        self.assertEqual(c360["identity"]["match_method"], "NEW")


class TestPersistRetriesTransientWindowsReplaceFailure(unittest.TestCase):
    """Real incident, confirmed live 2026-11-20 — a Tally outstanding
    sync failed with OSError errno 22 on the tmp->json replace. Fix:
    store.py's _replace_with_retry() retries a bounded number of times
    on OSError before giving up."""

    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_succeeds_after_a_transient_failure_without_losing_data(self):
        from pathlib import Path
        from unittest.mock import patch

        real_replace = Path.replace
        calls = {"count": 0}

        def flaky_replace(self, target):
            calls["count"] += 1
            if calls["count"] == 1:
                raise OSError(22, "Invalid argument")
            return real_replace(self, target)

        with patch.object(Path, "replace", flaky_replace), patch("agent_core.customer_identity.store.time.sleep"):
            resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)

        self.assertEqual(calls["count"], 2)
        reloaded = CustomerIdentityStore(store_dir=self.store._store_dir)
        self.assertEqual(len(reloaded.list_all_canonical()), 1)

    def test_reraises_the_real_error_once_the_retry_budget_is_exhausted(self):
        from pathlib import Path
        from unittest.mock import patch

        def always_fails(self, target):
            raise OSError(22, "Invalid argument")

        with patch.object(Path, "replace", always_fails), patch("agent_core.customer_identity.store.time.sleep"):
            with self.assertRaises(OSError):
                resolve_or_create_canonical_customer("Beta Traders", "sales", self.store)


class TestSecurityAndAuthReuse(unittest.TestCase):
    def test_review_resolution_reuses_existing_approver_roles_constant(self):
        from agent_core.approval.approval_rules import APPROVER_ROLES
        from agent_core.customer_identity.review import resolve_review
        import inspect

        # Confirms review.py imports the SAME constant kill_switch.py uses,
        # rather than defining a new permission concept.
        src = inspect.getsource(resolve_review)
        self.assertIn("APPROVER_ROLES", src)
        self.assertEqual(APPROVER_ROLES, frozenset({"md"}))


if __name__ == "__main__":
    unittest.main()
