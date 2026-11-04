"""MASTER TASK v3 — ledger-level outstanding (owner decision: ledger-level
is the PRIMARY outstanding figure; bill-wise, via the existing
rollup_outstanding_by_customer(), is for ageing only and is currently
NOT_AVAILABLE in this environment).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history.outstanding_rollup import build_ledger_level_outstanding


def _record(name, parent, closing_balance, gstin=None, state=None):
    return {"entity_type": "ledger_outstanding", "data": {
        "name": name, "parent": parent, "closing_balance": closing_balance, "gstin": gstin, "state": state,
    }}


class TestBuildLedgerLevelOutstanding(unittest.TestCase):
    def test_filters_to_the_requested_parent_group(self):
        records = [
            _record("Customer A", "Sundry Debtors", "1,000.00"),
            _record("Vendor B", "Sundry Creditors", "2,000.00"),
        ]
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors")
        self.assertEqual([r["ledger_name"] for r in rows], ["Customer A"])

    def test_parses_comma_formatted_closing_balance(self):
        records = [_record("Customer A", "Sundry Debtors", "19,70,259.00")]
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors")
        self.assertEqual(rows[0]["closing_balance"], 1970259.0)

    def test_zero_balance_ledgers_are_excluded(self):
        records = [
            _record("Zero Co", "Sundry Debtors", "0.00"),
            _record("Real Co", "Sundry Debtors", "500.00"),
        ]
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors")
        self.assertEqual([r["ledger_name"] for r in rows], ["Real Co"])

    def test_can_select_creditors_instead_of_debtors(self):
        records = [
            _record("Customer A", "Sundry Debtors", "1,000.00"),
            _record("Vendor B", "Sundry Creditors", "2,000.00"),
        ]
        rows = build_ledger_level_outstanding(records, parent="Sundry Creditors")
        self.assertEqual([r["ledger_name"] for r in rows], ["Vendor B"])

    def test_gstin_and_state_pass_through(self):
        records = [_record("Customer A", "Sundry Debtors", "100.00", gstin="27ABCDE1234F1Z5", state="Maharashtra")]
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors")
        self.assertEqual(rows[0]["gstin"], "27ABCDE1234F1Z5")
        self.assertEqual(rows[0]["state"], "Maharashtra")


if __name__ == "__main__":
    unittest.main()
