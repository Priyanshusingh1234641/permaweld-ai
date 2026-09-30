"""Phase 24 — Real Feedback & Outcome Learning tests.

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


class TestManualOutcome(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def _seed_evidence(self, category="unmapped-category"):
        from agent_core.learning.recommendation_tracker import record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        feed = [{"recommendation": "Review Acme Corp", "source": "SomeAgent", "data_quality": "real", "related_page": f"/{category}"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "SomeAgent", "Review Acme Corp")
        record_feedback(evidence_id, "md_user", "md", "ACCEPTED")
        return evidence_id

    def test_record_manual_outcome_success(self):
        from agent_core.learning.recommendation_tracker import record_manual_outcome
        from agent_core.learning.evidence_store import get_evidence_store

        evidence_id = self._seed_evidence()
        record = record_manual_outcome(evidence_id, "md_user", "md", "SUCCESS", "Customer paid in full.")

        self.assertEqual(record.outcome_status, "SUCCESS")
        self.assertEqual(record.outcome_source, "human")
        self.assertEqual(record.outcome_recorded_by, "md_user")
        self.assertEqual(record.outcome_note, "Customer paid in full.")
        self.assertEqual(len(record.outcome_history), 1)

        reloaded = get_evidence_store().get(evidence_id)
        self.assertEqual(reloaded.outcome_status, "SUCCESS")

    def test_record_manual_outcome_rejects_invalid_status(self):
        from agent_core.learning.recommendation_tracker import record_manual_outcome

        evidence_id = self._seed_evidence()
        with self.assertRaises(ValueError):
            record_manual_outcome(evidence_id, "md_user", "md", "MAYBE")

    def test_record_manual_outcome_on_unknown_id_raises(self):
        from agent_core.learning.recommendation_tracker import UnknownEvidenceError, record_manual_outcome

        with self.assertRaises(UnknownEvidenceError):
            record_manual_outcome("does-not-exist", "md_user", "md", "SUCCESS")

    def test_repeated_manual_outcomes_preserve_full_history_not_just_the_latest(self):
        from agent_core.learning.recommendation_tracker import record_manual_outcome

        evidence_id = self._seed_evidence()
        record_manual_outcome(evidence_id, "md_user", "md", "INCONCLUSIVE", "Too early to tell.")
        record = record_manual_outcome(evidence_id, "md_user", "md", "SUCCESS", "Confirmed later.")

        self.assertEqual(record.outcome_status, "SUCCESS", "the CURRENT status reflects the latest entry")
        self.assertEqual(len(record.outcome_history), 2, "but both entries must remain in history — never overwritten")
        self.assertEqual(record.outcome_history[0]["outcome_status"], "INCONCLUSIVE")
        self.assertEqual(record.outcome_history[1]["outcome_status"], "SUCCESS")

    def test_manual_outcome_persists_across_a_fresh_store_instance(self):
        from agent_core.learning.evidence_store import LearningEvidenceStore
        from agent_core.learning.recommendation_tracker import record_manual_outcome

        evidence_id = self._seed_evidence()
        record_manual_outcome(evidence_id, "md_user", "md", "FAILURE", "Did not work out.")

        fresh_store = LearningEvidenceStore(store_dir=self._tmp.name)
        reloaded = fresh_store.get(evidence_id)
        self.assertEqual(reloaded.outcome_status, "FAILURE")
        self.assertEqual(reloaded.outcome_source, "human")
        self.assertEqual(len(reloaded.outcome_history), 1)


class TestOutcomeTrackerHonorsManualOutcome(unittest.TestCase):
    def test_check_outcome_returns_the_real_manual_outcome_for_outstanding(self):
        """Even the 'always INSUFFICIENT_DATA' outstanding category must
        defer to a real human-recorded outcome — a human's real statement
        of fact outranks the 'no automatic data source' default."""
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.outcome_tracker import check_outcome

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding",
            feedback_status="ACCEPTED", outcome_status="SUCCESS", outcome_source="human",
            outcome_recorded_by="md_user",
        )
        result = check_outcome(record)
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["source"], "human")

    def test_check_outcome_still_insufficient_data_without_a_manual_entry(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.outcome_tracker import INSUFFICIENT_DATA, check_outcome

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding", feedback_status="ACCEPTED",
        )
        self.assertEqual(check_outcome(record)["status"], INSUFFICIENT_DATA)

    def test_quotation_category_reports_insufficient_data(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.outcome_tracker import INSUFFICIENT_DATA, check_outcome

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="QuotationAgent",
            summary="Review Quote Q-1", data_quality="real", category="quotation", feedback_status="ACCEPTED",
        )
        result = check_outcome(record)
        self.assertEqual(result["status"], INSUFFICIENT_DATA)
        self.assertIn("quote_log", result["reason"])


class TestEvaluationWithManualOutcome(unittest.TestCase):
    def test_manual_success_evaluates_as_correct(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.evaluation import CORRECT, evaluate

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding",
            feedback_status="ACCEPTED", outcome_status="SUCCESS", outcome_source="human",
        )
        self.assertEqual(evaluate(record)["status"], CORRECT)

    def test_manual_failure_evaluates_as_incorrect(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.evaluation import INCORRECT, evaluate

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding",
            feedback_status="REJECTED", outcome_status="FAILURE", outcome_source="human",
        )
        self.assertEqual(evaluate(record)["status"], INCORRECT)

    def test_manual_inconclusive_evaluates_as_inconclusive(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.evaluation import INCONCLUSIVE, evaluate

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding",
            feedback_status="ACCEPTED", outcome_status="INCONCLUSIVE", outcome_source="human",
        )
        self.assertEqual(evaluate(record)["status"], INCONCLUSIVE)

    def test_acceptance_alone_never_evaluates_as_correct(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord
        from agent_core.learning.evaluation import CORRECT, evaluate

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding", feedback_status="ACCEPTED",
        )
        self.assertNotEqual(evaluate(record)["status"], CORRECT)


class TestTrainingReadinessEvaluableFix(unittest.TestCase):
    """Phase 24 bug fix: OUTCOME_PENDING was incorrectly counted as
    'evaluable' in Phase 23 — a record with real feedback but no real
    outcome is not ready for evaluation just because it isn't
    INSUFFICIENT_DATA."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_accepted_recommendation_with_no_outcome_is_not_evaluable(self):
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.recommendation_tracker import record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.training_readiness import COLLECTING_DATA, assess_training_readiness

        feed = [{"recommendation": "Review X", "source": "SomeAgent", "data_quality": "real", "related_page": "/unmapped-category"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "SomeAgent", "Review X")
        record_feedback(evidence_id, "md_user", "md", "ACCEPTED")  # -> OUTCOME_PENDING, not evaluable

        result = assess_training_readiness()
        self.assertEqual(result["recommendations"]["overall"]["status"], COLLECTING_DATA)
        self.assertEqual(result["recommendations"]["overall"]["evaluable_count"], 0)

    def test_a_real_manual_outcome_makes_the_record_evaluable(self):
        from agent_core.learning.recommendation_tracker import (
            record_feedback,
            record_manual_outcome,
            record_recommendation_evidence,
        )
        from agent_core.learning.evidence_store import make_evidence_id
        from agent_core.learning.training_readiness import READY_FOR_EVALUATION, THRESHOLD_NOT_DEFINED, assess_training_readiness

        feed = [{"recommendation": "Review X", "source": "SomeAgent", "data_quality": "real", "related_page": "/unmapped-category"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "SomeAgent", "Review X")
        record_feedback(evidence_id, "md_user", "md", "ACCEPTED")
        record_manual_outcome(evidence_id, "md_user", "md", "SUCCESS", "Confirmed.")

        result = assess_training_readiness()
        self.assertEqual(result["recommendations"]["overall"]["status"], READY_FOR_EVALUATION)
        self.assertEqual(result["recommendations"]["overall"]["evaluable_count"], 1)
        # Even with a real evaluable pair, training readiness itself never
        # becomes anything but THRESHOLD_NOT_DEFINED — no threshold exists.
        self.assertEqual(result["training_readiness"], THRESHOLD_NOT_DEFINED)


class TestLearningDataset(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._orig = _swap_store(self._tmp.name)
        self.addCleanup(lambda: _restore_store(self._orig))

    def test_dataset_preserves_all_required_fields(self):
        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        feed = [{"recommendation": "Review Acme Corp", "source": "OutstandingAgent", "data_quality": "derived", "severity": "high", "related_page": "/outstanding"}]
        record_recommendation_evidence(feed)

        dataset = build_learning_dataset()
        self.assertEqual(dataset["total_examples"], 1)
        example = dataset["examples"][0]
        for field in ("source", "category", "timestamp", "severity", "data_quality", "feedback_status", "outcome_status", "evaluation_status"):
            self.assertIn(field, example)
        self.assertEqual(example["severity"], "high")
        self.assertEqual(example["evaluation_status"], "INSUFFICIENT_DATA")

    def test_dataset_never_duplicates_a_business_calculation(self):
        """The dataset must never contain a raw business figure (e.g. a
        rupee amount) — only the recommendation's own summary/reference
        fields, matching the evidence store's own no-duplication rule."""
        from agent_core.learning.dataset import build_learning_dataset
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        feed = [{"recommendation": "Review Acme Corp", "source": "OutstandingAgent", "data_quality": "real", "related_page": "/outstanding"}]
        record_recommendation_evidence(feed)
        example = build_learning_dataset()["examples"][0]
        self.assertNotIn("total_outstanding", example)
        self.assertNotIn("amount", example)


if __name__ == "__main__":
    unittest.main()
