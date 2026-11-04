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


class TestResolveQuarantineAgainstKnownCompanies(unittest.TestCase):
    """MASTER TASK v3, multi-company fix, step 4 — compares quarantined
    records against the companies now confirmed in the main store;
    confirmed matches are removed from active quarantine (not
    re-inserted — the match proves an equivalent record already
    exists); genuinely unmatched records stay quarantined."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)

        self._qtmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._qtmp.cleanup)

        self._quarantine_path = Path(self._qtmp.name, "quarantine.json")

    def _append(self, entity_type, rows, source_company):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        for r in rows:
            r["source_company"] = source_company
        self.store.append_records(entity_type, rows, keys)

    def _write_quarantine(self, records):
        with open(self._quarantine_path, "w", encoding="utf-8") as f:
            json.dump({"reason": "test", "record_count": len(records), "records": records}, f)

    def test_a_record_matching_a_known_companys_voucher_is_confirmed_and_removed(self):
        from agent_core.tally_history.quarantine import resolve_quarantine_against_known_companies

        self._append("sales", [{"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Co B")
        self._write_quarantine([
            {"stable_record_key": "q1", "entity_type": "sales", "data": {"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}},
        ])

        with patch("utils.tally_company.get_target_companies", return_value=[{"name": "Co A"}, {"name": "Co B"}]):
            result = resolve_quarantine_against_known_companies(self._quarantine_path, store=self.store)

        self.assertEqual(result["confirmed_count"], 1)
        self.assertEqual(result["confirmed_matches"], {"Co B": 1})
        self.assertEqual(result["still_quarantined_count"], 0)

        with open(self._quarantine_path, encoding="utf-8") as f:
            remaining = json.load(f)
        self.assertEqual(remaining["record_count"], 0)

    def test_a_record_matching_no_known_company_stays_quarantined(self):
        from agent_core.tally_history.quarantine import resolve_quarantine_against_known_companies

        self._append("sales", [{"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Co B")
        self._write_quarantine([
            {"stable_record_key": "q1", "entity_type": "sales", "data": {"date": "2099-01-01", "voucher_no": "V-999", "party": "Z", "vch_type": "Sales", "amount": 5.0}},
        ])

        with patch("utils.tally_company.get_target_companies", return_value=[{"name": "Co A"}, {"name": "Co B"}]):
            result = resolve_quarantine_against_known_companies(self._quarantine_path, store=self.store)

        self.assertEqual(result["confirmed_count"], 0)
        self.assertEqual(result["still_quarantined_count"], 1)
        with open(self._quarantine_path, encoding="utf-8") as f:
            remaining = json.load(f)
        self.assertEqual(remaining["record_count"], 1)

    def test_a_keyless_record_is_inferred_from_the_same_batchs_confirmed_majority(self):
        from agent_core.tally_history.quarantine import resolve_quarantine_against_known_companies

        self._append("sales", [
            {"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0},
            {"date": "2026-04-02", "voucher_no": "V-2", "party": "B", "vch_type": "Sales", "amount": 200.0},
        ], "Co B")
        self._write_quarantine([
            {"stable_record_key": "q1", "entity_type": "sales", "data": {"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}},
            {"stable_record_key": "q2", "entity_type": "sales", "data": {"date": "2026-04-02", "voucher_no": "V-2", "party": "B", "vch_type": "Sales", "amount": 200.0}},
            {"stable_record_key": "q3", "entity_type": "stock", "data": {"product": "X", "quantity": 1, "rate": 1, "value": 1, "as_on_date": "20261103"}},
        ])

        with patch("utils.tally_company.get_target_companies", return_value=[{"name": "Co A"}, {"name": "Co B"}]):
            result = resolve_quarantine_against_known_companies(self._quarantine_path, store=self.store)

        self.assertEqual(result["confirmed_count"], 2)
        self.assertEqual(result["inferred_count"], 1)
        self.assertEqual(result["inferred_matches"], {"Co B": 1})
        self.assertEqual(result["still_quarantined_count"], 0)

    def test_a_keyless_record_with_no_confirmed_batchmates_stays_quarantined(self):
        from agent_core.tally_history.quarantine import resolve_quarantine_against_known_companies

        self._write_quarantine([
            {"stable_record_key": "q1", "entity_type": "stock", "data": {"product": "X", "quantity": 1, "rate": 1, "value": 1, "as_on_date": "20261103"}},
        ])

        with patch("utils.tally_company.get_target_companies", return_value=[{"name": "Co A"}, {"name": "Co B"}]):
            result = resolve_quarantine_against_known_companies(self._quarantine_path, store=self.store)

        self.assertEqual(result["inferred_count"], 0)
        self.assertEqual(result["still_quarantined_count"], 1)

    def test_mixed_batch_confirms_some_and_keeps_others_quarantined(self):
        from agent_core.tally_history.quarantine import resolve_quarantine_against_known_companies

        self._append("sales", [{"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Co B")
        self._append("purchase", [{"date": "2024-06-01", "voucher_no": "P-1", "party": "C", "vch_type": "Purchase", "amount": 50.0}], "Co A")
        self._write_quarantine([
            {"stable_record_key": "q1", "entity_type": "sales", "data": {"date": "2026-04-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}},
            {"stable_record_key": "q2", "entity_type": "purchase", "data": {"date": "2024-06-01", "voucher_no": "P-1", "party": "C", "vch_type": "Purchase", "amount": 50.0}},
            {"stable_record_key": "q3", "entity_type": "sales", "data": {"date": "2099-01-01", "voucher_no": "V-999", "party": "Z", "vch_type": "Sales", "amount": 5.0}},
        ])

        with patch("utils.tally_company.get_target_companies", return_value=[{"name": "Co A"}, {"name": "Co B"}]):
            result = resolve_quarantine_against_known_companies(self._quarantine_path, store=self.store)

        self.assertEqual(result["confirmed_count"], 2)
        self.assertEqual(result["confirmed_matches"], {"Co B": 1, "Co A": 1})
        self.assertEqual(result["still_quarantined_count"], 1)
        self.assertEqual(result["still_quarantined"][0]["stable_record_key"], "q3")


if __name__ == "__main__":
    unittest.main()
