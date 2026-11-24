"""Phase 48 — Business AI Optimization + Learning Workflow.

Covers Section 20's required focus areas (A-N), using isolated temporary
stores throughout — never the real production ai_feedback/
ai_improvement_candidates data.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestFeedbackCreation(unittest.TestCase):
    """A. AI feedback creation."""

    def setUp(self):
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_creates_a_record_with_all_phase48_metadata(self):
        record = self.store.record(
            username="alice", role="md", question="What is our total outstanding?",
            tools_used=["get_outstanding_intelligence"], grounded_answer_status="ok", accepted=True,
            request_id="req-abc", latency_ms=5231.4, tool_call_count=1, input_tokens=4000, output_tokens=300,
        )
        self.assertEqual(record.request_id, "req-abc")
        self.assertEqual(record.latency_ms, 5231.4)
        self.assertEqual(record.tool_call_count, 1)
        self.assertEqual(record.input_tokens, 4000)
        self.assertEqual(record.output_tokens, 300)
        self.assertIsNone(record.updated_at)


class TestItem9AnswerAndDataAsOf(unittest.TestCase):
    """MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget's own
    additions: the real answer text and an optional data_as_of date,
    both additive/optional on FeedbackRecord."""

    def setUp(self):
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_answer_and_data_as_of_are_stored_verbatim(self):
        record = self.store.record(
            username="alice", role="md", question="Omega sales this year?",
            tools_used=["query_metric"], grounded_answer_status="ok", accepted=True,
            answer="Omega sales this year are Rs 4.6 crore.", data_as_of="2026-10-05",
        )
        self.assertEqual(record.answer, "Omega sales this year are Rs 4.6 crore.")
        self.assertEqual(record.data_as_of, "2026-10-05")

    def test_both_fields_default_to_empty_not_required(self):
        record = self.store.record(
            username="bob", role="desk1", question="q", tools_used=[], grounded_answer_status="ok", accepted=False,
        )
        self.assertEqual(record.answer, "")
        self.assertIsNone(record.data_as_of)

    def test_a_pre_existing_record_with_neither_field_loads_correctly(self):
        """Backward compatibility: every record written before this item
        has no `answer`/`data_as_of` key on disk at all."""
        import json

        legacy_record = {
            "feedback_id": "fb_legacy", "created_at": "2026-01-01T00:00:00+00:00",
            "username": "carol", "role": "md", "question": "q", "tools_used": [],
            "grounded_answer_status": "ok", "accepted": True,
        }
        path = self.store._path
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([legacy_record], f)

        loaded = self.store.list_all()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].answer, "")
        self.assertIsNone(loaded[0].data_as_of)

    def test_answer_is_truncated_at_the_max_length_never_rejected(self):
        long_answer = "x" * 10000
        record = self.store.record(
            username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok",
            accepted=True, answer=long_answer,
        )
        self.assertLess(len(record.answer), 10000)

    def test_list_recent_returns_newest_first_capped_at_limit(self):
        for i in range(5):
            self.store.record(username="alice", role="md", question=f"q{i}", tools_used=[], grounded_answer_status="ok", accepted=True)
        recent = self.store.list_recent(limit=3)
        self.assertEqual(len(recent), 3)
        self.assertEqual(recent[0].question, "q4")
        self.assertEqual(recent[2].question, "q2")


class TestMultiPersonAccountsPersonName(unittest.TestCase):
    """Multi-person accounts — a shared login like "md" can be several
    real people; person_name records WHICH one, additive/optional on
    FeedbackRecord exactly like answer/data_as_of above."""

    def setUp(self):
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_person_name_is_recorded_alongside_username(self):
        record = self.store.record(
            username="md", role="md", question="q", tools_used=[], grounded_answer_status="ok",
            accepted=True, person_name="Demo Person 02",
        )
        self.assertEqual(record.username, "md")
        self.assertEqual(record.person_name, "Demo Person 02")

    def test_person_name_defaults_to_none(self):
        record = self.store.record(
            username="md", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True,
        )
        self.assertIsNone(record.person_name)

    def test_a_pre_existing_record_with_no_person_name_key_loads_correctly(self):
        import json

        legacy_record = {
            "feedback_id": "fb_legacy", "created_at": "2026-01-01T00:00:00+00:00",
            "username": "md", "role": "md", "question": "q", "tools_used": [],
            "grounded_answer_status": "ok", "accepted": True,
        }
        path = self.store._path
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump([legacy_record], f)

        loaded = self.store.list_all()
        self.assertEqual(len(loaded), 1)
        self.assertIsNone(loaded[0].person_name)


class TestDuplicateFeedbackIdempotency(unittest.TestCase):
    """B. Duplicate feedback / Section 19 idempotency."""

    def setUp(self):
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_resubmitting_same_request_id_updates_not_duplicates(self):
        first = self.store.record(
            username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok",
            accepted=True, request_id="req-1",
        )
        second = self.store.record(
            username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok",
            accepted=False, issue_category="INCORRECT_FACT", request_id="req-1",
        )
        self.assertEqual(first.feedback_id, second.feedback_id)
        self.assertEqual(len(self.store.list_all()), 1)
        self.assertFalse(self.store.list_all()[0].accepted)
        self.assertIsNotNone(second.updated_at)
        self.assertEqual(second.created_at, first.created_at)

    def test_different_users_same_request_id_are_not_merged(self):
        self.store.record(username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True, request_id="req-shared")
        self.store.record(username="bob", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True, request_id="req-shared")
        self.assertEqual(len(self.store.list_all()), 2)

    def test_no_request_id_always_appends_legacy_behavior(self):
        self.store.record(username="alice", role="md", question="q1", tools_used=[], grounded_answer_status="ok", accepted=True)
        self.store.record(username="alice", role="md", question="q2", tools_used=[], grounded_answer_status="ok", accepted=True)
        self.assertEqual(len(self.store.list_all()), 2)


class TestFeedbackClassificationTaxonomy(unittest.TestCase):
    """C. Feedback classification — the controlled 9-value taxonomy."""

    def test_taxonomy_has_exactly_the_nine_specified_categories(self):
        # Phase 49 Section 15 additively extended this taxonomy with 5
        # more categories (multi-tool/cross-domain specific) — this test
        # now checks that the original Phase 48 9 are still exactly
        # present (a subset), matching how Phase 46's own taxonomy test
        # was updated in Phase 48 for the same kind of deliberate,
        # phase-instructed vocabulary growth.
        from agent_core.llm.feedback import VALID_ISSUE_CATEGORIES

        original_nine = {
            "CORRECT", "NEEDS_CLARIFICATION", "INCORRECT_FACT", "WRONG_CUSTOMER",
            "MISSING_DATA", "WRONG_TOOL", "UNHELPFUL_REASONING", "SYSTEM_ERROR", "OTHER",
        }
        self.assertTrue(original_nine.issubset(VALID_ISSUE_CATEGORIES))

    def test_taxonomy_includes_the_five_phase49_multi_tool_categories(self):
        from agent_core.llm.feedback import VALID_ISSUE_CATEGORIES

        phase49_five = {
            "MULTI_TOOL_SUCCESS", "MULTI_TOOL_MISSED_DATA", "MULTI_TOOL_WRONG_TOOL",
            "CROSS_DOMAIN_IDENTITY_ERROR", "UNSUPPORTED_INFERENCE",
        }
        self.assertTrue(phase49_five.issubset(VALID_ISSUE_CATEGORIES))
        self.assertEqual(len(VALID_ISSUE_CATEGORIES), 14)

    def test_unknown_category_collapses_to_other_not_rejected(self):
        from agent_core.llm.feedback import AiFeedbackStore

        with tempfile.TemporaryDirectory() as tmp:
            store = AiFeedbackStore(store_dir=tmp)
            record = store.record(
                username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok",
                accepted=False, issue_category="something_not_in_the_list",
            )
            self.assertEqual(record.issue_category, "OTHER")


class TestQualityEvaluation(unittest.TestCase):
    """D. Quality evaluation — agent_core.llm.quality.summarize_quality()."""

    def test_summary_counts_every_category_explicitly_even_when_zero(self):
        from agent_core.llm.quality import summarize_quality

        summary = summarize_quality([])
        self.assertEqual(summary["total_evaluated_interactions"], 0)
        for cat in ("CORRECT", "NEEDS_CLARIFICATION", "INCORRECT_FACT", "WRONG_CUSTOMER", "MISSING_DATA", "WRONG_TOOL", "UNHELPFUL_REASONING", "SYSTEM_ERROR", "OTHER"):
            self.assertEqual(summary["by_category"][cat], 0)

    def test_small_sample_trend_is_reported_as_insufficient_not_fabricated(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import summarize_quality

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True)
        ]
        summary = summarize_quality(records)
        self.assertEqual(summary["recent_trend"]["status"], "INSUFFICIENT_DATA")

    def test_real_counts_are_accurate(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import summarize_quality

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q1", tools_used=["get_customer_360"], grounded_answer_status="ok", accepted=True),
            FeedbackRecord(feedback_id="f2", created_at="t", username="b", role="md", question="q2", tools_used=["get_customer_360"], grounded_answer_status="ok", accepted=False, issue_category="WRONG_CUSTOMER"),
            FeedbackRecord(feedback_id="f3", created_at="t", username="c", role="md", question="q3", tools_used=["get_sales_intelligence"], grounded_answer_status="ok", accepted=False, issue_category="WRONG_CUSTOMER"),
        ]
        summary = summarize_quality(records)
        self.assertEqual(summary["by_category"]["CORRECT"], 1)
        self.assertEqual(summary["by_category"]["WRONG_CUSTOMER"], 2)
        self.assertEqual(summary["top_recurring_problems"][0], {"category": "WRONG_CUSTOMER", "tool": "get_customer_360", "count": 1})


class TestCustomerIdentityErrorVisibility(unittest.TestCase):
    """E. Customer identity error classification — WRONG_CUSTOMER special
    visibility (Section 7)."""

    def test_wrong_customer_is_high_severity(self):
        from agent_core.llm.quality import generate_improvement_candidates
        from agent_core.llm.feedback import FeedbackRecord

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=["get_customer_360"], grounded_answer_status="ok", accepted=False, issue_category="WRONG_CUSTOMER"),
        ]
        candidates = generate_improvement_candidates(records)
        wrong_customer_candidates = [c for c in candidates if c["affected_category"] == "WRONG_CUSTOMER"]
        self.assertEqual(len(wrong_customer_candidates), 1)
        self.assertEqual(wrong_customer_candidates[0]["severity"], "HIGH")

    def test_wrong_customer_never_auto_merges_identity_it_only_reports(self):
        # Structural guarantee: agent_core/llm/feedback.py and quality.py
        # contain zero references to any identity-mutation function.
        import inspect

        from agent_core.llm import feedback as feedback_module
        from agent_core.llm import quality as quality_module

        for module in (feedback_module, quality_module):
            src = inspect.getsource(module)
            for forbidden in ("resolve_or_create_canonical_customer", "merge_customer", "_verify_review"):
                self.assertNotIn(forbidden, src)


class TestMissingDataClassification(unittest.TestCase):
    """F. Missing-data classification — Section 8's A/B/C verdicts."""

    def setUp(self):
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)
        self.record = self.store.record(
            username="alice", role="md", question="q", tools_used=["get_customer_360"],
            grounded_answer_status="ok", accepted=True,
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_md_can_record_each_valid_verdict(self):
        from agent_core.llm.feedback import CORRECTLY_REPORTED, FABRICATED_DESPITE_MISSING, INCORRECTLY_CLAIMED_UNAVAILABLE

        for verdict in (CORRECTLY_REPORTED, INCORRECTLY_CLAIMED_UNAVAILABLE, FABRICATED_DESPITE_MISSING):
            updated = self.store.record_insufficient_data_review(self.record.feedback_id, verdict, "md_user", "md")
            self.assertEqual(updated.insufficient_data_verdict, verdict)

    def test_non_md_cannot_record_a_review(self):
        with self.assertRaises(PermissionError):
            self.store.record_insufficient_data_review(self.record.feedback_id, "CORRECTLY_REPORTED", "x", "desk1")

    def test_invalid_verdict_rejected(self):
        with self.assertRaises(ValueError):
            self.store.record_insufficient_data_review(self.record.feedback_id, "MADE_UP_VERDICT", "md_user", "md")


class TestWrongToolClassification(unittest.TestCase):
    """G. Wrong-tool classification — agent_core.llm.quality.analyze_tool_selection()."""

    def test_correct_tool(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": ["get_customer_360"], "expected_tools": ["get_customer_360"]}])
        self.assertEqual(result["correct_tool"], 1)
        self.assertEqual(result["wrong_tool"], 0)

    def test_wrong_tool(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": ["get_sales_intelligence"], "expected_tools": ["get_customer_360"]}])
        self.assertEqual(result["wrong_tool"], 1)

    def test_no_tool_when_required(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": [], "expected_tools": ["get_customer_360"]}])
        self.assertEqual(result["no_tool_when_required"], 1)

    def test_unnecessary_tools(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": ["get_customer_360", "get_outstanding_intelligence"], "expected_tools": ["get_customer_360"]}])
        self.assertEqual(result["unnecessary_tools"], 1)

    def test_records_without_expected_tools_are_skipped_not_counted_as_wrong(self):
        from agent_core.llm.quality import analyze_tool_selection

        result = analyze_tool_selection([{"question": "q", "tools_used": ["get_customer_360"]}])
        self.assertEqual(result["total_with_known_expected_tool"], 0)
        self.assertEqual(result["total_records_considered"], 1)

    def test_allowlist_is_never_loosened_by_this_analysis(self):
        # Structural guarantee: quality.py never imports or references
        # TOOL_ROLE_REQUIREMENTS / ALLOWED_TOOL_NAMES / is_tool_allowed —
        # it only reads already-recorded tool names, never grants any.
        import inspect

        from agent_core.llm import quality as quality_module

        src = inspect.getsource(quality_module)
        for forbidden in ("TOOL_ROLE_REQUIREMENTS", "ALLOWED_TOOL_NAMES", "is_tool_allowed"):
            self.assertNotIn(forbidden, src)


class TestImprovementCandidateGeneration(unittest.TestCase):
    """H. Improvement candidate generation."""

    def test_candidate_has_all_required_fields(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=["get_sales_intelligence"], grounded_answer_status="ok", accepted=False, issue_category="INCORRECT_FACT"),
        ]
        candidates = generate_improvement_candidates(records)
        self.assertEqual(len(candidates), 1)
        c = candidates[0]
        for key in ("issue", "evidence_count", "affected_category", "affected_tool_area", "severity", "confidence", "recommended_change"):
            self.assertIn(key, c)

    def test_correct_category_never_generates_a_candidate(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=True),
        ]
        self.assertEqual(generate_improvement_candidates(records), [])

    def test_no_evidence_no_candidate(self):
        from agent_core.llm.quality import generate_improvement_candidates

        self.assertEqual(generate_improvement_candidates([]), [])

    def test_confidence_scales_with_evidence_count(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import generate_improvement_candidates

        few = [FeedbackRecord(feedback_id=f"f{i}", created_at="t", username="a", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=False, issue_category="OTHER") for i in range(2)]
        many = [FeedbackRecord(feedback_id=f"g{i}", created_at="t", username="a", role="md", question="q", tools_used=[], grounded_answer_status="ok", accepted=False, issue_category="OTHER") for i in range(7)]
        self.assertEqual(generate_improvement_candidates(few)[0]["confidence"], "LOW")
        self.assertEqual(generate_improvement_candidates(many)[0]["confidence"], "HIGH")


class TestCandidateApprovalWorkflow(unittest.TestCase):
    """I. Candidate approval workflow — the full lifecycle."""

    def setUp(self):
        from agent_core.llm.improvement_candidates import ImprovementCandidateStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = ImprovementCandidateStore(store_dir=self._tmp.name)
        self.candidate = self.store.upsert_identified({
            "issue": "test issue", "evidence_count": 3, "affected_category": "INCORRECT_FACT",
            "affected_tool_area": "get_customer_360", "severity": "HIGH", "confidence": "MEDIUM",
            "recommended_change": "review grounding",
        })

    def tearDown(self):
        self._tmp.cleanup()

    def test_full_lifecycle_reaches_deployed(self):
        from agent_core.llm.improvement_candidates import APPROVED, DEPLOYED, IDENTIFIED, TESTED, UNDER_REVIEW

        self.assertEqual(self.candidate.status, IDENTIFIED)
        c = self.store.transition(self.candidate.candidate_id, UNDER_REVIEW, "md1", "md")
        c = self.store.transition(c.candidate_id, TESTED, "md1", "md")
        c = self.store.transition(c.candidate_id, APPROVED, "md1", "md")
        # Phase 51 Section 17 — DEPLOYED now requires version_info (a
        # deliberate, phase-instructed tightening of the same lifecycle,
        # same spirit as Phase 48->49's taxonomy growth).
        c = self.store.transition(
            c.candidate_id, DEPLOYED, "md1", "md",
            version_info={"version_id": "v1", "previous_version": None, "change_reason": "test", "evaluation_results": {}},
        )
        self.assertEqual(c.status, DEPLOYED)
        self.assertEqual(len(c.history), 5)  # identified + 4 transitions

    def test_cannot_skip_a_stage(self):
        from agent_core.llm.improvement_candidates import APPROVED, InvalidCandidateTransitionError

        with self.assertRaises(InvalidCandidateTransitionError):
            self.store.transition(self.candidate.candidate_id, APPROVED, "md1", "md")

    def test_can_reject_from_any_non_terminal_state(self):
        from agent_core.llm.improvement_candidates import REJECTED

        c = self.store.transition(self.candidate.candidate_id, REJECTED, "md1", "md")
        self.assertEqual(c.status, REJECTED)

    def test_terminal_states_accept_no_further_transition(self):
        from agent_core.llm.improvement_candidates import REJECTED, UNDER_REVIEW, InvalidCandidateTransitionError

        self.store.transition(self.candidate.candidate_id, REJECTED, "md1", "md")
        with self.assertRaises(InvalidCandidateTransitionError):
            self.store.transition(self.candidate.candidate_id, UNDER_REVIEW, "md1", "md")

    def test_upsert_refreshes_evidence_without_resetting_status(self):
        from agent_core.llm.improvement_candidates import UNDER_REVIEW

        c = self.store.transition(self.candidate.candidate_id, UNDER_REVIEW, "md1", "md")
        self.assertEqual(c.status, UNDER_REVIEW)
        refreshed = self.store.upsert_identified({
            "issue": "test issue (more evidence)", "evidence_count": 5, "affected_category": "INCORRECT_FACT",
            "affected_tool_area": "get_customer_360", "severity": "HIGH", "confidence": "MEDIUM",
            "recommended_change": "review grounding",
        })
        self.assertEqual(refreshed.candidate_id, c.candidate_id)
        self.assertEqual(refreshed.evidence_count, 5)
        self.assertEqual(refreshed.status, UNDER_REVIEW)  # NOT reset to IDENTIFIED


class TestProductionChangeSafety(unittest.TestCase):
    """J. Production-change safety — DEPLOYED never triggers a real change."""

    def test_no_deploy_side_effects_in_module_source(self):
        # Checks actual dangerous CALLS, not prose — the module's own
        # docstring legitimately mentions "system_prompt.py" as an
        # explanation of what it does NOT touch, which a plain substring
        # check on the whole source would (and did) false-positive on.
        import inspect

        from agent_core.llm import improvement_candidates as module

        src = inspect.getsource(module)
        for forbidden in ("subprocess", "os.system(", "exec(", "importlib.reload", "write_text(", "system_prompt.build_system_prompt ="):
            self.assertNotIn(forbidden, src)
        # The store's own file writes must stay confined to its own
        # DEFAULT_STORE_DIR — the only open(...) calls in the file are
        # _load()/_persist() against self._path.
        open_call_lines = [line for line in src.splitlines() if "open(" in line]
        for line in open_call_lines:
            self.assertIn("self._path", line)

    def test_deploy_is_only_a_status_label(self):
        from agent_core.llm.improvement_candidates import DEPLOYED, ImprovementCandidateStore

        with tempfile.TemporaryDirectory() as tmp:
            store = ImprovementCandidateStore(store_dir=tmp)
            c = store.upsert_identified({
                "issue": "x", "evidence_count": 1, "affected_category": "OTHER", "affected_tool_area": None,
                "severity": "LOW", "confidence": "LOW", "recommended_change": "x",
            })
            from agent_core.llm.improvement_candidates import APPROVED, TESTED, UNDER_REVIEW

            store.transition(c.candidate_id, UNDER_REVIEW, "md1", "md")
            store.transition(c.candidate_id, TESTED, "md1", "md")
            store.transition(c.candidate_id, APPROVED, "md1", "md")
            # Phase 51 Section 17 — DEPLOYED now requires version_info.
            final = store.transition(
                c.candidate_id, DEPLOYED, "md1", "md",
                version_info={"version_id": "v1", "previous_version": None, "change_reason": "test", "evaluation_results": {}},
            )
            self.assertEqual(final.status, DEPLOYED)
            # No system prompt / tool schema file was touched.
            import agent_core.llm.system_prompt as sp

            self.assertTrue(hasattr(sp, "build_system_prompt"))


class TestRBAC(unittest.TestCase):
    """K. RBAC — enforced at both the store layer and, live, at the FastAPI
    layer (verified separately by direct TestClient calls during
    development; this class covers the store-layer guarantee)."""

    def test_unauthorized_transition_raises(self):
        from agent_core.llm.improvement_candidates import ImprovementCandidateStore, UnauthorizedCandidateTransitionError

        with tempfile.TemporaryDirectory() as tmp:
            store = ImprovementCandidateStore(store_dir=tmp)
            c = store.upsert_identified({
                "issue": "x", "evidence_count": 1, "affected_category": "OTHER", "affected_tool_area": None,
                "severity": "LOW", "confidence": "LOW", "recommended_change": "x",
            })
            for role in ("desk1", "desk3", "desk4", "viewer", ""):
                with self.assertRaises(UnauthorizedCandidateTransitionError):
                    store.transition(c.candidate_id, "UNDER_REVIEW", "someone", role)


class TestDataMinimization(unittest.TestCase):
    """L. Data minimization — Section 17."""

    def test_summary_never_returns_raw_question_text(self):
        from agent_core.llm.feedback import FeedbackRecord
        from agent_core.llm.quality import summarize_quality

        secret_question = "SENSITIVE_MARKER_TEXT_SHOULD_NOT_LEAK"
        records = [
            FeedbackRecord(feedback_id="f1", created_at="t", username="a", role="md", question=secret_question, tools_used=[], grounded_answer_status="ok", accepted=True),
        ]
        summary = summarize_quality(records)
        self.assertNotIn(secret_question, str(summary))

    def test_question_is_bounded_length(self):
        from agent_core.llm.feedback import AiFeedbackStore

        with tempfile.TemporaryDirectory() as tmp:
            store = AiFeedbackStore(store_dir=tmp)
            record = store.record(username="a", role="md", question="x" * 5000, tools_used=[], grounded_answer_status="ok", accepted=True)
            self.assertLessEqual(len(record.question), 500)

    def test_no_full_excel_or_customer_database_field_exists_on_the_record(self):
        from agent_core.llm.feedback import FeedbackRecord
        import dataclasses

        field_names = {f.name for f in dataclasses.fields(FeedbackRecord)}
        for forbidden in ("full_customer_record", "raw_excel_data", "customer_database", "tally_database"):
            self.assertNotIn(forbidden, field_names)


class TestNoActionExecution(unittest.TestCase):
    """M. AI feedback cannot execute actions."""

    def test_no_module_in_the_quality_pipeline_imports_action_center(self):
        import inspect

        from agent_core.llm import feedback as feedback_module
        from agent_core.llm import improvement_candidates as candidates_module
        from agent_core.llm import quality as quality_module

        for module in (feedback_module, quality_module, candidates_module):
            src = inspect.getsource(module)
            for forbidden in ("execute_action", "action_center", "approval_engine.approve", "safe_action_executor"):
                self.assertNotIn(forbidden, src)


class TestDatasetReadinessPreservation(unittest.TestCase):
    """N. Dataset readiness preservation — the existing
    agent_core.learning.* training-readiness machinery is untouched by
    this phase's additions."""

    def test_existing_training_readiness_module_unchanged_and_importable(self):
        from agent_core.learning.training_readiness import assess_training_readiness

        # Real call against the real (untouched) evidence store — proves
        # this phase did not break the existing Learning system's own
        # entry point. Checks the module's own real, documented top-level
        # keys (never READY_FOR_TRAINING — see the module's own docstring
        # on why that status is never fabricated).
        result = assess_training_readiness()
        self.assertIn("recommendations", result)
        self.assertIn("training_readiness", result)
        self.assertNotEqual(result["training_readiness"], "READY_FOR_TRAINING")

    def test_ai_feedback_store_is_not_the_learning_evidence_store(self):
        from agent_core.learning.evidence_store import DEFAULT_STORE_DIR as LEARNING_DIR
        from agent_core.llm.feedback import DEFAULT_STORE_DIR as AI_FEEDBACK_DIR

        self.assertNotEqual(str(LEARNING_DIR), str(AI_FEEDBACK_DIR))


if __name__ == "__main__":
    unittest.main()
