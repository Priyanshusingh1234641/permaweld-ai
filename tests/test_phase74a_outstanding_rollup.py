"""Phase 74A — Tally-grounded outstanding rollup.

Pure-function tests use plain in-memory fixture lists shaped exactly like
TallyHistoricalStore.list_all("outstanding")'s real return value — no
store, no file, no network, no customer-identity service call. The one
test that touches TallyHistoricalStore at all constructs its own
instance pointed at a tempfile.TemporaryDirectory(), mirroring
tests/test_phase27_tally_ingestion.py's own established isolation
pattern exactly — never the real data/tally_history/ store.

NO test in this file reads data/desk3_accounts/outstanding_data.xlsx,
writes to any real business-data file, calls the live Tally connector,
or restarts any service. rollup_outstanding_by_customer() itself is a
pure function with no I/O at all.
"""
from __future__ import annotations

import tempfile
import unittest

from agent_core.tally_history.outstanding_rollup import (
    build_outstanding_rollup_from_store,
    rollup_outstanding_by_customer,
)


def _rec(party: str, pending: float, overdue_days: int, canonical_customer_id: str | None = None, ref_no: str = "B1", due_date: str | None = "2026-10-01") -> dict:
    """Builds one fixture record in the exact shape
    normalize_outstanding_rows() + _attach_canonical_identity() produce,
    wrapped the way TallyHistoricalStore.list_all() returns it."""
    return {
        "stable_record_key": f"outstanding:{party}:{ref_no}",
        "source": "tally",
        "entity_type": "outstanding",
        "schema_version": 1,
        "ingested_at": "2026-10-07T00:00:00+00:00",
        "data": {
            "party": party,
            "ref_no": ref_no,
            "pending": pending,
            "due_date": due_date,
            "overdue_days": overdue_days,
            "canonical_customer_id": canonical_customer_id,
        },
    }


class TestEmptyAndZeroData(unittest.TestCase):
    def test_empty_list_returns_empty_list(self):
        self.assertEqual(rollup_outstanding_by_customer([]), [])

    def test_single_zero_pending_bill_still_produces_a_row_with_zero_totals(self):
        rows = rollup_outstanding_by_customer([_rec("Zero Client", 0.0, 10, "cid_zero")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_outstanding"], 0.0)
        self.assertEqual(rows[0]["aging_category"], "Normal (<60 days)")


class TestMultipleBillsOneCustomer(unittest.TestCase):
    def test_two_bills_same_canonical_id_sum_correctly(self):
        records = [
            _rec("ABC Engineers", 1000.0, 10, "cid_abc", ref_no="B1"),
            _rec("ABC Engineers", 2500.0, 40, "cid_abc", ref_no="B2"),
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["canonical_customer_id"], "cid_abc")
        self.assertEqual(row["total_outstanding"], 3500.0)
        self.assertEqual(row["bill_count"], 2)
        self.assertEqual(row["days_0_30"], 1000.0)
        self.assertEqual(row["days_30_60"], 2500.0)
        self.assertEqual(row["days_60_90"], 0.0)

    def test_three_bills_same_customer_different_buckets_all_counted(self):
        records = [
            _rec("ABC Engineers", 100.0, 5, "cid_abc", ref_no="B1"),
            _rec("ABC Engineers", 200.0, 95, "cid_abc", ref_no="B2"),
            _rec("ABC Engineers", 300.0, 400, "cid_abc", ref_no="B3"),
        ]
        rows = rollup_outstanding_by_customer(records)
        row = rows[0]
        self.assertEqual(row["total_outstanding"], 600.0)
        self.assertEqual(row["days_0_30"], 100.0)
        self.assertEqual(row["days_90_180"], 200.0)
        self.assertEqual(row["days_360_plus"], 300.0)
        self.assertEqual(row["bill_count"], 3)
        self.assertEqual(row["aging_category"], "Critical (>360 days)")


class TestMultipleCustomersNeverCrossContaminate(unittest.TestCase):
    def test_two_distinct_resolved_customers_stay_separate(self):
        records = [
            _rec("ABC Engineers", 1000.0, 10, "cid_abc"),
            _rec("XYZ Pvt Ltd", 5000.0, 10, "cid_xyz"),
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 2)
        totals = {r["canonical_customer_id"]: r["total_outstanding"] for r in rows}
        self.assertEqual(totals["cid_abc"], 1000.0)
        self.assertEqual(totals["cid_xyz"], 5000.0)

    def test_many_customers_each_bucketed_independently(self):
        records = []
        for i in range(10):
            records.append(_rec(f"Client {i}", 100.0 * (i + 1), 10, f"cid_{i}"))
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 10)
        self.assertEqual(sum(r["total_outstanding"] for r in rows), sum(100.0 * (i + 1) for i in range(10)))


class TestAgeingBucketBoundaries(unittest.TestCase):
    """Exact boundary values — the half-open ranges this module's own
    docstring commits to: [0,30),[30,60),[60,90),[90,180),[180,360),[360,inf)."""

    def _bucket_of(self, overdue_days: int) -> str:
        rows = rollup_outstanding_by_customer([_rec("Boundary Client", 1.0, overdue_days, "cid_b")])
        for bucket in ("days_0_30", "days_30_60", "days_60_90", "days_90_180", "days_180_360", "days_360_plus"):
            if rows[0][bucket] == 1.0:
                return bucket
        raise AssertionError("no bucket received the pending amount")

    def test_day_0_is_days_0_30(self):
        self.assertEqual(self._bucket_of(0), "days_0_30")

    def test_day_29_is_days_0_30(self):
        self.assertEqual(self._bucket_of(29), "days_0_30")

    def test_day_30_is_days_30_60(self):
        self.assertEqual(self._bucket_of(30), "days_30_60")

    def test_day_59_is_days_30_60(self):
        self.assertEqual(self._bucket_of(59), "days_30_60")

    def test_day_60_is_days_60_90(self):
        self.assertEqual(self._bucket_of(60), "days_60_90")

    def test_day_89_is_days_60_90(self):
        self.assertEqual(self._bucket_of(89), "days_60_90")

    def test_day_90_is_days_90_180(self):
        self.assertEqual(self._bucket_of(90), "days_90_180")

    def test_day_179_is_days_90_180(self):
        self.assertEqual(self._bucket_of(179), "days_90_180")

    def test_day_180_is_days_180_360(self):
        self.assertEqual(self._bucket_of(180), "days_180_360")

    def test_day_359_is_days_180_360(self):
        self.assertEqual(self._bucket_of(359), "days_180_360")

    def test_day_360_is_days_360_plus(self):
        self.assertEqual(self._bucket_of(360), "days_360_plus")

    def test_day_1000_is_days_360_plus(self):
        self.assertEqual(self._bucket_of(1000), "days_360_plus")

    def test_negative_overdue_days_not_yet_due_clamps_to_days_0_30(self):
        # A bill not yet due (future due_date) must still appear as real,
        # current pending — never dropped for being "too early".
        self.assertEqual(self._bucket_of(-15), "days_0_30")


class TestAgingCategoryCascadeMatchesExistingLoaderExactly(unittest.TestCase):
    def test_only_180_360_present_is_high_not_critical(self):
        rows = rollup_outstanding_by_customer([_rec("C", 1.0, 200, "cid_c")])
        self.assertEqual(rows[0]["aging_category"], "High (180-360 days)")

    def test_only_90_180_present_is_medium(self):
        rows = rollup_outstanding_by_customer([_rec("C", 1.0, 100, "cid_c")])
        self.assertEqual(rows[0]["aging_category"], "Medium (90-180 days)")

    def test_only_60_90_present_is_low(self):
        rows = rollup_outstanding_by_customer([_rec("C", 1.0, 70, "cid_c")])
        self.assertEqual(rows[0]["aging_category"], "Low (60-90 days)")

    def test_only_0_30_or_30_60_present_is_normal(self):
        rows = rollup_outstanding_by_customer([_rec("C", 1.0, 10, "cid_c")])
        self.assertEqual(rows[0]["aging_category"], "Normal (<60 days)")

    def test_highest_bucket_wins_even_when_lower_buckets_also_have_amounts(self):
        records = [
            _rec("C", 50.0, 10, "cid_c", ref_no="B1"),   # days_0_30
            _rec("C", 50.0, 400, "cid_c", ref_no="B2"),  # days_360_plus
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(rows[0]["aging_category"], "Critical (>360 days)")  # highest wins, not first


class TestCustomerIdentityHandling(unittest.TestCase):
    def test_unresolved_records_with_different_party_names_never_merge(self):
        # MATCH_REVIEW_REQUIRED/UNMATCHED at ingestion time means
        # canonical_customer_id is None (ingestion.py:89) — two distinct
        # unresolved names must stay distinct, never silently combined.
        records = [
            _rec("Ambiguous Traders", 100.0, 10, canonical_customer_id=None),
            _rec("Another Unresolved Co", 200.0, 10, canonical_customer_id=None),
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertFalse(row["identity_resolved"])
            self.assertIsNone(row["canonical_customer_id"])

    def test_same_unresolved_party_name_does_still_group_by_text(self):
        # Two bills for the identical raw party string (still unresolved)
        # legitimately belong to the same row — grouping falls back to
        # the normalized party text precisely so this case isn't lost.
        records = [
            _rec("Ambiguous Traders", 100.0, 10, canonical_customer_id=None, ref_no="B1"),
            _rec("Ambiguous Traders", 50.0, 10, canonical_customer_id=None, ref_no="B2"),
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_outstanding"], 150.0)

    def test_two_different_party_spellings_same_canonical_id_merge_correctly(self):
        # The exact case canonical_customer_id grouping exists to solve —
        # "ABC Engineers" vs "ABC Engineers Pvt Ltd" in raw Tally data,
        # already resolved to the SAME real customer at ingestion time.
        records = [
            _rec("ABC Engineers", 1000.0, 10, "cid_abc", ref_no="B1"),
            _rec("ABC ENGINEERS PVT LTD", 2000.0, 10, "cid_abc", ref_no="B2"),
        ]
        rows = rollup_outstanding_by_customer(records)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["total_outstanding"], 3000.0)
        self.assertTrue(rows[0]["identity_resolved"])

    def test_client_name_field_is_populated_from_the_first_party_string_seen(self):
        rows = rollup_outstanding_by_customer([_rec("Real Display Name Ltd", 100.0, 10, "cid_x")])
        self.assertEqual(rows[0]["client_name"], "Real Display Name Ltd")


class TestPurityAndNonMutation(unittest.TestCase):
    def test_input_list_is_never_mutated(self):
        records = [_rec("ABC Engineers", 1000.0, 10, "cid_abc")]
        original_copy = [dict(r, data=dict(r["data"])) for r in records]
        rollup_outstanding_by_customer(records)
        self.assertEqual(records, original_copy)

    def test_calling_twice_with_the_same_input_is_deterministic(self):
        records = [
            _rec("ABC Engineers", 1000.0, 10, "cid_abc", ref_no="B1"),
            _rec("XYZ Pvt Ltd", 500.0, 400, "cid_xyz", ref_no="B2"),
        ]
        first = rollup_outstanding_by_customer(records)
        second = rollup_outstanding_by_customer(records)
        self.assertEqual(first, second)


class TestBuildFromIsolatedStore(unittest.TestCase):
    """The one test that touches TallyHistoricalStore at all — an
    isolated instance pointed at a tempfile.TemporaryDirectory(), never
    the real data/tally_history/ store. Mirrors
    tests/test_phase27_tally_ingestion.py's own established pattern."""

    def test_wrapper_reads_an_isolated_store_and_matches_the_pure_function(self):
        from agent_core.tally_history.keys import compute_stable_key
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            normalized = [
                {"party": "ABC Engineers", "ref_no": "B1", "pending": 1000.0, "due_date": "2026-10-01", "overdue_days": 10, "canonical_customer_id": "cid_abc"},
                {"party": "XYZ Pvt Ltd", "ref_no": "B2", "pending": 500.0, "due_date": "2026-09-01", "overdue_days": 400, "canonical_customer_id": "cid_xyz"},
            ]
            keys = [compute_stable_key("outstanding", r) for r in normalized]
            store.append_records("outstanding", normalized, keys)

            rows = build_outstanding_rollup_from_store(store)

        self.assertEqual(len(rows), 2)
        expected = rollup_outstanding_by_customer(store.list_all("outstanding"))
        self.assertEqual(rows, expected)

    def test_wrapper_on_an_empty_isolated_store_returns_empty_list(self):
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            rows = build_outstanding_rollup_from_store(store)
        self.assertEqual(rows, [])

    def test_wrapper_only_reads_outstanding_entity_type_never_other_entities(self):
        from agent_core.tally_history.keys import compute_stable_key
        from agent_core.tally_history.store import TallyHistoricalStore

        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            sales_record = {"vch_type": "Sales", "amount": 999999.0}
            store.append_records("sales", [sales_record], [compute_stable_key("sales", sales_record)])
            rows = build_outstanding_rollup_from_store(store)
        self.assertEqual(rows, [])  # the sales record must never leak into an outstanding total


if __name__ == "__main__":
    unittest.main()
