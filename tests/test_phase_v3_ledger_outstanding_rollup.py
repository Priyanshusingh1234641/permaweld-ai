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
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=bill_rows), \
             patch.object(smart_accounts, "_tally_group_outstanding_total", return_value=None):
            result = smart_accounts.calculate_outstanding_analysis()

        # Owner decision (2026-11-05): ledger-level is only the fallback
        # total when Tally's own Balance Sheet group total (mocked
        # unavailable here) can't be reached — see
        # _tally_group_outstanding_total()'s own docstring.
        self.assertEqual(result["total_outstanding"], 1000.0)
        self.assertTrue(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], 500.0)
        self.assertEqual(result["bill_wise_bill_count"], 2)
        self.assertEqual(result["bill_wise_aging"]["days_0_30"], 500.0)
        self.assertEqual(result["bill_wise_top_customers"][0]["client"], "Acme")

    def test_bill_wise_unavailable_is_reported_honestly_not_omitted(self):
        import smart_accounts

        ledger_rows = [{"ledger_name": "Acme", "closing_balance": 1000.0, "gstin": None, "state": None}]
        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=ledger_rows), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=[]), \
             patch.object(smart_accounts, "_tally_group_outstanding_total", return_value=None):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertFalse(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], 0)
        self.assertEqual(result["bill_wise_bill_count"], 0)


class TestOutstandingAnalysisAuthoritativeGroupTotal(unittest.TestCase):
    """Owner decision (2026-11-05) — STEP 2 verification found ledger-level
    outstanding does not reliably tie back to Tally's own Balance Sheet
    (sub-group nesting + a Dr/Cr polarity issue in $ClosingBalance; even
    after understanding both, a residual gap remained). The owner's
    explicit direction: total_outstanding must come directly from Tally's
    own Balance Sheet report when available — ledger-level data is for
    party-wise detail only, with an explicit reconciliation line against
    the authoritative total, never presented as the total itself."""

    def test_group_total_is_authoritative_over_ledger_sum(self):
        import smart_accounts

        ledger_rows = [{"ledger_name": "Acme", "closing_balance": 1000.0, "gstin": None, "state": None}]
        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=ledger_rows), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=[]), \
             patch.object(smart_accounts, "_tally_group_outstanding_total", return_value=20280671.03):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 20280671.03)
        self.assertEqual(result["source"], "tally_balance_sheet_group")
        self.assertEqual(result["ledger_level_sum"], 1000.0)
        self.assertAlmostEqual(result["reconciliation_diff"], 20280671.03 - 1000.0, delta=0.01)
        # Party-wise detail still comes from the ledger-level rows, not the group total.
        self.assertEqual(result["top_outstanding"][0]["client"], "Acme")

    def test_falls_back_to_ledger_sum_when_group_total_unavailable(self):
        import smart_accounts

        ledger_rows = [{"ledger_name": "Acme", "closing_balance": 1000.0, "gstin": None, "state": None}]
        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=ledger_rows), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=[]), \
             patch.object(smart_accounts, "_tally_group_outstanding_total", return_value=None):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 1000.0)
        self.assertEqual(result["source"], "tally_ledger_level_fallback")
        self.assertIsNone(result["reconciliation_diff"])

    def test_group_total_used_even_when_no_ledger_rows_at_all(self):
        import smart_accounts

        with patch.object(smart_accounts, "_tally_ledger_level_outstanding", return_value=[]), \
             patch.object(smart_accounts, "_tally_bill_wise_outstanding", return_value=[]), \
             patch.object(smart_accounts, "_tally_group_outstanding_total", return_value=831314.59):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 831314.59)
        self.assertEqual(result["source"], "tally_balance_sheet_group")
        self.assertEqual(result["ledger_level_sum"], 0.0)


if __name__ == "__main__":
    unittest.main()
