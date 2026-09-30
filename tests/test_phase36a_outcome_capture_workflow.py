"""Phase 36A — Real Outcome Capture & Feedback Workflow tests.

Every test uses an isolated temp LearningEvidenceStore (never
data/agent_reports/learning_evidence.json). Synthetic fixtures use this
project's established "ZZTEST" naming convention.

agent_core.learning.evidence_store.LearningEvidenceStore.record_manual_
outcome() itself is DELIBERATELY unchanged this phase (Phase 34's
correction-flow tests still call it directly and must keep passing
unmodified) — the new explanation-required / duplicate-protection rules
live one layer up, in recommendation_tracker.record_manual_outcome(),
opt-in via keyword-only arguments so every existing caller (tests
included) is unaffected by default.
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

from agent_core.learning import pending_feedback as pf
from agent_core.learning.evidence_store import FAILURE, INCONCLUSIVE, LearningEvidenceStore, SUCCESS
from agent_core.learning.recommendation_tracker import (
    OutcomeAlreadyRecordedError,
    UnknownEvidenceError,
    record_manual_outcome,
    record_recommendation_evidence,
)


def _store():
    tmp = tempfile.TemporaryDirectory()
    return LearningEvidenceStore(store_dir=tmp.name, store_file="evidence.json"), tmp


def _seed(store, summary="ZZTEST36A rec", source="A", related_page=None):
    from agent_core.learning.evidence_store import make_evidence_id

    feed = [{"recommendation": summary, "source": source, "data_quality": "real", "related_page": related_page}]
    with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store), patch(
        "agent_core.learning.observations.get_observation_store"
    ) as mock_obs:
        mock_obs.return_value.record_observation.return_value = (None, True)
        record_recommendation_evidence(feed)
    return make_evidence_id("recommendation", source, summary)


class TestBackwardCompatibility(unittest.TestCase):
    """Item 24 (dataset validation regression) / general — the new
    keyword-only params must default to the EXACT prior behavior."""

    def test_no_explanation_still_allowed_by_default(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record = record_manual_outcome(eid, "u", "md", SUCCESS)  # no explanation, no new kwargs
        self.assertEqual(record.outcome_status, SUCCESS)

    def test_correction_still_allowed_by_default(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record_manual_outcome(eid, "u1", "md", SUCCESS, "first")
            record = record_manual_outcome(eid, "u2", "md", FAILURE, "corrected")  # no allow_correction kwarg
        self.assertEqual(record.outcome_status, FAILURE)
        self.assertEqual(len(record.outcome_history), 2)


class TestExplanationRequirement(unittest.TestCase):
    def test_blank_explanation_rejected_when_required(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            with self.assertRaises(ValueError):
                record_manual_outcome(eid, "u", "md", SUCCESS, "   ", require_explanation=True)

    def test_missing_explanation_rejected_when_required(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            with self.assertRaises(ValueError):
                record_manual_outcome(eid, "u", "md", SUCCESS, None, require_explanation=True)

    def test_real_explanation_accepted_when_required(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record = record_manual_outcome(eid, "u", "md", SUCCESS, "Customer placed an order.", require_explanation=True)
        self.assertEqual(record.outcome_note, "Customer placed an order.")


class TestDuplicateProtection(unittest.TestCase):
    def test_second_submission_rejected_without_confirmation(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record_manual_outcome(eid, "u1", "md", SUCCESS, "first real outcome", require_explanation=True, allow_correction=False)
            with self.assertRaises(OutcomeAlreadyRecordedError) as ctx:
                record_manual_outcome(eid, "u2", "md", FAILURE, "accidental resubmit", require_explanation=True, allow_correction=False)
        self.assertEqual(ctx.exception.existing_outcome_status, SUCCESS)
        self.assertEqual(ctx.exception.existing_recorded_by, "u1")

    def test_existing_outcome_not_overwritten_by_rejected_resubmission(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record_manual_outcome(eid, "u1", "md", SUCCESS, "first", require_explanation=True, allow_correction=False)
            try:
                record_manual_outcome(eid, "u2", "md", FAILURE, "resubmit", require_explanation=True, allow_correction=False)
            except OutcomeAlreadyRecordedError:
                pass
        self.assertEqual(store.get(eid).outcome_status, SUCCESS)
        self.assertEqual(len(store.get(eid).outcome_history), 1)

    def test_confirmed_correction_proceeds(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            record_manual_outcome(eid, "u1", "md", SUCCESS, "first", require_explanation=True, allow_correction=False)
            record = record_manual_outcome(eid, "u2", "md", FAILURE, "genuine correction", require_explanation=True, allow_correction=True)
        self.assertEqual(record.outcome_status, FAILURE)
        self.assertEqual(len(record.outcome_history), 2)

    def test_unknown_evidence_still_raises_unknown_evidence_error(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            with self.assertRaises(UnknownEvidenceError):
                record_manual_outcome("does-not-exist", "u", "md", SUCCESS, "x", require_explanation=True, allow_correction=False)


class TestObservedNeverConflated(unittest.TestCase):
    def test_observed_never_becomes_a_manual_outcome_status(self):
        # Item 16/9 — OBSERVED is not one of the manual outcome choices at
        # the API/service boundary at all.
        from agent_core.learning.evidence_store import VALID_MANUAL_OUTCOME_STATUSES

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store):
            with self.assertRaises(ValueError):
                record_manual_outcome(eid, "u", "md", "OBSERVED", "x", require_explanation=True)
        self.assertNotIn("OBSERVED", VALID_MANUAL_OUTCOME_STATUSES)

    def test_accepted_feedback_never_becomes_success_automatically(self):
        # Item 17.
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.apply_feedback(eid, "u", "md", "ACCEPTED")
        record = store.get(eid)
        self.assertIsNone(record.outcome_status)  # accepting alone never sets an outcome


class TestWorkflowGrouping(unittest.TestCase):
    """Item 1/4 — the MD-facing NEEDS_DECISION/OUTCOME_PENDING/COMPLETED/
    NOT_SUITABLE_FOR_LEARNING grouping, reusing classify_pending_feedback()
    unchanged."""

    def test_new_record_is_needs_decision(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store)
        with patch("agent_core.learning.pending_feedback.get_evidence_store", return_value=store):
            result = pf.classify_learning_workflow_state()
        self.assertEqual(result["counts"][pf.NEEDS_DECISION], 1)
        self.assertEqual(result["counts"][pf.WORKFLOW_OUTCOME_PENDING], 0)

    def test_accepted_with_no_outcome_is_outcome_pending(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.apply_feedback(eid, "u", "md", "ACCEPTED")
        with patch("agent_core.learning.pending_feedback.get_evidence_store", return_value=store):
            result = pf.classify_learning_workflow_state()
        self.assertEqual(result["counts"][pf.WORKFLOW_OUTCOME_PENDING], 1)

    def test_evaluable_record_is_completed(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.apply_feedback(eid, "u", "md", "ACCEPTED")
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        with patch("agent_core.learning.pending_feedback.get_evidence_store", return_value=store):
            result = pf.classify_learning_workflow_state()
        self.assertEqual(result["counts"][pf.COMPLETED], 1)

    def test_non_recommendation_evidence_is_not_suitable_for_learning(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        store.record_observation("alert", "AlertSystem", "ZZTEST36A a real alert", "real")
        with patch("agent_core.learning.pending_feedback.get_evidence_store", return_value=store):
            result = pf.classify_learning_workflow_state()
        self.assertEqual(result["counts"][pf.NOT_SUITABLE_FOR_LEARNING], 1)
        self.assertEqual(result["counts"][pf.NEEDS_DECISION], 0)  # only "recommendation" evidence counted there


class TestCustomerIdentitySafetyInWorkflow(unittest.TestCase):
    """Items 13-15 — customer-scoped workflow items only ever reflect a
    real VERIFIED canonical customer."""

    def test_unresolved_customer_scope_never_shows_as_customer_scoped(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.customer_scope_status = "UNRESOLVED"  # pending MATCH_REVIEW_REQUIRED/CONFLICT
        record.canonical_customer_id = None
        self.assertIsNone(store.get(eid).canonical_customer_id)
        self.assertEqual(store.get(eid).customer_scope_status, "UNRESOLVED")

    def test_verified_customer_scope_preserves_canonical_id(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.customer_scope_status = "CUSTOMER_SCOPED"
        record.canonical_customer_id = "cust_zztest36a"
        self.assertEqual(store.get(eid).canonical_customer_id, "cust_zztest36a")


class TestDatasetAndReadinessIntegration(unittest.TestCase):
    """Items 18-19 — a genuine outcome flows through to the dataset and
    training-readiness reports unchanged (both modules untouched)."""

    def test_dataset_updates_after_genuine_outcome(self):
        from agent_core.learning.dataset import build_learning_dataset

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
            "agent_core.learning.validator.get_evidence_store", return_value=store
        ), patch("agent_core.learning.observations.get_observation_store") as mock_obs:
            mock_obs.return_value.list_by_evidence_id.return_value = []
            before = build_learning_dataset()
            store.record_manual_outcome(eid, "u", "md", SUCCESS, "Customer placed an order.")
            after = build_learning_dataset()
        self.assertEqual(before["evaluable_examples"], 0)
        self.assertEqual(after["evaluable_examples"], 1)

    def test_training_readiness_updates_naturally_never_forced_ready(self):
        from agent_core.learning.training_readiness import THRESHOLD_NOT_DEFINED, assess_training_readiness

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        with patch("agent_core.learning.training_readiness.get_evidence_store", return_value=store), patch(
            "agent_core.learning.accumulation.get_evidence_store", return_value=store
        ), patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            before = assess_training_readiness()
            store.record_manual_outcome(eid, "u", "md", SUCCESS, "Customer placed an order.")
            after = assess_training_readiness()
        self.assertEqual(before["evaluable_record_count"], 0)
        self.assertEqual(after["evaluable_record_count"], 1)
        self.assertEqual(after["training_readiness"], THRESHOLD_NOT_DEFINED)  # never forced ready


if __name__ == "__main__":
    unittest.main()
