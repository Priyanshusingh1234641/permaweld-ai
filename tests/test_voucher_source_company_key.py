"""`source_company` in the voucher stable key, and the two bugs it fixes.

Hermetic: the store is pointed at a temp directory, so no real data store
is read or written; no Tally, no network.

The two real bugs, both measured live on 2026-12-12:

1. A voucher carried forward across a company split hashed IDENTICALLY
   under either company, so a full re-ingestion under the new current
   company skipped it as a duplicate and could never re-tag it. Tally
   returned 436 FY2026-27 sales vouchers while only 132 stored records
   carried the current company.

2. `_KNOWN_CROSS_COMPANY_DUPLICATES`' entry for `PMB/26-27/CM-012`
   deleted the only surviving copy of a real voucher once the 9-Dec
   restore removed its counterpart — the ₹42,480 FY sales gap.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_core.tally_history import cross_company_dedup as ccd
from agent_core.tally_history.keys import STABLE_FIELDS, compute_stable_key
from agent_core.tally_history.store import TallyHistoricalStore

CURRENT = "Permaweld Private Limited 2026-27"
PREVIOUS = "Permaweld Private Limited 2025-2026"
OLDEST = "Permaweld Private Limited (from 1-Apr-24)"

# The real voucher, exactly as Tally returns it (verified against the raw
# Voucher Register XML on 2026-12-12: party line -42480.00,
# ISPARTYLEDGER=Yes, ISCANCELLED=No).
CM012 = {
    "date": "2026-05-05",
    "voucher_no": "PMB/26-27/CM-012",
    "party": "MEDREICH  LTD.",
    "vch_type": "Sales",
    "amount": 42480.0,
}

VOUCHER_ENTITY_TYPES = (
    "sales", "purchase", "receipt", "payment", "journal", "contra",
    "sales_return", "purchase_return",
)


def rec(data: dict, key: str | None = None, ingested_at: str = "2026-11-04T12:20:12+00:00") -> dict:
    """TallyHistoricalStore.list_all()'s own record shape."""
    return {
        "stable_record_key": key or compute_stable_key("sales", data),
        "entity_type": "sales",
        "source": "tally",
        "schema_version": 1,
        "ingested_at": ingested_at,
        "data": dict(data),
    }


class KeyDefinitionTests(unittest.TestCase):
    def test_every_summary_voucher_type_keys_on_source_company(self):
        for entity_type in VOUCHER_ENTITY_TYPES:
            with self.subTest(entity_type=entity_type):
                self.assertIn("source_company", STABLE_FIELDS[entity_type])

    def test_the_same_voucher_under_two_companies_now_hashes_differently(self):
        """Bug 1. Before this change all three were the identical digest
        (measured: 3cbf871984cdf821…), which is why re-ingestion could
        never re-tag a carried-forward voucher."""
        keys = {
            company: compute_stable_key("sales", {**CM012, "source_company": company})
            for company in (CURRENT, PREVIOUS, OLDEST)
        }
        self.assertEqual(len(set(keys.values())), 3, f"expected 3 distinct keys, got {keys}")

    def test_the_key_is_still_deterministic(self):
        data = {**CM012, "source_company": CURRENT}
        self.assertEqual(compute_stable_key("sales", data), compute_stable_key("sales", dict(data)))

    def test_a_missing_source_company_is_stable_not_an_error(self):
        """Records ingested before source_company existed carry None; the
        key must still compute rather than raising mid-migration."""
        without = compute_stable_key("sales", CM012)
        explicit_none = compute_stable_key("sales", {**CM012, "source_company": None})
        self.assertEqual(without, explicit_none)

    def test_detail_types_deliberately_do_NOT_key_on_source_company(self):
        """business_unit_classification and gst_detail reference detail
        records by source_stable_key (2,569 live references on
        2026-12-12); rekeying detail would orphan all of them."""
        for entity_type in ("sales_detail", "purchase_detail", "journal_detail"):
            with self.subTest(entity_type=entity_type):
                self.assertNotIn("source_company", STABLE_FIELDS[entity_type])

    def test_bills_already_had_it_and_still_do(self):
        for entity_type in ("outstanding", "payable"):
            with self.subTest(entity_type=entity_type):
                self.assertIn("source_company", STABLE_FIELDS[entity_type])


class RetaggingTests(unittest.TestCase):
    """Bug 1, end to end against a real (temp-dir) store."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = TallyHistoricalStore(store_dir=Path(self._tmp.name))
        self.addCleanup(self._tmp.cleanup)

    def test_a_carried_forward_voucher_can_now_be_retagged(self):
        old = {**CM012, "source_company": PREVIOUS}
        self.store.append_records("sales", [old], [compute_stable_key("sales", old)])

        new = {**CM012, "source_company": CURRENT}
        result = self.store.append_records("sales", [new], [compute_stable_key("sales", new)])

        self.assertEqual(result.records_added, 1, "the current company's copy must be stored")
        self.assertEqual(result.duplicates_skipped, 0)
        companies = {(r["data"] or {}).get("source_company") for r in self.store.list_all("sales")}
        self.assertEqual(companies, {PREVIOUS, CURRENT})

    def test_the_same_company_s_identical_voucher_is_still_a_duplicate(self):
        """The append-only dedup guarantee must survive the change."""
        data = {**CM012, "source_company": CURRENT}
        key = compute_stable_key("sales", data)
        self.store.append_records("sales", [data], [key])
        result = self.store.append_records("sales", [dict(data)], [key])
        self.assertEqual(result.records_added, 0)
        self.assertEqual(result.duplicates_skipped, 1)
        self.assertEqual(self.store.count("sales"), 1)

    def test_read_time_dedup_collapses_the_retagged_pair_to_one(self):
        """So re-tagging cannot double-count: Tier 1 groups on date +
        voucher_no + vch_type and keeps the current company's copy."""
        records = [
            rec({**CM012, "source_company": PREVIOUS}),
            rec({**CM012, "source_company": CURRENT}),
        ]
        with patch("utils.tally_company.get_target_companies", return_value=[{"name": CURRENT}]):
            kept = ccd.dedupe_cross_company_voucher_records(records)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["data"]["source_company"], CURRENT)
        self.assertEqual(sum(r["data"]["amount"] for r in kept), 42480.0)


class RekeyMigrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = TallyHistoricalStore(store_dir=Path(self._tmp.name))
        self.addCleanup(self._tmp.cleanup)

    def _seed_with_old_style_keys(self, rows: list[dict]) -> list[str]:
        """Store records under the PRE-change key (no source_company),
        which is the state the real store was in."""
        old_fields = ("date", "voucher_no", "party", "vch_type", "amount")
        keys = []
        with patch.dict(STABLE_FIELDS, {"sales": old_fields}):
            for row in rows:
                key = compute_stable_key("sales", row)
                keys.append(key)
                self.store.append_records("sales", [row], [key])
        return keys

    def test_rekey_moves_every_record_and_loses_none(self):
        rows = [
            {**CM012, "source_company": PREVIOUS},
            {"date": "2026-06-01", "voucher_no": "S-1", "party": "ACME", "vch_type": "Sales",
             "amount": 1000.0, "source_company": CURRENT},
        ]
        old_keys = self._seed_with_old_style_keys(rows)
        self.assertEqual(self.store.count("sales"), 2)

        report = self.store.rekey_records(("sales",))

        self.assertEqual(report["rekeyed"], 2)
        self.assertEqual(report["collisions"], 0)
        self.assertEqual(self.store.count("sales"), 2, "a rekey must never add or drop a record")
        for old_key in old_keys:
            self.assertIsNone(self.store.get_record(old_key), "the old key must be gone")
        for row in rows:
            new_key = compute_stable_key("sales", row)
            stored = self.store.get_record(new_key)
            self.assertIsNotNone(stored, "the record must be findable under its new key")
            self.assertEqual(stored["stable_record_key"], new_key)

    def test_rekey_preserves_data_and_provenance_exactly(self):
        row = {**CM012, "source_company": PREVIOUS}
        self._seed_with_old_style_keys([row])
        before = dict(self.store.list_all("sales")[0])

        self.store.rekey_records(("sales",))
        after = self.store.list_all("sales")[0]

        self.assertEqual(after["data"], before["data"])
        self.assertEqual(after["ingested_at"], before["ingested_at"], "provenance must not be rewritten")
        self.assertEqual(after["source"], before["source"])
        self.assertEqual(after["entity_type"], before["entity_type"])
        self.assertNotEqual(after["stable_record_key"], before["stable_record_key"])

    def test_dry_run_writes_nothing(self):
        row = {**CM012, "source_company": PREVIOUS}
        old_keys = self._seed_with_old_style_keys([row])

        report = self.store.rekey_records(("sales",), dry_run=True)

        self.assertEqual(report["rekeyed"], 1)
        self.assertTrue(report["dry_run"])
        self.assertIsNotNone(self.store.get_record(old_keys[0]), "dry run must not move the record")

    def test_rekey_is_idempotent(self):
        row = {**CM012, "source_company": PREVIOUS}
        self._seed_with_old_style_keys([row])
        self.store.rekey_records(("sales",))

        second = self.store.rekey_records(("sales",))

        self.assertEqual(second["rekeyed"], 0)
        self.assertEqual(second["unchanged"], 1)
        self.assertEqual(self.store.count("sales"), 1)

    def test_rekey_leaves_other_entity_types_untouched(self):
        row = {**CM012, "source_company": PREVIOUS}
        self._seed_with_old_style_keys([row])
        detail = {"date": "2026-05-05", "voucher_no": "PMB/26-27/CM-012", "vch_type": "Sales",
                  "party": "MEDREICH  LTD.", "source_company": PREVIOUS}
        detail_key = compute_stable_key("sales_detail", detail)
        self.store.append_records("sales_detail", [detail], [detail_key])

        self.store.rekey_records(("sales",))

        self.assertIsNotNone(self.store.get_record(detail_key),
                             "sales_detail must keep its key so derived source_stable_key refs survive")


class KnownDuplicateCounterpartTests(unittest.TestCase):
    """Bug 2 — the ₹42,480 gap."""

    def _dedupe(self, records):
        with patch("utils.tally_company.get_target_companies", return_value=[{"name": CURRENT}]):
            return ccd.dedupe_cross_company_voucher_records(records)

    def test_the_last_surviving_copy_is_NOT_deleted(self):
        """Exactly the live 2026-12-12 state: the store held only the
        2025-2026 @ 2026-05-05 copy, because the restore removed the
        2026-27 @ 2026-07-31 counterpart. Tier 3 deleted it and FY sales
        silently lost Rs 42,480."""
        records = [rec({**CM012, "source_company": PREVIOUS})]
        kept = self._dedupe(records)
        self.assertEqual(len(kept), 1, "a real voucher's only copy must never be dropped")
        self.assertEqual(kept[0]["data"]["amount"], 42480.0)

    def test_it_IS_still_deleted_when_the_counterpart_survives(self):
        """The 2026-12-05 state the hardcoded entry was written for: two
        copies, so preferring the current company's is correct and the
        total must not double-count."""
        records = [
            rec({**CM012, "source_company": PREVIOUS}),
            rec({**CM012, "date": "2026-07-31", "source_company": CURRENT}),
        ]
        kept = self._dedupe(records)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["data"]["source_company"], CURRENT)
        self.assertEqual(sum(r["data"]["amount"] for r in kept), 42480.0, "never 84,960")

    def test_a_counterpart_under_the_same_company_does_not_count(self):
        """The entry names a counterpart under a SPECIFIC other company;
        another copy under the listed record's own company is not it."""
        records = [
            rec({**CM012, "source_company": PREVIOUS}),
            rec({**CM012, "date": "2026-07-31", "source_company": PREVIOUS}),
        ]
        kept = self._dedupe(records)
        dates = [r["data"]["date"] for r in kept]
        self.assertIn("2026-05-05", dates, "the listed record must survive with no named counterpart")

    def test_an_unlisted_voucher_is_never_touched_by_tier_3(self):
        records = [rec({**CM012, "voucher_no": "PMB/26-27/CM-999", "source_company": PREVIOUS})]
        self.assertEqual(len(self._dedupe(records)), 1)

    def test_the_counterpart_test_ignores_date_and_amount(self):
        """All four hardcoded entries exist precisely BECAUSE their two
        copies disagree on date and/or amount — requiring those to match
        would make the list a permanent no-op."""
        listed = rec({**CM012, "source_company": PREVIOUS})
        counterpart = rec({**CM012, "date": "2026-09-30", "amount": 33292.0, "source_company": CURRENT})
        self.assertTrue(ccd._counterpart_survives(
            (CURRENT, CM012["voucher_no"]), [listed, counterpart], listed))

    def test_counterpart_must_be_the_named_company_and_voucher_no(self):
        listed = rec({**CM012, "source_company": PREVIOUS})
        wrong_vno = rec({**CM012, "voucher_no": "SOMETHING-ELSE", "source_company": CURRENT})
        self.assertFalse(ccd._counterpart_survives(
            (CURRENT, CM012["voucher_no"]), [listed, wrong_vno], listed))
        wrong_company = rec({**CM012, "source_company": OLDEST})
        self.assertFalse(ccd._counterpart_survives(
            (CURRENT, CM012["voucher_no"]), [listed, wrong_company], listed))

    def test_a_differently_numbered_counterpart_is_honoured(self):
        """Purchase "172" defers to "PSI013017144" — a completely
        different voucher_no. A structural same-voucher_no test silently
        broke this entry and let the duplicate back in."""
        listed = rec({"date": "2026-06-03", "voucher_no": "172", "vch_type": "Purchase",
                      "party": "ITW  PP AND F KOREA LTD.", "amount": 3637410.73,
                      "source_company": PREVIOUS})
        keeper = rec({"date": "2026-06-03", "voucher_no": "PSI013017144", "vch_type": "Purchase",
                      "party": "ITW  PP AND F KOREA LTD.", "amount": 3629273.27,
                      "source_company": CURRENT})
        with patch("utils.tally_company.get_target_companies",
                   return_value=[{"name": PREVIOUS}, {"name": CURRENT}]):
            kept = ccd.dedupe_cross_company_voucher_records([listed, keeper])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["data"]["voucher_no"], "PSI013017144")

    def test_every_hardcoded_entry_names_a_usable_counterpart(self):
        """Guards against a malformed entry silently never matching, which
        would turn the whole list into a no-op without any error."""
        for key, counterpart in ccd._KNOWN_CROSS_COMPANY_DUPLICATES.items():
            with self.subTest(entry=key):
                self.assertEqual(len(key), 3)
                company, date_text, voucher_no = key
                self.assertTrue(company and voucher_no)
                self.assertRegex(date_text, r"^\d{4}-\d{2}-\d{2}$")
                self.assertEqual(len(counterpart), 2)
                cp_company, cp_voucher_no = counterpart
                self.assertTrue(cp_company and cp_voucher_no)
                self.assertNotEqual(cp_company, company,
                                    "a counterpart under the same company is not a cross-company counterpart")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
