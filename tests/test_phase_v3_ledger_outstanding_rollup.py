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

from agent_core.tally_history.outstanding_rollup import build_ledger_level_outstanding, resolve_debtor_creditor_bucket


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


class TestResolveDebtorCreditorBucket(unittest.TestCase):
    """Owner decision (2026-11-05) — real bug found in STEP 2 verification:
    company 2's chart of accounts nests Sundry Debtors into ~17 named
    industry sub-groups (e.g. "Manufacturing") and Sundry Creditors into
    2 (Fynsea, "TRADE CREDITORS") — confirmed live via fetch_groups_live().
    A flat `parent == "Sundry Debtors"` match silently excluded every
    ledger filed under one of those sub-groups (e.g. "Demo Customer 42",
    parent="Manufacturing") — understating total receivables."""

    def test_direct_parent_resolves_in_zero_hops(self):
        self.assertEqual(resolve_debtor_creditor_bucket("Sundry Debtors", {}), "Sundry Debtors")
        self.assertEqual(resolve_debtor_creditor_bucket("Sundry Creditors", {}), "Sundry Creditors")

    def test_nested_industry_subgroup_resolves_up_to_sundry_debtors(self):
        group_index = {"Manufacturing": "Sundry Debtors"}
        self.assertEqual(resolve_debtor_creditor_bucket("Manufacturing", group_index), "Sundry Debtors")

    def test_nested_creditor_subgroup_resolves_up_to_sundry_creditors(self):
        group_index = {"Fynsea": "Sundry Creditors", "TRADE CREDITORS": "Sundry Creditors"}
        self.assertEqual(resolve_debtor_creditor_bucket("Fynsea", group_index), "Sundry Creditors")
        self.assertEqual(resolve_debtor_creditor_bucket("TRADE CREDITORS", group_index), "Sundry Creditors")

    def test_unrelated_group_resolves_to_none_never_guessed(self):
        group_index = {"Bank Accounts": "Current Assets"}
        self.assertIsNone(resolve_debtor_creditor_bucket("Bank Accounts", group_index))

    def test_missing_parent_resolves_to_none(self):
        self.assertIsNone(resolve_debtor_creditor_bucket(None, {}))

    def test_circular_group_graph_never_infinite_loops(self):
        group_index = {"A": "B", "B": "A"}
        self.assertIsNone(resolve_debtor_creditor_bucket("A", group_index))

    def test_self_referencing_group_never_infinite_loops(self):
        self.assertIsNone(resolve_debtor_creditor_bucket("A", {"A": "A"}))


class TestBuildLedgerLevelOutstandingGroupHierarchy(unittest.TestCase):
    """build_ledger_level_outstanding() with a real group_index — the
    exact scenario the flat-match bug missed."""

    def test_ledger_under_nested_subgroup_is_included_via_group_index(self):
        records = [_record("Demo Customer 42", "Manufacturing", "5,000.00")]
        group_index = {"Manufacturing": "Sundry Debtors"}
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors", group_index=group_index)
        self.assertEqual([r["ledger_name"] for r in rows], ["Demo Customer 42"])

    def test_ledger_under_nested_subgroup_excluded_without_group_index(self):
        """The pre-fix behavior for backward compatibility: no group_index
        passed means only a direct, flat parent match is honored."""
        records = [_record("Demo Customer 42", "Manufacturing", "5,000.00")]
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors")
        self.assertEqual(rows, [])

    def test_mixed_direct_and_nested_ledgers_all_included(self):
        records = [
            _record("Direct Co", "Sundry Debtors", "1,000.00"),
            _record("Nested Co", "Manufacturing", "2,000.00"),
            _record("Other Nested Co", "Glass", "3,000.00"),
        ]
        group_index = {"Manufacturing": "Sundry Debtors", "Glass": "Sundry Debtors"}
        rows = build_ledger_level_outstanding(records, parent="Sundry Debtors", group_index=group_index)
        self.assertEqual({r["ledger_name"] for r in rows}, {"Direct Co", "Nested Co", "Other Nested Co"})


# RETIRED 2026-12-07: TestCalculateOutstandingAnalysisIsBillWise.
#
# That class was written on 2026-12-06, when bill-wise WAS the headline
# outstanding figure. The owner changed that the next day — the headline
# is now Tally's Balance Sheet ledger balance, pending the accountant's
# confirmation, and which figure leads is a setting. Every assertion it
# made is now covered, for BOTH settings, by
# tests/test_outstanding_headline_source.py, which also pins the
# reconciling line, the per-party payables gap, and the rule that a
# missing headline is reported rather than filled in from the other
# source. Keeping this class alongside it would have meant two suites
# asserting different things about the same function.


if __name__ == "__main__":
    unittest.main()
