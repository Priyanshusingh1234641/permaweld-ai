"""MASTER TASK v3 — quarantine fix.

Covers TallyHistoricalStore.remove_records() and agent_core.tally_history.
quarantine.quarantine_records_by_ingested_at_prefix() directly against an
isolated tmp_path store — never the real data/tally_history/ store.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore


class TestRemoveRecords(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)

    def _append(self, entity_type, rows):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        self.store.append_records(entity_type, rows, keys)
        return keys

    def test_removes_exactly_the_given_keys(self):
        keys = self._append("sales", [
            {"date": "2026-01-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100},
            {"date": "2026-01-02", "voucher_no": "2", "party": "B", "vch_type": "Sales", "amount": 200},
        ])
        removed = self.store.remove_records([keys[0]])
        self.assertEqual(removed, 1)
        self.assertEqual(self.store.count("sales"), 1)
        self.assertIsNone(self.store.get_record(keys[0]))
        self.assertIsNotNone(self.store.get_record(keys[1]))

    def test_a_key_not_present_is_silently_skipped(self):
        removed = self.store.remove_records(["does-not-exist"])
        self.assertEqual(removed, 0)

    def test_removal_persists_to_disk(self):
        keys = self._append("sales", [{"date": "2026-01-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100}])
        self.store.remove_records(keys)

        reloaded = TallyHistoricalStore(store_dir=self._tmp.name)
        self.assertEqual(reloaded.count("sales"), 0)


class TestQuarantineByIngestedAtPrefix(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)

        self._qtmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._qtmp.cleanup)

        patcher = patch("agent_core.tally_history.quarantine.get_tally_historical_store", return_value=self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

        qdir_patcher = patch("agent_core.tally_history.quarantine.QUARANTINE_DIR", Path(self._qtmp.name))
        qdir_patcher.start()
        self.addCleanup(qdir_patcher.stop)

    def _append_with_fake_ingested_at(self, entity_type, rows, ingested_at):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        self.store.append_records(entity_type, rows, keys)
        # append_records() always stamps "now" — overwrite ingested_at
        # directly on the in-memory+persisted record to simulate a past run.
        for key in keys:
            self.store._records[key]["ingested_at"] = ingested_at
        self.store._persist()
        return keys

    def test_moves_matching_records_to_the_quarantine_file_and_removes_them(self):
        from agent_core.tally_history.quarantine import quarantine_records_by_ingested_at_prefix

        self._append_with_fake_ingested_at("sales", [
            {"date": "2026-04-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100},
        ], "2026-11-03T12:19:07.412978+00:00")
        self._append_with_fake_ingested_at("sales", [
            {"date": "2024-06-01", "voucher_no": "2", "party": "B", "vch_type": "Sales", "amount": 200},
        ], "2026-10-15T06:00:00+00:00")

        result = quarantine_records_by_ingested_at_prefix(
            "2026-11-03", reason="source company unknown", quarantine_filename="test_quarantine.json"
        )

        self.assertEqual(result["quarantined"], 1)
        self.assertEqual(result["by_entity_type"], {"sales": 1})
        self.assertEqual(self.store.count("sales"), 1)
        remaining = self.store.list_all("sales")
        self.assertEqual(remaining[0]["data"]["voucher_no"], "2")

    def test_quarantine_file_preserves_the_record_verbatim_with_a_reason_note(self):
        from agent_core.tally_history.quarantine import quarantine_records_by_ingested_at_prefix

        self._append_with_fake_ingested_at("sales", [
            {"date": "2026-04-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100},
        ], "2026-11-03T12:19:07.412978+00:00")

        result = quarantine_records_by_ingested_at_prefix(
            "2026-11-03", reason="source company unknown", quarantine_filename="test_quarantine.json"
        )

        with open(result["quarantine_file"], encoding="utf-8") as f:
            payload = json.load(f)
        self.assertEqual(payload["reason"], "source company unknown")
        self.assertEqual(payload["record_count"], 1)
        self.assertEqual(payload["records"][0]["data"]["voucher_no"], "1")

    def test_no_match_is_a_no_op_writes_nothing_removes_nothing(self):
        from agent_core.tally_history.quarantine import quarantine_records_by_ingested_at_prefix

        self._append_with_fake_ingested_at("sales", [
            {"date": "2024-06-01", "voucher_no": "2", "party": "B", "vch_type": "Sales", "amount": 200},
        ], "2026-10-15T06:00:00+00:00")

        result = quarantine_records_by_ingested_at_prefix(
            "2026-11-03", reason="unused", quarantine_filename="never_written.json"
        )

        self.assertEqual(result["quarantined"], 0)
        self.assertIsNone(result["quarantine_file"])
        self.assertEqual(self.store.count("sales"), 1)

    def test_refuses_to_overwrite_an_existing_quarantine_file(self):
        from agent_core.tally_history.quarantine import quarantine_records_by_ingested_at_prefix

        self._append_with_fake_ingested_at("sales", [
            {"date": "2026-04-01", "voucher_no": "1", "party": "A", "vch_type": "Sales", "amount": 100},
        ], "2026-11-03T12:19:07.412978+00:00")

        Path(self._qtmp.name, "already_exists.json").write_text("{}", encoding="utf-8")

        with self.assertRaises(FileExistsError):
            quarantine_records_by_ingested_at_prefix(
                "2026-11-03", reason="source company unknown", quarantine_filename="already_exists.json"
            )
        # Refusing to write must also refuse to remove — all or nothing.
        self.assertEqual(self.store.count("sales"), 1)


if __name__ == "__main__":
    unittest.main()
