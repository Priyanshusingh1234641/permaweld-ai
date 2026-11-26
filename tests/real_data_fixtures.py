"""Owner request, 2026-11-26 (round 3 of the git-history name scrub) — a
handful of tests are genuine LIVE integration tests against the real
customer_identity_store/Tally data (data/, gitignored, never redacted,
since it's business data, not source). Those tests need the real customer
name as input to the live lookup, or as the expected value the live store
actually returns — a fictional placeholder in the test SOURCE can't make
that lookup succeed, since the live data itself was never renamed.

This module resolves a redacted placeholder (e.g. "Demo Customer 05") back
to the real name, from a local-only, gitignored fixture file
(private_docs/real_data_test_fixtures.json) that is never committed. If
that file — or a specific entry in it — isn't present, the caller gets a
clean, explained skip rather than a confusing lookup failure.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

FIXTURE_PATH = Path(__file__).resolve().parent.parent / "private_docs" / "real_data_test_fixtures.json"

_cache: dict[str, str] | None = None


def _load() -> dict[str, str]:
    global _cache
    if _cache is None:
        if not FIXTURE_PATH.exists():
            _cache = {}
        else:
            _cache = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    return _cache


def fixtures_available() -> bool:
    return FIXTURE_PATH.exists()


def real_name(placeholder: str) -> str:
    """Resolve a redacted placeholder to the real customer/person name.
    Raises unittest.SkipTest (with a clear reason) if the fixture file or
    this specific entry isn't present locally."""
    if not FIXTURE_PATH.exists():
        raise unittest.SkipTest(
            f"real-data fixture not present at {FIXTURE_PATH} — this is a live "
            "integration test against real, unredacted data and cannot run "
            "meaningfully without it."
        )
    data = _load()
    if placeholder not in data:
        raise unittest.SkipTest(
            f"real-data fixture at {FIXTURE_PATH} has no entry for {placeholder!r}"
        )
    return data[placeholder]


def real_names(*placeholders: str) -> list[str]:
    return [real_name(p) for p in placeholders]
