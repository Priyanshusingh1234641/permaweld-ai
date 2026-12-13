"""A stock item RENAMED in Tally must stop being counted twice.

Hermetic: a temp-dir store and a temp-dir manifest store, no Tally, no
network, no writes to real data.

The real bug, measured live 2026-12-13. `stock_item_current` is keyed by
`name` alone (keys.py's _MASTER_NAME_ONLY) and the store is append-only,
so when Tally renamed

    "JF5X-8-25MM  REPAIR KIT"
 -> "JF5X-8-25MM  REPAIR KIT( Without Orifice)"

between the 8-Dec and 13-Dec syncs, the new name was appended and the old
record stayed. Both carried 15 No's / Rs 69,830.42, so
build_stock_summary_from_store() counted the item twice: TLV Traps read
Rs 30,55,596.79 against Tally's Rs 29,85,766.37. That Rs 69,830.42 was
the 7 PM report's whole stock variance from 8-Dec onward.

A rename is indistinguishable from "new item + deleted item" in Tally's
XML feed (no GUID is exposed), so no stable-key change can fix it. The
fix is the snapshot manifest: only the keys the LATEST sync returned are
current.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_core.tally_history import snapshot_manifest as sm
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.snapshot_manifest import SNAPSHOT_ENTITY_TYPES
from agent_core.tally_history.stock_summary import build_stock_summary_from_store
from agent_core.tally_history.store import TallyHistoricalStore

COMPANY = "Permaweld Private Limited 2026-27"
OLD_NAME = "JF5X-8-25MM  REPAIR KIT"
NEW_NAME = "JF5X-8-25MM  REPAIR KIT( Without Orifice)"
VALUE = "69,830.42"
QTY = "15 No's"
# A second, unrelated item that is present in both syncs, so the test can
# tell "the orphan was dropped" apart from "everything was dropped".
STABLE_ITEM = "OMEGA 28 CAN"
STABLE_VALUE = "10,000.00"


def item(name: str, closing_value: str, closing_balance: str = QTY) -> dict:
    return {
        "name": name,
        "closing_value": closing_value,
        "closing_balance": closing_balance,
        "source_company": COMPANY,
    }


def master(name: str, parent: str) -> dict:
    return {"name": name, "parent": parent, "source_company": COMPANY}


class StockItemRenameTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.store = TallyHistoricalStore(store_dir=self.dir, store_file="store.json")
        sm.reset_snapshot_manifest_store()
        self.addCleanup(sm.reset_snapshot_manifest_store)
        # bills_current resolves "the current company" from the configured
        # target list; pin it so the test does not depend on .env.
        patcher = patch("utils.tally_company.get_target_companies", return_value=[{"name": COMPANY}])
        patcher.start()
        self.addCleanup(patcher.stop)

        for m in (master(OLD_NAME, "TLV Traps"), master(NEW_NAME, "TLV Traps"), master(STABLE_ITEM, "OMEGA")):
            self.store.append_records("stock_item_master", [m], [compute_stable_key("stock_item_master", m)])

    def _sync(self, items: list[dict]) -> None:
        """One 'sync', mirroring master_sync._ingest_master_batch with
        override_existing=True: remove whatever is stored under this
        batch's keys FIRST so a changed value actually lands (master data
        is name-keyed, so a plain append would skip it as a duplicate and
        keep the stale value), then append, then record the manifest
        naming exactly the keys this fetch returned."""
        keys = [compute_stable_key("stock_item_current", i) for i in items]
        existing = [k for k in keys if self.store.get_record(k) is not None]
        if existing:
            self.store.remove_records(existing)
        self.store.append_records("stock_item_current", items, keys)
        sm.get_snapshot_manifest_store(self.dir).record("stock_item_current", COMPANY, keys)

    def test_stock_item_current_is_a_manifested_snapshot_entity(self):
        """If this is ever removed from the tuple, the double-count comes
        straight back and nothing else would catch it."""
        self.assertIn("stock_item_current", SNAPSHOT_ENTITY_TYPES)

    def test_the_renamed_item_is_counted_once_not_twice(self):
        self._sync([item(OLD_NAME, VALUE), item(STABLE_ITEM, STABLE_VALUE)])      # 8-Dec
        self._sync([item(NEW_NAME, VALUE), item(STABLE_ITEM, STABLE_VALUE)])      # 13-Dec, post-rename

        summary = build_stock_summary_from_store(store=self.store)
        names = [i["product_name"] for i in summary["items"]]

        self.assertIn(NEW_NAME, names, "the live name must be present")
        self.assertNotIn(OLD_NAME, names, "the renamed-away name must NOT be counted")
        self.assertAlmostEqual(summary["physical_total_value"], 69830.42 + 10000.00, places=2)

    def test_the_store_still_RETAINS_the_old_record(self):
        """The fix is a read-time narrowing, not a delete — the
        append-only history must stay intact and auditable."""
        self._sync([item(OLD_NAME, VALUE)])
        self._sync([item(NEW_NAME, VALUE)])
        stored = {(r["data"] or {}).get("name") for r in self.store.list_all("stock_item_current")}
        self.assertEqual(stored, {OLD_NAME, NEW_NAME})

    def test_without_the_manifest_the_item_would_be_double_counted(self):
        """Characterises the bug, so the test proves the fix is doing the
        work rather than the numbers happening to line up. A rename never
        collides with the old key, so override_existing cannot help here
        — only the manifest can."""
        self._sync([item(OLD_NAME, VALUE)])
        self._sync([item(NEW_NAME, VALUE)])
        from agent_core.tally_history.stock_summary import build_stock_summary

        naive = build_stock_summary(
            self.store.list_all("stock_item_current"), self.store.list_all("stock_item_master")
        )
        self.assertAlmostEqual(naive["physical_total_value"], 2 * 69830.42, places=2)

    def test_an_item_deleted_in_tally_also_drops_out(self):
        """Same mechanism, the simpler case: an item that simply stops
        being returned is no longer current."""
        self._sync([item(OLD_NAME, VALUE), item(STABLE_ITEM, STABLE_VALUE)])
        self._sync([item(STABLE_ITEM, STABLE_VALUE)])
        summary = build_stock_summary_from_store(store=self.store)
        self.assertEqual([i["product_name"] for i in summary["items"]], [STABLE_ITEM])

    def test_a_changed_value_resolves_to_the_latest_state(self):
        self._sync([item(STABLE_ITEM, "10,000.00")])
        self._sync([item(STABLE_ITEM, "12,500.00")])
        summary = build_stock_summary_from_store(store=self.store)
        self.assertEqual(len(summary["items"]), 1)
        self.assertAlmostEqual(summary["physical_total_value"], 12500.00, places=2)

    def test_an_unchanged_item_is_still_included(self):
        """The trap snapshot_manifest.py was written for: append_records()
        does not refresh ingested_at, so an unchanged row would vanish
        under a naive 'latest ingested_at' reading."""
        self._sync([item(STABLE_ITEM, STABLE_VALUE), item(NEW_NAME, VALUE)])
        self._sync([item(STABLE_ITEM, STABLE_VALUE), item(NEW_NAME, VALUE)])
        summary = build_stock_summary_from_store(store=self.store)
        self.assertEqual(len(summary["items"]), 2)
        self.assertAlmostEqual(summary["physical_total_value"], 79830.42, places=2)

    def test_no_manifest_and_no_rows_falls_back_rather_than_reporting_zero(self):
        """An empty snapshot must never be mistaken for "the business
        holds no stock" — the fallback keeps the old behaviour."""
        items = [item(STABLE_ITEM, STABLE_VALUE)]
        keys = [compute_stable_key("stock_item_current", i) for i in items]
        self.store.append_records("stock_item_current", items, keys)  # no manifest recorded
        with patch("utils.tally_company.get_target_companies", return_value=[]):
            summary = build_stock_summary_from_store(store=self.store)
        self.assertAlmostEqual(summary["physical_total_value"], 10000.00, places=2)

    def test_service_items_are_still_excluded_from_the_physical_total(self):
        """The report's figure is physical-only; the manifest change must
        not quietly fold the Services group back in."""
        svc = master("Air Leak Survey", "Services")
        self.store.append_records("stock_item_master", [svc], [compute_stable_key("stock_item_master", svc)])
        self._sync([item(STABLE_ITEM, STABLE_VALUE), item("Air Leak Survey", "50,000.00")])
        summary = build_stock_summary_from_store(store=self.store)
        self.assertAlmostEqual(summary["physical_total_value"], 10000.00, places=2)
        self.assertEqual(summary["service_item_count"], 1)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
