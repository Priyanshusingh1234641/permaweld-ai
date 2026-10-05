"""Phase 67 — Learning Dataset UI + Final Integration & Security Audit.

Covers the one small, genuinely-new backend surface this phase added (a
single-entry conversation-memory lookup, and an MD-gated "view a proposal's
source" endpoint built on top of it, plus evaluations now surfacing on the
existing model-versions list) and the security-regression checklist the
task explicitly asked for. No new UI logic lives in Python — the frontend
is covered by next-app/tests/*.test.tsx. No real email/WhatsApp is sent, no
live Claude API call is made, no authoritative business data file is
touched anywhere in this file — every store below is an explicit
tmp_path/isolated instance.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


# ===========================================================================
# A. ConversationMemoryStore.get_entry — new single-entry, single-owner lookup
# ===========================================================================
class TestConversationMemoryGetEntry(unittest.TestCase):
    def setUp(self):
        from agent_core.memory.consent_store import ConsentStore
        from agent_core.memory.conversation_memory_store import ConversationMemoryStore

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.consent_store = ConsentStore(store_dir=Path(self._tmp.name) / "consent")
        self.consent_store.set("alice", text_memory_enabled=True, acting_username="alice")
        self.store = ConversationMemoryStore(store_dir=Path(self._tmp.name) / "memory")

    def test_finds_an_entry_that_exists_for_that_exact_user(self):
        entry = self.store.append_turn("alice", "conv1", "text", "user", "hello there", consent_store=self.consent_store)
        assert entry is not None
        found = self.store.get_entry("alice", entry.entry_id)
        self.assertIsNotNone(found)
        self.assertEqual(found.content, "hello there")

    def test_returns_none_for_an_unknown_entry_id(self):
        self.assertIsNone(self.store.get_entry("alice", "mem_does_not_exist"))

    def test_scoped_to_the_given_username_only_never_a_cross_user_search(self):
        entry = self.store.append_turn("alice", "conv1", "text", "user", "alice's secret", consent_store=self.consent_store)
        assert entry is not None
        # Same entry_id, wrong owner — must not be found. This is the
        # structural guarantee the review endpoint below depends on: a
        # proposal's source_record_id is only ever looked up against its
        # own proposer's store, never searched across every user.
        self.assertIsNone(self.store.get_entry("bob", entry.entry_id))

    def test_deleted_entry_is_no_longer_found(self):
        entry = self.store.append_turn("alice", "conv1", "text", "user", "temp", consent_store=self.consent_store)
        assert entry is not None
        self.store.delete_conversation("alice", "conv1")
        self.assertIsNone(self.store.get_entry("alice", entry.entry_id))


# ===========================================================================
# B. GET proposal source — MD-gated review endpoint
# ===========================================================================
class TestExampleProposalSource(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_rejects_non_md_with_403(self):
        from fastapi import HTTPException

        from routers.memory import ProposalSourceRequest, get_example_proposal_source

        with self.assertRaises(HTTPException) as ctx:
            get_example_proposal_source("prop_x", ProposalSourceRequest(role="desk1"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_unknown_proposal_id_returns_404(self):
        from agent_core.learning.example_proposals import ExampleProposalStore
        from fastapi import HTTPException

        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=proposal_store):
            from routers.memory import ProposalSourceRequest, get_example_proposal_source

            with self.assertRaises(HTTPException) as ctx:
                get_example_proposal_source("prop_nonexistent", ProposalSourceRequest(role="md"))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_conversation_memory_source_returns_the_real_entry_md_only(self):
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore
        from agent_core.memory.consent_store import ConsentStore
        from agent_core.memory.conversation_memory_store import ConversationMemoryStore

        consent_store = ConsentStore(store_dir=Path(self._tmp.name) / "consent")
        consent_store.set("alice", text_memory_enabled=True, acting_username="alice")
        memory_store = ConversationMemoryStore(store_dir=Path(self._tmp.name) / "memory")
        entry = memory_store.append_turn("alice", "conv1", "text", "user", "what is my outstanding", consent_store=consent_store)
        assert entry is not None

        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        proposal = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, entry.entry_id, "alice")

        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=proposal_store), patch(
            "agent_core.memory.conversation_memory_store.get_conversation_memory_store", return_value=memory_store
        ):
            from routers.memory import ProposalSourceRequest, get_example_proposal_source

            result = get_example_proposal_source(proposal.proposal_id, ProposalSourceRequest(role="md"))
        self.assertTrue(result["available"])
        self.assertEqual(result["content"], "what is my outstanding")
        self.assertEqual(result["turn_role"], "user")

    def test_conversation_memory_source_already_deleted_is_reported_unavailable_not_an_error(self):
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore
        from agent_core.memory.conversation_memory_store import ConversationMemoryStore

        memory_store = ConversationMemoryStore(store_dir=Path(self._tmp.name) / "memory")
        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        # Proposed, but the entry_id was never actually saved (e.g. consent
        # was off, or it was deleted since) — the design this module's own
        # docstring describes: a proposal referencing gone data becomes
        # unreachable, never a crash.
        proposal = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, "mem_never_existed", "alice")

        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=proposal_store), patch(
            "agent_core.memory.conversation_memory_store.get_conversation_memory_store", return_value=memory_store
        ):
            from routers.memory import ProposalSourceRequest, get_example_proposal_source

            result = get_example_proposal_source(proposal.proposal_id, ProposalSourceRequest(role="md"))
        self.assertFalse(result["available"])

    def test_ai_feedback_source_returns_question_and_metadata_never_a_stored_answer_field(self):
        from agent_core.learning.example_proposals import SOURCE_AI_FEEDBACK, ExampleProposalStore
        from agent_core.llm.feedback import AiFeedbackStore

        feedback_store = AiFeedbackStore(store_dir=Path(self._tmp.name) / "feedback")
        record = feedback_store.record(
            username="priya",
            role="md",
            question="What is the outstanding for Acme?",
            tools_used=["get_outstanding"],
            grounded_answer_status="GROUNDED",
            accepted=True,
        )
        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        proposal = proposal_store.propose(SOURCE_AI_FEEDBACK, record.feedback_id, "priya")

        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=proposal_store), patch(
            "agent_core.llm.feedback.get_ai_feedback_store", return_value=feedback_store
        ):
            from routers.memory import ProposalSourceRequest, get_example_proposal_source

            result = get_example_proposal_source(proposal.proposal_id, ProposalSourceRequest(role="md"))
        self.assertTrue(result["available"])
        self.assertEqual(result["question"], "What is the outstanding for Acme?")
        self.assertNotIn("answer", result)

    def test_cross_user_scoping_cannot_be_tricked_by_a_mismatched_proposer(self):
        """A proposal's source_record_id is only ever looked up against
        proposal.proposed_by's OWN store — confirms there is no way for a
        reviewer's lookup to accidentally (or deliberately, via a crafted
        proposal) read a different user's entry that merely happens to
        share an entry_id-shaped string."""
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore
        from agent_core.memory.consent_store import ConsentStore
        from agent_core.memory.conversation_memory_store import ConversationMemoryStore

        consent_store = ConsentStore(store_dir=Path(self._tmp.name) / "consent")
        consent_store.set("bob", text_memory_enabled=True, acting_username="bob")
        memory_store = ConversationMemoryStore(store_dir=Path(self._tmp.name) / "memory")
        bob_entry = memory_store.append_turn("bob", "conv1", "text", "user", "bob's private data", consent_store=consent_store)
        assert bob_entry is not None

        # Proposal falsely claims "alice" proposed bob's real entry_id.
        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        proposal = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, bob_entry.entry_id, "alice")

        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=proposal_store), patch(
            "agent_core.memory.conversation_memory_store.get_conversation_memory_store", return_value=memory_store
        ):
            from routers.memory import ProposalSourceRequest, get_example_proposal_source

            result = get_example_proposal_source(proposal.proposal_id, ProposalSourceRequest(role="md"))
        # Looked up against "alice" (proposed_by), not "bob" — never found,
        # bob's content never leaks through a mismatched proposal.
        self.assertFalse(result["available"])


# ===========================================================================
# C. Model versions — evaluations now included, still MD-only, still never activates
# ===========================================================================
class TestModelVersionsWithEvaluations(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_rejects_non_md_with_403(self):
        from fastapi import HTTPException

        from routers.memory import RoleOnlyRequest, list_model_versions

        with self.assertRaises(HTTPException) as ctx:
            list_model_versions(RoleOnlyRequest(role="desk2"))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_each_version_carries_its_own_real_evaluations_including_baseline(self):
        from agent_core.learning.model_registry import ModelRegistry
        from agent_core.learning.training_contract import EvaluationResult, ModelVersion

        registry = ModelRegistry(store_dir=Path(self._tmp.name) / "model_registry")
        version = registry.register(ModelVersion(version_id="v1", trained_from_run_id="run1", created_at="2026-10-05T00:00:00Z"))
        registry.add_evaluation(
            EvaluationResult(
                model_version_id=version.version_id,
                metric_name="accuracy",
                metric_value=0.81,
                evaluated_at="2026-10-05T00:00:00Z",
                baseline_metric_value=0.76,
            )
        )

        with patch("agent_core.learning.model_registry.get_model_registry", return_value=registry):
            from routers.memory import RoleOnlyRequest, list_model_versions

            result = list_model_versions(RoleOnlyRequest(role="md"))
        self.assertEqual(len(result["versions"]), 1)
        evaluations = result["versions"][0]["evaluations"]
        self.assertEqual(len(evaluations), 1)
        self.assertEqual(evaluations[0]["metric_value"], 0.81)
        self.assertEqual(evaluations[0]["baseline_metric_value"], 0.76)
        # Never promoted/activated by merely registering + evaluating.
        self.assertFalse(result["versions"][0]["promoted"])
        self.assertIsNone(result["active"])

    def test_empty_registry_is_an_honest_empty_list_never_a_fabricated_version(self):
        from agent_core.learning.model_registry import ModelRegistry

        registry = ModelRegistry(store_dir=Path(self._tmp.name) / "model_registry")
        with patch("agent_core.learning.model_registry.get_model_registry", return_value=registry):
            from routers.memory import RoleOnlyRequest, list_model_versions

            result = list_model_versions(RoleOnlyRequest(role="md"))
        self.assertEqual(result["versions"], [])
        self.assertIsNone(result["active"])


# ===========================================================================
# D. Security regression checklist (Phase 67 §6)
# ===========================================================================
class TestPhase67SecurityRegression(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_unauthorized_proposal_approval_is_rejected(self):
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore
        from fastapi import HTTPException

        store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        proposal = store.propose(SOURCE_CONVERSATION_MEMORY, "mem_x", "priya")
        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=store):
            from routers.memory import ReviewExampleRequest, approve_example

            with self.assertRaises(HTTPException) as ctx:
                approve_example(proposal.proposal_id, ReviewExampleRequest(role="desk1", username="desk1.user"))
        self.assertEqual(ctx.exception.status_code, 403)
        # Confirm nothing actually changed.
        self.assertEqual(store.get(proposal.proposal_id).status, "PENDING")

    def test_unauthorized_proposal_deletion_is_rejected(self):
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore
        from fastapi import HTTPException

        store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        proposal = store.propose(SOURCE_CONVERSATION_MEMORY, "mem_x", "priya")
        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=store):
            from routers.memory import RoleOnlyRequest, delete_example

            with self.assertRaises(HTTPException) as ctx:
                delete_example(proposal.proposal_id, RoleOnlyRequest(role="desk4"))
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIsNotNone(store.get(proposal.proposal_id))

    def test_any_authenticated_role_may_self_propose_consistent_with_self_service_design(self):
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore

        store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        with patch("agent_core.learning.example_proposals.get_example_proposal_store", return_value=store):
            from routers.memory import ProposeExampleRequest, propose_example

            result = propose_example(ProposeExampleRequest(source=SOURCE_CONVERSATION_MEMORY, source_record_id="mem_x", username="desk2.user"))
        self.assertEqual(result["status"], "PENDING")
        self.assertEqual(result["proposed_by"], "desk2.user")

    def test_md_only_dataset_snapshot_creation(self):
        from agent_core.learning.dataset_snapshots import DatasetSnapshotStore
        from fastapi import HTTPException

        store = DatasetSnapshotStore(store_dir=Path(self._tmp.name) / "learning")
        with patch("agent_core.learning.dataset_snapshots.get_dataset_snapshot_store", return_value=store):
            from routers.memory import RoleOnlyRequest, create_dataset_snapshot, list_dataset_snapshots

            with self.assertRaises(HTTPException) as ctx:
                create_dataset_snapshot(RoleOnlyRequest(role="desk1"))
            self.assertEqual(ctx.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx2:
                list_dataset_snapshots(RoleOnlyRequest(role="desk1"))
            self.assertEqual(ctx2.exception.status_code, 403)

            created = create_dataset_snapshot(RoleOnlyRequest(role="md"))
        self.assertEqual(created["example_count"], 0)

    def test_no_automatic_model_activation_structurally_unreachable_from_this_phases_new_code(self):
        """Phase 67 added no HTTP path to model_registry.activate() at
        all — list_model_versions is read-only. Confirms the router module
        this phase edited contains no call to .activate(."""
        import inspect

        from routers import memory as memory_router

        source = inspect.getsource(memory_router)
        self.assertNotIn(".activate(", source)

    def test_no_training_or_fitting_code_exists_anywhere_this_phase_touched(self):
        import inspect

        from agent_core.memory import conversation_memory_store
        from routers import memory as memory_router

        for module in (memory_router, conversation_memory_store):
            source = inspect.getsource(module)
            for banned in ("fit(", "train(", "fine_tune", "torch.", "tensorflow", "sklearn"):
                self.assertNotIn(banned, source)

    def test_dataset_snapshot_is_built_only_from_approved_proposals_never_pending_or_rejected(self):
        from agent_core.learning.dataset_snapshots import DatasetSnapshotStore
        from agent_core.learning.example_proposals import SOURCE_CONVERSATION_MEMORY, ExampleProposalStore

        proposal_store = ExampleProposalStore(store_dir=Path(self._tmp.name) / "learning")
        pending = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, "mem_pending", "priya")
        to_approve = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, "mem_approved", "priya")
        to_reject = proposal_store.propose(SOURCE_CONVERSATION_MEMORY, "mem_rejected", "priya")
        proposal_store.approve(to_approve.proposal_id, "md", "md.user")
        proposal_store.reject(to_reject.proposal_id, "md", "md.user")

        snapshot_store = DatasetSnapshotStore(store_dir=Path(self._tmp.name) / "learning")
        snapshot = snapshot_store.create_snapshot("md", proposal_store=proposal_store)
        self.assertEqual(snapshot.example_count, 1)
        self.assertEqual(snapshot.source_evidence_ids, [to_approve.proposal_id])
        self.assertNotIn(pending.proposal_id, snapshot.source_evidence_ids)
        self.assertNotIn(to_reject.proposal_id, snapshot.source_evidence_ids)


if __name__ == "__main__":
    unittest.main()
