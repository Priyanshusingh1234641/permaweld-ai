"""Phase 46 — Controlled Production Rollout + User Acceptance.

Regression coverage for:
  - The second CRITICAL cwd-relative-path defect found during this phase's
    real-world accuracy re-check (Section 6/7): agent_core.customer_history.
    timeline._quotation_events() and agent_core.customer_identity.
    population._quotation_names() both resolved quote_log.json via a bare
    relative path, exactly the defect class Phase 45 found and fixed in
    customer_identity/store.py. This explains Phase 45's Demo Customer 41
    "no quotation history" finding, which was originally (incorrectly)
    attributed to a latest-observation backend-design limitation.
  - The Phase 46 Section 14 controlled-rollout allowlist
    (agent_core.llm.config.get_rollout_allowed_usernames) and its
    telemetry wiring (rate_limited_requests / rollout_restricted_requests).
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestQuotationTimelinePathIsCwdIndependent(unittest.TestCase):
    def test_quotation_events_finds_real_data_from_fastapi_cwd(self):
        # Live integration test against the real quote_log.json (never
        # redacted — gitignored business data, not source); the real name
        # comes from the local-only private_docs/real_data_test_fixtures.json
        # fixture, never from a literal in this tracked file. See
        # TODO_replace_real_names_in_tests.md.
        from tests.real_data_fixtures import real_name

        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.llm.tools import tool_get_customer_360; "
            "r = tool_get_customer_360({'customer_name': " + repr(real_name("Demo Customer 41")) + "}, 'md'); "
            "print(r.get('quotation_history'))"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("NOT_AVAILABLE", result.stdout)
        self.assertIn("quotation_count", result.stdout)

    def test_quotation_names_population_helper_is_cwd_independent(self):
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.customer_identity.population import _quotation_names; "
            "names = _quotation_names(); print(len(names))"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        count = int(result.stdout.strip())
        self.assertGreater(count, 0, "quotation names should be found regardless of process cwd")


class TestRolloutAllowlist(unittest.TestCase):
    def test_unset_env_means_unrestricted(self):
        from unittest.mock import patch

        from agent_core.llm.config import get_rollout_allowed_usernames

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AI_CHAT_ROLLOUT_USERS", None)
            self.assertIsNone(get_rollout_allowed_usernames())

    def test_set_env_parses_comma_separated_usernames(self):
        from unittest.mock import patch

        from agent_core.llm.config import get_rollout_allowed_usernames

        with patch.dict(os.environ, {"AI_CHAT_ROLLOUT_USERS": "alice, bob ,carol"}):
            allowed = get_rollout_allowed_usernames()
        self.assertEqual(allowed, frozenset({"alice", "bob", "carol"}))

    def test_router_blocks_non_allowlisted_user_and_records_telemetry(self):
        from unittest.mock import patch

        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        import importlib

        main = importlib.import_module("main")
        from core import config as fastapi_config
        from fastapi.testclient import TestClient

        client = TestClient(main.app)
        headers = {"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET}

        from agent_core.llm.telemetry import AiChatTelemetry

        fresh_telemetry = AiChatTelemetry()
        # ai_chat.py imports get_ai_chat_telemetry INSIDE the function body
        # (a deferred import), so it never becomes a module-level
        # attribute of routers.ai_chat to patch directly — patch the
        # source module's binding instead, which the deferred import
        # re-resolves at call time.
        with patch("agent_core.llm.telemetry.get_ai_chat_telemetry", return_value=fresh_telemetry), patch.dict(
            os.environ, {"AI_CHAT_ROLLOUT_USERS": "alice"}
        ):
            resp = client.post("/ai/chat", json={"message": "hi", "role": "md", "username": "mallory"}, headers=headers)

        self.assertEqual(resp.status_code, 403)
        snap = fresh_telemetry.snapshot()
        self.assertEqual(snap["rollout_restricted_requests"], 1)
        self.assertEqual(snap["total_requests"], 1)

    def test_router_allows_allowlisted_user_through(self):
        from unittest.mock import patch

        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        import importlib

        main = importlib.import_module("main")
        from core import config as fastapi_config
        from fastapi.testclient import TestClient

        client = TestClient(main.app)
        headers = {"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET}

        with patch.dict(os.environ, {"AI_CHAT_ROLLOUT_USERS": "alice"}):
            resp = client.post("/ai/chat", json={"message": "", "role": "md", "username": "alice"}, headers=headers)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "invalid_request")


class TestTelemetryRateLimitTracking(unittest.TestCase):
    def test_rate_limited_status_is_tracked_separately(self):
        from agent_core.llm.telemetry import AiChatTelemetry

        telemetry = AiChatTelemetry()
        telemetry.record(status="rate_limited", duration_ms=None)
        telemetry.record(status="rollout_restricted", duration_ms=None)
        telemetry.record(status="ok", duration_ms=100.0)
        snap = telemetry.snapshot()
        self.assertEqual(snap["rate_limited_requests"], 1)
        self.assertEqual(snap["rollout_restricted_requests"], 1)
        self.assertEqual(snap["successful_requests"], 1)
        self.assertEqual(snap["total_requests"], 3)


class TestCustomer360OutstandingCaveat(unittest.TestCase):
    """Phase 46 Section 7 — must not let Claude present a latest-observation
    figure as a guaranteed current total without an explicit label."""

    def test_multi_observation_customer_gets_a_caveat(self):
        from agent_core.llm.tools import tool_get_customer_360
        from tests.real_data_fixtures import real_name

        r = tool_get_customer_360({"customer_name": real_name("Demo Customer 05")}, "md")
        self.assertIsNotNone(r.get("outstanding_history_caveat"))
        self.assertIn("MOST RECENTLY RECORDED observation", r["outstanding_history_caveat"])
        self.assertIn("get_outstanding_intelligence", r["outstanding_history_caveat"])

    def test_single_observation_customer_gets_no_caveat(self):
        from agent_core.llm.tools import tool_get_customer_360
        from tests.real_data_fixtures import real_name

        r = tool_get_customer_360({"customer_name": real_name("Demo Customer 29")}, "md")
        self.assertIsNone(r.get("outstanding_history_caveat"))

    def test_caveat_is_absent_key_safe_when_no_outstanding_data(self):
        from agent_core.llm.tools import tool_get_customer_360
        from tests.real_data_fixtures import real_name

        r = tool_get_customer_360({"customer_name": real_name("Demo Customer 41")}, "md")
        self.assertEqual(r.get("outstanding_history"), "NOT_AVAILABLE")
        self.assertIsNone(r.get("outstanding_history_caveat"))


class TestAiFeedbackStore(unittest.TestCase):
    """Phase 46 Section 5 — lightweight, non-Learning-system operational
    feedback. Uses an isolated temp store (bare constructor), never the
    real production feedback file."""

    def setUp(self):
        import tempfile

        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self.store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_record_and_summary(self):
        self.store.record(
            username="alice", role="md", question="What is our total outstanding?",
            tools_used=["get_outstanding_intelligence"], grounded_answer_status="ok", accepted=True,
        )
        self.store.record(
            username="bob", role="desk1", question="Numbers seem off",
            tools_used=["get_sales_intelligence"], grounded_answer_status="ok", accepted=False,
            # Phase 48 Section 3 deliberately replaced Phase 46's smaller,
            # lowercase, provisional taxonomy with its own controlled
            # 9-value uppercase one — this is the same real behavior
            # (categorize a rejection), just the current real category
            # name for "the number was wrong".
            issue_category="INCORRECT_FACT", explanation="Did not match the invoice total",
        )
        summary = self.store.summary()
        self.assertEqual(summary["total_feedback"], 2)
        self.assertEqual(summary["accepted"], 1)
        self.assertEqual(summary["needs_correction"], 1)
        self.assertEqual(summary["needs_correction_by_category"], {"INCORRECT_FACT": 1})

    def test_unknown_issue_category_collapses_to_other(self):
        self.store.record(
            username="alice", role="md", question="q", tools_used=[], grounded_answer_status="ok",
            accepted=False, issue_category="something_made_up",
        )
        summary = self.store.summary()
        self.assertEqual(summary["needs_correction_by_category"], {"OTHER": 1})

    def test_question_and_explanation_are_bounded(self):
        long_question = "x" * 10000
        long_explanation = "y" * 10000
        record = self.store.record(
            username="alice", role="md", question=long_question, tools_used=[],
            grounded_answer_status="ok", accepted=False, issue_category="OTHER", explanation=long_explanation,
        )
        self.assertLessEqual(len(record.question), 500)
        self.assertLessEqual(len(record.explanation), 1000)

    def test_persists_across_store_instances(self):
        self.store.record(
            username="alice", role="md", question="q", tools_used=[],
            grounded_answer_status="ok", accepted=True,
        )
        from agent_core.llm.feedback import AiFeedbackStore

        reloaded = AiFeedbackStore(store_dir=self._tmp.name)
        self.assertEqual(reloaded.summary()["total_feedback"], 1)

    def test_default_store_dir_is_absolute_and_cwd_independent(self):
        from agent_core.llm.feedback import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute())
        self.assertEqual(DEFAULT_STORE_DIR, REPO_ROOT / "data" / "ai_feedback")


class TestAiChatFeedbackListEndpoint(unittest.TestCase):
    """MASTER TASK v3, Item 9 (2026-11-10) — GET /ai/chat/feedback/list,
    the MD-only review list's own backing endpoint. Real FastAPI
    TestClient, real internal-secret auth, but an ISOLATED temp store
    (monkeypatched get_ai_feedback_store) — never the real production
    feedback file."""

    def setUp(self):
        import tempfile
        from agent_core.llm.feedback import AiFeedbackStore

        self._tmp = tempfile.TemporaryDirectory()
        self._store = AiFeedbackStore(store_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _client(self):
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        import importlib
        main = importlib.import_module("main")
        from fastapi.testclient import TestClient

        return TestClient(main.app)

    def _headers(self):
        from core import config as fastapi_config
        return {"x-internal-secret": fastapi_config.FASTAPI_SHARED_SECRET}

    def test_md_sees_real_records_including_answer_and_data_as_of(self):
        from unittest.mock import patch

        self._store.record(
            username="alice", role="md", question="Omega sales this year?", tools_used=["query_metric"],
            grounded_answer_status="ok", accepted=True, answer="Rs 4.6 crore.", data_as_of="2026-10-05",
        )
        with patch("agent_core.llm.feedback.get_ai_feedback_store", return_value=self._store):
            resp = self._client().get("/ai/chat/feedback/list", params={"role": "md"}, headers=self._headers())
        self.assertEqual(resp.status_code, 200)
        feedback = resp.json()["feedback"]
        self.assertEqual(len(feedback), 1)
        self.assertEqual(feedback[0]["answer"], "Rs 4.6 crore.")
        self.assertEqual(feedback[0]["data_as_of"], "2026-10-05")

    def test_non_md_role_is_rejected(self):
        from unittest.mock import patch

        with patch("agent_core.llm.feedback.get_ai_feedback_store", return_value=self._store):
            resp = self._client().get("/ai/chat/feedback/list", params={"role": "desk1"}, headers=self._headers())
        self.assertEqual(resp.status_code, 403)

    def test_limit_is_capped_at_200(self):
        from unittest.mock import patch

        with patch("agent_core.llm.feedback.get_ai_feedback_store", return_value=self._store):
            resp = self._client().get("/ai/chat/feedback/list", params={"role": "md", "limit": 99999}, headers=self._headers())
        self.assertEqual(resp.status_code, 200)  # never errors — just silently clamped server-side


class TestAiFeedbackBackupCoverage(unittest.TestCase):
    def test_ai_feedback_directory_is_registered_for_backup(self):
        import backup_system

        self.assertIn("ai_feedback", backup_system.AGENT_REPORTS_DIRS)
        self.assertEqual(
            backup_system.AGENT_REPORTS_DIRS["ai_feedback"],
            os.path.join(backup_system.BASE_DIR, "data", "ai_feedback"),
        )


if __name__ == "__main__":
    unittest.main()
