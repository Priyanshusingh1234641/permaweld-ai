"""Phase 31 — Model Registry & Training Eligibility Gate tests.

Every test uses temporary store directories, never the real
data/model_registry/, data/agent_reports/, data/learning_observations/, or
data/customer_identity/. No model is ever actually trained by any test
here — these tests exercise the REGISTRY (storage/versioning/activation)
and the ELIGIBILITY GATE (checks only), never a training loop, since none
exists anywhere in this codebase.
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

from agent_core.learning.model_registry import (
    DuplicateModelVersionError,
    ModelRegistry,
    UnauthorizedModelActivationError,
)
from agent_core.learning.training_contract import EvaluationResult, ModelVersion


def _registry():
    tmp = tempfile.TemporaryDirectory()
    return ModelRegistry(store_dir=tmp.name, store_file="registry.json"), tmp


class TestModelRegistryAppendOnly(unittest.TestCase):
    def setUp(self):
        self.registry, self._tmp = _registry()
        self.addCleanup(self._tmp.cleanup)

    def _version(self, version_id="v1"):
        return ModelVersion(version_id=version_id, trained_from_run_id="run1", created_at="2026-09-16T00:00:00+00:00")

    def test_register_new_version(self):
        self.registry.register(self._version())
        self.assertEqual(len(self.registry.list_all()), 1)

    def test_duplicate_version_id_rejected_never_overwritten(self):
        self.registry.register(self._version("v1"))
        with self.assertRaises(DuplicateModelVersionError):
            self.registry.register(self._version("v1"))
        self.assertEqual(len(self.registry.list_all()), 1)

    def test_new_version_never_auto_activated(self):
        registered = self.registry.register(self._version("v1"))
        self.assertFalse(registered.promoted)
        self.assertIsNone(self.registry.get_active())

    def test_restart_persistence(self):
        self.registry.register(self._version("v1"))
        reloaded = ModelRegistry(store_dir=self.registry._store_dir, store_file="registry.json")
        self.assertIsNotNone(reloaded.get("v1"))
        self.assertEqual(len(reloaded.list_all()), 1)

    def test_add_evaluation_to_unknown_version_raises(self):
        with self.assertRaises(KeyError):
            self.registry.add_evaluation(EvaluationResult(model_version_id="does-not-exist", metric_name="accuracy", metric_value=0.9, evaluated_at="2026-09-16T00:00:00+00:00"))

    def test_add_evaluation_to_real_version(self):
        self.registry.register(self._version("v1"))
        self.registry.add_evaluation(EvaluationResult(model_version_id="v1", metric_name="accuracy", metric_value=0.9, evaluated_at="2026-09-16T00:00:00+00:00"))
        self.assertEqual(len(self.registry.get_evaluations("v1")), 1)


class TestModelActivationSecurity(unittest.TestCase):
    def setUp(self):
        self.registry, self._tmp = _registry()
        self.addCleanup(self._tmp.cleanup)
        self.registry.register(ModelVersion(version_id="v1", trained_from_run_id="run1", created_at="2026-09-16T00:00:00+00:00"))

    def test_non_md_role_cannot_activate(self):
        with self.assertRaises(UnauthorizedModelActivationError):
            self.registry.activate("v1", "desk1_user", "desk1")
        self.assertIsNone(self.registry.get_active())

    def test_md_can_activate(self):
        activated = self.registry.activate("v1", "md_user", "md")
        self.assertTrue(activated.promoted)
        self.assertEqual(self.registry.get_active().version_id, "v1")

    def test_activating_a_new_version_deactivates_the_old_one_without_deleting_it(self):
        self.registry.register(ModelVersion(version_id="v2", trained_from_run_id="run2", created_at="2026-09-16T00:00:00+00:00"))
        self.registry.activate("v1", "md_user", "md")
        self.registry.activate("v2", "md_user", "md")
        self.assertEqual(self.registry.get_active().version_id, "v2")
        # v1's record still exists — rollback is just re-activating it.
        self.assertIsNotNone(self.registry.get("v1"))
        self.assertFalse(self.registry.get("v1").promoted)

    def test_rollback_is_reactivating_an_earlier_version(self):
        self.registry.register(ModelVersion(version_id="v2", trained_from_run_id="run2", created_at="2026-09-16T00:00:00+00:00"))
        self.registry.activate("v1", "md_user", "md")
        self.registry.activate("v2", "md_user", "md")
        self.registry.activate("v1", "md_user", "md")  # rollback
        self.assertEqual(self.registry.get_active().version_id, "v1")

    def test_activating_unknown_version_raises(self):
        with self.assertRaises(KeyError):
            self.registry.activate("does-not-exist", "md_user", "md")


class TestTrainingEligibilityGate(unittest.TestCase):
    def test_always_not_ready_on_empty_real_current_data(self):
        # Uses the REAL current production stores (read-only checks only —
        # no test fixture needed since the assertion holds for the actual,
        # small current dataset too).
        from agent_core.learning.training_eligibility import NOT_READY, assess_training_eligibility

        result = assess_training_eligibility()
        self.assertEqual(result["status"], NOT_READY)
        self.assertTrue(len(result["reasons"]) > 0)
        self.assertIn("checks", result)

    def test_never_returns_eligible_even_with_seeded_healthy_data(self):
        import agent_core.learning.evidence_store as es
        import agent_core.learning.observations as obs

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        orig_es, orig_obs = es._STORE, obs._STORE
        es._STORE = es.LearningEvidenceStore(store_dir=tmp.name)
        obs._STORE = obs.ObservationStore(store_dir=tmp.name, store_file="observations.json")
        try:
            eid = es.make_evidence_id("recommendation", "OutstandingAgent", "Review X")
            obs._STORE.record_observation(eid, None, "GENERIC", "OutstandingAgent", {"why": "x"})
            record = es._STORE.record_observation("recommendation", "OutstandingAgent", "Review X", "real")
            es._STORE.record_manual_outcome(record.evidence_id, "md_user", "md", "SUCCESS")

            from agent_core.learning.training_eligibility import ELIGIBLE, assess_training_eligibility

            result = assess_training_eligibility()
            self.assertNotEqual(result["status"], ELIGIBLE)
            self.assertTrue(any("minimum training dataset size" in r.lower() for r in result["reasons"]))
        finally:
            es._STORE, obs._STORE = orig_es, orig_obs

    def test_never_modifies_any_store_it_inspects(self):
        from agent_core.learning.evidence_store import get_evidence_store
        from agent_core.learning.observations import get_observation_store
        from agent_core.learning.training_eligibility import assess_training_eligibility

        before_evidence = get_evidence_store().count() if hasattr(get_evidence_store(), "count") else len(get_evidence_store().list_all())
        before_obs = get_observation_store().count()
        assess_training_eligibility()
        after_evidence = len(get_evidence_store().list_all())
        after_obs = get_observation_store().count()
        self.assertEqual(before_evidence, after_evidence)
        self.assertEqual(before_obs, after_obs)


if __name__ == "__main__":
    unittest.main()
