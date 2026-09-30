"""Phase 30 — Point-in-Time Learning Data Foundation tests.

Every test uses temporary store directories for evidence/identity/
observation stores — never the real data/agent_reports/,
data/customer_identity/, or data/learning_observations/. All fixtures are
synthetic TEST DATA, never presented as real Tally/business data.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.learning.evidence_store import CUSTOMER_SCOPED, GENERIC, LearningEvidenceStore
from agent_core.learning.observations import ObservationStore, compute_observation_id
from agent_core.learning.recommendation_tracker import record_recommendation_evidence
from agent_core.learning.validator import (
    DATA_LEAKAGE_DETECTED,
    FEATURE_AFTER_RECOMMENDATION,
    HEALTHY,
    INVALID,
    MISSING_OBSERVATION_TIMESTAMP,
    MUTABLE_HISTORICAL_RECORD,
    OUTCOME_BEFORE_RECOMMENDATION,
    validate_observations,
)


def _obs_store():
    tmp = tempfile.TemporaryDirectory()
    return ObservationStore(store_dir=tmp.name, store_file="observations.json"), tmp


class TestImmutableObservation(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _obs_store()
        self.addCleanup(self._tmp.cleanup)

    def test_first_observation_is_created(self):
        record, was_new = self.store.record_observation(
            evidence_id="ev1", canonical_customer_id=None, customer_scope_status=GENERIC,
            source_type="TestSource", feature_payload={"severity": "high"},
        )
        self.assertTrue(was_new)
        self.assertEqual(self.store.count(), 1)

    def test_duplicate_observation_is_not_recreated(self):
        self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"})
        _, was_new = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"})
        self.assertFalse(was_new)
        self.assertEqual(self.store.count(), 1)

    def test_changed_payload_same_day_creates_a_new_version_not_a_mutation(self):
        first, _ = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"})
        second, was_new = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "medium"})
        self.assertTrue(was_new)
        self.assertNotEqual(first.observation_id, second.observation_id)
        self.assertEqual(self.store.count(), 2)
        # The original is untouched.
        self.assertEqual(self.store.get(first.observation_id).feature_payload["severity"], "high")

    def test_different_day_creates_a_new_observation(self):
        first, _ = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"}, observation_date="2026-09-15")
        second, was_new = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"}, observation_date="2026-09-16")
        self.assertTrue(was_new)
        self.assertNotEqual(first.observation_id, second.observation_id)

    def test_recorded_observation_never_mutates_on_duplicate_call(self):
        first, _ = self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"})
        original_timestamp = first.observation_timestamp
        self.store.record_observation("ev1", None, GENERIC, "TestSource", {"severity": "high"})
        reloaded = self.store.get(first.observation_id)
        self.assertEqual(reloaded.observation_timestamp, original_timestamp)

    def test_restart_persistence(self):
        record, _ = self.store.record_observation("ev1", "cust_x", CUSTOMER_SCOPED, "TestSource", {"amount": 100})
        # A fresh store instance pointed at the same directory (simulating a restart).
        reloaded_store = ObservationStore(store_dir=self.store._store_dir, store_file="observations.json")
        reloaded = reloaded_store.get(record.observation_id)
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.canonical_customer_id, "cust_x")


class TestCustomerLinkage(unittest.TestCase):
    def setUp(self):
        self.evidence_store = LearningEvidenceStore(store_dir=tempfile.mkdtemp())
        self.observation_store, self._tmp = _obs_store()
        self.addCleanup(self._tmp.cleanup)
        p1 = patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=self.evidence_store)
        p1.start()
        self.addCleanup(p1.stop)
        p2 = patch("agent_core.learning.observations.get_observation_store", return_value=self.observation_store)
        p2.start()
        self.addCleanup(p2.stop)
        p3 = patch(
            "agent_core.customer_identity.service.get_customer_identity_store",
            return_value=__import__("agent_core.customer_identity.store", fromlist=["CustomerIdentityStore"]).CustomerIdentityStore(store_dir=tempfile.mkdtemp()),
        )
        p3.start()
        self.addCleanup(p3.stop)

    def test_customer_scoped_recommendation_observation_carries_canonical_id(self):
        feed = [{
            "recommendation": "Review Acme Industries", "why": "HIGH risk", "source": "OutstandingAgent (collection_priority)",
            "data_quality": "derived", "severity": "high", "related_page": "/outstanding",
            "customer_name": "Acme Industries", "feature_snapshot": {"risk": "HIGH", "total_pending": 500000},
        }]
        record_recommendation_evidence(feed)
        observations = self.observation_store.list_all()
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].customer_scope_status, CUSTOMER_SCOPED)
        self.assertIsNotNone(observations[0].canonical_customer_id)
        self.assertEqual(observations[0].feature_payload["feature_snapshot"], {"risk": "HIGH", "total_pending": 500000})

    def test_generic_recommendation_observation_has_no_customer_linkage(self):
        feed = [{
            "recommendation": "Prioritize collection follow-up.", "why": "x", "source": "OutstandingAgent",
            "data_quality": "real", "severity": "high", "related_page": "/outstanding",
        }]
        record_recommendation_evidence(feed)
        observations = self.observation_store.list_all()
        self.assertEqual(observations[0].customer_scope_status, GENERIC)
        self.assertIsNone(observations[0].canonical_customer_id)


class TestValidatorLeakageChecks(unittest.TestCase):
    def setUp(self):
        self.evidence_store = LearningEvidenceStore(store_dir=tempfile.mkdtemp())
        self.observation_store, self._tmp = _obs_store()
        self.addCleanup(self._tmp.cleanup)

    def _now(self, offset_minutes=0):
        return (datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)).isoformat()

    def test_healthy_when_all_observations_are_well_formed(self):
        # Real causality (matches recommendation_tracker.py's own ordering):
        # the observation is captured BEFORE the evidence record itself.
        # Uses a real, recognized source_type so this specifically tests
        # the "no warnings either" HEALTHY path, not the WARNING path.
        from agent_core.learning.evidence_store import make_evidence_id

        eid = make_evidence_id("recommendation", "OutstandingAgent", "Review X")
        self.observation_store.record_observation(eid, None, GENERIC, "OutstandingAgent", {"why": "x"})
        self.evidence_store.record_observation("recommendation", "OutstandingAgent", "Review X", "real")
        result = validate_observations(self.evidence_store, self.observation_store)
        self.assertEqual(result["status"], HEALTHY)

    def test_missing_observation_timestamp_detected(self):
        record = self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        obs, _ = self.observation_store.record_observation(record.evidence_id, None, GENERIC, "A", {"why": "x"})
        obs.observation_timestamp = ""  # simulate corruption
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn(MISSING_OBSERVATION_TIMESTAMP, codes)

    def test_invalid_evidence_linkage_detected(self):
        obs, _ = self.observation_store.record_observation("does-not-exist", None, GENERIC, "A", {"why": "x"})
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn("INVALID_EVIDENCE_LINKAGE", codes)

    def test_mutable_historical_record_detected_as_tamper(self):
        record = self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        obs, _ = self.observation_store.record_observation(record.evidence_id, None, GENERIC, "A", {"why": "x"})
        obs.feature_payload["why"] = "TAMPERED"  # edited after creation, id no longer matches
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn(MUTABLE_HISTORICAL_RECORD, codes)
        self.assertEqual(result["status"], DATA_LEAKAGE_DETECTED)

    def test_feature_after_recommendation_is_leakage(self):
        record = self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        # Simulate an observation timestamped AFTER the recommendation was made.
        future_ts = (datetime.fromisoformat(record.first_observed_at) + timedelta(hours=1)).isoformat()
        obs, _ = self.observation_store.record_observation(record.evidence_id, None, GENERIC, "A", {"why": "x"})
        obs.observation_timestamp = future_ts
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn(FEATURE_AFTER_RECOMMENDATION, codes)
        self.assertEqual(result["status"], DATA_LEAKAGE_DETECTED)

    def test_outcome_before_recommendation_is_leakage(self):
        record = self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        self.observation_store.record_observation(record.evidence_id, None, GENERIC, "A", {"why": "x"})
        # Force an impossible outcome_checked_at before first_observed_at.
        earlier_ts = (datetime.fromisoformat(record.first_observed_at) - timedelta(hours=1)).isoformat()
        record.outcome_checked_at = earlier_ts
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn(OUTCOME_BEFORE_RECOMMENDATION, codes)
        self.assertEqual(result["status"], DATA_LEAKAGE_DETECTED)

    def test_invalid_customer_linkage_detected(self):
        from agent_core.learning.evidence_store import make_evidence_id

        eid = make_evidence_id("recommendation", "A", "Review X")
        # CUSTOMER_SCOPED but no canonical_customer_id — invalid combination.
        self.observation_store.record_observation(eid, None, CUSTOMER_SCOPED, "A", {"why": "x"})
        self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        result = validate_observations(self.evidence_store, self.observation_store)
        codes = [e["code"] for e in result["errors"]]
        self.assertIn("INVALID_CUSTOMER_LINKAGE", codes)
        self.assertEqual(result["status"], INVALID)

    def test_unknown_source_type_is_a_warning_not_an_error(self):
        from agent_core.learning.evidence_store import make_evidence_id

        eid = make_evidence_id("recommendation", "A", "Review X")
        self.observation_store.record_observation(eid, None, GENERIC, "TotallyNewAgent", {"why": "x"})
        self.evidence_store.record_observation("recommendation", "A", "Review X", "real")
        result = validate_observations(self.evidence_store, self.observation_store)
        self.assertEqual(result["errors"], [])
        codes = [w["code"] for w in result["warnings"]]
        self.assertIn("UNKNOWN_SOURCE_TYPE", codes)
        self.assertEqual(result["status"], "WARNING")


class TestDatasetPointInTimeStatus(unittest.TestCase):
    def setUp(self):
        self.evidence_store = LearningEvidenceStore(store_dir=tempfile.mkdtemp())
        self.observation_store, self._tmp = _obs_store()
        self.addCleanup(self._tmp.cleanup)
        p1 = patch("agent_core.learning.dataset.get_evidence_store", return_value=self.evidence_store)
        p1.start()
        self.addCleanup(p1.stop)
        p2 = patch("agent_core.learning.observations.get_observation_store", return_value=self.observation_store)
        p2.start()
        self.addCleanup(p2.stop)

    def test_example_with_valid_observation_is_time_order_valid(self):
        # Real causality: observation captured BEFORE the evidence record,
        # matching recommendation_tracker.py's own ordering.
        from agent_core.learning.evidence_store import make_evidence_id

        eid = make_evidence_id("recommendation", "A", "Review X")
        self.observation_store.record_observation(eid, None, GENERIC, "A", {"why": "x"})
        self.evidence_store.record_observation("recommendation", "A", "Review X", "real")

        from agent_core.learning.dataset import TIME_ORDER_VALID, build_learning_dataset

        dataset = build_learning_dataset()
        self.assertEqual(dataset["examples"][0]["point_in_time_status"], TIME_ORDER_VALID)
        self.assertIsNotNone(dataset["examples"][0]["feature_timestamp"])

    def test_example_with_no_observation_is_not_training_ready(self):
        self.evidence_store.record_observation("recommendation", "A", "Review Y", "real")

        from agent_core.learning.dataset import NOT_TRAINING_READY, build_learning_dataset

        dataset = build_learning_dataset()
        self.assertEqual(dataset["examples"][0]["point_in_time_status"], NOT_TRAINING_READY)
        self.assertIsNone(dataset["examples"][0]["feature_timestamp"])

    def test_feature_after_recommendation_marks_not_training_ready(self):
        record = self.evidence_store.record_observation("recommendation", "A", "Review Z", "real")
        obs, _ = self.observation_store.record_observation(record.evidence_id, None, GENERIC, "A", {"why": "x"})
        obs.observation_timestamp = (datetime.fromisoformat(record.first_observed_at) + timedelta(hours=1)).isoformat()

        from agent_core.learning.dataset import NOT_TRAINING_READY, build_learning_dataset

        dataset = build_learning_dataset()
        self.assertEqual(dataset["examples"][0]["point_in_time_status"], NOT_TRAINING_READY)


class TestPointInTimeTrainingReadiness(unittest.TestCase):
    def test_no_data_when_store_is_empty(self):
        empty_obs_store = ObservationStore(store_dir=tempfile.mkdtemp(), store_file="observations.json")
        with patch("agent_core.learning.observations.get_observation_store", return_value=empty_obs_store):
            from agent_core.learning.training_readiness import POINT_IN_TIME_NO_DATA, assess_point_in_time_training_readiness

            result = assess_point_in_time_training_readiness()
        self.assertEqual(result["status"], POINT_IN_TIME_NO_DATA)

    def test_never_returns_ready_for_training(self):
        from agent_core.learning.evidence_store import make_evidence_id

        evidence_store = LearningEvidenceStore(store_dir=tempfile.mkdtemp())
        obs_store = ObservationStore(store_dir=tempfile.mkdtemp(), store_file="observations.json")
        # Real causality: observation captured first.
        eid = make_evidence_id("recommendation", "A", "Review X")
        obs_store.record_observation(eid, None, GENERIC, "A", {"why": "x"})
        record = evidence_store.record_observation("recommendation", "A", "Review X", "real")
        evidence_store.record_manual_outcome(record.evidence_id, "md_user", "md", "SUCCESS")

        with (
            patch("agent_core.learning.observations.get_observation_store", return_value=obs_store),
            patch("agent_core.learning.dataset.get_evidence_store", return_value=evidence_store),
            # validate_observations() (called internally, with no explicit
            # store args) falls back to its OWN module-level
            # get_evidence_store() reference — a separate binding from
            # dataset.py's — so it must be patched here too.
            patch("agent_core.learning.validator.get_evidence_store", return_value=evidence_store),
        ):
            from agent_core.learning.training_readiness import (
                POINT_IN_TIME_READY_FOR_TRAINING,
                assess_point_in_time_training_readiness,
            )

            result = assess_point_in_time_training_readiness()
        self.assertNotEqual(result["status"], POINT_IN_TIME_READY_FOR_TRAINING)
        self.assertEqual(result["status"], "THRESHOLD_NOT_DEFINED")


class TestBackwardCompatibility(unittest.TestCase):
    def test_pre_phase30_dataset_example_has_no_observation_and_is_not_training_ready(self):
        evidence_store = LearningEvidenceStore(store_dir=tempfile.mkdtemp())
        obs_store = ObservationStore(store_dir=tempfile.mkdtemp(), store_file="observations.json")
        evidence_store.record_observation("recommendation", "A", "Pre-existing recommendation", "real")

        with (
            patch("agent_core.learning.dataset.get_evidence_store", return_value=evidence_store),
            patch("agent_core.learning.observations.get_observation_store", return_value=obs_store),
        ):
            from agent_core.learning.dataset import NOT_TRAINING_READY, build_learning_dataset

            dataset = build_learning_dataset()
        example = dataset["examples"][0]
        self.assertIsNone(example["canonical_customer_id"])
        self.assertIsNone(example["customer_scope_status"])
        self.assertEqual(example["point_in_time_status"], NOT_TRAINING_READY)


if __name__ == "__main__":
    unittest.main()
