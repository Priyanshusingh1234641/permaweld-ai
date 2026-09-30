"""Phase 35 — Learning Dataset Expansion & Training Readiness tests.

Every test uses an isolated temp LearningEvidenceStore (never
data/agent_reports/learning_evidence.json) and, where needed, an isolated
temp CustomerIdentityStore (never data/customer_identity). Synthetic
fixtures use this project's established "ZZTEST" naming convention.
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

from agent_core.learning import dataset_readiness as dr
from agent_core.learning.evidence_store import FAILURE, INCONCLUSIVE, LearningEvidenceStore, OBSERVED, SUCCESS
from agent_core.learning.recommendation_tracker import record_recommendation_evidence
from agent_core.learning.validator import validate_dataset


def _store():
    tmp = tempfile.TemporaryDirectory()
    return LearningEvidenceStore(store_dir=tmp.name, store_file="evidence.json"), tmp


def _seed(store, summary="ZZTEST35 rec", source="A", related_page=None):
    from agent_core.learning.evidence_store import make_evidence_id

    feed = [{"recommendation": summary, "source": source, "data_quality": "real", "related_page": related_page}]
    with patch("agent_core.learning.recommendation_tracker.get_evidence_store", return_value=store), patch(
        "agent_core.learning.observations.get_observation_store"
    ) as mock_obs:
        mock_obs.return_value.record_observation.return_value = (None, True)
        record_recommendation_evidence(feed)
    return make_evidence_id("recommendation", source, summary)


def _report(store):
    with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
        "agent_core.learning.validator.get_evidence_store", return_value=store
    ), patch("agent_core.learning.observations.get_observation_store") as mock_obs:
        mock_obs.return_value.list_by_evidence_id.return_value = []
        mock_obs.return_value.count.return_value = 0
        return dr.build_dataset_readiness_report()


class TestEmptyAndEvidenceOnly(unittest.TestCase):
    def test_empty_dataset(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        report = _report(store)
        self.assertEqual(report["total_examples"], 0)
        self.assertEqual(report["evaluable_examples"], 0)
        self.assertEqual(report["threshold_status"], dr.THRESHOLD_NOT_DEFINED)
        self.assertIn(dr.BLOCKER_NO_OUTCOMES, report["blockers"])

    def test_evidence_only_no_outcome(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store)
        report = _report(store)
        self.assertEqual(report["total_examples"], 1)
        self.assertEqual(report["outcome_labeled_examples"], 0)
        self.assertEqual(report["evaluable_examples"], 0)
        self.assertIn(dr.BLOCKER_INSUFFICIENT_EVALUABLE_EXAMPLES, report["blockers"])


class TestHumanOutcomes(unittest.TestCase):
    def test_human_success(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        report = _report(store)
        self.assertEqual(report["success_count"], 1)
        self.assertEqual(report["evaluable_examples"], 1)

    def test_human_failure(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", FAILURE, "no")
        report = _report(store)
        self.assertEqual(report["failure_count"], 1)

    def test_human_inconclusive(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", INCONCLUSIVE, "?")
        report = _report(store)
        self.assertEqual(report["inconclusive_count"], 1)


class TestObservedNeverSupervised(unittest.TestCase):
    def test_observed_is_not_a_positive_supervised_label(self):
        # Item 6 / Part 7 — an all-OBSERVED dataset must read as NO_OUTCOMES
        # for diversity/supervised-label purposes, never as a class.
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_automatic_observation(eid, "real later sale", "SALE|src|ref|2024-02-01")
        report = _report(store)
        self.assertEqual(report["observed_only_count"], 1)
        self.assertEqual(report["outcome_diversity"]["status"], dr.NO_OUTCOMES)
        self.assertEqual(report["outcome_diversity"]["supervised_example_count"], 0)

    def test_training_candidate_label_none_for_observed(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_automatic_observation(eid, "real later sale", "SALE|src|ref|2024-02-01")
        with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
            "agent_core.learning.observations.get_observation_store"
        ) as mock_obs:
            mock_obs.return_value.list_by_evidence_id.return_value = []
            export = dr.build_training_candidate_export()
        # point_in_time_status is NOT_TRAINING_READY without a captured
        # observation (feature_timestamp is None), so nothing is exported —
        # itself a correct, non-fabricated result, asserted explicitly.
        self.assertEqual(export["export_type"], dr.EXPORT_TYPE_TRAINING_CANDIDATE)
        self.assertEqual(len(export["candidates"]), 0)


class TestOutcomeDiversity(unittest.TestCase):
    def test_one_class_only(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        for i in range(3):
            eid = _seed(store, summary=f"ZZTEST35 rec {i}", source=f"S{i}")
            store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        report = _report(store)
        self.assertEqual(report["outcome_diversity"]["status"], dr.ONE_CLASS_ONLY)
        self.assertIn(dr.BLOCKER_INSUFFICIENT_OUTCOME_DIVERSITY, report["blockers"])

    def test_diverse_outcomes(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST35 rec 1", source="S1")
        eid2 = _seed(store, summary="ZZTEST35 rec 2", source="S2")
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        report = _report(store)
        self.assertEqual(report["outcome_diversity"]["status"], dr.DIVERSE_OUTCOMES)
        self.assertNotIn(dr.BLOCKER_INSUFFICIENT_OUTCOME_DIVERSITY, report["blockers"])

    def test_100_success_0_failure_is_not_training_ready(self):
        # Part 8's explicit example.
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        for i in range(5):
            eid = _seed(store, summary=f"ZZTEST35 rec {i}", source=f"S{i}")
            store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        report = _report(store)
        self.assertEqual(report["success_count"], 5)
        self.assertEqual(report["outcome_diversity"]["status"], dr.ONE_CLASS_ONLY)
        self.assertEqual(report["threshold_status"], dr.THRESHOLD_NOT_DEFINED)


class TestDuplicateAndOrphanDetection(unittest.TestCase):
    def test_duplicate_outcome_id_counted(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.outcome_history.append({"outcome_id": "outcome_dup", "outcome_status": SUCCESS, "source": "human", "timestamp": "2026-01-01T00:00:00+00:00"})
        record.outcome_history.append({"outcome_id": "outcome_dup", "outcome_status": SUCCESS, "source": "human", "timestamp": "2026-01-02T00:00:00+00:00"})
        report = _report(store)
        self.assertGreaterEqual(report["duplicate_count"], 1)

    def test_orphan_outcome_detected_by_existing_validator(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.outcome_source = "human"  # no outcome_history entry — orphaned
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("orphaned outcome" in w for w in result["warnings"]))


class TestTimestampAndFutureDating(unittest.TestCase):
    def test_impossible_timestamp_detected(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.first_observed_at = "2026-06-01T00:00:00+00:00"
        record.outcome_checked_at = "2026-01-01T00:00:00+00:00"
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("impossible timestamp" in w for w in result["warnings"]))

    def test_future_dated_evidence_rejected(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.first_observed_at = (datetime.now(timezone.utc) + timedelta(days=3650)).isoformat()
        with patch("agent_core.learning.validator.get_evidence_store", return_value=store):
            result = validate_dataset()
        self.assertTrue(any("is in the future" in e for e in result["errors"]))
        self.assertEqual(result["data_quality_status"], "INVALID")


class TestLeakageAndPointInTime(unittest.TestCase):
    def test_point_in_time_unavailable_with_zero_observations(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        _seed(store)
        report = _report(store)
        self.assertEqual(report["leakage_risk"], dr.POINT_IN_TIME_UNAVAILABLE)
        self.assertIn(dr.BLOCKER_POINT_IN_TIME_UNAVAILABLE, report["blockers"])

    def test_future_feature_leakage_flags_leakage_detected(self):
        from agent_core.learning.observations import ObservationStore

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store, related_page="/sales")
        obs_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(obs_tmp.cleanup)
        obs_store = ObservationStore(store_dir=obs_tmp.name, store_file="observations.json")
        record = store.get(eid)
        # A "feature" observed AFTER the recommendation's last_observed_at
        # — impossible, must be flagged as leakage by the existing Phase 30
        # validator, and must exclude the example from the training
        # candidate export.
        future_ts = (datetime.fromisoformat(record.last_observed_at) + timedelta(days=1)).isoformat()
        obs_store.record_observation(
            evidence_id=eid, canonical_customer_id=None, customer_scope_status="GENERIC",
            source_type=record.source, feature_payload={"why": "test"},
        )
        obs = obs_store.list_by_evidence_id(eid)[0]
        obs.observation_timestamp = future_ts
        obs_store._persist()

        with patch("agent_core.learning.dataset.get_evidence_store", return_value=store), patch(
            "agent_core.learning.validator.get_evidence_store", return_value=store
        ), patch("agent_core.learning.observations.get_observation_store", return_value=obs_store):
            report = dr.build_dataset_readiness_report()
        self.assertEqual(report["leakage_risk"], dr.LEAKAGE_DETECTED)


class TestTemporalSplitReadiness(unittest.TestCase):
    def test_insufficient_data_with_one_evaluable_example(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        report = _report(store)
        self.assertEqual(report["temporal_coverage"]["temporal_split_status"], dr.TEMPORAL_SPLIT_INSUFFICIENT_DATA)
        self.assertIn(dr.BLOCKER_INSUFFICIENT_TEMPORAL_COVERAGE, report["blockers"])

    def test_ready_with_two_distinct_dated_evaluable_examples(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST35 rec 1", source="S1")
        eid2 = _seed(store, summary="ZZTEST35 rec 2", source="S2")
        r1, r2 = store.get(eid1), store.get(eid2)
        r1.first_observed_at = "2024-01-01T00:00:00+00:00"
        r2.first_observed_at = "2024-06-01T00:00:00+00:00"
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        report = _report(store)
        self.assertEqual(report["temporal_coverage"]["temporal_split_status"], dr.TEMPORAL_SPLIT_READY)
        self.assertIsNotNone(report["temporal_coverage"]["split_candidate"])


class TestCustomerIdentitySafety(unittest.TestCase):
    """Items 15-18 — only VERIFIED canonical customers ever appear as
    customer-scoped examples."""

    def _identity_store(self):
        from agent_core.customer_identity.store import CustomerIdentityStore

        tmp = tempfile.TemporaryDirectory()
        return CustomerIdentityStore(store_dir=tmp.name, store_file="store.json"), tmp

    def test_verified_customer_counted_in_customer_coverage(self):
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        identity_store, id_tmp = self._identity_store()
        self.addCleanup(id_tmp.cleanup)
        result = resolve_or_create_canonical_customer("ZZTEST35 VERIFIED CO", "seed", identity_store)
        cid = result["canonical_customer_id"]

        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.canonical_customer_id = cid
        record.customer_scope_status = "CUSTOMER_SCOPED"
        report = _report(store)
        self.assertEqual(report["customer_scoped_examples"], 1)
        self.assertEqual(report["customer_coverage"]["unique_customers"], 1)

    def test_match_review_required_excluded_as_unresolved(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.customer_scope_status = "UNRESOLVED"  # pending MATCH_REVIEW_REQUIRED
        record.canonical_customer_id = None
        report = _report(store)
        self.assertEqual(report["customer_scoped_examples"], 0)
        self.assertEqual(report["customer_coverage"]["unique_customers"], 0)

    def test_conflict_excluded_as_unresolved(self):
        # CONFLICT reviews also surface as UNRESOLVED on the evidence
        # record — same exclusion path, no separate CONFLICT status exists
        # on LearningEvidenceRecord (see agent_core.customer_identity.
        # service's VALID statuses: VERIFIED/MATCH_REVIEW_REQUIRED/
        # CONFLICT/UNMATCHED all collapse to CUSTOMER_SCOPED or UNRESOLVED
        # on the evidence record itself).
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.customer_scope_status = "UNRESOLVED"
        record.canonical_customer_id = None
        report = _report(store)
        self.assertEqual(report["customer_coverage"]["unique_customers"], 0)

    def test_unmatched_never_produces_a_customer_scoped_example(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        record = store.get(eid)
        record.customer_scope_status = "GENERIC"
        record.canonical_customer_id = None
        report = _report(store)
        self.assertEqual(report["customer_scoped_examples"], 0)


class TestCategoryCoverage(unittest.TestCase):
    def test_category_breakdown(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST35 rec 1", source="S1", related_page="/outstanding")
        eid2 = _seed(store, summary="ZZTEST35 rec 2", source="S2", related_page="/sales")
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        report = _report(store)
        self.assertEqual(report["category_coverage"]["by_category"]["outstanding"]["success"], 1)
        self.assertEqual(report["category_coverage"]["by_category"]["sales"]["failure"], 1)
        self.assertTrue(report["category_coverage"]["category_separation_required"])
        self.assertIn(dr.BLOCKER_CATEGORY_SEPARATION_REQUIRED, report["blockers"])


class TestDatasetFingerprint(unittest.TestCase):
    def test_deterministic_across_two_calls(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        first = _report(store)
        second = _report(store)
        self.assertEqual(first["dataset_fingerprint"]["dataset_hash"], second["dataset_fingerprint"]["dataset_hash"])
        self.assertEqual(first["dataset_fingerprint"]["dataset_version"], second["dataset_fingerprint"]["dataset_version"])

    def test_hash_changes_when_data_changes(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid = _seed(store)
        before = _report(store)
        store.record_manual_outcome(eid, "u", "md", SUCCESS, "ok")
        after = _report(store)
        self.assertNotEqual(before["dataset_fingerprint"]["dataset_hash"], after["dataset_fingerprint"]["dataset_hash"])

    def test_version_metadata_present(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        report = _report(store)
        fp = report["dataset_fingerprint"]
        for key in ("dataset_version", "generated_at", "record_count", "schema_version", "data_quality_status", "dataset_hash"):
            self.assertIn(key, fp)


class TestThresholdNeverInvented(unittest.TestCase):
    def test_threshold_not_defined_even_with_diverse_healthy_data(self):
        store, tmp = _store()
        self.addCleanup(tmp.cleanup)
        eid1 = _seed(store, summary="ZZTEST35 rec 1", source="S1")
        eid2 = _seed(store, summary="ZZTEST35 rec 2", source="S2")
        store.record_manual_outcome(eid1, "u", "md", SUCCESS, "ok")
        store.record_manual_outcome(eid2, "u", "md", FAILURE, "no")
        report = _report(store)
        self.assertEqual(report["threshold_status"], "THRESHOLD_NOT_DEFINED")

    def test_no_fake_model_registry_entry(self):
        # Item 24 — this phase never writes to the model registry at all.
        import inspect

        source = inspect.getsource(dr)
        self.assertNotIn("model_registry", source.lower())
        self.assertNotIn("ModelRegistry", source)


if __name__ == "__main__":
    unittest.main()
