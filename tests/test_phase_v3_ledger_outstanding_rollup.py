"""MASTER TASK v3 — ledger-level outstanding (owner decision: ledger-level
is the PRIMARY outstanding figure; bill-wise, via the existing
rollup_outstanding_by_customer(), is for ageing. Was NOT_AVAILABLE for
the original single company ("Bills Receivable" returned a bare empty
envelope) — the multi-company fix found company 2's version of that
same report genuinely works, so bill-wise ageing is real, additive data
now (see TestCalculateOutstandingAnalysisBillWise below), still never
required to reconcile with the ledger-level total.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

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


class TestCalculateOutstandingAnalysisBillWise(unittest.TestCase):
    """MASTER TASK v3, multi-company fix — company 2's Bills Receivable
    report genuinely works (unlike company 1's), so bill-wise ageing is
    now real, additive data alongside the ledger-level primary total —
    never required to reconcile with it (a real, smaller subset: only
    debtors with bill-wise tracking enabled)."""

    def test_bill_wise_fields_present_and_additive_when_available(self):
        import smart_accounts

        ledger_rows = [{"ledger_name": "Acme", "closing_balance": 1000.0, "gstin": None, "state": None}]
        bill_rows = [{
            "client_name": "Acme", "canonical_customer_id": "c1", "identity_resolved": True,
            "total_outstanding": 500.0, "bill_count": 2, "aging_category": "Normal (<60 days)",
            "days_0_30": 500.0, "days_30_60": 0.0, "days_60_90": 0.0,
            "days_90_180": 0.0, "days_180_360": 0.0, "days_360_plus": 0.0,
        }]
        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=ledger_rows), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=bill_rows):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 1000.0)  # unaffected — still ledger-level
        self.assertTrue(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], 500.0)
        self.assertEqual(result["bill_wise_bill_count"], 2)
        self.assertEqual(result["bill_wise_aging"]["days_0_30"], 500.0)
        self.assertEqual(result["bill_wise_top_customers"][0]["client"], "Acme")

    def test_bill_wise_unavailable_is_reported_honestly_not_omitted(self):
        import smart_accounts

        ledger_rows = [{"ledger_name": "Acme", "closing_balance": 1000.0, "gstin": None, "state": None}]
        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=ledger_rows), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=[]):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertFalse(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], 0)
        self.assertEqual(result["bill_wise_bill_count"], 0)


if __name__ == "__main__":
    unittest.main()
