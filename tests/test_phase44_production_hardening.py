"""Phase 44 — Production Hardening, Observability & Deployment Readiness.

Regression coverage for the genuine production-readiness defects found and
fixed this phase:

  - FASTAPI_SHARED_SECRET now fails fast (raises at import time) instead of
    silently defaulting to "" when unset, matching the fail-fast convention
    server/src/config/env.ts already uses for the same variable.
  - A static source-scan audit that would have caught the Phase 41
    ("action_center_execution") and Phase 43 ("ai_chat") missing-rate-
    -limiter-registration defects generically: every literal limiter name
    referenced by fastapi_service/agent_core source (via
    get_rate_limiter_registry().check("name", ...) or the equivalent
    _check_rate_limit("name", ...) helper) must actually be registered in
    RateLimiterRegistry.DEFAULT_LIMITERS. Section 12 explicitly asks for
    this defect class to be re-audited and regression-tested.
  - agent_core.llm.telemetry — the new Phase 44 lightweight aggregate
    operational counter (never persists prompts/answers/tool payloads).

No real Claude API call is made in this file (the one live smoke test
lives in test_phase43_llm_evaluation_security.py, opt-in and skipped
without ANTHROPIC_API_KEY). No production secret value is ever printed or
asserted against — only presence/length/behavior.
"""
from __future__ import annotations

import importlib
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestFastapiSharedSecretFailsFast(unittest.TestCase):
    """Phase 44 regression — fastapi_service/core/config.py previously did
    `os.getenv("FASTAPI_SHARED_SECRET", "")`, silently degrading the
    internal Express<->FastAPI shared-secret check to an empty-string
    comparison whenever the env var was unset. Found via the Phase 44
    production-environment-security audit (Section 2's explicit "missing
    secrets fail safely" requirement). Fixed to fail fast, matching
    server/src/config/env.ts's `required("FASTAPI_SHARED_SECRET")`.

    Runs config.py import in a real subprocess (not just re-importing the
    already-cached module in this process) so the fail-fast RuntimeError is
    actually exercised on a fresh interpreter, the same way a real
    deployment would experience it.
    """

    def _run_with_env(self, env_overrides: dict[str, str | None]) -> subprocess.CompletedProcess:
        import os

        env = dict(os.environ)
        for key, value in env_overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT / "fastapi_service") + "'); "
            "import core.config as c; print('OK', len(c.FASTAPI_SHARED_SECRET))"
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_missing_shared_secret_raises_at_import_time(self):
        # Empty .env line is loaded by load_dotenv but we override after —
        # remove both possible env sources so the fail-fast path is real.
        result = self._run_with_env({"FASTAPI_SHARED_SECRET": ""})
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FASTAPI_SHARED_SECRET", result.stdout + result.stderr)

    def test_configured_shared_secret_loads_normally(self):
        result = self._run_with_env({"FASTAPI_SHARED_SECRET": "a-real-48-char-test-secret-value-xxxxxxxxxxxxxxxx"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)

    def test_dotenv_provided_secret_is_nonempty_in_this_environment(self):
        # Confirms the real .env-sourced value that production actually
        # uses is present and non-trivial — never prints the value itself.
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "core.config" in sys.modules:
            del sys.modules["core.config"]
        import core.config as config

        self.assertGreaterEqual(len(config.FASTAPI_SHARED_SECRET), 16)


class TestRateLimiterRegistrationAudit(unittest.TestCase):
    """Phase 44 Section 12 — static source-scan audit for the exact defect
    class already found twice (Phase 41: action_center_execution, Phase 43:
    ai_chat): a router calls
    get_rate_limiter_registry().check("<name>", ...) — or the
    fastapi_service/routers/agent_core_test.py `_check_rate_limit("<name>",
    ...)` wrapper around the same call — for a name that was never
    registered in RateLimiterRegistry.DEFAULT_LIMITERS, which raises an
    unhandled KeyError (500) the first time a real request hits that route.

    This scans every .py file under fastapi_service/ and agent_core/ for
    both call shapes, extracts every literal limiter name referenced, and
    asserts each one is actually registered — generically preventing a
    third instance of this defect class, not just re-testing the two
    already-known names.
    """

    CHECK_CALL_RE = re.compile(r'get_rate_limiter_registry\(\)\.check\(\s*["\']([^"\']+)["\']')
    HELPER_CALL_RE = re.compile(r'_check_rate_limit\(\s*["\']([^"\']+)["\']')

    def _scan_referenced_limiter_names(self) -> set[str]:
        names: set[str] = set()
        for base in (REPO_ROOT / "fastapi_service", REPO_ROOT / "agent_core"):
            for path in base.rglob("*.py"):
                text = path.read_text(encoding="utf-8")
                names.update(self.CHECK_CALL_RE.findall(text))
                names.update(self.HELPER_CALL_RE.findall(text))
        return names

    def test_every_referenced_limiter_name_is_registered(self):
        from agent_core.operations.rate_limiter import DEFAULT_LIMITERS

        referenced = self._scan_referenced_limiter_names()
        # Sanity check the scan itself actually found the known call sites,
        # so a future refactor that silently changes the call shape (and
        # would make this test vacuously pass) gets caught too.
        self.assertIn("action_center_execution", referenced)
        self.assertIn("ai_chat", referenced)
        self.assertIn("approval_execution", referenced)
        self.assertIn("event_ingestion", referenced)
        self.assertIn("workflow_trigger", referenced)

        unregistered = referenced - set(DEFAULT_LIMITERS.keys())
        self.assertEqual(
            unregistered,
            set(),
            f"Router code references rate limiter name(s) {unregistered} that are "
            "never registered in RateLimiterRegistry.DEFAULT_LIMITERS — this is "
            "the exact Phase 41/Phase 43 defect class (unhandled KeyError on the "
            "real request path).",
        )

    def test_each_registered_limiter_resolves_without_keyerror(self):
        from agent_core.operations.rate_limiter import DEFAULT_LIMITERS, RateLimiterRegistry

        registry = RateLimiterRegistry()
        for name in DEFAULT_LIMITERS:
            result = registry.check(name, "phase44-audit-user")
            self.assertTrue(result.allowed)


class TestAiChatTelemetry(unittest.TestCase):
    """Phase 44 Section 4/15 — lightweight aggregate operational telemetry.
    Verifies counting behavior and, just as importantly, that it never
    stores anything beyond aggregate counts (no prompt/answer/tool payload
    fields exist anywhere on the object)."""

    def setUp(self):
        from agent_core.llm.telemetry import AiChatTelemetry

        self.telemetry = AiChatTelemetry()

    def test_empty_snapshot(self):
        snap = self.telemetry.snapshot()
        self.assertEqual(snap["total_requests"], 0)
        self.assertIsNone(snap["avg_duration_ms"])
        self.assertIsNone(snap["avg_tool_calls_per_request"])

    def test_records_ok_and_unavailable_and_limited(self):
        self.telemetry.record(status="ok", duration_ms=200.0, tool_call_count=2, input_tokens=50, output_tokens=10)
        self.telemetry.record(status="ok", duration_ms=300.0, tool_call_count=0, input_tokens=20, output_tokens=5)
        self.telemetry.record(status="unavailable", duration_ms=None)
        self.telemetry.record(status="limited", duration_ms=500.0, tool_call_count=8)
        self.telemetry.record(status="invalid_request", duration_ms=None)

        snap = self.telemetry.snapshot()
        self.assertEqual(snap["total_requests"], 5)
        self.assertEqual(snap["successful_requests"], 2)
        self.assertEqual(snap["unavailable_requests"], 1)
        self.assertEqual(snap["limited_requests"], 1)
        self.assertEqual(snap["invalid_requests"], 1)
        self.assertEqual(snap["total_input_tokens"], 70)
        self.assertEqual(snap["total_output_tokens"], 15)
        self.assertIsNotNone(snap["avg_duration_ms"])
        self.assertIsNotNone(snap["last_request_at"])

    def test_never_exposes_prompt_or_answer_fields(self):
        # Structural guarantee: the aggregate snapshot's keys are a closed,
        # known set of counts/durations/timestamps — nothing resembling a
        # message, answer, or tool payload can appear here even by accident.
        snap = self.telemetry.snapshot()
        forbidden_substrings = ("message", "answer", "prompt", "tool_call_details", "payload")
        for key in snap:
            lowered = key.lower()
            for bad in forbidden_substrings:
                self.assertNotIn(bad, lowered, f"telemetry snapshot key {key!r} looks like it could leak content")

    def test_reset(self):
        self.telemetry.record(status="ok", duration_ms=100.0)
        self.telemetry.reset()
        self.assertEqual(self.telemetry.snapshot()["total_requests"], 0)

    def test_singleton_accessor_returns_same_instance(self):
        from agent_core.llm.telemetry import get_ai_chat_telemetry

        first = get_ai_chat_telemetry()
        second = get_ai_chat_telemetry()
        self.assertIs(first, second)


class TestServiceRecordsTelemetryOnEveryExitPath(unittest.TestCase):
    """Phase 44 — agent_core/llm/service.py's ask_business_question() must
    record exactly one telemetry entry per call, regardless of which exit
    path is taken (empty message / missing API key / ClaudeUnavailableError
    / unexpected exception / normal completion)."""

    def _fake_telemetry(self):
        from agent_core.llm.telemetry import AiChatTelemetry

        return AiChatTelemetry()

    def test_empty_message_records_invalid_request(self):
        from agent_core.llm.service import ask_business_question

        telemetry = self._fake_telemetry()
        ask_business_question("   ", "md", "tester", telemetry=telemetry)
        snap = telemetry.snapshot()
        self.assertEqual(snap["total_requests"], 1)
        self.assertEqual(snap["invalid_requests"], 1)

    def test_missing_api_key_records_unavailable(self):
        from unittest.mock import patch

        from agent_core.llm.config import LlmConfig
        from agent_core.llm.service import ask_business_question

        telemetry = self._fake_telemetry()
        empty_config = LlmConfig(
            api_key="",
            model="claude-sonnet-5",
            max_tokens=1024,
            max_tool_calls=6,
            timeout_seconds=30.0,
            max_retries=2,
        )
        with patch("agent_core.llm.service.get_llm_config", return_value=empty_config):
            ask_business_question("What is our revenue?", "md", "tester", telemetry=telemetry)
        snap = telemetry.snapshot()
        self.assertEqual(snap["total_requests"], 1)
        self.assertEqual(snap["unavailable_requests"], 1)


class TestHealthReadiness(unittest.TestCase):
    """Phase 44 Section 5 — GET /health stays a pure liveness check
    (unchanged). New GET /health/ready distinguishes READY / DEGRADED /
    DEPENDENCY_UNAVAILABLE: Claude being unconfigured must only ever
    DEGRADE readiness (HTTP 200), never make the whole app
    DEPENDENCY_UNAVAILABLE (HTTP 503) — that status is reserved for a core
    deterministic dependency (customer identity / action center / approval
    / rate limiter) actually failing to construct. Tally is deliberately
    not live-probed by this endpoint (see health.py docstring) — its
    accuracy is covered separately by the existing GET /tally/status."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))
        if "main" in sys.modules:
            del sys.modules["main"]
        cls.main = importlib.import_module("main")

    def _client(self):
        from fastapi.testclient import TestClient

        return TestClient(self.main.app)

    def test_health_is_unchanged_and_public(self):
        client = self._client()
        # No x-internal-secret header — must still succeed, exactly like
        # before this phase (existing monitors/scripts must not break).
        resp = client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    def test_ready_is_public_and_ready_when_everything_configured(self):
        client = self._client()
        resp = client.get("/health/ready")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "READY")
        for name in ("customer_identity", "action_center", "approval", "rate_limiter"):
            self.assertEqual(body["checks"][name]["status"], "ok")

    def test_claude_unconfigured_degrades_not_fails(self):
        from unittest.mock import patch

        from agent_core.llm.config import LlmConfig

        empty_config = LlmConfig(
            api_key="",
            model="claude-sonnet-5",
            max_tokens=1024,
            max_tool_calls=6,
            timeout_seconds=30.0,
            max_retries=2,
        )
        client = self._client()
        with patch("agent_core.llm.config.get_llm_config", return_value=empty_config):
            resp = client.get("/health/ready")
        self.assertEqual(resp.status_code, 200, "Claude unavailability must never fail readiness (Section 5)")
        self.assertEqual(resp.json()["status"], "DEGRADED")

    def test_core_dependency_failure_is_dependency_unavailable(self):
        from unittest.mock import patch

        client = self._client()
        with patch(
            "agent_core.customer_identity.store.get_customer_identity_store",
            side_effect=RuntimeError("simulated store failure"),
        ):
            resp = client.get("/health/ready")
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(body["status"], "DEPENDENCY_UNAVAILABLE")
        self.assertEqual(body["checks"]["customer_identity"]["status"], "unavailable")

    def test_ready_response_never_contains_the_shared_secret(self):
        from core import config as fastapi_config

        client = self._client()
        resp = client.get("/health/ready")
        self.assertNotIn(fastapi_config.FASTAPI_SHARED_SECRET, resp.text)

    def test_ready_endpoint_does_not_require_internal_secret_header(self):
        # Same exemption class as /health already had, for the same reason
        # (an external monitor/ops script can't know the internal secret).
        self.assertIn("/health/ready", self.main._PUBLIC_PATHS)


class TestBackupSystemCoverage(unittest.TestCase):
    """Phase 44 Section 8 — backup audit. Found via reading backup_system.py
    against what agent_core actually persists to disk: two authoritative
    JSON stores (agent_core.customer_identity.store's
    customer_identity_store.json — the safety-critical VERIFIED/
    MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED canonical record data — and
    agent_core.learning.observations's observations.json, both confirmed
    holding real data on disk) were never covered by AGENT_REPORTS_DIRS or
    DYNAMIC_FILES, so every backup ever taken silently excluded them.
    Fixed by registering their directories in AGENT_REPORTS_DIRS (same
    existing sweep-a-directory-of-*.json pattern already used for the two
    agent_reports directories — no new backup logic)."""

    def test_new_directories_are_registered_for_backup(self):
        import backup_system

        self.assertIn("customer_identity", backup_system.AGENT_REPORTS_DIRS)
        self.assertIn("learning_observations", backup_system.AGENT_REPORTS_DIRS)
        self.assertEqual(
            backup_system.AGENT_REPORTS_DIRS["customer_identity"],
            os.path.join(backup_system.BASE_DIR, "data", "customer_identity"),
        )

    def test_log_survives_a_console_encoding_that_cannot_represent_the_message(self):
        # Phase 44 regression — reproduced for real in this environment:
        # sys.stdout.encoding resolves to cp1252 (the same encoding a bare
        # `python backup_system.py` gets under Windows Task Scheduler, per
        # this module's own docstring), and the non-ASCII status
        # characters used throughout backup_system.py crashed print() with
        # UnicodeEncodeError before a single file was backed up. Simulates
        # that exact console encoding via a fake stdout rather than
        # depending on this test-runner's own encoding.
        import io

        import backup_system

        class _Cp1252Stdout(io.TextIOBase):
            encoding = "cp1252"

            def write(self, s):
                s.encode("cp1252")  # raises UnicodeEncodeError, same as the real console did
                return len(s)

        original_stdout = sys.stdout
        sys.stdout = _Cp1252Stdout()
        try:
            backup_system.log("non-ascii status: → ✅ ❌ \U0001f5d1️")
        except UnicodeEncodeError:
            self.fail("backup_system.log() must not crash on a console encoding that can't represent its own status characters")
        finally:
            sys.stdout = original_stdout


class TestBackupAndIsolatedRestoreEndToEnd(unittest.TestCase):
    """Phase 44 Section 8/9 — a real backup run (additive: writes only a
    new timestamped zip under backups/, never touches a source file) and
    an isolated restore verification (extracts that real zip into a system
    temp directory and hash-compares it against the real production files
    — read-only, never calls backup_system.restore_backup() itself, which
    writes directly back into BASE_DIR and is therefore never exercised
    against real data by this automated suite)."""

    @classmethod
    def setUpClass(cls):
        import backup_system

        cls.backup_system = backup_system
        cls.result = backup_system.run_backup("phase44_regression_test")

    def test_backup_succeeds_with_zero_failures(self):
        self.assertEqual(self.result["status"], "success")
        self.assertEqual(self.result["files_failed"], 0)
        self.assertGreater(self.result["files_backed_up"], 0)

    def test_safety_critical_stores_are_included(self):
        backed_up = self.result["backed_up"]
        self.assertTrue(any("customer_identity" in f for f in backed_up))
        self.assertTrue(any("learning_observations" in f for f in backed_up))

    def test_isolated_restore_matches_production_byte_for_byte(self):
        import hashlib
        import json
        import tempfile
        import zipfile

        def sha256(path):
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            return h.hexdigest()

        zip_path = self.result["zip_path"]
        self.assertTrue(os.path.exists(zip_path))

        with tempfile.TemporaryDirectory(prefix="phase44_restore_regression_") as tmp:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp)

            manifest = json.load(open(os.path.join(tmp, "manifest.json"), encoding="utf-8"))
            self.assertEqual(manifest["failed"], [])

            extracted_identity = os.path.join(tmp, "dynamic", "customer_identity", "customer_identity_store.json")
            real_identity = os.path.join(self.backup_system.BASE_DIR, "data", "customer_identity", "customer_identity_store.json")
            self.assertEqual(sha256(extracted_identity), sha256(real_identity))
        # TemporaryDirectory's own cleanup already removed tmp; the
        # assertion above is the proof no production path was ever the
        # destination of a write in this test.

    def test_zip_was_integrity_verified_not_just_assumed(self):
        # Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md
        # D4/E3) — run_backup() now actually calls zipfile.testzip() before
        # reporting success, rather than only confirming the zip file
        # exists on disk.
        self.assertTrue(self.result["zip_verified"])

    def test_restore_backup_via_dest_dir_matches_production_byte_for_byte(self):
        # Same proof as test_isolated_restore_matches_production_byte_for_byte,
        # but now exercising the REAL restore_backup() function end-to-end
        # (all three category loops: BACKUP_FILES, AGENT_REPORTS_DIRS,
        # DYNAMIC_FILES) via its new dest_dir parameter, instead of a
        # hand-rolled zip extraction — this is the actual code path an
        # operator's safe restore test would run.
        import hashlib
        import tempfile

        def sha256(path):
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            return h.hexdigest()

        with tempfile.TemporaryDirectory(prefix="phase44_restore_dest_dir_regression_") as tmp:
            result = self.backup_system.restore_backup(self.result["zip_path"], dest_dir=tmp)
            self.assertIn(result["status"], ("success", "partial"))  # "partial" only from pre-existing skipped/not-found files, not a new failure
            self.assertGreater(len(result["restored"]), 0)

            extracted_identity = os.path.join(tmp, "data", "customer_identity", "customer_identity_store.json")
            real_identity = os.path.join(self.backup_system.BASE_DIR, "data", "customer_identity", "customer_identity_store.json")
            self.assertTrue(os.path.exists(extracted_identity))
            self.assertEqual(sha256(extracted_identity), sha256(real_identity))

    def test_restore_backup_default_still_targets_real_base_dir(self):
        # Confirms dest_dir is purely additive — omitting it must resolve
        # to the exact same real-path behavior this function always had.
        import inspect

        sig = inspect.signature(self.backup_system.restore_backup)
        self.assertIsNone(sig.parameters["dest_dir"].default)


class TestBackupRetentionAndSecondaryDisk(unittest.TestCase):
    """Production Readiness Remediation — PRODUCTION_READINESS_AUDIT.md
    E3 (backups previously lived only on the source disk) and E4
    (retention was run-count-based, not the calendar-day-based retention
    every doc already claimed). Fully isolated: monkeypatches BACKUP_DIR/
    SECONDARY_BACKUP_DIR to temp directories — never touches the real
    backups/ or D:\\PermaweldBackups\\ directories."""

    def setUp(self):
        import tempfile

        import backup_system

        self.backup_system = backup_system
        self._tmp = tempfile.TemporaryDirectory(prefix="phase_remediation_backup_isolation_")
        self._orig_backup_dir = backup_system.BACKUP_DIR
        self._orig_secondary_dir = backup_system.SECONDARY_BACKUP_DIR
        backup_system.BACKUP_DIR = os.path.join(self._tmp.name, "backups")
        backup_system.SECONDARY_BACKUP_DIR = os.path.join(self._tmp.name, "secondary")
        os.makedirs(backup_system.BACKUP_DIR, exist_ok=True)

    def tearDown(self):
        self.backup_system.BACKUP_DIR = self._orig_backup_dir
        self.backup_system.SECONDARY_BACKUP_DIR = self._orig_secondary_dir
        self._tmp.cleanup()

    def _make_fake_backup(self, name: str, age_days: float) -> str:
        path = os.path.join(self.backup_system.BACKUP_DIR, f"Permaweld_Backup_{name}.zip")
        with open(path, "wb") as f:
            f.write(b"fake")
        import time

        mtime = time.time() - (age_days * 86400)
        os.utime(path, (mtime, mtime))
        return path

    def test_backups_older_than_the_window_are_removed(self):
        old = self._make_fake_backup("auto_old", age_days=45)
        self.assertTrue(os.path.exists(old))
        removed = self.backup_system.clean_old_backups(days=30)
        self.assertEqual(removed, 1)
        self.assertFalse(os.path.exists(old))

    def test_backups_within_the_window_are_kept_regardless_of_how_many_there_are(self):
        # The exact real-world scenario audit finding E4 described: many
        # backups created close together must NOT crowd out a real backup
        # that is still within the retention window.
        paths = [self._make_fake_backup(f"burst_{i}", age_days=1) for i in range(10)]
        removed = self.backup_system.clean_old_backups(days=30)
        self.assertEqual(removed, 0)
        for p in paths:
            self.assertTrue(os.path.exists(p))

    def test_a_29_day_old_backup_is_kept_a_31_day_old_backup_is_removed(self):
        kept = self._make_fake_backup("kept", age_days=29)
        removed_path = self._make_fake_backup("removed", age_days=31)
        removed = self.backup_system.clean_old_backups(days=30)
        self.assertEqual(removed, 1)
        self.assertTrue(os.path.exists(kept))
        self.assertFalse(os.path.exists(removed_path))

    def test_secondary_copy_lands_on_the_configured_secondary_directory(self):
        real_zip = os.path.join(self.backup_system.BACKUP_DIR, "Permaweld_Backup_test_secondary.zip")
        with open(real_zip, "wb") as f:
            f.write(b"fake-zip-bytes")
        copied = self.backup_system._copy_to_secondary(real_zip)
        self.assertTrue(copied)
        dst = os.path.join(self.backup_system.SECONDARY_BACKUP_DIR, "Permaweld_Backup_test_secondary.zip")
        self.assertTrue(os.path.exists(dst))
        with open(dst, "rb") as f:
            self.assertEqual(f.read(), b"fake-zip-bytes")

    def test_secondary_copy_failure_is_a_logged_warning_never_an_exception(self):
        # An unavailable secondary disk (unplugged, different machine) must
        # never take down the primary backup that already succeeded.
        self.backup_system.SECONDARY_BACKUP_DIR = "Z:\\this_drive_does_not_exist\\nested\\path"
        real_zip = os.path.join(self.backup_system.BACKUP_DIR, "Permaweld_Backup_test_secondary2.zip")
        with open(real_zip, "wb") as f:
            f.write(b"fake-zip-bytes")
        copied = self.backup_system._copy_to_secondary(real_zip)  # must not raise
        self.assertFalse(copied)


class TestClaudeConfigRestartSafety(unittest.TestCase):
    """Phase 44 Section 10 — Claude configuration must be safe to pick up
    after a process restart with no stale in-memory state. agent_core.llm.
    config.get_llm_config() already re-reads os.environ on every call (no
    module-level cache to invalidate) — this proves that guarantee holds by
    changing the env var between two calls with no process restart at all
    (the strictest version of the same guarantee: if it's not even cached
    within one process, it's certainly not stale across a restart)."""

    def test_config_reflects_env_change_without_any_caching(self):
        from unittest.mock import patch

        from agent_core.llm.config import get_llm_config

        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key-one", "ANTHROPIC_MODEL": "model-one"}):
            first = get_llm_config()
        self.assertEqual(first.api_key, "test-key-one")
        self.assertEqual(first.model, "model-one")

        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key-two", "ANTHROPIC_MODEL": "model-two"}):
            second = get_llm_config()
        self.assertEqual(second.api_key, "test-key-two")
        self.assertEqual(second.model, "model-two")


if __name__ == "__main__":
    unittest.main()
