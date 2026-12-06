"""Regression tests for Smart Features Phase 2 — Daily Historical Snapshot
Infrastructure (SMART_PHASE2_IMPLEMENTATION_REPORT.md, DAILY_SNAPSHOT_DATA_MODEL.md).

Store/comparison tests use an isolated temp directory (never the real
data/agent_reports/), matching the existing convention every other
agent_core persistence module's own tests already use (kill_switch.py,
safe_action_executor.py). Capture tests that exercise real agents run
against real data files and are skipped if those files are not present in
this environment.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DB_PATH = REPO_ROOT / "data" / "permaweld.db"
STOCK_DIR = REPO_ROOT / "data" / "stock"


def make_snapshot(date: str, outstanding: float = 100.0, low_stock: int = 5, out_of_stock: int = 2, revenue: float = 1000.0, sales_date: str = "2026-01-01") -> dict:
    return {
        "snapshot_date": date,
        "captured_at": f"{date}T10:00:00+00:00",
        "sales": {
            "data_quality": "real",
            "source": "test",
            "most_recent_recorded_date": sales_date,
            "most_recent_recorded_revenue": revenue,
            "most_recent_recorded_transaction_count": 3,
            "is_today": False,
        },
        "outstanding": {"data_quality": "real", "source": "test", "total_outstanding": outstanding, "overdue_count": 10},
        "inventory": {"data_quality": "real", "source": "test", "total_products": 100, "low_stock": low_stock, "out_of_stock": out_of_stock},
        "metadata": {"triggered_by": "test", "captured_by_role": "md", "agent_errors": []},
    }


class TestDailySnapshotStore(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        self.store = DailySnapshotStore(store_dir=self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_empty_store_returns_no_snapshots(self):
        self.assertEqual(self.store.list_sorted(), [])
        self.assertEqual(self.store.get_latest_two(), (None, None))
        self.assertEqual(self.store.count(), 0)

    def test_first_upsert_creates_a_record(self):
        self.store.upsert(make_snapshot("2026-09-01"))
        self.assertEqual(self.store.count(), 1)
        record = self.store.get("2026-09-01")
        self.assertEqual(record["snapshot_date"], "2026-09-01")
        self.assertIsNotNone(record["created_at"])
        self.assertEqual(record["created_at"], record["updated_at"])

    def test_re_upserting_the_same_date_never_creates_a_second_record(self):
        """Idempotency — Option A (update in place), not Option B (reject)."""
        self.store.upsert(make_snapshot("2026-09-01", outstanding=100.0))
        self.store.upsert(make_snapshot("2026-09-01", outstanding=999.0))
        self.assertEqual(self.store.count(), 1)
        record = self.store.get("2026-09-01")
        self.assertEqual(record["outstanding"]["total_outstanding"], 999.0)

    def test_re_upsert_preserves_original_created_at_but_updates_updated_at(self):
        first = self.store.upsert(make_snapshot("2026-09-01"))
        second_input = make_snapshot("2026-09-01")
        second_input["captured_at"] = "2026-09-01T18:00:00+00:00"
        second = self.store.upsert(second_input)
        self.assertEqual(second["created_at"], first["created_at"])
        self.assertNotEqual(second["updated_at"], first["updated_at"])

    def test_persists_across_store_instances(self):
        self.store.upsert(make_snapshot("2026-09-01"))
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        reloaded = DailySnapshotStore(store_dir=self._tmpdir.name)
        self.assertEqual(reloaded.count(), 1)

    def test_list_sorted_is_chronological(self):
        self.store.upsert(make_snapshot("2026-09-03"))
        self.store.upsert(make_snapshot("2026-09-01"))
        self.store.upsert(make_snapshot("2026-09-02"))
        dates = [s["snapshot_date"] for s in self.store.list_sorted()]
        self.assertEqual(dates, ["2026-09-01", "2026-09-02", "2026-09-03"])

    def test_get_latest_two_with_one_snapshot(self):
        self.store.upsert(make_snapshot("2026-09-01"))
        latest, previous = self.store.get_latest_two()
        self.assertEqual(latest["snapshot_date"], "2026-09-01")
        self.assertIsNone(previous)

    def test_get_latest_two_with_multiple_snapshots_skips_nothing_fabricated(self):
        """A gap in dates (no 09-02) still correctly returns the real
        previous snapshot (09-01), not a fabricated interpolation."""
        self.store.upsert(make_snapshot("2026-09-01"))
        self.store.upsert(make_snapshot("2026-09-04"))
        latest, previous = self.store.get_latest_two()
        self.assertEqual(latest["snapshot_date"], "2026-09-04")
        self.assertEqual(previous["snapshot_date"], "2026-09-01")


class TestSnapshotCapture(unittest.TestCase):
    def test_non_md_role_is_rejected(self):
        from agent_core.snapshots.snapshot_capture import capture_daily_snapshot, UnauthorizedSnapshotCaptureError

        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.assertRaises(UnauthorizedSnapshotCaptureError):
                capture_daily_snapshot(role=role)

    @unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
    def test_real_capture_matches_authoritative_outstanding_exactly(self):
        import tempfile
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore
        from agent_core.snapshots.snapshot_capture import capture_daily_snapshot
        from smart_accounts import calculate_outstanding_analysis

        with tempfile.TemporaryDirectory() as tmp:
            store = DailySnapshotStore(store_dir=tmp)
            snapshot = capture_daily_snapshot(role="md", snapshot_date="2026-09-04", store=store)

            authoritative = calculate_outstanding_analysis()["total_outstanding"]
            captured = snapshot["outstanding"]["total_outstanding"]
            # Updated 2026-12-06. `total_outstanding` is now legitimately
            # None when Tally has no bill-wise data for the current
            # company (owner requirement 3 — "Not available", never a
            # fallback), and this asserted float(None), crashing instead
            # of checking the thing it exists to check. The real property
            # is that the snapshot MATCHES the authoritative figure —
            # including when that figure is "not available".
            if authoritative is None:
                self.assertIsNone(captured, "snapshot invented a figure the authoritative source does not have")
            else:
                self.assertEqual(float(captured), float(authoritative))
            self.assertIn("OutstandingAgent", snapshot["outstanding"]["source"])
            self.assertNotIn("BusinessMonitoringAgent", snapshot["outstanding"]["source"])

    @unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
    def test_real_capture_never_stores_a_raw_excel_dump(self):
        """Only a small, verified subset of fields — see
        DAILY_SNAPSHOT_DATA_MODEL.md's field-by-field list. `per_product_stock`
        was added additively in Smart Features Phase 4 (a compact
        product_name -> current_stock map, not a raw Excel dump — see
        SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md) — allowed here, but still
        checked to be exactly that shape, not an uncontrolled field."""
        import tempfile
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore
        from agent_core.snapshots.snapshot_capture import capture_daily_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            store = DailySnapshotStore(store_dir=tmp)
            snapshot = capture_daily_snapshot(role="md", snapshot_date="2026-09-04", store=store)

            allowed_outstanding_keys = {"data_quality", "source", "total_outstanding", "overdue_count", "status"}
            allowed_inventory_keys = {"data_quality", "source", "total_products", "low_stock", "out_of_stock", "status", "per_product_stock"}
            self.assertTrue(set(snapshot["outstanding"].keys()) <= allowed_outstanding_keys)
            self.assertTrue(set(snapshot["inventory"].keys()) <= allowed_inventory_keys)

            per_product = snapshot["inventory"].get("per_product_stock")
            if per_product is not None:
                self.assertIsInstance(per_product, dict)
                for product, stock in per_product.items():
                    self.assertIsInstance(product, str)
                    self.assertIsInstance(stock, (int, float))

    @unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
    def test_capturing_the_same_date_twice_stays_idempotent(self):
        import tempfile
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore
        from agent_core.snapshots.snapshot_capture import capture_daily_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            store = DailySnapshotStore(store_dir=tmp)
            capture_daily_snapshot(role="md", snapshot_date="2026-09-04", store=store)
            capture_daily_snapshot(role="md", snapshot_date="2026-09-04", store=store)
            self.assertEqual(store.count(), 1)


class TestDailyComparison(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        self.store = DailySnapshotStore(store_dir=self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_no_snapshot_at_all(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        result = build_daily_comparison(store=self.store)
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        for metric in ("outstanding", "sales", "low_stock", "out_of_stock"):
            self.assertEqual(result["comparisons"][metric]["status"], "DATA_NOT_AVAILABLE")

    def test_first_day_only_one_snapshot_never_shows_a_fabricated_zero(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01"))
        result = build_daily_comparison(store=self.store)
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result["latest_snapshot_date"], "2026-09-01")
        self.assertIsNone(result["previous_snapshot_date"])
        for metric in ("outstanding", "sales", "low_stock", "out_of_stock"):
            self.assertEqual(result["comparisons"][metric]["status"], "DATA_NOT_AVAILABLE")
            self.assertNotIn("current_value", result["comparisons"][metric])

    def test_outstanding_increase(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", outstanding=100.0))
        self.store.upsert(make_snapshot("2026-09-02", outstanding=150.0))
        result = build_daily_comparison(store=self.store)
        out = result["comparisons"]["outstanding"]
        self.assertEqual(out["status"], "AVAILABLE")
        self.assertEqual(out["current_value"], 150.0)
        self.assertEqual(out["previous_value"], 100.0)
        self.assertEqual(out["absolute_change"], 50.0)
        self.assertEqual(out["percentage_change"], 50.0)
        self.assertEqual(out["previous_snapshot_date"], "2026-09-01")

    def test_outstanding_decrease(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", outstanding=200.0))
        self.store.upsert(make_snapshot("2026-09-02", outstanding=150.0))
        result = build_daily_comparison(store=self.store)
        out = result["comparisons"]["outstanding"]
        self.assertEqual(out["absolute_change"], -50.0)
        self.assertEqual(out["percentage_change"], -25.0)

    def test_zero_change(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", outstanding=100.0))
        self.store.upsert(make_snapshot("2026-09-02", outstanding=100.0))
        result = build_daily_comparison(store=self.store)
        out = result["comparisons"]["outstanding"]
        self.assertEqual(out["status"], "AVAILABLE")
        self.assertEqual(out["absolute_change"], 0.0)
        self.assertEqual(out["percentage_change"], 0.0)

    def test_percentage_change_undefined_when_previous_is_zero(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", low_stock=0))
        self.store.upsert(make_snapshot("2026-09-02", low_stock=3))
        result = build_daily_comparison(store=self.store)
        low_stock = result["comparisons"]["low_stock"]
        self.assertEqual(low_stock["status"], "AVAILABLE")
        self.assertEqual(low_stock["absolute_change"], 3)
        self.assertIsNone(low_stock["percentage_change"])

    def test_low_stock_and_out_of_stock_both_compared_independently(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", low_stock=10, out_of_stock=2))
        self.store.upsert(make_snapshot("2026-09-02", low_stock=8, out_of_stock=5))
        result = build_daily_comparison(store=self.store)
        self.assertEqual(result["comparisons"]["low_stock"]["absolute_change"], -2)
        self.assertEqual(result["comparisons"]["out_of_stock"]["absolute_change"], 3)

    def test_sales_comparison_available_when_recorded_day_advances(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", revenue=1000.0, sales_date="2026-08-30"))
        self.store.upsert(make_snapshot("2026-09-02", revenue=1500.0, sales_date="2026-08-31"))
        result = build_daily_comparison(store=self.store)
        sales = result["comparisons"]["sales"]
        self.assertEqual(sales["status"], "AVAILABLE")
        self.assertEqual(sales["absolute_change"], 500.0)

    def test_sales_comparison_unavailable_when_recorded_day_has_not_advanced(self):
        """The core anti-fabrication guard: same underlying recorded sales
        day in both snapshots must never present as "zero change"."""
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", revenue=1000.0, sales_date="2026-06-10"))
        self.store.upsert(make_snapshot("2026-09-02", revenue=1000.0, sales_date="2026-06-10"))
        result = build_daily_comparison(store=self.store)
        sales = result["comparisons"]["sales"]
        self.assertEqual(sales["status"], "DATA_NOT_AVAILABLE")
        self.assertIn("has not", sales["reason"])

    def test_invalid_comparison_when_one_side_is_not_real(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        broken = make_snapshot("2026-09-01")
        broken["outstanding"] = {"status": "DATA_NOT_AVAILABLE"}
        self.store.upsert(broken)
        self.store.upsert(make_snapshot("2026-09-02", outstanding=150.0))
        result = build_daily_comparison(store=self.store)
        self.assertEqual(result["comparisons"]["outstanding"]["status"], "DATA_NOT_AVAILABLE")

    def test_uses_the_most_recent_two_snapshots_even_across_a_gap(self):
        from agent_core.snapshots.snapshot_comparison import build_daily_comparison

        self.store.upsert(make_snapshot("2026-09-01", outstanding=100.0))
        self.store.upsert(make_snapshot("2026-09-05", outstanding=130.0))
        result = build_daily_comparison(store=self.store)
        self.assertEqual(result["previous_snapshot_date"], "2026-09-01")
        self.assertEqual(result["latest_snapshot_date"], "2026-09-05")
        self.assertEqual(result["comparisons"]["outstanding"]["absolute_change"], 30.0)


if __name__ == "__main__":
    unittest.main()
