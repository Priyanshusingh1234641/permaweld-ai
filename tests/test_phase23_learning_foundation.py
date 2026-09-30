"""Phase 23 — Continuous Learning Foundation tests.

Uses a real temporary store directory for every test (never the real
data/agent_reports/), matching kill_switch.py's/alert_acknowledgement_
store.py's own existing test convention. No test reads or writes any real
business data — every recommendation-like item used here is a literal
dict constructed in the test, not a live agent call.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestLearningEvidenceStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self):
        from agent_core.learning.evidence_store import LearningEvidenceStore

        return LearningEvidenceStore(store_dir=self._tmp.name)

    def test_records_new_evidence(self):
        store = self._store()
        record = store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")
        self.assertEqual(record.observation_count, 1)
        self.assertEqual(record.feedback_status, "NEW")
        self.assertEqual(len(store.list_all()), 1)

    def test_same_evidence_observed_twice_deduplicates(self):
        store = self._store()
        first = store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")
        second = store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")
        self.assertEqual(first.evidence_id, second.evidence_id)
        self.assertEqual(second.observation_count, 2)
        self.assertEqual(len(store.list_all()), 1, "must not create a duplicate record for the same evidence")

    def test_different_summary_creates_a_new_record(self):
        store = self._store()
        store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")
        store.record_observation("recommendation", "OutstandingAgent", "Review Beta Corp", "real", "outstanding")
        self.assertEqual(len(store.list_all()), 2)

    def test_persists_across_a_fresh_store_instance(self):
        from agent_core.learning.evidence_store import LearningEvidenceStore

        store1 = LearningEvidenceStore(store_dir=self._tmp.name)
        record = store1.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")

        store2 = LearningEvidenceStore(store_dir=self._tmp.name)
        reloaded = store2.get(record.evidence_id)
        self.assertIsNotNone(reloaded, "evidence must survive a restart (a fresh store instance)")
        self.assertEqual(reloaded.summary, "Review Acme Corp")

    def test_apply_feedback_rejects_invalid_status(self):
        store = self._store()
        record = store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")
        with self.assertRaises(ValueError):
            store.apply_feedback(record.evidence_id, "md_user", "md", "SUCCESS")

    def test_apply_feedback_on_unknown_id_raises(self):
        store = self._store()
        with self.assertRaises(KeyError):
            store.apply_feedback("does-not-exist", "md_user", "md", "VIEWED")


class TestRecommendationTracker(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        import agent_core.learning.evidence_store as es

        self._orig_store = es._STORE
        es._STORE = es.LearningEvidenceStore(store_dir=self._tmp.name)
        self.addCleanup(self._restore_store)

        # Phase 30 — record_recommendation_evidence() now also captures a
        # point-in-time observation per item; isolate that store the same
        # way, so this test never writes into the real
        # data/learning_observations/.
        import agent_core.learning.observations as obs

        self._orig_obs_store = obs._STORE
        obs._STORE = obs.ObservationStore(store_dir=self._tmp.name, store_file="observations.json")
        self.addCleanup(self._restore_obs_store)

    def _restore_store(self):
        import agent_core.learning.evidence_store as es

        es._STORE = self._orig_store

    def _restore_obs_store(self):
        import agent_core.learning.observations as obs

        obs._STORE = self._orig_obs_store

    def test_records_real_recommendation_feed_items(self):
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        feed = [
            {"recommendation": "Review Acme Corp", "source": "OutstandingAgent (collection_priority)", "data_quality": "derived", "related_page": "/outstanding"},
            {"recommendation": "Review stock for Widget X", "source": "InventoryAgent (reorder_recommendations)", "data_quality": "derived", "related_page": "/stock-intelligence"},
        ]
        result = record_recommendation_evidence(feed)
        self.assertEqual(result["recommendations_observed"], 2)
        self.assertEqual(result["total_recommendation_evidence"], 2)

    def test_skips_malformed_items_without_recommendation_or_source(self):
        from agent_core.learning.recommendation_tracker import record_recommendation_evidence

        result = record_recommendation_evidence([{"data_quality": "real"}])
        self.assertEqual(result["recommendations_observed"], 0)

    def test_mark_viewed_then_feedback_lifecycle(self):
        from agent_core.learning.recommendation_tracker import mark_viewed, record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        feed = [{"recommendation": "Review Acme Corp", "source": "OutstandingAgent", "data_quality": "real", "related_page": "/outstanding"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "OutstandingAgent", "Review Acme Corp")

        viewed = mark_viewed(evidence_id, "md_user", "md")
        self.assertEqual(viewed.feedback_status, "VIEWED")

        accepted = record_feedback(evidence_id, "md_user", "md", "ACCEPTED")
        self.assertEqual(accepted.feedback_status, "ACCEPTED")

    def test_mark_viewed_never_regresses_a_real_decision(self):
        from agent_core.learning.recommendation_tracker import mark_viewed, record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        feed = [{"recommendation": "Review Acme Corp", "source": "OutstandingAgent", "data_quality": "real", "related_page": "/outstanding"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "OutstandingAgent", "Review Acme Corp")
        record_feedback(evidence_id, "md_user", "md", "REJECTED")

        result = mark_viewed(evidence_id, "md_user", "md")
        self.assertEqual(result.feedback_status, "REJECTED", "a later view must not erase a real prior decision")

    def test_unknown_evidence_id_raises(self):
        from agent_core.learning.recommendation_tracker import UnknownEvidenceError, mark_viewed

        with self.assertRaises(UnknownEvidenceError):
            mark_viewed("does-not-exist", "md_user", "md")

    def test_record_feedback_rejects_invalid_decision(self):
        from agent_core.learning.recommendation_tracker import record_feedback, record_recommendation_evidence
        from agent_core.learning.evidence_store import make_evidence_id

        feed = [{"recommendation": "Review Acme Corp", "source": "OutstandingAgent", "data_quality": "real", "related_page": "/outstanding"}]
        record_recommendation_evidence(feed)
        evidence_id = make_evidence_id("recommendation", "OutstandingAgent", "Review Acme Corp")
        with self.assertRaises(ValueError):
            record_feedback(evidence_id, "md_user", "md", "MAYBE")


class TestOutcomeTracker(unittest.TestCase):
    def _record(self, category="outstanding", feedback_status="NEW"):
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        return LearningEvidenceRecord(
            evidence_id="x",
            evidence_type="recommendation",
            source="OutstandingAgent",
            summary="Review Acme Corp",
            data_quality="real",
            category=category,
            feedback_status=feedback_status,
        )

    def test_outstanding_category_is_always_insufficient_data(self):
        from agent_core.learning.outcome_tracker import INSUFFICIENT_DATA, check_outcome

        result = check_outcome(self._record(category="outstanding", feedback_status="ACCEPTED"))
        self.assertEqual(result["status"], INSUFFICIENT_DATA)
        self.assertIn("payment", result["reason"].lower())

    def test_new_recommendation_with_no_feedback_is_insufficient_data(self):
        from agent_core.learning.outcome_tracker import INSUFFICIENT_DATA, check_outcome

        result = check_outcome(self._record(category="unmapped-category", feedback_status="NEW"))
        self.assertEqual(result["status"], INSUFFICIENT_DATA)

    def test_accepted_recommendation_in_an_unmapped_category_is_pending_not_fabricated(self):
        from agent_core.learning.outcome_tracker import OUTCOME_PENDING, check_outcome

        result = check_outcome(self._record(category="unmapped-category", feedback_status="ACCEPTED"))
        self.assertEqual(result["status"], OUTCOME_PENDING)


class TestEvaluation(unittest.TestCase):
    def test_evaluate_never_returns_correct_without_real_outcome_data(self):
        from agent_core.learning.evaluation import evaluate
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="OutstandingAgent",
            summary="Review Acme Corp", data_quality="real", category="outstanding", feedback_status="ACCEPTED",
        )
        result = evaluate(record)
        self.assertNotIn(result["status"], ("CORRECT", "INCORRECT", "PARTIALLY_CORRECT"))


class TestTrainingReadiness(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        import agent_core.learning.evidence_store as es

        self._orig_store = es._STORE
        es._STORE = es.LearningEvidenceStore(store_dir=self._tmp.name)
        self.addCleanup(self._restore_store)

    def _restore_store(self):
        import agent_core.learning.evidence_store as es

        es._STORE = self._orig_store

    def test_empty_store_reports_not_ready_everywhere(self):
        from agent_core.learning.training_readiness import NOT_READY, assess_training_readiness

        result = assess_training_readiness()
        self.assertEqual(result["recommendations"]["overall"]["status"], NOT_READY)
        self.assertEqual(result["predictions"]["status"], NOT_READY)

    def test_never_reports_ready_for_training(self):
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.training_readiness import THRESHOLD_NOT_DEFINED, assess_training_readiness

        store = get_evidence_store()
        for i in range(100):
            store.record_observation("recommendation", "OutstandingAgent", f"Review Client {i}", "real", "outstanding")

        result = assess_training_readiness()
        self.assertEqual(result["training_readiness"], THRESHOLD_NOT_DEFINED, "must never invent a training-ready threshold, regardless of record count")

    def test_recommendations_with_data_report_collecting_not_ready_for_evaluation(self):
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.training_readiness import COLLECTING_DATA, assess_training_readiness

        store = get_evidence_store()
        store.record_observation("recommendation", "OutstandingAgent", "Review Acme Corp", "real", "outstanding")

        result = assess_training_readiness()
        # outstanding category is always INSUFFICIENT_DATA per outcome_tracker, so never evaluable
        self.assertEqual(result["recommendations"]["by_category"]["outstanding"]["status"], COLLECTING_DATA)


if __name__ == "__main__":
    unittest.main()
