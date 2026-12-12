"""Removing vouchers Tally no longer has — the plan, and its four guards.

Hermetic: `plan_voucher_reconciliation()` is a pure function, and
`reconcile_voucher_entity()` is exercised against a fake store, so there
is no Tally, no network, no real data store and no writes anywhere.

The scenario throughout is the one that motivated the module: a restored
Tally backup in which one voucher was ALTERED (its amount changed, so it
hashes to a new stable key and the old record lingers beside it) and one
was DELETED (it simply stopped appearing in the register).
"""
from __future__ import annotations

import unittest

from agent_core.tally_history.voucher_reconciliation import (
    DEFAULT_MAX_REMOVAL_FRACTION,
    plan_voucher_reconciliation,
    reconcile_voucher_entity,
)

COMPANY = "Permaweld Private Limited 2026-27"
OLD_COMPANY = "Permaweld Private Limited 2025-2026"


def record(key: str, date: str, voucher_no: str, amount: float, company: str = COMPANY) -> dict:
    """Exactly TallyHistoricalStore.list_all()'s own record shape."""
    return {
        "stable_record_key": key,
        "entity_type": "sales",
        "source": "tally",
        "ingested_at": "2026-12-12T06:00:00+00:00",
        "data": {
            "date": date,
            "voucher_no": voucher_no,
            "party": "ACME ENGINEERING",
            "vch_type": "Sales",
            "amount": amount,
            "source_company": company,
        },
    }


class FakeStore:
    """Minimal stand-in for TallyHistoricalStore: just the two methods
    reconcile_voucher_entity() actually calls."""

    def __init__(self, records: list[dict]) -> None:
        self.records = list(records)
        self.removed: list[str] = []

    def list_all(self, entity_type: str | None = None) -> list[dict]:
        return list(self.records)

    def remove_records(self, stable_keys: list[str]) -> int:
        before = len(self.records)
        self.records = [r for r in self.records if r["stable_record_key"] not in set(stable_keys)]
        self.removed.extend(stable_keys)
        return before - len(self.records)


class PlanTests(unittest.TestCase):
    def test_an_altered_voucher_s_superseded_copy_is_stale(self):
        """The old amount's record is not in the fresh fetch, so it goes;
        the new one stays. This is the double-count case."""
        stored = [
            record("k-unchanged", "2026-05-02", "S-1", 10_000.0),
            record("k-old-amount", "2026-05-03", "S-2", 70_456.50),   # pre-restore
            record("k-new-amount", "2026-05-03", "S-2", 83_138.70),   # post-restore
        ]
        plan = plan_voucher_reconciliation(
            entity_type="sales",
            stored_records=stored,
            fetched_stable_keys={"k-unchanged", "k-new-amount"},
            source_company=COMPANY,
            from_date="20260401",
            to_date="20270331",
        )
        self.assertIsNone(plan.refused_reason)
        self.assertEqual(plan.stale_keys, ("k-old-amount",))
        self.assertEqual(plan.in_window_count, 3)

    def test_a_deleted_voucher_is_stale(self):
        """No duplicate to collapse — read-time dedup cannot help here,
        which is the whole reason this module exists."""
        stored = [
            record("k-kept", "2026-06-01", "S-10", 5_000.0),
            record("k-deleted", "2026-06-02", "S-11", 6_000.0),
        ]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-kept"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ("k-deleted",))

    def test_nothing_is_stale_when_the_fetch_matches_the_store(self):
        stored = [record("k1", "2026-04-01", "S-1", 1.0), record("k2", "2026-04-02", "S-2", 2.0)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k1", "k2"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertEqual(plan.would_remove, 0)
        self.assertIsNone(plan.refused_reason)

    # ── Guard 1 — another company's records are never touched.
    def test_another_company_s_records_are_left_alone(self):
        """The carried-over FY2026-27-dated records tagged to the previous
        company (VERIFICATION_2026-12-09.md 8.2). company_merge owns that
        decision; this module must not make it."""
        stored = [
            record("k-current", "2026-07-01", "S-20", 100.0, company=COMPANY),
            record("k-previous", "2026-07-02", "S-21", 200.0, company=OLD_COMPANY),
        ]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-current"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertEqual(plan.skipped_other_company, 1)
        self.assertEqual(plan.in_window_count, 1)

    # ── Guard 2 — outside the fetched window is out of scope.
    def test_records_outside_the_window_are_out_of_scope(self):
        stored = [
            record("k-in", "2026-05-01", "S-30", 10.0),
            record("k-before", "2026-03-31", "S-31", 20.0),
            record("k-after", "2027-04-01", "S-32", 30.0),
        ]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-in"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertEqual(plan.skipped_out_of_window, 2)

    def test_a_record_with_an_unparseable_date_is_out_of_scope_not_deleted(self):
        stored = [
            record("k-ok", "2026-05-01", "S-40", 10.0),
            record("k-baddate", "not-a-date", "S-41", 20.0),
        ]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-ok"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertEqual(plan.skipped_out_of_window, 1)

    # ── Guard 3 — an empty fetch is never authoritative.
    def test_an_empty_fetch_removes_nothing_and_says_why(self):
        stored = [record("k1", "2026-05-01", "S-50", 10.0), record("k2", "2026-05-02", "S-51", 20.0)]
        plan = plan_voucher_reconciliation(
            "sales", stored, set(), COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertIsNotNone(plan.refused_reason)
        self.assertIn("zero records", plan.refused_reason)

    # ── Guard 4 — the bulk-removal ceiling.
    def test_removing_more_than_the_ceiling_is_refused_whole(self):
        """Three of four in-window records (75%) is above the 50% ceiling,
        so NOTHING is removed — never a partial removal."""
        stored = [record(f"k{i}", f"2026-05-0{i}", f"S-{i}", float(i)) for i in range(1, 5)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k1"}, COMPANY, "20260401", "20270331",
        )
        self.assertEqual(plan.stale_keys, ())
        self.assertIsNotNone(plan.refused_reason)
        self.assertIn("ceiling", plan.refused_reason)

    def test_the_ceiling_is_configurable_and_a_loose_one_allows_the_removal(self):
        stored = [record(f"k{i}", f"2026-05-0{i}", f"S-{i}", float(i)) for i in range(1, 5)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k1"}, COMPANY, "20260401", "20270331",
            max_removal_fraction=1.0,
        )
        self.assertIsNone(plan.refused_reason)
        self.assertEqual(set(plan.stale_keys), {"k2", "k3", "k4"})

    def test_exactly_at_the_ceiling_is_allowed(self):
        """The guard triggers ABOVE the fraction, not at it — two of four
        is exactly 50% and proceeds."""
        stored = [record(f"k{i}", f"2026-05-0{i}", f"S-{i}", float(i)) for i in range(1, 5)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k1", "k2"}, COMPANY, "20260401", "20270331",
            max_removal_fraction=DEFAULT_MAX_REMOVAL_FRACTION,
        )
        self.assertIsNone(plan.refused_reason)
        self.assertEqual(set(plan.stale_keys), {"k3", "k4"})

    # ── Window handling.
    def test_both_date_formats_are_accepted_for_the_window(self):
        stored = [record("k1", "2026-05-01", "S-1", 1.0)]
        for from_date, to_date in (("20260401", "20270331"), ("2026-04-01", "2027-03-31")):
            with self.subTest(from_date=from_date):
                plan = plan_voucher_reconciliation(
                    "sales", stored, {"k1"}, COMPANY, from_date, to_date,
                )
                self.assertEqual(plan.from_date, "2026-04-01")
                self.assertEqual(plan.to_date, "2027-03-31")

    def test_a_malformed_window_raises_rather_than_guessing(self):
        with self.assertRaises(ValueError):
            plan_voucher_reconciliation("sales", [], {"k"}, COMPANY, "April 2026", "20270331")

    def test_an_inverted_window_raises(self):
        with self.assertRaises(ValueError):
            plan_voucher_reconciliation("sales", [], {"k"}, COMPANY, "20270331", "20260401")

    def test_the_window_boundaries_are_inclusive(self):
        stored = [
            record("k-first", "2026-04-01", "S-1", 1.0),
            record("k-last", "2027-03-31", "S-2", 2.0),
        ]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-other"}, COMPANY, "20260401", "20270331",
            max_removal_fraction=1.0,
        )
        self.assertEqual(set(plan.stale_keys), {"k-first", "k-last"})

    def test_a_none_source_company_matches_records_with_no_company_tag(self):
        """Records ingested before source_company existed carry None, and
        a run with no configured company must still address them rather
        than silently skipping every row."""
        stored = [record("k1", "2026-05-01", "S-1", 1.0, company=None)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-other"}, None, "20260401", "20270331", max_removal_fraction=1.0,
        )
        self.assertEqual(plan.stale_keys, ("k1",))

    def test_samples_describe_what_would_go(self):
        stored = [record("k-gone", "2026-05-03", "S-99", 1234.5)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k-other"}, COMPANY, "20260401", "20270331", max_removal_fraction=1.0,
        )
        self.assertEqual(len(plan.stale_samples), 1)
        self.assertEqual(plan.stale_samples[0]["voucher_no"], "S-99")
        self.assertEqual(plan.stale_samples[0]["amount"], 1234.5)

    def test_samples_are_capped_so_a_report_stays_readable(self):
        stored = [record(f"k{i}", "2026-05-01", f"S-{i}", float(i)) for i in range(40)]
        plan = plan_voucher_reconciliation(
            "sales", stored, {"k0"}, COMPANY, "20260401", "20270331", max_removal_fraction=1.0,
        )
        self.assertEqual(plan.would_remove, 39)
        self.assertEqual(len(plan.stale_samples), 10)

    def test_to_dict_carries_the_decision(self):
        plan = plan_voucher_reconciliation(
            "sales", [record("k1", "2026-05-01", "S-1", 1.0)], {"k1"},
            COMPANY, "20260401", "20270331",
        )
        as_dict = plan.to_dict()
        self.assertEqual(as_dict["entity_type"], "sales")
        self.assertEqual(as_dict["would_remove"], 0)
        self.assertIsNone(as_dict["refused_reason"])


class ApplyTests(unittest.TestCase):
    def test_apply_removes_exactly_the_stale_keys(self):
        store = FakeStore([
            record("k-keep", "2026-05-01", "S-1", 1.0),
            record("k-stale", "2026-05-02", "S-2", 2.0),
        ])
        result = reconcile_voucher_entity(
            "sales", {"k-keep"}, COMPANY, "20260401", "20270331", store=store,
        )
        self.assertEqual(result["records_removed"], 1)
        self.assertEqual(store.removed, ["k-stale"])
        self.assertEqual([r["stable_record_key"] for r in store.records], ["k-keep"])

    def test_dry_run_touches_nothing(self):
        store = FakeStore([
            record("k-keep", "2026-05-01", "S-1", 1.0),
            record("k-stale", "2026-05-02", "S-2", 2.0),
        ])
        result = reconcile_voucher_entity(
            "sales", {"k-keep"}, COMPANY, "20260401", "20270331", store=store, apply=False,
        )
        self.assertEqual(result["would_remove"], 1)
        self.assertEqual(result["records_removed"], 0)
        self.assertEqual(store.removed, [])
        self.assertEqual(len(store.records), 2)

    def test_a_refusal_removes_nothing_even_when_applying(self):
        store = FakeStore([record(f"k{i}", f"2026-05-0{i}", f"S-{i}", float(i)) for i in range(1, 5)])
        result = reconcile_voucher_entity(
            "sales", {"k1"}, COMPANY, "20260401", "20270331", store=store,
        )
        self.assertEqual(result["records_removed"], 0)
        self.assertIsNotNone(result["refused_reason"])
        self.assertEqual(store.removed, [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
