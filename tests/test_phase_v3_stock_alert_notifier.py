"""MASTER TASK v3, Part 4 — agent_core/stock_intelligence/stock_alert_notifier.py.

Confirms: TEST MODE only (every queued record's own "mode" field, via the
shared outbox), daily dedupe, and that a non-OK plan is reported honestly
rather than raising.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.notifications.test_mode_outbox import list_outbox
from agent_core.stock_intelligence.stock_alert_notifier import build_and_queue_stock_alerts


def _plan_with(*items):
    return {
        "status": "OK",
        "data_as_of": "2026-10-10",
        "items": list(items),
        "watch_count": sum(1 for i in items if i["status"] == "WATCH"),
        "critical_count": sum(1 for i in items if i["status"] == "CRITICAL"),
        "out_of_stock_count": sum(1 for i in items if i["status"] == "OUT_OF_STOCK"),
    }


def _item(name, status, days_of_cover=2.0, confidence="HIGH", reorder_qty=50.0, current_stock=5):
    return {
        "product_name": name,
        "status": status,
        "days_of_cover": days_of_cover,
        "confidence": confidence,
        "reorder_qty": reorder_qty,
        "current_stock": current_stock,
    }


class TestBuildAndQueueStockAlerts(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._dir = Path(self._tmp.name)
        self._outbox_dir = self._dir / "outbox"
        self._dedupe_path = self._dir / "dedupe.json"

    def test_non_ok_plan_reported_honestly_not_raised(self):
        result = build_and_queue_stock_alerts(
            {"status": "DATA_NOT_AVAILABLE", "reason": "no data-as-of date"},
            dedupe_path=self._dedupe_path,
            outbox_dir=self._outbox_dir,
        )
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        self.assertEqual(result["queued"], [])

    def test_ok_items_are_never_queued(self):
        plan = _plan_with(_item("HEALTHY ITEM", "OK"))
        result = build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(result["queued"], [])

    def test_critical_and_watch_items_are_queued_test_mode_only(self):
        plan = _plan_with(_item("OMEGA 77", "CRITICAL"), _item("MAGNA 405", "WATCH"))
        result = build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(len(result["queued"]), 2)
        records = list_outbox(channel="email", outbox_dir=self._outbox_dir)
        self.assertEqual(len(records), 2)
        for r in records:
            self.assertEqual(r["mode"], "TEST_MODE")
        self.assertEqual({r["to"][0] for r in records} | {r["to"][1] for r in records}, {"md", "desk4"})

    def test_out_of_stock_queued_as_critical_severity(self):
        plan = _plan_with(_item("DEAD STOCK", "OUT_OF_STOCK", days_of_cover=0.0, current_stock=0))
        result = build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(result["queued"][0]["severity"], "CRITICAL")

    def test_dedupe_skips_a_second_call_same_day(self):
        plan = _plan_with(_item("OMEGA 77", "CRITICAL"))
        build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        result2 = build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(result2["queued"], [])
        self.assertEqual(len(result2["skipped_duplicate"]), 1)
        records = list_outbox(channel="email", outbox_dir=self._outbox_dir)
        self.assertEqual(len(records), 1)  # not re-sent

    def test_dedupe_is_per_day_a_new_data_as_of_date_sends_again(self):
        plan_day1 = _plan_with(_item("OMEGA 77", "CRITICAL"))
        build_and_queue_stock_alerts(plan_day1, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        plan_day2 = dict(plan_day1)
        plan_day2["data_as_of"] = "2026-10-11"
        result = build_and_queue_stock_alerts(plan_day2, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(len(result["queued"]), 1)

    def test_dedupe_file_is_valid_json_on_disk(self):
        plan = _plan_with(_item("OMEGA 77", "CRITICAL"))
        build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        with open(self._dedupe_path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertIn("2026-10-10", data)
        self.assertIn("OMEGA 77::CRITICAL", data["2026-10-10"])

    def test_critical_sorted_before_watch(self):
        plan = _plan_with(_item("WATCH ITEM", "WATCH"), _item("CRITICAL ITEM", "CRITICAL"))
        result = build_and_queue_stock_alerts(plan, dedupe_path=self._dedupe_path, outbox_dir=self._outbox_dir)
        self.assertEqual(result["queued"][0]["severity"], "CRITICAL")


if __name__ == "__main__":
    unittest.main()
