"""Phase 45 — Controlled Real-Data Claude Pilot.

Regression coverage for the one CRITICAL defect found and fixed during the
real-data pilot: agent_core/customer_identity/store.py's DEFAULT_STORE_DIR
was a bare relative path (`Path("data") / "customer_identity"`), resolved
against the *importing process's* cwd rather than a fixed location. The
real FastAPI service runs with cwd=fastapi_service/ (an already-documented
ambiguity — see backup_system.py's Phase 10.1 comments about the same
issue for agent_reports), where a stale 2-customer test fixture shadowed
the real 708-customer production store at the repo root. Every real
Customer 360 / Tally / customer-specific Outstanding lookup made through
the running app was silently resolving against the near-empty stale copy.

Fixed by anchoring DEFAULT_STORE_DIR to this module's own file location
(parents[2] == repo root) instead of cwd. This file proves the fix is
cwd-independent and regresses if it is ever reverted to a bare relative
path.
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


class TestCustomerIdentityStorePathIsCwdIndependent(unittest.TestCase):
    """Phase 45 regression — the exact defect: DEFAULT_STORE_DIR must not
    depend on the importing process's current working directory."""

    def test_default_store_dir_is_absolute(self):
        from agent_core.customer_identity.store import DEFAULT_STORE_DIR

        self.assertTrue(DEFAULT_STORE_DIR.is_absolute(), f"DEFAULT_STORE_DIR must be absolute, got {DEFAULT_STORE_DIR!r}")

    def test_default_store_dir_points_at_the_real_repo_root_data_dir(self):
        from agent_core.customer_identity.store import DEFAULT_STORE_DIR

        expected = REPO_ROOT / "data" / "customer_identity"
        self.assertEqual(DEFAULT_STORE_DIR, expected)

    def test_resolves_to_the_same_file_regardless_of_process_cwd(self):
        # Reproduces the exact failure mode: run a fresh interpreter with
        # cwd=fastapi_service/ (the real production convention) and
        # confirm get_customer_identity_store() still loads the real,
        # large, 700+-customer store rather than the stale local fixture.
        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.customer_identity.store import get_customer_identity_store; "
            "store = get_customer_identity_store(); store._load(); "
            "print(len(store._canonical))"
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
        # The stale fixture that used to shadow the real store had exactly
        # 2 customers; the real production store has hundreds. This
        # threshold distinguishes "reading the real store" from "reading
        # the stale fixture" without hardcoding an exact count that would
        # need updating as real customers are added.
        self.assertGreater(count, 100, "resolved to a small/stale store, not the real production customer_identity_store.json")

    def test_a_known_real_verified_customer_resolves_from_fastapi_cwd(self):
        # The exact symptom from the pilot: match_customer() for a real
        # customer name returned VERIFIED when run from the repo root, but
        # UNMATCHED when the real app's tool layer ran it (cwd=
        # fastapi_service/) prior to this fix. This is a live integration
        # test against the real customer_identity_store (never redacted —
        # it's gitignored business data, not source); the real name comes
        # from the local-only private_docs/real_data_test_fixtures.json
        # fixture (tests.real_data_fixtures), never from a literal in this
        # tracked file. See TODO_replace_real_names_in_tests.md.
        from tests.real_data_fixtures import real_name

        code = (
            "import sys; sys.path.insert(0, r'" + str(REPO_ROOT) + "'); "
            "from agent_core.customer_identity.store import get_customer_identity_store; "
            "from agent_core.customer_identity.matcher import match_customer; "
            "store = get_customer_identity_store(); "
            "r = match_customer(" + repr(real_name("Demo Customer 05")) + ", store); "
            "print(r.status)"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT / "fastapi_service"),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "VERIFIED")


if __name__ == "__main__":
    unittest.main()
