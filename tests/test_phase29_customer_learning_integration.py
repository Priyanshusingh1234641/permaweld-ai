"""Phase 29 — Customer 360 <-> Learning Intelligence integration tests.

Every test uses temporary store directories for BOTH the evidence store and
the customer identity store (never the real data/agent_reports/ or
data/customer_identity/), matching every prior phase's isolation
convention. Names used are synthetic test fixtures, clearly distinguished
from real production data.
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

from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.learning.evidence_store import (
    CUSTOMER_SCOPED,
    GENERIC,
    UNRESOLVED,
    LearningEvidenceRecord,
    LearningEvidenceStore,
)
from agent_core.learning.recommendation_tracker import record_recommendation_evidence
from agent_core.learning.validator import _validate_one


def _stores():
    tmp = tempfile.TemporaryDirectory()
    evidence_store = LearningEvidenceStore(store_dir=tmp.name, store_file="evidence.json")
    identity_store = CustomerIdentityStore(store_dir=tmp.name, store_file="identity.json")
    return evidence_store, identity_store, tmp


class TestCustomerScopedClassification(unittest.TestCase):
    def setUp(self):
        self.evidence_store, self.identity_store, self._tmp = _stores()
        self.addCleanup(self._tmp.cleanup)
        patcher1 = patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=self.evidence_store)
        patcher1.start()
        self.addCleanup(patcher1.stop)
        patcher2 = patch("agent_core.customer_identity.service.get_customer_identity_store", return_value=self.identity_store)
        patcher2.start()
        self.addCleanup(patcher2.stop)
        # Phase 30 — record_recommendation_evidence() now also captures a
        # point-in-time observation per item; isolate that store too, the
        # same way the evidence and identity stores above are isolated, so
        # this test NEVER writes into the real data/learning_observations/.
        from agent_core.learning.observations import ObservationStore

        self.observation_store = ObservationStore(store_dir=self._tmp.name, store_file="observations.json")
        patcher3 = patch("agent_core.learning.observations.get_observation_store", return_value=self.observation_store)
        patcher3.start()
        self.addCleanup(patcher3.stop)

    def test_customer_scoped_recommendation_gets_canonical_id(self):
        feed = [{
            "recommendation": "Review Acme Industries",
            "why": "Classified HIGH risk",
            "source": "OutstandingAgent (collection_priority)",
            "data_quality": "derived",
            "severity": "high",
            "related_page": "/outstanding",
            "customer_name": "Acme Industries",
        }]
        record_recommendation_evidence(feed)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].customer_scope_status, CUSTOMER_SCOPED)
        self.assertIsNotNone(records[0].canonical_customer_id)
        self.assertTrue(records[0].canonical_customer_id.startswith("cust_"))

    def test_generic_recommendation_stays_customer_less(self):
        feed = [{
            "recommendation": "Prioritize collection follow-up on CRITICAL-risk clients first.",
            "why": "Derived from this agent's current real findings.",
            "source": "OutstandingAgent",
            "data_quality": "real",
            "severity": "high",
            "related_page": "/outstanding",
            # no customer_name — this is the multi-client, portfolio-level recommendation
        }]
        record_recommendation_evidence(feed)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(records[0].customer_scope_status, GENERIC)
        self.assertIsNone(records[0].canonical_customer_id)

    def test_generic_stock_recommendation_never_acquires_a_random_customer_id(self):
        feed = [{
            "recommendation": "Review stock for Omega 22",
            "why": "Out of stock AND has real recent dispatch activity.",
            "source": "InventoryAgent (reorder_recommendations)",
            "data_quality": "derived",
            "severity": "high",
            "related_page": "/stock-intelligence",
        }]
        record_recommendation_evidence(feed)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(records[0].customer_scope_status, GENERIC)
        self.assertIsNone(records[0].canonical_customer_id)

    def test_uncertain_match_is_unresolved_never_guessed(self):
        # Seed an existing canonical customer so the second, similar name
        # becomes a Tier-4 fuzzy candidate (MATCH_REVIEW_REQUIRED), never a guess.
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        resolve_or_create_canonical_customer("Alpha Engineering Works", "sales", self.identity_store)

        feed = [{
            "recommendation": "Review Alpha Engineering Workss",
            "why": "Classified HIGH risk",
            "source": "OutstandingAgent (collection_priority)",
            "data_quality": "derived",
            "severity": "high",
            "related_page": "/outstanding",
            "customer_name": "Alpha Engineering Workss",
        }]
        record_recommendation_evidence(feed)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(records[0].customer_scope_status, UNRESOLVED)
        self.assertIsNone(records[0].canonical_customer_id)

    def test_verified_alias_resolves_to_the_correct_canonical_id(self):
        from agent_core.customer_identity.review import resolve_review
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        original = resolve_or_create_canonical_customer("Beta Traders", "sales", self.identity_store)
        resolve_or_create_canonical_customer("Beta Traderss", "outstanding", self.identity_store)
        review_id = self.identity_store.list_pending_reviews()[0].review_id
        resolve_review(review_id, "VERIFIED", "md_user", "md", store=self.identity_store)

        feed = [{
            "recommendation": "Review Beta Traderss",
            "why": "Classified HIGH risk",
            "source": "OutstandingAgent (collection_priority)",
            "data_quality": "derived",
            "severity": "high",
            "related_page": "/outstanding",
            "customer_name": "Beta Traderss",
        }]
        record_recommendation_evidence(feed)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(records[0].canonical_customer_id, original["canonical_customer_id"])
        self.assertEqual(records[0].customer_scope_status, CUSTOMER_SCOPED)

    def test_same_customer_across_multiple_recommendations_gets_the_same_id(self):
        feed = [
            {
                "recommendation": "Review Gamma Corp", "why": "x", "source": "OutstandingAgent (collection_priority)",
                "data_quality": "derived", "severity": "high", "related_page": "/outstanding", "customer_name": "Gamma Corp",
            },
        ]
        record_recommendation_evidence(feed)
        feed2 = [
            {
                "recommendation": "Review Gamma Corp again", "why": "y", "source": "OutstandingAgent (collection_priority)",
                "data_quality": "derived", "severity": "medium", "related_page": "/outstanding", "customer_name": "Gamma Corp",
            },
        ]
        record_recommendation_evidence(feed2)
        records = self.evidence_store.list_all("recommendation")
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].canonical_customer_id, records[1].canonical_customer_id)

    def test_malformed_item_skipped_before_customer_resolution_is_attempted(self):
        feed = [{"recommendation": None, "source": "X", "customer_name": "Should Not Be Resolved"}]
        record_recommendation_evidence(feed)
        self.assertEqual(self.identity_store.list_all_canonical(), [])


class TestBackwardCompatibility(unittest.TestCase):
    def test_pre_phase29_record_has_no_canonical_fields_set(self):
        raw = {
            "evidence_id": "abc123",
            "evidence_type": "recommendation",
            "source": "OutstandingAgent",
            "summary": "Review these accounts: A, B, C",
            "data_quality": "REAL",
        }
        record = LearningEvidenceRecord.from_dict(raw)
        self.assertIsNone(record.canonical_customer_id)
        self.assertIsNone(record.customer_scope_status)
        d = record.to_dict()
        self.assertIn("canonical_customer_id", d)
        self.assertIn("customer_scope_status", d)

    def test_existing_customer_key_field_untouched_by_canonical_id_logic(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = LearningEvidenceStore(store_dir=tmp.name)
        record = store.record_observation("recommendation", "SalesAgent", "Revenue dropped", "REAL")
        store.set_customer_key(record.evidence_id, "acme industries")
        store.set_canonical_customer_id(record.evidence_id, "cust_abc123", CUSTOMER_SCOPED)
        reloaded = store.get(record.evidence_id)
        self.assertEqual(reloaded.customer_key, "acme industries")  # untouched
        self.assertEqual(reloaded.canonical_customer_id, "cust_abc123")


class TestSetCanonicalCustomerIdInvariants(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = LearningEvidenceStore(store_dir=tmp.name)
        self.record = self.store.record_observation("recommendation", "X", "Y", "REAL")

    def test_customer_scoped_requires_a_canonical_id(self):
        with self.assertRaises(ValueError):
            self.store.set_canonical_customer_id(self.record.evidence_id, None, CUSTOMER_SCOPED)

    def test_generic_forbids_a_canonical_id(self):
        with self.assertRaises(ValueError):
            self.store.set_canonical_customer_id(self.record.evidence_id, "cust_x", GENERIC)

    def test_invalid_status_rejected(self):
        with self.assertRaises(ValueError):
            self.store.set_canonical_customer_id(self.record.evidence_id, None, "NOT_A_REAL_STATUS")


class TestValidatorConsistency(unittest.TestCase):
    def test_consistent_customer_scoped_record_passes(self):
        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="s", summary="sum", data_quality="REAL",
            canonical_customer_id="cust_abc", customer_scope_status=CUSTOMER_SCOPED,
        )
        errors, _ = _validate_one("x", record)
        self.assertEqual([e for e in errors if "canonical_customer_id" in e or "customer_scope_status" in e], [])

    def test_canonical_id_without_scoped_status_is_invalid(self):
        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="s", summary="sum", data_quality="REAL",
            canonical_customer_id="cust_abc", customer_scope_status=GENERIC,
        )
        errors, _ = _validate_one("x", record)
        self.assertTrue(any("canonical_customer_id" in e for e in errors))

    def test_scoped_status_without_canonical_id_is_invalid(self):
        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="s", summary="sum", data_quality="REAL",
            canonical_customer_id=None, customer_scope_status=CUSTOMER_SCOPED,
        )
        errors, _ = _validate_one("x", record)
        self.assertTrue(any("customer_scope_status is CUSTOMER_SCOPED" in e for e in errors))


class TestDatasetExportsCanonicalId(unittest.TestCase):
    def test_dataset_example_includes_canonical_fields(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch("agent_core.learning.dataset.get_evidence_store") as mock_get:
            store = LearningEvidenceStore(store_dir=tmp.name)
            record = store.record_observation("recommendation", "OutstandingAgent (collection_priority)", "Review Acme", "derived")
            store.set_canonical_customer_id(record.evidence_id, "cust_abc", CUSTOMER_SCOPED)
            mock_get.return_value = store

            from agent_core.learning.dataset import build_learning_dataset

            dataset = build_learning_dataset()
            example = dataset["examples"][0]
            self.assertEqual(example["canonical_customer_id"], "cust_abc")
            self.assertEqual(example["customer_scope_status"], CUSTOMER_SCOPED)


class TestCustomerLearningHistory(unittest.TestCase):
    def test_lookup_by_canonical_id_returns_only_that_customers_records(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = LearningEvidenceStore(store_dir=tmp.name)
        r1 = store.record_observation("recommendation", "OutstandingAgent", "Review Acme", "derived")
        store.set_canonical_customer_id(r1.evidence_id, "cust_acme", CUSTOMER_SCOPED)
        r2 = store.record_observation("recommendation", "OutstandingAgent", "Review Beta", "derived")
        store.set_canonical_customer_id(r2.evidence_id, "cust_beta", CUSTOMER_SCOPED)
        r3 = store.record_observation("recommendation", "InventoryAgent", "Generic stock alert", "derived")

        acme_records = store.list_by_canonical_customer_id("cust_acme")
        self.assertEqual([r.evidence_id for r in acme_records], [r1.evidence_id])

    def test_customer_360_learning_history_reflects_only_that_customer(self):
        from agent_core.customer_identity.customer_learning import build_customer_learning_history

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch("agent_core.learning.evidence_store.get_evidence_store") as mock_get:
            store = LearningEvidenceStore(store_dir=tmp.name)
            r1 = store.record_observation("recommendation", "OutstandingAgent", "Review Acme", "derived")
            store.set_canonical_customer_id(r1.evidence_id, "cust_acme", CUSTOMER_SCOPED)
            mock_get.return_value = store

            history = build_customer_learning_history("cust_acme")
            self.assertEqual(history["recommendation_count"], 1)
            self.assertEqual(history["recommendations"][0]["evidence_id"], r1.evidence_id)


class TestNoDuplicateCustomerHistoryOnCustomer360(unittest.TestCase):
    def test_customer_360_merges_alias_timelines_without_duplication(self):
        from agent_core.customer_identity.customer_360 import build_customer_360
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        identity_store = CustomerIdentityStore(store_dir=tmp.name)
        result = resolve_or_create_canonical_customer("Delta Traders", "sales", identity_store)

        same_event = [{"event_type": "SALE", "event_date": "2026-04-01", "source": "sales_data.xlsx", "source_reference": "S-1", "amount": 1000.0, "raw_name": "Delta Traders"}]
        with patch("agent_core.customer_identity.customer_360.build_customer_timeline", return_value=same_event):
            c360 = build_customer_360(result["canonical_customer_id"], identity_store)
        self.assertEqual(len(c360["historical_activity_timeline"]), 1)  # not duplicated even though checked per-alias


if __name__ == "__main__":
    unittest.main()
