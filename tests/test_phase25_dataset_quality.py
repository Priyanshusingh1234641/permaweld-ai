"""Phase 25 — Learning Data Quality & Continuous Intelligence tests.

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


class TestSchemaVersionBackwardCompatibility(unittest.TestCase):
    def test_a_record_written_before_versioning_loads_as_version_1(self):
        """A real Phase 23/24 record on disk has no schema_version key at
        all — from_dict() must treat that as version 1, not fail."""
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        legacy_raw = {
            "evidence_id": "abc",
            "evidence_type": "recommendation",
            "source": "OutstandingAgent",
            "summary": "Review Acme Corp",
            "data_quality": "real",
        }
        record = LearningEvidenceRecord.from_dict(legacy_raw)
        self.assertEqual(record.schema_version, 1)

    def test_a_freshly_written_record_carries_the_current_schema_version(self):
        from agent_core.learning.evidence_store import CURRENT_SCHEMA_VERSION, LearningEvidenceRecord

        record = LearningEvidenceRecord(evidence_id="x", evidence_type="recommendation", source="A", summary="S", data_quality="real")
        self.assertEqual(record.schema_version, CURRENT_SCHEMA_VERSION)

    def test_round_trip_through_the_real_store_preserves_schema_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            orig = _swap_store(tmp)
            try:
                from agent_core.learning.evidence_store import CURRENT_SCHEMA_VERSION
                from agent_core.learning.recommendation_tracker import record_recommendation_evidence
                from agent_core.learning.evidence_store import make_evidence_id, get_evidence_store

                record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
                evidence_id = make_evidence_id("recommendation", "A", "Review X")
                reloaded = get_evidence_store().get(evidence_id)
                self.assertEqual(reloaded.schema_version, CURRENT_SCHEMA_VERSION)
            finally:
                _restore_store(orig)


class TestDatasetValidator(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_a_freshly_written_valid_record_is_healthy(self):
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence
        from agent_core.learning.validator import HEALTHY, validate_dataset

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        result = validate_dataset()
        self.assertEqual(result["total_records"], 1)
        self.assertEqual(result["valid_records"], 1)
        self.assertEqual(result["invalid_records"], 0)
        self.assertEqual(result["data_quality_status"], HEALTHY)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["warnings"], [])

    def test_empty_store_is_healthy_with_zero_records(self):
        from agent_core.learning.validator import HEALTHY, validate_dataset

        result = validate_dataset()
        self.assertEqual(result["total_records"], 0)
        self.assertEqual(result["data_quality_status"], HEALTHY)

    def test_detects_evidence_id_content_mismatch_tamper(self):
        """A record whose evidence_id no longer matches a fresh hash of
        its own (type, source, summary) — as if the JSON were hand-edited
        after the fact — must be flagged INVALID, never silently trusted."""
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.validator import INVALID, validate_dataset

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        evidence_id = make_evidence_id("recommendation", "A", "Review X")
        store = get_evidence_store()
        record = store.get(evidence_id)
        record.summary = "Review Y (tampered after the id was computed)"  # direct mutation, simulating external edit

        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], INVALID)
        self.assertEqual(result["invalid_records"], 1)
        self.assertTrue(any("does not match a fresh hash" in e for e in result["errors"]))

    def test_detects_missing_required_source_field(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store
        from agent_core.learning.validator import INVALID, validate_dataset

        store = get_evidence_store()
        bad = LearningEvidenceRecord(evidence_id="bad1", evidence_type="recommendation", source="", summary="Review X", data_quality="real")
        store._records = {"bad1": bad}  # direct injection — the only way to get a malformed record into the store for this test
        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], INVALID)
        self.assertTrue(any("missing required field 'source'" in e for e in result["errors"]))

    def test_detects_orphaned_feedback_status_mismatch(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store
        from agent_core.learning.validator import WARNING, validate_dataset

        store = get_evidence_store()
        record = LearningEvidenceRecord(
            evidence_id=__import__("agent_core.learning.evidence_store", fromlist=["make_evidence_id"]).make_evidence_id("recommendation", "A", "S"),
            evidence_type="recommendation", source="A", summary="S", data_quality="real",
            feedback_status="ACCEPTED",
            feedback_events=[{"status": "VIEWED", "username": "u", "role": "md", "timestamp": "2026-09-01T00:00:00+00:00"}],
        )
        store._records = {record.evidence_id: record}
        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], WARNING)
        self.assertTrue(any("orphaned feedback" in w for w in result["warnings"]))

    def test_detects_orphaned_outcome_missing_history(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store, make_evidence_id
        from agent_core.learning.validator import WARNING, validate_dataset

        store = get_evidence_store()
        record = LearningEvidenceRecord(
            evidence_id=make_evidence_id("recommendation", "A", "S"),
            evidence_type="recommendation", source="A", summary="S", data_quality="real",
            outcome_status="SUCCESS", outcome_source="human", outcome_history=[],
        )
        store._records = {record.evidence_id: record}
        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], WARNING)
        self.assertTrue(any("orphaned outcome" in w for w in result["warnings"]))

    def test_detects_impossible_timestamp_order(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store, make_evidence_id
        from agent_core.learning.validator import WARNING, validate_dataset

        store = get_evidence_store()
        record = LearningEvidenceRecord(
            evidence_id=make_evidence_id("recommendation", "A", "S"),
            evidence_type="recommendation", source="A", summary="S", data_quality="real",
            first_observed_at="2026-09-05T00:00:00+00:00",
            last_observed_at="2026-09-01T00:00:00+00:00",  # before first_observed_at
        )
        store._records = {record.evidence_id: record}
        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], WARNING)
        self.assertTrue(any("impossible timestamp" in w for w in result["warnings"]))

    def test_unrecognized_category_is_a_warning_not_an_error(self):
        """A new category is a legitimate product change, not corruption
        — must never be treated as INVALID."""
        from agent_core.learning.evidence_store import LearningEvidenceRecord, get_evidence_store, make_evidence_id
        from agent_core.learning.validator import WARNING, validate_dataset

        store = get_evidence_store()
        record = LearningEvidenceRecord(
            evidence_id=make_evidence_id("recommendation", "A", "S"),
            evidence_type="recommendation", source="A", summary="S", data_quality="real", category="brand-new-category",
        )
        store._records = {record.evidence_id: record}
        result = validate_dataset()
        self.assertEqual(result["data_quality_status"], WARNING)
        self.assertEqual(result["invalid_records"], 0)

    def test_never_modifies_the_store_it_inspects(self):
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence
        from agent_core.learning.validator import validate_dataset

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        before = get_evidence_store().list_all()[0].to_dict()
        validate_dataset()
        after = get_evidence_store().list_all()[0].to_dict()
        self.assertEqual(before, after, "validation must be strictly read-only")


class TestTrainingReadinessBlockers(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_empty_store_reports_insufficient_evaluable_records_and_no_automatic_source(self):
        from agent_core.learning.training_readiness import (
            INSUFFICIENT_EVALUABLE_RECORDS,
            NO_AUTOMATIC_OUTCOME_SOURCE,
            THRESHOLD_NOT_DEFINED_BLOCKER,
            assess_training_readiness,
        )

        result = assess_training_readiness()
        self.assertIn(THRESHOLD_NOT_DEFINED_BLOCKER, result["blockers"])
        self.assertIn(INSUFFICIENT_EVALUABLE_RECORDS, result["blockers"])
        self.assertIn(NO_AUTOMATIC_OUTCOME_SOURCE, result["blockers"])
        self.assertEqual(result["outcome_source_breakdown"], {"human": 0, "automatic": 0})
        self.assertEqual(result["evaluable_record_count"], 0)

    def test_one_evaluable_record_reports_insufficient_diversity_not_insufficient_records(self):
        from agent_core.learning.recommendation_tracker import record_feedback, record_manual_outcome, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.training_readiness import (
            INSUFFICIENT_EVALUABLE_RECORDS,
            INSUFFICIENT_OUTCOME_DIVERSITY,
            assess_training_readiness,
        )

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        evidence_id = make_evidence_id("recommendation", "A", "Review X")
        record_feedback(evidence_id, "md_user", "md", "ACCEPTED")
        record_manual_outcome(evidence_id, "md_user", "md", "SUCCESS")

        result = assess_training_readiness()
        self.assertNotIn(INSUFFICIENT_EVALUABLE_RECORDS, result["blockers"])
        self.assertIn(INSUFFICIENT_OUTCOME_DIVERSITY, result["blockers"], "a single-outcome dataset cannot teach correct vs incorrect")
        self.assertEqual(result["outcome_source_breakdown"]["human"], 1)

    def test_two_diverse_evaluable_outcomes_drop_the_diversity_blocker(self):
        from agent_core.learning.recommendation_tracker import record_feedback, record_manual_outcome, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.training_readiness import INSUFFICIENT_OUTCOME_DIVERSITY, assess_training_readiness

        feed = [
            {"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
            {"recommendation": "Review Y", "source": "A", "data_quality": "real", "related_page": "/outstanding"},
        ]
        record_recommendation_evidence(feed)
        id_x = make_evidence_id("recommendation", "A", "Review X")
        id_y = make_evidence_id("recommendation", "A", "Review Y")
        record_feedback(id_x, "md_user", "md", "ACCEPTED")
        record_manual_outcome(id_x, "md_user", "md", "SUCCESS")
        record_feedback(id_y, "md_user", "md", "REJECTED")
        record_manual_outcome(id_y, "md_user", "md", "FAILURE")

        result = assess_training_readiness()
        self.assertNotIn(INSUFFICIENT_OUTCOME_DIVERSITY, result["blockers"])

    def test_data_quality_status_is_embedded_and_matches_the_validator(self):
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence
        from agent_core.learning.training_readiness import assess_training_readiness
        from agent_core.learning.validator import validate_dataset

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        readiness = assess_training_readiness()
        validator_result = validate_dataset()
        self.assertEqual(readiness["data_quality_status"], validator_result["data_quality_status"])
        self.assertEqual(readiness["data_quality_summary"]["total_records"], validator_result["total_records"])

    def test_training_readiness_never_becomes_ready_regardless_of_blockers(self):
        from agent_core.learning.training_readiness import THRESHOLD_NOT_DEFINED, assess_training_readiness

        result = assess_training_readiness()
        self.assertEqual(result["training_readiness"], THRESHOLD_NOT_DEFINED)


class TestDatasetExportFields(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_export_includes_recommendation_type_and_evaluation_timestamp(self):
        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        example = build_learning_dataset()["examples"][0]
        self.assertEqual(example["recommendation_type"], "recommendation")
        self.assertIsNone(example["evaluation_timestamp"], "no outcome has ever been checked yet — must be honestly None, not fabricated")
        self.assertIn("schema_version", example)

    def test_evaluation_timestamp_reflects_a_real_manual_outcome_check(self):
        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.recommendation_tracker import record_feedback, record_manual_outcome, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        record_recommendation_evidence([{"recommendation": "Review X", "source": "A", "data_quality": "real", "related_page": "/outstanding"}])
        evidence_id = make_evidence_id("recommendation", "A", "Review X")
        record_feedback(evidence_id, "md_user", "md", "ACCEPTED")
        record_manual_outcome(evidence_id, "md_user", "md", "SUCCESS")

        example = build_learning_dataset()["examples"][0]
        self.assertIsNotNone(example["evaluation_timestamp"])


if __name__ == "__main__":
    unittest.main()
