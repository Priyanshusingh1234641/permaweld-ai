"""agent_core/tally_history/sync_cursor.py's get_overall_sync_freshness()
— added 2026-12-04 for the global period selector's "Tally data as of"
freshness badge (amber >24h, red >4 days, per the owner's own spec).

Always constructs an isolated SyncCursorStore (tmp_path) — never touches
the real data/tally_history/sync_cursors.json.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.sync_cursor import SyncCursorStore, get_overall_sync_freshness


def _iso(hours_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).isoformat()


class TestGetOverallSyncFreshness(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = SyncCursorStore(store_dir=self._tmp.name)

    def test_never_synced_when_no_entity_has_ever_succeeded(self):
        result = get_overall_sync_freshness(entity_types=("sales",), store=self.store)
        self.assertEqual(result["status"], "never_synced")
        self.assertIsNone(result["last_successful_sync_at"])
        self.assertIsNone(result["hours_since_last_successful_sync"])

    def test_fresh_within_24h(self):
        self.store.record_attempt("sales", status="success", to_date="20261204", duration_seconds=1.0)
        result = get_overall_sync_freshness(entity_types=("sales",), store=self.store)
        self.assertEqual(result["status"], "fresh")
        self.assertIsNotNone(result["last_successful_sync_at"])
        self.assertLess(result["hours_since_last_successful_sync"], 24)

    def test_amber_between_24h_and_4_days(self):
        # Manually seed an entry 30 hours old (record_attempt always
        # stamps "now", so write the store state directly for a specific
        # past timestamp).
        entry = self.store.get("sales")
        entry.last_attempt_at = _iso(30)
        entry.last_status = "success"
        self.store._cursors = {"sales": entry}  # noqa: SLF001 — test-only direct seed
        self.store._persist()  # noqa: SLF001

        result = get_overall_sync_freshness(entity_types=("sales",), store=self.store)
        self.assertEqual(result["status"], "amber")

    def test_red_beyond_4_days(self):
        entry = self.store.get("sales")
        entry.last_attempt_at = _iso(4 * 24 + 1)
        entry.last_status = "success"
        self.store._cursors = {"sales": entry}  # noqa: SLF001
        self.store._persist()  # noqa: SLF001

        result = get_overall_sync_freshness(entity_types=("sales",), store=self.store)
        self.assertEqual(result["status"], "red")

    def test_an_error_only_attempt_never_counts_as_successful(self):
        self.store.record_attempt("sales", status="error", to_date=None, duration_seconds=1.0, error="boom")
        result = get_overall_sync_freshness(entity_types=("sales",), store=self.store)
        self.assertEqual(result["status"], "never_synced")

    def test_uses_the_most_recent_successful_attempt_across_entity_types_never_the_oldest(self):
        """A rarely-synced reference entity type must never make a
        genuinely fresh, actively-syncing one look stale."""
        stale_entry = self.store.get("company")
        stale_entry.last_attempt_at = _iso(400)  # weeks old
        stale_entry.last_status = "success"

        fresh_entry = self.store.get("sales")
        fresh_entry.last_attempt_at = _iso(1)
        fresh_entry.last_status = "success"

        self.store._cursors = {"company": stale_entry, "sales": fresh_entry}  # noqa: SLF001
        self.store._persist()  # noqa: SLF001

        result = get_overall_sync_freshness(entity_types=("company", "sales"), store=self.store)
        self.assertEqual(result["status"], "fresh")
        self.assertLess(result["hours_since_last_successful_sync"], 2)

    def test_defaults_to_the_voucher_entity_types_when_none_given(self):
        # No patching needed — this just proves the function doesn't
        # crash and reports "never_synced" against the isolated store
        # when called with its own default scope.
        result = get_overall_sync_freshness(store=self.store)
        self.assertEqual(result["status"], "never_synced")


if __name__ == "__main__":
    unittest.main()
