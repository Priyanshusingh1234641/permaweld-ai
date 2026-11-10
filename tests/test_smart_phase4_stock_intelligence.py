"""Regression tests for Smart Features Phase 4 — Smart Stock Intelligence
(SMART_PHASE4_IMPLEMENTATION_REPORT.md, SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md,
STOCK_DATA_AUTHORITY_REPORT.md, STOCK_RECONCILIATION_RULES.md).

Real-data tests are skipped if the underlying stock Excel files are not
present in this environment. Comparison-history tests use an isolated temp
DailySnapshotStore (never the real data/agent_reports/), matching Phase 2/3.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

STOCK_DIR = REPO_ROOT / "data" / "stock"


def _real_stock_available() -> bool:
    return STOCK_DIR.exists() and any(STOCK_DIR.glob("*.xlsx"))


class TestStockStatus(unittest.TestCase):
    def test_healthy(self):
        from agent_core.stock_intelligence.stock_status import HEALTHY, classify_stock_status

        self.assertEqual(classify_stock_status(5), HEALTHY)
        self.assertEqual(classify_stock_status(100), HEALTHY)

    def test_low_stock(self):
        from agent_core.stock_intelligence.stock_status import LOW_STOCK, classify_stock_status

        self.assertEqual(classify_stock_status(1), LOW_STOCK)
        self.assertEqual(classify_stock_status(4.9), LOW_STOCK)

    def test_critical_stock(self):
        from agent_core.stock_intelligence.stock_status import CRITICAL_STOCK, classify_stock_status

        self.assertEqual(classify_stock_status(0), CRITICAL_STOCK)
        self.assertEqual(classify_stock_status(-1), CRITICAL_STOCK)

    def test_missing_value_is_data_unavailable_not_fabricated(self):
        from agent_core.stock_intelligence.stock_status import DATA_UNAVAILABLE, classify_stock_status

        self.assertEqual(classify_stock_status(None), DATA_UNAVAILABLE)


class TestProductIntelligenceServiceItemPassthrough(unittest.TestCase):
    """MASTER TASK v3, Item 6 (2026-11-10) — mocked, never needs the real
    Excel fixture. build_product_table() must pass is_service_item
    through unchanged (never re-derive it) so downstream callers
    (stock_health_summary.py) can exclude service rows from physical-
    stock counts while this table itself keeps listing every real
    product, services included."""

    def test_is_service_item_is_passed_through_from_the_source_row(self):
        import pandas as pd
        from unittest.mock import patch

        import agent_core.stock_intelligence.product_intelligence as pi

        combined_df = pd.DataFrame([
            {"product_name": "OMEGA 77", "category": "OMEGA", "current_stock": 10, "qty_in": 10, "is_service_item": False},
            {"product_name": "System Sustenance Audit", "category": "CTRL", "current_stock": 0, "qty_in": 0, "is_service_item": True},
        ])
        with patch("agent_core.agents._shared_inventory_data.load_combined_stock_df", return_value=combined_df), \
             patch("agent_core.agents._shared_inventory_data.compute_dispatch_totals_by_product", return_value={}), \
             patch("agent_core.agents._shared_inventory_data.load_dispatch_df", return_value=pd.DataFrame()):
            table = pi.build_product_table()

        by_name = {row["product"]: row for row in table}
        self.assertFalse(by_name["OMEGA 77"]["is_service_item"])
        self.assertTrue(by_name["System Sustenance Audit"]["is_service_item"])

    def test_missing_column_defaults_to_not_a_service_item(self):
        import pandas as pd
        from unittest.mock import patch

        import agent_core.stock_intelligence.product_intelligence as pi

        combined_df = pd.DataFrame([{"product_name": "Legacy Item", "category": "OMEGA", "current_stock": 10, "qty_in": 10}])
        with patch("agent_core.agents._shared_inventory_data.load_combined_stock_df", return_value=combined_df), \
             patch("agent_core.agents._shared_inventory_data.compute_dispatch_totals_by_product", return_value={}), \
             patch("agent_core.agents._shared_inventory_data.load_dispatch_df", return_value=pd.DataFrame()):
            table = pi.build_product_table()

        self.assertFalse(table[0]["is_service_item"])


@unittest.skipUnless(_real_stock_available(), "real stock data not present in this environment")
class TestProductIntelligence(unittest.TestCase):
    def setUp(self):
        from agent_core.stock_intelligence.product_intelligence import build_product_table

        self.table = build_product_table()

    def test_every_product_has_a_stock_status_and_movement_classification(self):
        self.assertGreater(len(self.table), 0)
        for row in self.table:
            self.assertIn(row["stock_status"], ("HEALTHY", "LOW STOCK", "CRITICAL STOCK", "DATA UNAVAILABLE"))
            self.assertIn(row["movement_classification"], ("FAST MOVING", "NORMAL", "NO RECENT MOVEMENT", "DATA NOT AVAILABLE"))

    def test_stock_status_counts_match_get_stock_summary_exactly(self):
        """The per-product breakdown must not silently diverge from the
        existing, already-authoritative aggregate counts."""
        from utils.stock_loader import get_stock_summary

        # MASTER TASK v3, Item 6 (2026-11-10): get_stock_summary()'s
        # low_stock/out_of_stock are physical-only (service items —
        # surveys/audits/demo/maintenance — excluded); self.table still
        # lists every real product including services ("still show them
        # under Services where useful"), so the comparison must exclude
        # them here too, same is_service_item field both sides carry.
        summary = get_stock_summary()
        physical_rows = [r for r in self.table if not r.get("is_service_item")]
        low = sum(1 for r in physical_rows if r["stock_status"] == "LOW STOCK")
        critical = sum(1 for r in physical_rows if r["stock_status"] == "CRITICAL STOCK")
        self.assertEqual(low, summary["low_stock"])
        self.assertEqual(critical, summary["out_of_stock"])

    def test_verified_dispatched_absent_from_log_is_a_real_zero_not_unavailable(self):
        """A product with zero recorded dispatches in a genuinely populated
        Dispatch Log must show 0.0, not None/DATA_NOT_AVAILABLE — the log
        having no rows for it is itself real, known information."""
        no_movement = [r for r in self.table if r["movement_classification"] == "NO RECENT MOVEMENT"]
        self.assertGreater(len(no_movement), 0)
        for row in no_movement:
            self.assertEqual(row["verified_dispatched_qty"], 0.0)

    def test_fast_moving_is_a_rank_not_a_magnitude_threshold(self):
        fast = [r for r in self.table if r["movement_classification"] == "FAST MOVING"]
        self.assertLessEqual(len(fast), 20)

    def test_opening_stock_and_current_stock_are_independent_fields(self):
        """Never assume Opening - Dispatched = Current — both raw fields
        must be preserved as read, not silently reconciled."""
        for row in self.table:
            self.assertIn("opening_stock", row)
            self.assertIn("current_stock", row)

    def test_no_velocity_score_anywhere_in_the_product_table(self):
        for row in self.table:
            self.assertNotIn("velocity_score", row)
            self.assertNotIn("velocity", str(row.get("movement_classification", "")).lower())


class TestStockReconciliation(unittest.TestCase):
    def test_matched_when_expected_equals_actual(self):
        from agent_core.stock_intelligence.stock_reconciliation import MATCHED, build_stock_reconciliation

        table = [{"product": "A", "current_stock": 50.0, "opening_stock": 60.0, "verified_dispatched_qty": 10.0}]
        result = build_stock_reconciliation(table)
        self.assertEqual(result["discrepancies"], [])
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["discrepancy_count"], 0)

    def test_discrepancy_detected_and_never_silently_corrected(self):
        from agent_core.stock_intelligence.stock_reconciliation import DISCREPANCY_DETECTED, build_stock_reconciliation

        table = [{"product": "B", "current_stock": 435.0, "opening_stock": 0.0, "verified_dispatched_qty": 15.0}]
        result = build_stock_reconciliation(table)
        self.assertEqual(result["discrepancy_count"], 1)
        row = result["discrepancies"][0]
        self.assertEqual(row["status"], DISCREPANCY_DETECTED)
        self.assertEqual(row["actual_current_stock"], 435.0)  # never overwritten to match "expected"
        self.assertEqual(row["expected_stock"], -15.0)

    def test_missing_fields_excluded_from_check_not_fabricated(self):
        from agent_core.stock_intelligence.stock_reconciliation import build_stock_reconciliation

        table = [{"product": "C", "current_stock": None, "opening_stock": 10.0, "verified_dispatched_qty": 5.0}]
        result = build_stock_reconciliation(table)
        self.assertEqual(result["products_checked"], 0)
        self.assertEqual(result["unavailable_for_check_count"], 1)

    def test_epsilon_boundary(self):
        from agent_core.stock_intelligence.stock_reconciliation import MATCHED, build_stock_reconciliation

        table = [{"product": "D", "current_stock": 100.005, "opening_stock": 100.0, "verified_dispatched_qty": 0.0}]
        result = build_stock_reconciliation(table)
        self.assertEqual(result["discrepancies"], [])


class TestStockAlerts(unittest.TestCase):
    def test_findings_republished_verbatim(self):
        from agent_core.stock_intelligence.stock_alerts import build_stock_alerts

        inventory_result = {"findings": [{"type": "out_of_stock_high", "severity": "high", "message": "25 products are fully out of stock."}]}
        alerts = build_stock_alerts(inventory_result, [], {"discrepancy_count": 0})
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["type"], "out_of_stock_high")
        self.assertIn("InventoryAgent.findings", alerts[0]["source"])

    def test_no_recent_movement_alert_uses_existing_threshold(self):
        from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS
        from agent_core.stock_intelligence.stock_alerts import build_stock_alerts

        table = [{"movement_classification": "NO RECENT MOVEMENT"} for _ in range(DEFAULT_THRESHOLDS.INVENTORY_RISK_COUNT_THRESHOLD)]
        alerts = build_stock_alerts({"findings": []}, table, {"discrepancy_count": 0})
        types = [a["type"] for a in alerts]
        self.assertIn("no_recent_movement_elevated", types)

    def test_no_alert_below_movement_threshold(self):
        from agent_core.stock_intelligence.stock_alerts import build_stock_alerts

        table = [{"movement_classification": "NO RECENT MOVEMENT"}]
        alerts = build_stock_alerts({"findings": []}, table, {"discrepancy_count": 0})
        self.assertEqual(alerts, [])

    def test_discrepancy_alert_from_reconciliation(self):
        from agent_core.stock_intelligence.stock_alerts import build_stock_alerts

        alerts = build_stock_alerts({"findings": []}, [], {"discrepancy_count": 3})
        types = [a["type"] for a in alerts]
        self.assertIn("stock_data_discrepancy", types)

    def test_no_fabricated_alerts_from_empty_input(self):
        from agent_core.stock_intelligence.stock_alerts import build_stock_alerts

        alerts = build_stock_alerts({"findings": []}, [], {"discrepancy_count": 0})
        self.assertEqual(alerts, [])


class TestStockHealthSummary(unittest.TestCase):
    def test_high_quality_when_everything_real(self):
        from agent_core.stock_intelligence.stock_health_summary import build_stock_health_summary

        table = [{"stock_status": "HEALTHY", "movement_classification": "NORMAL"}]
        result = build_stock_health_summary(table, {"data_quality": "real", "freshness_warning": None})
        self.assertEqual(result["data_quality"], "HIGH")

    def test_medium_quality_when_stock_value_is_stale(self):
        """Stale SQLite stock-value data must never let the health summary
        claim HIGH quality — this is the core anti-fabrication guarantee
        for this module."""
        from agent_core.stock_intelligence.stock_health_summary import build_stock_health_summary

        table = [{"stock_status": "HEALTHY", "movement_classification": "NORMAL"}]
        result = build_stock_health_summary(table, {"data_quality": "real", "freshness_warning": "data/permaweld.db was last modified 107 days ago"})
        self.assertEqual(result["data_quality"], "MEDIUM")

    def test_counts_are_plain_aggregation_not_fabricated(self):
        from agent_core.stock_intelligence.stock_health_summary import build_stock_health_summary

        table = [
            {"stock_status": "HEALTHY", "movement_classification": "FAST MOVING"},
            {"stock_status": "LOW STOCK", "movement_classification": "NO RECENT MOVEMENT"},
            {"stock_status": "CRITICAL STOCK", "movement_classification": "NO RECENT MOVEMENT"},
        ]
        result = build_stock_health_summary(table, {})
        self.assertEqual(result["total_products"], 3)
        self.assertEqual(result["healthy_products"], 1)
        self.assertEqual(result["low_stock_products"], 1)
        self.assertEqual(result["critical_stock_products"], 1)
        self.assertEqual(result["fast_moving_products"], 1)
        self.assertEqual(result["no_recent_movement_products"], 2)

    def test_service_items_counted_in_total_but_excluded_from_every_status_breakdown(self):
        """MASTER TASK v3, Item 6 (2026-11-10): total_products stays the
        full catalog count (parity with utils.stock_loader.get_stock_
        summary()'s own total_products — both pipelines must agree on
        "how many real products exist"), but a service item has no real
        stock-status/movement concept and must never inflate
        critical/low/healthy/movement counts."""
        from agent_core.stock_intelligence.stock_health_summary import build_stock_health_summary

        table = [
            {"stock_status": "HEALTHY", "movement_classification": "FAST MOVING", "is_service_item": False},
            {"stock_status": "CRITICAL STOCK", "movement_classification": "NO RECENT MOVEMENT", "is_service_item": False},
            {"stock_status": "CRITICAL STOCK", "movement_classification": "NO RECENT MOVEMENT", "is_service_item": True},
        ]
        result = build_stock_health_summary(table, {})
        self.assertEqual(result["total_products"], 3)  # full catalog, services included
        self.assertEqual(result["critical_stock_products"], 1)  # only the real physical item
        self.assertEqual(result["no_recent_movement_products"], 1)


class TestDataAuthority(unittest.TestCase):
    def test_non_stock_role_is_rejected(self):
        from agent_core.stock_intelligence.stock_intelligence_service import (
            UnauthorizedStockIntelligenceError,
            get_current_stock_intelligence,
        )

        for role in ("desk1", "desk2", "desk3"):
            with self.assertRaises(UnauthorizedStockIntelligenceError):
                get_current_stock_intelligence(role=role)

    def test_md_and_desk4_are_both_permitted_roles(self):
        from agent_core.stock_intelligence.stock_intelligence_service import ALLOWED_ROLES

        self.assertEqual(set(ALLOWED_ROLES), {"md", "desk4"})

    @unittest.skipUnless(_real_stock_available(), "real stock data not present in this environment")
    def test_stale_sqlite_stock_value_never_labeled_as_live_current_stock(self):
        from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence

        result = get_current_stock_intelligence(role="md")
        stock_value = (result["inventory_agent_result"].get("data") or {}).get("stock_value") or {}
        if stock_value.get("data_quality") == "real":
            # It is real DATA, but it is stock VALUE (currency), a distinct
            # concept from current_stock (quantity) — confirm the product
            # table's current_stock is never sourced from this section.
            self.assertNotIn("current_stock", stock_value)
            self.assertIn("total_value", stock_value)

    @unittest.skipUnless(_real_stock_available(), "real stock data not present in this environment")
    def test_current_stock_matches_authoritative_get_stock_summary(self):
        from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence
        from utils.stock_loader import get_stock_summary

        result = get_current_stock_intelligence(role="md")
        authoritative = get_stock_summary()
        self.assertEqual(result["health_summary"]["total_products"], authoritative["total_products"])

    @unittest.skipUnless(_real_stock_available(), "real stock data not present in this environment")
    def test_reorder_recommendations_are_surfaced_phase12(self):
        """Phase 12: InventoryAgent's existing STRONG/WEAK reorder
        classification (Phase 3, already implemented and tested) must now
        reach the live service response — it was computed but discarded
        before this phase since REORDER_RECOMMENDATIONS was never requested."""
        from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence

        result = get_current_stock_intelligence(role="md")
        self.assertIn("reorder_recommendations", result)
        rr = result["reorder_recommendations"]
        if rr.get("status") != "DATA_NOT_AVAILABLE":
            self.assertEqual(rr.get("data_quality"), "derived")
            self.assertIn("strong_candidates", rr)
            self.assertIn("weak_candidates", rr)
            self.assertIn("definition", rr)


class TestStockComparison(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore

        self.store = DailySnapshotStore(store_dir=self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def _snapshot(self, date: str, low_stock=0, out_of_stock=0, per_product=None) -> dict:
        inventory: dict = {"data_quality": "real", "source": "test", "total_products": 3, "low_stock": low_stock, "out_of_stock": out_of_stock}
        if per_product is not None:
            inventory["per_product_stock"] = per_product
        return {
            "snapshot_date": date,
            "captured_at": f"{date}T10:00:00+00:00",
            "sales": {"status": "DATA_NOT_AVAILABLE"},
            "outstanding": {"status": "DATA_NOT_AVAILABLE"},
            "inventory": inventory,
            "metadata": {"triggered_by": "test", "captured_by_role": "md", "agent_errors": []},
        }

    def test_no_previous_snapshot(self):
        from agent_core.stock_intelligence.stock_comparison import get_stock_comparison

        result = get_stock_comparison(store=self.store)
        self.assertEqual(result["per_product"]["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result["aggregate"]["low_stock"]["status"], "DATA_NOT_AVAILABLE")

    def test_old_snapshot_without_per_product_stock_is_honest_not_available(self):
        """Snapshots captured before the Phase 4 field existed must not be
        treated as zero-change — they simply lack the data."""
        from agent_core.stock_intelligence.stock_comparison import get_stock_comparison

        self.store.upsert(self._snapshot("2026-09-01", per_product=None))
        self.store.upsert(self._snapshot("2026-09-02", per_product={"A": 10.0}))
        result = get_stock_comparison(store=self.store)
        self.assertEqual(result["per_product"]["status"], "DATA_NOT_AVAILABLE")
        self.assertIn("captured after this feature shipped", result["per_product"]["reason"])

    def test_products_increased_and_decreased(self):
        from agent_core.stock_intelligence.stock_comparison import get_stock_comparison

        self.store.upsert(self._snapshot("2026-09-01", per_product={"A": 10.0, "B": 20.0, "C": 5.0}))
        self.store.upsert(self._snapshot("2026-09-02", per_product={"A": 15.0, "B": 12.0, "C": 5.0}))
        result = get_stock_comparison(store=self.store)
        self.assertEqual(result["per_product"]["status"], "AVAILABLE")
        self.assertEqual(result["per_product"]["products_increased_count"], 1)
        self.assertEqual(result["per_product"]["products_decreased_count"], 1)
        top_change = result["per_product"]["major_changes"][0]
        self.assertEqual(top_change["product"], "B")

    def test_aggregate_comparison_reused_from_phase2_unmodified(self):
        from agent_core.stock_intelligence.stock_comparison import get_stock_comparison

        self.store.upsert(self._snapshot("2026-09-01", low_stock=10, out_of_stock=2))
        self.store.upsert(self._snapshot("2026-09-02", low_stock=8, out_of_stock=5))
        result = get_stock_comparison(store=self.store)
        self.assertEqual(result["aggregate"]["low_stock"]["absolute_change"], -2)
        self.assertEqual(result["aggregate"]["out_of_stock"]["absolute_change"], 3)


if __name__ == "__main__":
    unittest.main()
