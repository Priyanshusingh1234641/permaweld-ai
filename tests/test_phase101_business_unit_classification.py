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

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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


if __name__ == "__main__":
    unittest.main()
