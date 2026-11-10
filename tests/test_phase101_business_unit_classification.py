"""Phase 101 — Business-unit classification (Complete TallyPrime Data
Extraction phase, Phase G).

Classifies sales/purchase inventory lines into OMEGA/MAGNA/VALVE/TLV/
SERVICES using the REAL Tally stock_group master as evidence (never a
keyword guess on the product name). Every stock_item_master_records
fixture below uses the REAL stock group names confirmed live this phase
(OMEGA, MAGNA, VALVES, TLV Traps, Services, plus one "other" group,
Finalloy) — but entirely fabricated item names, never real product
data. No test here touches live Tally or the real store.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.tally_history.business_unit_classification as cls  # noqa: E402
from agent_core.tally_history.business_unit_classification import (  # noqa: E402
    UNCLASSIFIED,
    build_stock_item_group_index,
    classify_stock_item,
    classify_voucher_detail_record,
)

FIXTURE_STOCK_ITEMS = [
    {"data": {"name": "Omega Test Item A", "parent": "OMEGA"}},
    {"data": {"name": "Magna Test Item B", "parent": "MAGNA"}},
    {"data": {"name": "Valve Test Item C", "parent": "VALVES"}},
    {"data": {"name": "Trap Test Item D", "parent": "TLV Traps"}},
    {"data": {"name": "Survey Test Item E", "parent": "Services"}},
    {"data": {"name": "Other Test Item F", "parent": "Finalloy"}},
]


class TestClassifyStockItem(unittest.TestCase):
    def setUp(self):
        self.index = build_stock_item_group_index(FIXTURE_STOCK_ITEMS)

    def test_priority_groups_map_to_requested_canonical_labels(self):
        self.assertEqual(classify_stock_item("Omega Test Item A", self.index)["business_unit"], "OMEGA")
        self.assertEqual(classify_stock_item("Magna Test Item B", self.index)["business_unit"], "MAGNA")
        self.assertEqual(classify_stock_item("Valve Test Item C", self.index)["business_unit"], "VALVE")
        self.assertEqual(classify_stock_item("Trap Test Item D", self.index)["business_unit"], "TLV")
        self.assertEqual(classify_stock_item("Survey Test Item E", self.index)["business_unit"], "SERVICES")

    def test_non_priority_group_keeps_its_own_real_name_not_unclassified(self):
        result = classify_stock_item("Other Test Item F", self.index)
        self.assertEqual(result["business_unit"], "Finalloy")
        self.assertEqual(result["confidence"], "high")

    def test_unknown_item_is_unclassified_never_guessed(self):
        result = classify_stock_item("Never Seen Before Item", self.index)
        self.assertEqual(result["business_unit"], UNCLASSIFIED)
        self.assertEqual(result["confidence"], "none")

    def test_blank_item_name_is_unclassified(self):
        self.assertEqual(classify_stock_item(None, self.index)["business_unit"], UNCLASSIFIED)
        self.assertEqual(classify_stock_item("", self.index)["business_unit"], UNCLASSIFIED)

    def test_high_confidence_always_cites_real_stock_group_evidence(self):
        result = classify_stock_item("Omega Test Item A", self.index)
        self.assertIn("OMEGA", result["evidence"])
        self.assertNotIn("guess", result["evidence"].lower().replace("not a keyword guess", ""))

    def test_tlv_classification_always_carries_pending_confirmation_flag(self):
        """Task 8's explicit requirement: never silently classify TLV as
        TLC. Any item landing in TLV Traps must carry an unmissable flag
        that the TLV<->TLC mapping is the classifier's own belief, not a
        confirmed fact."""
        result = classify_stock_item("Trap Test Item D", self.index)
        self.assertEqual(result["business_unit"], "TLV")
        self.assertIn("mapping_pending_confirmation", result)
        self.assertIn("TLC", result["mapping_pending_confirmation"])

    def test_non_tlv_classifications_never_carry_the_tlv_flag(self):
        for name in ("Omega Test Item A", "Magna Test Item B", "Valve Test Item C", "Survey Test Item E"):
            result = classify_stock_item(name, self.index)
            self.assertNotIn("mapping_pending_confirmation", result)


class TestClassifyVoucherDetailRecord(unittest.TestCase):
    def setUp(self):
        self.index = build_stock_item_group_index(FIXTURE_STOCK_ITEMS)

    def test_multi_product_voucher_spanning_two_business_units_is_never_forced_into_one(self):
        record = {
            "date": "2024-04-01", "voucher_no": "TEST-001", "vch_type": "Sales", "party": "Test Client",
            "inventory_entries": [
                {"stock_item_name": "Omega Test Item A"},
                {"stock_item_name": "Magna Test Item B"},
            ],
        }
        result = classify_voucher_detail_record(record, self.index)
        self.assertEqual(result["business_units_touched"], ["MAGNA", "OMEGA"])
        self.assertEqual(len(result["line_classifications"]), 2)

    def test_raw_record_is_never_mutated(self):
        record = {
            "date": "2024-04-01", "voucher_no": "TEST-002", "vch_type": "Sales", "party": "Test Client",
            "inventory_entries": [{"stock_item_name": "Omega Test Item A"}],
        }
        original_keys = set(record.keys())
        classify_voucher_detail_record(record, self.index)
        self.assertEqual(set(record.keys()), original_keys)  # no new key added to the original dict
        self.assertEqual(record["inventory_entries"], [{"stock_item_name": "Omega Test Item A"}])

    def test_voucher_with_no_inventory_entries_yields_empty_result_not_an_error(self):
        record = {"date": "2024-04-01", "voucher_no": "TEST-003", "vch_type": "Receipt", "party": "Test Client"}
        result = classify_voucher_detail_record(record, self.index)
        self.assertEqual(result["line_classifications"], [])
        self.assertEqual(result["business_units_touched"], [])


class TestServiceItemOverride(unittest.TestCase):
    """MASTER TASK v3, Item 6 (2026-11-10) — reference/SERVICE_ITEMS.json
    forces specific real stock items to classify as SERVICES regardless
    of their real (but owner-flagged-as-wrong) Tally stock group. Uses a
    throwaway fixture file, never the real reference/SERVICE_ITEMS.json —
    this suite must keep passing even if the owner edits that list."""

    def setUp(self):
        cls.reset_service_item_override_cache()
        self._tmpdir = tempfile.TemporaryDirectory()
        self._fixture_path = Path(self._tmpdir.name) / "SERVICE_ITEMS.json"
        self._fixture_path.write_text(
            json.dumps({"items": [{"stock_item_name": "Charges for Fixture Demo", "tally_parent_group": "Primary"}]}),
            encoding="utf-8",
        )
        self._patcher = patch.object(cls, "_SERVICE_ITEMS_OVERRIDE_PATH", self._fixture_path)
        self._patcher.start()

    def tearDown(self):
        self._patcher.stop()
        cls.reset_service_item_override_cache()
        self._tmpdir.cleanup()

    def test_overridden_item_classifies_as_services_despite_its_real_primary_group(self):
        index = build_stock_item_group_index([{"data": {"name": "Charges for Fixture Demo", "parent": "Primary"}}])
        result = classify_stock_item("Charges for Fixture Demo", index)
        self.assertEqual(result["business_unit"], "SERVICES")
        self.assertTrue(result["override_applied"])
        self.assertIn("Primary", result["evidence"])

    def test_overridden_item_with_no_master_match_still_classifies_as_services(self):
        """The override fires on the name alone — it doesn't need the
        item to also exist in whatever index this particular caller
        built (e.g. a stale/partial master snapshot)."""
        result = classify_stock_item("Charges for Fixture Demo", {})
        self.assertEqual(result["business_unit"], "SERVICES")

    def test_non_overridden_item_is_unaffected(self):
        index = build_stock_item_group_index([{"data": {"name": "Omega Test Item A", "parent": "OMEGA"}}])
        result = classify_stock_item("Omega Test Item A", index)
        self.assertEqual(result["business_unit"], "OMEGA")
        self.assertNotIn("override_applied", result)

    def test_cache_is_reset_between_different_override_files(self):
        index = {}
        self.assertEqual(classify_stock_item("Charges for Fixture Demo", index)["business_unit"], "SERVICES")
        # Swap in a fixture that no longer lists this item.
        self._fixture_path.write_text(json.dumps({"items": []}), encoding="utf-8")
        cls.reset_service_item_override_cache()
        result = classify_stock_item("Charges for Fixture Demo", index)
        self.assertEqual(result["business_unit"], UNCLASSIFIED)  # no master match, no override either

    def test_missing_override_file_degrades_to_no_overrides_never_raises(self):
        cls.reset_service_item_override_cache()
        with patch.object(cls, "_SERVICE_ITEMS_OVERRIDE_PATH", Path(self._tmpdir.name) / "does_not_exist.json"):
            result = classify_stock_item("Anything", {"Anything": "OMEGA"})
        self.assertEqual(result["business_unit"], "OMEGA")

class TestRealServiceItemsOverrideFile(unittest.TestCase):
    """Reads the REAL reference/SERVICE_ITEMS.json (no fixture patching,
    unlike TestServiceItemOverride above) to pin the exact 8 items this
    pass found (via a live grep against the real stock_item_master store,
    cross-checked against SPOT_CHECK_SHEET.md's negative-stock list).
    Protects against an accidental edit silently dropping one."""

    def setUp(self):
        cls.reset_service_item_override_cache()

    def tearDown(self):
        cls.reset_service_item_override_cache()

    def test_the_real_reference_file_lists_exactly_the_8_known_items(self):
        real_overrides = cls._load_service_item_overrides()
        self.assertEqual(real_overrides, frozenset({
            "Carrying Out Inert Gases N2 & Hydrocarbon Leak Survey",
            "Charges for Acoustic Survey of Control Valve",
            "Charges for Carrying Out Thermography Service",
            "Charges for Condition Monitoring Service Using",
            "Charges for Mobilisation & Demo",
            "Charges for Predictive Maintenance Services",
            "Maintenance and repair services",
            "System Sustenance Audit",
        }))


if __name__ == "__main__":
    unittest.main()
