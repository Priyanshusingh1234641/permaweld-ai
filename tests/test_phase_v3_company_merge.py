"""MASTER TASK v3 — multi-company fix, step 3: cross-company voucher
overlap resolution (owner decision: dedupe by date+voucher_no+vch_type,
prefer the newer company, report exactly what overlapped).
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

from agent_core.tally_history.company_merge import find_voucher_overlap, resolve_voucher_overlap
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore


def _record(key, entity_type, date, voucher_no, vch_type, source_company, **extra):
    return {"stable_record_key": key, "entity_type": entity_type, "data": {
        "date": date, "voucher_no": voucher_no, "vch_type": vch_type, "source_company": source_company, **extra,
    }}


class TestFindVoucherOverlap(unittest.TestCase):
    def test_a_voucher_in_only_one_company_is_not_an_overlap(self):
        records = [_record("k1", "sales", "2025-06-01", "V-1", "Sales", "Co A")]
        self.assertEqual(find_voucher_overlap(records), [])

    def test_the_same_voucher_identity_in_two_companies_is_an_overlap(self):
        records = [
            _record("k1", "sales", "2025-06-01", "V-1", "Sales", "Co A", party="A", amount=100),
            _record("k2", "sales", "2025-06-01", "V-1", "Sales", "Co B", party="A", amount=100.5),
        ]
        overlaps = find_voucher_overlap(records)
        self.assertEqual(len(overlaps), 1)
        self.assertEqual(overlaps[0]["date"], "2025-06-01")
        self.assertEqual(overlaps[0]["voucher_no"], "V-1")
        self.assertEqual(set(overlaps[0]["companies"]), {"Co A", "Co B"})

    def test_two_different_vouchers_in_two_companies_is_not_an_overlap(self):
        records = [
            _record("k1", "sales", "2025-06-01", "V-1", "Sales", "Co A"),
            _record("k2", "sales", "2026-01-01", "V-99", "Sales", "Co B"),
        ]
        self.assertEqual(find_voucher_overlap(records), [])

    def test_different_voucher_types_on_the_same_date_and_number_are_not_an_overlap(self):
        records = [
            _record("k1", "sales", "2025-06-01", "1", "Sales", "Co A"),
            _record("k2", "sales", "2025-06-01", "1", "Payment", "Co B"),
        ]
        self.assertEqual(find_voucher_overlap(records), [])


class TestResolveVoucherOverlap(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)

    def _append(self, entity_type, rows, source_company):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        for r in rows:
            r["source_company"] = source_company
        self.store.append_records(entity_type, rows, keys)

    def test_prefers_the_newer_company_removing_the_olders_version(self):
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Old Co")
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.5}], "New Co")

        result = resolve_voucher_overlap("sales", "New Co", store=self.store)

        self.assertEqual(result["overlap_count"], 1)
        self.assertEqual(result["records_removed"], 1)
        remaining = self.store.list_all("sales")
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["data"]["source_company"], "New Co")

    def test_reports_exactly_what_overlapped(self):
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Old Co")
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.5}], "New Co")

        result = resolve_voucher_overlap("sales", "New Co", store=self.store)

        self.assertEqual(len(result["overlaps"]), 1)
        overlap = result["overlaps"][0]
        self.assertEqual(overlap["voucher_no"], "V-1")
        self.assertEqual(overlap["date"], "2025-06-01")
        self.assertEqual(overlap["kept_company"], "New Co")
        self.assertEqual(overlap["removed_count"], 1)

    def test_a_non_overlapping_voucher_is_untouched(self):
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Old Co")
        self._append("sales", [{"date": "2026-01-01", "voucher_no": "V-99", "party": "B", "vch_type": "Sales", "amount": 200.0}], "New Co")

        result = resolve_voucher_overlap("sales", "New Co", store=self.store)

        self.assertEqual(result["overlap_count"], 0)
        self.assertEqual(result["records_removed"], 0)
        self.assertEqual(self.store.count("sales"), 2)

    def test_a_group_without_the_preferred_company_is_left_untouched(self):
        """Should never happen right after the preferred company's own
        full ingestion, but if it does, never guess which to keep."""
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0}], "Old Co")
        self._append("sales", [{"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 101.0}], "Other Co")

        result = resolve_voucher_overlap("sales", "New Co", store=self.store)

        self.assertEqual(result["records_removed"], 0)
        self.assertEqual(self.store.count("sales"), 2)

    def test_multiple_overlapping_groups_are_all_resolved(self):
        self._append("sales", [
            {"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.0},
            {"date": "2025-06-02", "voucher_no": "V-2", "party": "B", "vch_type": "Sales", "amount": 200.0},
        ], "Old Co")
        self._append("sales", [
            {"date": "2025-06-01", "voucher_no": "V-1", "party": "A", "vch_type": "Sales", "amount": 100.5},
            {"date": "2025-06-02", "voucher_no": "V-2", "party": "B", "vch_type": "Sales", "amount": 200.5},
        ], "New Co")

        result = resolve_voucher_overlap("sales", "New Co", store=self.store)

        self.assertEqual(result["overlap_count"], 2)
        self.assertEqual(result["records_removed"], 2)
        remaining = self.store.list_all("sales")
        self.assertEqual(len(remaining), 2)
        self.assertTrue(all(r["data"]["source_company"] == "New Co" for r in remaining))


if __name__ == "__main__":
    unittest.main()
