"""Phase 26 — Continuous Learning Operations & Data Accumulation tests.

Uses a real temporary store directory for every test, never the real
data/agent_reports/. No test reads or writes any real business data.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _swap_store(tmp_dir: str):
    import agent_core.learning.evidence_store as es
    import agent_core.learning.observations as obs

    orig = es._STORE
    es._STORE = es.LearningEvidenceStore(store_dir=tmp_dir)
    # Phase 30 — record_recommendation_evidence() now also captures a
    # point-in-time observation per item; swapped here too so these tests
    # never write into the real data/learning_observations/.
    orig_obs = obs._STORE
    obs._STORE = obs.ObservationStore(store_dir=tmp_dir, store_file="observations.json")
    return (orig, orig_obs)


def _restore_store(orig):
    import agent_core.learning.evidence_store as es
    import agent_core.learning.observations as obs

    orig_evidence, orig_obs = orig
    es._STORE = orig_evidence
    obs._STORE = orig_obs


class TestAccumulationStatus(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_empty_store_reports_zero_counts_and_data_not_available_timestamps(self):
        from agent_core.learning.accumulation import DATA_NOT_AVAILABLE, assess_accumulation_status

        result = assess_accumulation_status()
        self.assertEqual(result["total_evidence_records"], 0)
        self.assertEqual(result["total_feedback_records"], 0)
        self.assertEqual(result["pending_feedback_records"], 0)
        self.assertEqual(result["first_evidence_at"], DATA_NOT_AVAILABLE)
        self.assertEqual(result["latest_evidence_at"], DATA_NOT_AVAILABLE)
        self.assertEqual(result["latest_feedback_at"], DATA_NOT_AVAILABLE)
        self.assertEqual(result["latest_outcome_at"], DATA_NOT_AVAILABLE)

    def test_real_counts_after_a_full_recommendation_lifecycle(self):
        from agent_core.learning.accumulation import DATA_NOT_AVAILABLE, assess_accumulation_status
        from agent_core.learning.recommendation_tracker import (
            mark_viewed,
            record_feedback,
            record_manual_outcome,
            record_recommendation_evidence,
        )
        from agent_core.learning.evidence_store import make_evidence_id

        feed = [
            {"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
            {"recommendation": "Review Y", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
        ]
        record_recommendation_evidence(feed)
        id_x = make_evidence_id("recommendation", "A", "Review X")
        id_y = make_evidence_id("recommendation", "A", "Review Y")
        mark_viewed(id_x, "u", "md")
        record_feedback(id_x, "u", "md", "ACCEPTED")
        record_manual_outcome(id_x, "u", "md", "SUCCESS")
        # id_y stays NEW — real pending case.

        result = assess_accumulation_status()
        self.assertEqual(result["total_evidence_records"], 2)
        self.assertEqual(result["accepted_records"], 1)
        self.assertEqual(result["pending_feedback_records"], 1)
        self.assertEqual(result["total_outcomes"], 1)
        self.assertEqual(result["evaluable_records"], 1)
        self.assertEqual(result["human_outcomes"], 1)
        self.assertEqual(result["automatic_outcomes"], 0)
        self.assertNotEqual(result["first_evidence_at"], DATA_NOT_AVAILABLE)
        self.assertNotEqual(result["latest_feedback_at"], DATA_NOT_AVAILABLE)
        self.assertNotEqual(result["latest_outcome_at"], DATA_NOT_AVAILABLE)

    def test_never_invents_a_timestamp_for_a_record_with_no_feedback_or_outcome(self):
        from agent_core.learning.accumulation import DATA_NOT_AVAILABLE, assess_accumulation_status
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        result = assess_accumulation_status()
        self.assertEqual(result["latest_feedback_at"], DATA_NOT_AVAILABLE)
        self.assertEqual(result["latest_outcome_at"], DATA_NOT_AVAILABLE)
        self.assertNotEqual(result["first_evidence_at"], DATA_NOT_AVAILABLE, "evidence itself was genuinely observed")


class TestLifecycleHealth(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_recommendation_lifecycle_and_outcome_states_are_kept_separate(self):
        from agent_core.learning.accumulation import assess_lifecycle_health
        from agent_core.learning.recommendation_tracker import record_feedback, record_manual_outcome, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        evidence_id = make_evidence_id("recommendation", "A", "Review X")
        record_feedback(evidence_id, "u", "md", "ACCEPTED")
        record_manual_outcome(evidence_id, "u", "md", "SUCCESS")

        result = assess_lifecycle_health()
        self.assertEqual(result["recommendation_lifecycle"]["ACCEPTED"], 1)
        self.assertEqual(result["recommendation_lifecycle"]["NEW"], 0)
        self.assertEqual(result["outcome_states"]["SUCCESS"], 1)
        self.assertEqual(result["outcome_states"]["FAILURE"], 0)
        # The two dicts must never be merged into one count.
        self.assertIn("recommendation_lifecycle", result)
        self.assertIn("outcome_states", result)
        self.assertNotEqual(result["recommendation_lifecycle"], result["outcome_states"])

    def test_empty_store_reports_all_zero_lifecycle_counts(self):
        from agent_core.learning.accumulation import assess_lifecycle_health

        result = assess_lifecycle_health()
        self.assertEqual(sum(result["recommendation_lifecycle"].values()), 0)
        self.assertEqual(sum(result["outcome_states"].values()), 0)


class TestPendingFeedback(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_classifies_new_record_as_pending_feedback(self):
        from agent_core.learning.pending_feedback import PENDING_FEEDBACK, classify_pending_feedback
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        result = classify_pending_feedback()
        self.assertEqual(result["records"][0]["status"], PENDING_FEEDBACK)
        self.assertEqual(result["counts"][PENDING_FEEDBACK], 1)

    def test_classifies_viewed_record_as_viewed_no_decision(self):
        from agent_core.learning.pending_feedback import VIEWED_NO_DECISION, classify_pending_feedback
        from agent_core.learning.recommendation_tracker import mark_viewed, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        mark_viewed(make_evidence_id("recommendation", "A", "Review X"), "u", "md")
        result = classify_pending_feedback()
        self.assertEqual(result["records"][0]["status"], VIEWED_NO_DECISION)

    def test_classifies_accepted_with_no_outcome_as_outcome_pending(self):
        from agent_core.learning.pending_feedback import OUTCOME_PENDING, classify_pending_feedback
        from agent_core.learning.recommendation_tracker import record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        record_feedback(make_evidence_id("recommendation", "A", "Review X"), "u", "md", "ACCEPTED")
        result = classify_pending_feedback()
        self.assertEqual(result["records"][0]["status"], OUTCOME_PENDING)

    def test_classifies_accepted_with_a_real_outcome_as_complete(self):
        from agent_core.learning.pending_feedback import COMPLETE, classify_pending_feedback
        from agent_core.learning.recommendation_tracker import record_feedback, record_manual_outcome, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        evidence_id = make_evidence_id("recommendation", "A", "Review X")
        record_feedback(evidence_id, "u", "md", "ACCEPTED")
        record_manual_outcome(evidence_id, "u", "md", "SUCCESS")
        result = classify_pending_feedback()
        self.assertEqual(result["records"][0]["status"], COMPLETE)

    def test_never_reclassifies_based_on_elapsed_time(self):
        """A record's classification must depend only on its real lifecycle
        state fields, never on how long ago first_observed_at was — there
        is no approved staleness threshold, so none must be applied."""
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store
        from agent_core.learning.pending_feedback import PENDING_FEEDBACK, classify_pending_feedback

        ancient = LearningEvidenceRecord(
            evidence_id="old1", evidence_type="recommendation", source="A", summary="Ancient",
            data_quality="real", first_observed_at="2020-01-01T00:00:00+00:00", last_observed_at="2020-01-01T00:00:00+00:00",
        )
        get_evidence_store()._records = {"old1": ancient}
        result = classify_pending_feedback()
        self.assertEqual(result["records"][0]["status"], PENDING_FEEDBACK, "still just PENDING_FEEDBACK, never auto-expired")

    def test_counts_sum_to_total_records(self):
        from agent_core.learning.pending_feedback import classify_pending_feedback
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        record_recommendation_evidence(
            [
                {"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
                {"recommendation": "Review Y", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
            ]
        )
        result = classify_pending_feedback()
        self.assertEqual(sum(result["counts"].values()), result["total_records"])


class TestValidatorTimestamp(unittest.TestCase):
    def test_validate_dataset_includes_a_real_validated_at(self):
        from agent_core.learning.validator import validate_dataset
        from datetime import datetime

        result = validate_dataset()
        self.assertIn("validated_at", result)
        datetime.fromisoformat(result["validated_at"])  # must be a real, parseable ISO timestamp


class TestDatasetExportMetadata(unittest.TestCase):
    """Phase 26, Part 9 — export-readiness metadata added to the existing
    dataset response. Reuses the Dataset Quality Validator's real status
    rather than recomputing it a second time."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_dataset_carries_real_generated_at_schema_version_and_quality_status(self):
        from datetime import datetime

        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.evidence_store import CURRENT_SCHEMA_VERSION

        result = build_learning_dataset()
        datetime.fromisoformat(result["generated_at"])  # must be a real, parseable timestamp
        self.assertEqual(result["schema_version"], CURRENT_SCHEMA_VERSION)
        self.assertEqual(result["data_quality_status"], "HEALTHY")  # empty store has no errors/warnings

    def test_dataset_quality_status_matches_the_validator_exactly(self):
        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store
        from agent_core.learning.validator import validate_dataset

        broken = LearningEvidenceRecord(
            evidence_id="bad1", evidence_type="recommendation", source="", summary="No source",
            data_quality="real", first_observed_at="2026-01-01T00:00:00+00:00", last_observed_at="2026-01-01T00:00:00+00:00",
        )
        get_evidence_store()._records = {"bad1": broken}

        dataset_result = build_learning_dataset()
        validator_result = validate_dataset("recommendation")
        self.assertEqual(dataset_result["data_quality_status"], validator_result["data_quality_status"])
        self.assertEqual(dataset_result["data_quality_status"], "INVALID")


class TestTrainingReadinessCollectionStatus(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_empty_store_reports_all_collection_inactive(self):
        from agent_core.learning.training_readiness import assess_training_readiness

        result = assess_training_readiness()
        self.assertFalse(result["collection_status"]["evidence_collection_active"])
        self.assertFalse(result["collection_status"]["feedback_collection_active"])
        self.assertFalse(result["collection_status"]["outcome_collection_active"])

    def test_quotation_category_appears_honestly_at_zero(self):
        from agent_core.learning.training_readiness import NOT_READY, assess_training_readiness

        result = assess_training_readiness()
        self.assertIn("quotation", result["recommendations"]["by_category"])
        self.assertEqual(result["recommendations"]["by_category"]["quotation"]["status"], NOT_READY)
        self.assertEqual(result["recommendations"]["by_category"]["quotation"]["evidence_count"], 0)

    def test_real_evidence_and_feedback_flip_the_flags_true(self):
        from agent_core.learning.recommendation_tracker import record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.training_readiness import assess_training_readiness

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        record_feedback(make_evidence_id("recommendation", "A", "Review X"), "u", "md", "ACCEPTED")

        result = assess_training_readiness()
        self.assertTrue(result["collection_status"]["evidence_collection_active"])
        self.assertTrue(result["collection_status"]["feedback_collection_active"])
        self.assertFalse(result["collection_status"]["outcome_collection_active"], "no outcome was recorded yet")


if __name__ == "__main__":
    unittest.main()
