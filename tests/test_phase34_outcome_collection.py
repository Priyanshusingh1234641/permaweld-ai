"""Phase 34 — Real Outcome Collection & Learning Dataset Growth tests.

Every test uses an isolated temp LearningEvidenceStore (never
data/agent_reports/learning_evidence.json) and, where a canonical customer
is needed, an isolated temp CustomerIdentityStore — never the real
data/customer_identity store. Synthetic fixtures use this project's
established "ZZTEST" naming convention.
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

from agent_core.learning.automatic_observation import (
    ALREADY_RECORDED,
    NO_RELIABLE_OUTCOME_SOURCE,
    SKIPPED_HUMAN_OUTCOME_EXISTS,
    check_automatic_observation,
    record_automatic_observation_if_new,
    run_automatic_observation_sweep,
)
from agent_core.learning.dataset import build_learning_dataset
from agent_core.learning.evaluation import CORRECT, INCORRECT, INCONCLUSIVE as EVAL_INCONCLUSIVE, evaluate
from agent_core.learning.evidence_store import (
    CUSTOMER_SCOPED,
    FAILURE,
    GENERIC,
    INCONCLUSIVE,
    OBSERVED,
    SUCCESS,
    UNRESOLVED,
    LearningEvidenceStore,
    make_outcome_id,
)
from agent_core.learning.outcome_tracker import check_outcome
from agent_core.learning.recommendation_tracker import record_manual_outcome, record_recommendation_evidence
from agent_core.learning.training_readiness import DIVERSE, NO_EVALUABLE_OUTCOMES, SINGLE_CLASS, _outcome_diversity
from agent_core.learning.validator import validate_dataset


def _store():
    tmp = tempfile.TemporaryDirectory()
    return LearningEvidenceStore(store_dir=tmp.name, store_file="evidence.json"), tmp


def _seed(store, summary="ZZTEST34 Reorder Product A", source="A", category=None, related_page=None):
    from agent_core.learning.evidence_store import make_evidence_id

    feed = [{"recommendation": summary, "source": source, "data_quality": "real", "related_page": related_page or (f"/{category}" if category else None)}]
    with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store), patch(
        "agent_core.learning.observations.get_observation_store"
    ) as mock_obs:
        mock_obs.return_value.record_observation.return_value = (None, True)
        record_recommendation_evidence(feed)
    return make_evidence_id("recommendation", source, summary)


class TestManualOutcomes(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)
        self.evidence_id = _seed(self.store)

    def test_manual_success_outcome(self):
        record = self.store.record_manual_outcome(self.evidence_id, "md_user", "md", SUCCESS, "Customer accepted and ordered.")
        self.assertEqual(record.outcome_status, SUCCESS)
        self.assertEqual(record.outcome_source, "human")
        self.assertEqual(evaluate(record)["status"], CORRECT)

    def test_manual_failure_outcome(self):
        record = self.store.record_manual_outcome(self.evidence_id, "md_user", "md", FAILURE, "Customer rejected.")
        self.assertEqual(record.outcome_status, FAILURE)
        self.assertEqual(evaluate(record)["status"], INCORRECT)

    def test_manual_inconclusive_outcome(self):
        record = self.store.record_manual_outcome(self.evidence_id, "md_user", "md", INCONCLUSIVE, "Could not verify.")
        self.assertEqual(record.outcome_status, INCONCLUSIVE)
        self.assertEqual(evaluate(record)["status"], EVAL_INCONCLUSIVE)

    def test_outcome_provenance(self):
        record = self.store.record_manual_outcome(self.evidence_id, "md_user", "md", SUCCESS, "note")
        entry = record.outcome_history[-1]
        self.assertEqual(entry["username"], "md_user")
        self.assertEqual(entry["role"], "md")
        self.assertIn("timestamp", entry)
        self.assertIn("outcome_id", entry)
        self.assertTrue(entry["outcome_id"].startswith("outcome_"))

    def test_outcome_history_append_only(self):
        self.store.record_manual_outcome(self.evidence_id, "u1", "md", SUCCESS, "first")
        self.store.record_manual_outcome(self.evidence_id, "u2", "md", FAILURE, "corrected")
        record = self.store.get(self.evidence_id)
        self.assertEqual(len(record.outcome_history), 2)
        self.assertEqual(record.outcome_history[0]["outcome_status"], SUCCESS)
        self.assertEqual(record.outcome_history[1]["outcome_status"], FAILURE)
        self.assertEqual(record.outcome_status, FAILURE)  # current reflects latest, history preserves both

    def test_invalid_outcome_rejected(self):
        with self.assertRaises(ValueError):
            self.store.record_manual_outcome(self.evidence_id, "md_user", "md", "MAYBE", "bad")


class TestOutcomeIdAndDuplicateProtection(unittest.TestCase):
    def test_outcome_id_deterministic(self):
        self.assertEqual(make_outcome_id("ev1", "human", "t1"), make_outcome_id("ev1", "human", "t1"))
        self.assertNotEqual(make_outcome_id("ev1", "human", "t1"), make_outcome_id("ev1", "human", "t2"))

    def test_duplicate_outcome_id_detected_by_validator(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        evidence_id = _seed(store)
        record = store.get(evidence_id)
        record.outcome_history.append({"outcome_id": "outcome_dup", "outcome_status": SUCCESS, "source": "human", "timestamp": "2026-01-01T00:00:00+00:00"})
        record.outcome_history.append({"outcome_id": "outcome_dup", "outcome_status": SUCCESS, "source": "human", "timestamp": "2026-01-02T00:00:00+00:00"})
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("duplicate outcome_id" in e for e in result["errors"]))


class TestOrphanAndTimestampValidation(unittest.TestCase):
    def test_orphan_outcome_detected(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        evidence_id = _seed(store)
        record = store.get(evidence_id)
        record.outcome_source = "human"  # set without any outcome_history entry — orphaned
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("orphaned outcome" in w for w in result["warnings"]))

    def test_impossible_timestamp_detected(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        evidence_id = _seed(store)
        record = store.get(evidence_id)
        record.first_observed_at = "2026-06-01T00:00:00+00:00"
        record.outcome_checked_at = "2026-01-01T00:00:00+00:00"  # before first_observed_at — impossible
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("impossible timestamp" in w for w in result["warnings"]))

    def test_synthetic_marker_flagged(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store, summary="ZZTEST34 obviously synthetic recommendation")
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("synthetic-test marker" in w for w in result["warnings"]))


class TestEvidenceFeedbackOutcomeEvaluationLinkage(unittest.TestCase):
    def test_full_chain(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        evidence_id = _seed(store)
        store.apply_feedback(evidence_id, "u1", "md", "ACCEPTED")
        store.record_manual_outcome(evidence_id, "u1", "md", SUCCESS, "worked")
        record = store.get(evidence_id)
        self.assertEqual(record.feedback_status, "ACCEPTED")
        self.assertEqual(record.outcome_status, SUCCESS)
        self.assertEqual(check_outcome(record)["status"], SUCCESS)
        self.assertEqual(evaluate(record)["status"], CORRECT)
        with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
            "agent_core.learning.validator.get_evidence_store", return_value=store
        ), patch("agent_core.learning.observations.get_observation_store") as mock_obs:
            mock_obs.return_value.list_by_evidence_id.return_value = []
            dataset = build_learning_dataset()
        example = next(e for e in dataset["examples"] if e["evidence_id"] == evidence_id)
        self.assertEqual(example["evaluation_status"], CORRECT)
        self.assertIsNotNone(example["outcome_id"])


class TestOutcomeDiversity(unittest.TestCase):
    def test_no_evaluable_outcomes(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store)
        self.assertEqual(_outcome_diversity(store.list_all())["status"], NO_EVALUABLE_OUTCOMES)

    def test_single_class_is_not_diverse(self):
        # Item 11 / Part 13 — 100% SUCCESS must not read as diverse.
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        for i in range(3):
            eid = _seed(store, summary=f"ZZTEST34 rec {i}", source=f"S{i}")
            store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        diversity = _outcome_diversity(store.list_all())
        self.assertEqual(diversity["status"], SINGLE_CLASS)
        self.assertEqual(diversity["distinct_outcome_count"], 1)

    def test_diverse_outcomes(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST34 rec 1", source="S1")
        eid2 = _seed(store, summary="ZZTEST34 rec 2", source="S2")
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        diversity = _outcome_diversity(store.list_all())
        self.assertEqual(diversity["status"], DIVERSE)
        self.assertEqual(diversity["distinct_outcome_count"], 2)


class TestTrainingReadinessRegression(unittest.TestCase):
    def test_threshold_remains_undefined_even_with_diverse_outcomes(self):
        from agent_core.learning.training_readiness import THRESHOLD_NOT_DEFINED, assess_training_readiness

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST34 rec 1", source="S1")
        eid2 = _seed(store, summary="ZZTEST34 rec 2", source="S2")
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        with patch("agent_core.learning.training_readiness.get_evidence_store", return_value=store), patch(
            "agent_core.learning.accumulation.get_evidence_store", return_value=store
        ), patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            readiness = assess_training_readiness()
        self.assertEqual(readiness["training_readiness"], THRESHOLD_NOT_DEFINED)
        self.assertIn("outcome_diversity", readiness)
        self.assertIn("customer_scope_breakdown", readiness)


class TestCustomerScopedAutomaticObservation(unittest.TestCase):
    """Items 13-18 — customer-scoped automatic observation obeys identity
    safety and never fabricates SUCCESS."""

    def _customer_store(self):
        from agent_core.customer_identity.store import CustomerIdentityStore

        tmp = tempfile.TemporaryDirectory()
        return CustomerIdentityStore(store_dir=tmp.name, store_file="store.json"), tmp

    def test_no_reliable_source_for_non_sales_category(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        record = LearningEvidenceRecord(
            evidence_id="ev1", evidence_type="recommendation", source="A", summary="ZZTEST34 outstanding rec",
            data_quality="real", category="outstanding", canonical_customer_id="cust_x", customer_scope_status=CUSTOMER_SCOPED,
            first_observed_at="2026-01-01T00:00:00+00:00",
        )
        result = check_automatic_observation(record)
        self.assertEqual(result["status"], NO_RELIABLE_OUTCOME_SOURCE)

    def test_no_reliable_source_for_unresolved_customer(self):
        # Items 14/15 — MATCH_REVIEW_REQUIRED/CONFLICT are surfaced as
        # UNRESOLVED on the evidence record; never treated as VERIFIED.
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        record = LearningEvidenceRecord(
            evidence_id="ev2", evidence_type="recommendation", source="A", summary="ZZTEST34 sales rec",
            data_quality="real", category="sales", canonical_customer_id=None, customer_scope_status=UNRESOLVED,
            first_observed_at="2026-01-01T00:00:00+00:00",
        )
        result = check_automatic_observation(record)
        self.assertEqual(result["status"], NO_RELIABLE_OUTCOME_SOURCE)
        self.assertIn("VERIFIED", result["reason"])

    def test_no_reliable_source_for_generic_evidence(self):
        from agent_core.learning.evidence_store import LearningEvidenceRecord

        record = LearningEvidenceRecord(
            evidence_id="ev3", evidence_type="recommendation", source="A", summary="ZZTEST34 sales rec",
            data_quality="real", category="sales", canonical_customer_id=None, customer_scope_status=GENERIC,
            first_observed_at="2026-01-01T00:00:00+00:00",
        )
        result = check_automatic_observation(record)
        self.assertEqual(result["status"], NO_RELIABLE_OUTCOME_SOURCE)

    def test_deterministic_observation_where_reliable_source_exists(self):
        # Item 16 — a real VERIFIED, CUSTOMER_SCOPED, sales-category
        # recommendation with a real later SALE event for that exact
        # customer produces OBSERVED, never SUCCESS.
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        identity_store, id_tmp = self._customer_store()
        self.addCleanup(id_tmp.cleanup)
        result = resolve_or_create_canonical_customer("ZZTEST34 CUSTOMER CO", "seed", identity_store)
        cid = result["canonical_customer_id"]

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store, summary="ZZTEST34 reorder rec", source="A", related_page="/sales")
        record = store.get(eid)
        record.canonical_customer_id = cid
        record.customer_scope_status = CUSTOMER_SCOPED
        record.category = "sales"
        record.first_observed_at = "2024-01-01T00:00:00+00:00"

        sale_event = {"event_type": "SALE", "event_date": "2024-02-01", "source": "sales_data.xlsx", "source_reference": "V1", "amount": 1000.0}
        with patch("agent_core.customer_identity.customer_360.build_customer_360", return_value={"historical_activity_timeline": [sale_event]}):
            check = check_automatic_observation(record)
        self.assertEqual(check["status"], OBSERVED)
        # Must explicitly DISCLAIM causation, never assert it.
        self.assertIn("does not establish that the recommendation caused", check["reason"].lower())

        with patch("agent_core.learning.automatic_observation.check_automatic_observation", return_value=check):
            outcome = record_automatic_observation_if_new(eid, store)
        self.assertEqual(outcome["status"], OBSERVED)
        updated = store.get(eid)
        self.assertEqual(updated.outcome_status, OBSERVED)
        self.assertEqual(updated.outcome_source, "automatic")
        self.assertEqual(evaluate(updated)["status"], OBSERVED)  # never CORRECT/INCORRECT

    def test_duplicate_automatic_observation_protection(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        fixed_check = {"status": OBSERVED, "reason": "real event", "trigger_reference": "SALE|src|ref|2024-02-01"}
        with patch("agent_core.learning.automatic_observation.check_automatic_observation", return_value=fixed_check):
            first = record_automatic_observation_if_new(eid, store)
            second = record_automatic_observation_if_new(eid, store)
        self.assertEqual(first["status"], OBSERVED)
        self.assertEqual(second["status"], ALREADY_RECORDED)
        self.assertEqual(len(store.get(eid).outcome_history), 1)  # not duplicated

    def test_automatic_never_overwrites_human_outcome(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "md_user", "md", SUCCESS, "human said so")
        fixed_check = {"status": OBSERVED, "reason": "real event", "trigger_reference": "SALE|src|ref|2024-02-01"}
        with patch("agent_core.learning.automatic_observation.check_automatic_observation", return_value=fixed_check):
            result = record_automatic_observation_if_new(eid, store)
        self.assertEqual(result["status"], SKIPPED_HUMAN_OUTCOME_EXISTS)
        self.assertEqual(store.get(eid).outcome_status, SUCCESS)  # unchanged

    def test_store_level_guard_also_rejects_overwrite(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "md_user", "md", SUCCESS, "human said so")
        with self.assertRaises(ValueError):
            store.record_automatic_observation(eid, "note", "trigger")

    def test_no_fabricated_success(self):
        # Item 18 — the automatic path can NEVER write SUCCESS/FAILURE.
        from agent_core.learning.evidence_store import VALID_AUTOMATIC_OUTCOME_STATUSES

        self.assertEqual(VALID_AUTOMATIC_OUTCOME_STATUSES, {OBSERVED})
        self.assertNotIn(SUCCESS, VALID_AUTOMATIC_OUTCOME_STATUSES)
        self.assertNotIn(FAILURE, VALID_AUTOMATIC_OUTCOME_STATUSES)

    def test_sweep_reports_no_reliable_source_when_nothing_qualifies(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store)  # GENERIC scope, no category — never qualifies
        result = run_automatic_observation_sweep(store)
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["counts"][NO_RELIABLE_OUTCOME_SOURCE], 1)
        self.assertEqual(result["counts"][OBSERVED], 0)


class TestNoSyntheticInProductionAndDeterminism(unittest.TestCase):
    def test_dataset_is_deterministic_across_two_calls(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
            "agent_core.learning.validator.get_evidence_store", return_value=store
        ), patch("agent_core.learning.observations.get_observation_store") as mock_obs:
            mock_obs.return_value.list_by_evidence_id.return_value = []
            first = build_learning_dataset()
            second = build_learning_dataset()
        # generated_at legitimately differs call-to-call; every other field must be identical.
        first.pop("generated_at")
        second.pop("generated_at")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
