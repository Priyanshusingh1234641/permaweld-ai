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


class TestCalculateOutstandingAnalysisIsBillWise(unittest.TestCase):
    """REWRITTEN 2026-12-06. Owner instruction: outstanding everywhere
    "must use ONLY the Tally-synced Bills Receivable / Bills Payable data
    (party-wise, bill-wise, ageing buckets)".

    What these used to pin, and why it changed. The old contract made the
    LEDGER-level figure (or Tally's Balance Sheet group total) the
    headline total_outstanding, left `aging` permanently empty with
    ageing_available False, and carried bill-wise only as an additive,
    explicitly-not-reconciling bill_wise_* block — because Tally's Bills
    Receivable report was returning an empty envelope when that was
    written. It no longer is: it returns 84 real bills for the current
    company with Tally's own computed overdue days. So bill-wise IS the
    figure now, ageing is real, and the Balance Sheet total is reported
    beside it as a cross-check rather than as the answer.

    The helpers these tests used to patch (_tally_ledger_level_outstanding,
    _tally_bill_wise_outstanding, _tally_group_outstanding_total) went
    with the old code path; the seam is now _bill_wise_section()."""

    @staticmethod
    def _section(total, bills=2, parties=1, available=True, reason=None):
        if not available:
            return {
                "available": False, "status": "DATA_NOT_AVAILABLE", "reason": reason,
                "entity_type": "outstanding", "total": None, "bill_count": 0,
                "party_count": 0, "buckets": {}, "source": "tally_bills",
                "top_parties": [], "reconciliation": {"comparable": False, "reason": reason},
            }
        buckets = {"days_0_30": total, "days_30_60": 0.0, "days_60_90": 0.0,
                   "days_90_180": 0.0, "days_180_360": 0.0, "days_360_plus": 0.0}
        return {
            "available": True, "entity_type": "outstanding", "total": total,
            "bill_count": bills, "party_count": parties, "buckets": buckets,
            "aging": {"0-30": total, "30-60": 0.0, "60-90": 0.0,
                      "90-180": 0.0, "180-360": 0.0, "360+": 0.0},
            "source_company": "Permaweld Test Company 2026-27",
            "synced_at": "2026-12-06T10:00:00+00:00", "source": "tally_bills",
            "top_parties": [{"client": "Acme", "amount": total, "bill_count": bills,
                             "max_overdue_days": 10, "aging_category": "Normal (<60 days)"}],
            "reconciliation": {"comparable": True, "bill_wise_total": total,
                               "balance_sheet_total": total, "balance_sheet_group": "Sundry Debtors",
                               "difference": 0.0, "difference_pct": 0.0,
                               "materially_different": False, "note": None},
        }

    def _both_sides(self):
        return lambda entity_type: (
            self._section(500.0) if entity_type == "outstanding" else self._section(300.0)
        )

    def test_the_headline_total_is_the_bill_wise_figure(self):
        import smart_accounts

        with patch.object(smart_accounts, "_bill_wise_section", side_effect=self._both_sides()):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 500.0)
        self.assertEqual(result["source"], "tally_bills_receivable")
        self.assertEqual(result["overdue_count"], 2)
        self.assertEqual(result["top_outstanding"][0]["client"], "Acme")

    def test_ageing_is_real_and_sums_to_the_total(self):
        """The invariant every downstream ageing consumer relies on:
        every rupee in exactly one bucket. `aging` used to be empty with
        ageing_available False."""
        import smart_accounts

        with patch.object(smart_accounts, "_bill_wise_section", side_effect=self._both_sides()):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertTrue(result["ageing_available"])
        self.assertEqual(
            sorted(result["aging"]),
            sorted(["0-30", "30-60", "60-90", "90-180", "180-360", "360+"]),
        )
        self.assertAlmostEqual(sum(result["aging"].values()), result["total_outstanding"], places=2)

    def test_payables_are_reported_alongside_receivables(self):
        import smart_accounts

        with patch.object(smart_accounts, "_bill_wise_section", side_effect=self._both_sides()):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["payables"]["total"], 300.0)
        self.assertEqual(result["receivables"]["total"], 500.0)

    def test_the_balance_sheet_cross_check_is_carried_not_substituted(self):
        """The two Tally reports disagree (0.76% on receivables, 402% on
        payables, measured live 2026-12-06). Both figures must stay
        visible; neither may silently replace the other."""
        import smart_accounts

        section = self._section(500.0)
        section["reconciliation"] = {
            "comparable": True, "bill_wise_total": 500.0, "balance_sheet_total": 100.0,
            "balance_sheet_group": "Sundry Debtors", "difference": 400.0,
            "difference_pct": 400.0, "materially_different": True, "note": "they disagree",
        }
        with patch.object(smart_accounts, "_bill_wise_section", return_value=section):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["total_outstanding"], 500.0)
        recon = result["receivables"]["reconciliation"]
        self.assertTrue(recon["materially_different"])
        self.assertEqual(recon["balance_sheet_total"], 100.0)

    def test_no_tally_bills_reports_not_available_never_zero(self):
        """Owner requirement 3. A missing sync must read as "Not
        available" with a reason — never 0, and never a fallback to the
        ledger-level figure or to any Excel file."""
        import smart_accounts

        unavailable = self._section(0.0, available=False, reason="never synced for the current company")
        with patch.object(smart_accounts, "_bill_wise_section", return_value=unavailable):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        self.assertIsNone(result["total_outstanding"])
        self.assertEqual(result["aging"], {})
        self.assertFalse(result["ageing_available"])
        self.assertIn("never synced", result["reason"])

    def test_the_legacy_bill_wise_fields_still_describe_the_same_figures(self):
        """Existing consumers read bill_wise_total/bill_wise_aging. They
        keep working, and now name the SAME numbers as the headline
        rather than a separate partial view."""
        import smart_accounts

        with patch.object(smart_accounts, "_bill_wise_section", side_effect=self._both_sides()):
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertTrue(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], result["total_outstanding"])
        self.assertEqual(result["bill_wise_bill_count"], result["overdue_count"])
        self.assertEqual(result["bill_wise_aging"]["days_0_30"], 500.0)

if __name__ == "__main__":
    unittest.main()
