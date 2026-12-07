"""The outstanding HEADLINE figure, and the single setting behind it.

Owner instruction, 2026-12-07:

    Until our accountant confirms: make the HEADLINE outstanding figure
    the Tally Balance Sheet ledger balance ... on every page, dashboard,
    PermaBot and the daily report. Keep bill-wise as the detail
    (party-wise bills + ageing), with a clear reconciling line:
    "Bill-wise pending Rs X - unadjusted on-account/advances Rs Y =
    Ledger balance Rs Z". For payables, also list the top parties
    contributing to the Rs 70.96L gap so the accountant can fix the
    allocations in Tally. Make the headline source a single setting so I
    can switch it after the accountant replies.

WHY THIS NEEDS ITS OWN SUITE. Tally reports two different answers for
what is owed, and the app now shows one as the headline and the other as
detail. Three things can go wrong and each is silent:

  * the headline could quietly follow the WRONG source;
  * the two figures could be averaged, swapped, or substituted for each
    other when one is missing — which is exactly what the setting exists
    to prevent;
  * the ageing buckets, which sum to the BILL-WISE total, could be
    reported as failing to reconcile with the headline, turning an
    expected and explained difference into a false "data error" on the
    Outstanding page.

HERMETIC: no Tally, no network, no live service. Every figure here comes
from an injected fixture, and the setting is read from and written to a
temp directory, never the real data/ one.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.outstanding_intelligence import headline_source as hs  # noqa: E402
from agent_core.tally_history.bills_current import BillsSnapshot, gap_by_party, reconciliation  # noqa: E402

TEST_COMPANY = "Permaweld Test Company 2026-27"


def _snapshot(entity_type: str, rows: list[dict]) -> BillsSnapshot:
    return BillsSnapshot(
        entity_type=entity_type, available=True, rows=rows,
        source_company=TEST_COMPANY, synced_at="2026-12-07T10:00:00+00:00",
    )


def _bill(party: str, pending: float, overdue_days: int = 10, ref_no: str = "R-1") -> dict:
    return {"party": party, "ref_no": ref_no, "pending": pending, "due_date": "2026-11-01",
            "overdue_days": overdue_days, "source_company": TEST_COMPANY}


class TheSettingTestCase(unittest.TestCase):
    """Every test here points the setting store at a temp directory, so
    none of them can read or write the real one."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store_dir = Path(self._tmp.name)
        # The env var takes precedence over everything, so it must be
        # cleared or these tests would silently pass for the wrong reason.
        env_patch = patch.dict("os.environ", {}, clear=False)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        import os

        os.environ.pop(hs.ENV_VAR, None)


class TestTheDefaultIsTheLedgerBalance(TheSettingTestCase):
    def test_the_documented_default_is_the_ledger_balance(self):
        """The owner's 2026-12-07 decision, pinned. If someone changes
        the default they have to change this line too, deliberately."""
        self.assertEqual(hs.DEFAULT_HEADLINE_SOURCE, hs.LEDGER_BALANCE)

    def test_with_nothing_configured_the_headline_is_the_ledger_balance(self):
        setting = hs.get_headline_source(store_dir=self.store_dir)
        self.assertEqual(setting.source, hs.LEDGER_BALANCE)
        self.assertEqual(setting.origin, "default")
        self.assertTrue(setting.is_ledger_balance)

    def test_the_setting_names_both_sources_so_a_ui_can_offer_the_switch(self):
        setting = hs.get_headline_source(store_dir=self.store_dir)
        self.assertEqual(setting.to_dict()["other_source"], hs.BILL_WISE)
        self.assertIn("Balance Sheet", setting.label)


class TestSwitchingTheSetting(TheSettingTestCase):
    def test_an_md_can_switch_it_and_the_change_sticks(self):
        hs.set_headline_source(hs.BILL_WISE, role="md", changed_by="tester", note="accountant confirmed", store_dir=self.store_dir)
        setting = hs.get_headline_source(store_dir=self.store_dir)
        self.assertEqual(setting.source, hs.BILL_WISE)
        self.assertEqual(setting.origin, "stored")
        self.assertEqual(setting.changed_by, "tester")
        self.assertEqual(setting.note, "accountant confirmed")

    def test_switching_back_works_too(self):
        hs.set_headline_source(hs.BILL_WISE, role="md", store_dir=self.store_dir)
        hs.set_headline_source(hs.LEDGER_BALANCE, role="md", store_dir=self.store_dir)
        self.assertEqual(hs.get_headline_source(store_dir=self.store_dir).source, hs.LEDGER_BALANCE)

    def test_a_non_md_role_cannot_change_which_figure_the_md_sees(self):
        for role in ("desk1", "desk2", "desk3", "desk4", ""):
            with self.subTest(role=role):
                with self.assertRaises(hs.UnauthorizedHeadlineSourceChangeError):
                    hs.set_headline_source(hs.BILL_WISE, role=role, store_dir=self.store_dir)

    def test_an_unknown_source_is_rejected_rather_than_stored(self):
        with self.assertRaises(ValueError):
            hs.set_headline_source("whatever_looks_best", role="md", store_dir=self.store_dir)

    def test_the_environment_variable_overrides_the_stored_setting(self):
        import os

        hs.set_headline_source(hs.LEDGER_BALANCE, role="md", store_dir=self.store_dir)
        with patch.dict(os.environ, {hs.ENV_VAR: hs.BILL_WISE}):
            setting = hs.get_headline_source(store_dir=self.store_dir)
        self.assertEqual(setting.source, hs.BILL_WISE)
        self.assertEqual(setting.origin, "environment")

    def test_a_corrupt_setting_file_degrades_to_the_default_never_crashes(self):
        """A page that cannot render because a config file got truncated
        is a worse failure than falling back to the documented default."""
        (self.store_dir / hs.DEFAULT_STORE_FILE).write_text("{ this is not json", encoding="utf-8")
        setting = hs.get_headline_source(store_dir=self.store_dir)
        self.assertEqual(setting.source, hs.DEFAULT_HEADLINE_SOURCE)
        self.assertEqual(setting.origin, "default")


class TestTheReconcilingLine(unittest.TestCase):
    def test_it_reads_exactly_as_the_owner_specified(self):
        snapshot = _snapshot("outstanding", [_bill("Acme", 1000.0)])
        result = reconciliation(snapshot, balance_sheet=900.0)
        self.assertEqual(
            result["reconciling_line"],
            "Bill-wise pending Rs 1,000.00 - unadjusted on-account/advances Rs 100.00 = Ledger balance Rs 900.00",
        )

    def test_the_three_figures_are_separately_available_not_only_in_the_sentence(self):
        """A caller laying out its own three-column panel must not have
        to parse the sentence to get the numbers back."""
        snapshot = _snapshot("outstanding", [_bill("Acme", 1000.0)])
        result = reconciliation(snapshot, balance_sheet=900.0)
        self.assertEqual(result["bill_wise_total"], 1000.0)
        self.assertEqual(result["unadjusted_on_account"], 100.0)
        self.assertEqual(result["ledger_balance"], 900.0)
        self.assertAlmostEqual(
            result["bill_wise_total"] - result["unadjusted_on_account"], result["ledger_balance"], places=2
        )

    def test_a_small_difference_is_not_flagged_as_material(self):
        snapshot = _snapshot("outstanding", [_bill("Acme", 1007.0)])
        result = reconciliation(snapshot, balance_sheet=1000.0)
        self.assertFalse(result["materially_different"])
        self.assertIsNone(result["note"])

    def test_a_large_difference_is_flagged_and_explained_as_tallys_own(self):
        """The payables case. The note must not read as an app error —
        both figures come from Tally and disagree inside Tally."""
        snapshot = _snapshot("payable", [_bill("Supplier", 5000.0)])
        result = reconciliation(snapshot, balance_sheet=1000.0)
        self.assertTrue(result["materially_different"])
        self.assertIn("straight from Tally", result["note"])
        self.assertIn("accountant", result["note"])

    def test_a_missing_ledger_balance_is_reported_not_guessed(self):
        snapshot = _snapshot("outstanding", [_bill("Acme", 1000.0)])
        with patch("agent_core.tally_history.bills_current.balance_sheet_total", return_value=None):
            result = reconciliation(snapshot)
        self.assertFalse(result["comparable"])
        self.assertIn("never been synced", result["reason"])
        self.assertEqual(result["bill_wise_total"], 1000.0)


class TestTheGapByParty(unittest.TestCase):
    """Owner instruction: "list the top parties contributing to the gap
    so the accountant can fix the allocations in Tally"."""

    def test_parties_are_ranked_by_how_far_their_bills_exceed_their_ledger(self):
        snapshot = _snapshot("payable", [
            _bill("Big Gap Ltd", 5000.0, ref_no="A"),
            _bill("Small Gap Ltd", 2000.0, ref_no="B"),
            _bill("Settled Ltd", 1000.0, ref_no="C"),
        ])
        balances = {"Big Gap Ltd": 1000.0, "Small Gap Ltd": 1500.0, "Settled Ltd": 1000.0}
        with patch("agent_core.tally_history.bills_current._ledger_balances_for", return_value=balances):
            rows = gap_by_party(snapshot)
        self.assertEqual([r["party"] for r in rows], ["Big Gap Ltd", "Small Gap Ltd", "Settled Ltd"])
        self.assertEqual(rows[0]["gap"], 4000.0)
        self.assertEqual(rows[1]["gap"], 500.0)
        self.assertEqual(rows[2]["gap"], 0.0)

    def test_each_row_carries_what_the_accountant_needs_to_act(self):
        snapshot = _snapshot("payable", [_bill("Big Gap Ltd", 5000.0, overdue_days=120)])
        with patch("agent_core.tally_history.bills_current._ledger_balances_for", return_value={"Big Gap Ltd": 1000.0}):
            row = gap_by_party(snapshot)[0]
        self.assertEqual(row["bill_wise_pending"], 5000.0)
        self.assertEqual(row["ledger_balance"], 1000.0)
        self.assertEqual(row["bill_count"], 1)
        self.assertEqual(row["oldest_overdue_days"], 120)
        self.assertTrue(row["ledger_found"])

    def test_a_party_with_no_ledger_row_says_so_rather_than_assuming_zero(self):
        """"We could not find this ledger" and "this ledger is settled"
        are different findings, and only one is the accountant's problem.
        Assuming zero would report the second as the first."""
        snapshot = _snapshot("payable", [_bill("Unknown Ltd", 5000.0)])
        with patch("agent_core.tally_history.bills_current._ledger_balances_for", return_value={}):
            row = gap_by_party(snapshot)[0]
        self.assertIsNone(row["ledger_balance"])
        self.assertIsNone(row["gap"])
        self.assertFalse(row["ledger_found"])

    def test_no_ledger_data_at_all_yields_no_attribution(self):
        snapshot = _snapshot("payable", [_bill("Anyone", 5000.0)])
        with patch("agent_core.tally_history.bills_current._ledger_balances_for", return_value=None):
            self.assertEqual(gap_by_party(snapshot), [])


class TestTheHeadlineFollowsTheSetting(unittest.TestCase):
    """calculate_outstanding_analysis() end to end, with both Tally
    figures injected so the assertions are about which one leads."""

    LEDGER = 900.0
    BILL_WISE = 1000.0

    def _run(self, source: str):
        import smart_accounts

        smart_accounts.reset_outstanding_cache()
        snapshot = _snapshot("outstanding", [_bill("Acme", self.BILL_WISE)])
        payable_snapshot = _snapshot("payable", [_bill("Supplier", 5000.0)])
        setting = hs.HeadlineSourceSetting(source=source, origin="stored")
        with patch("agent_core.tally_history.bills_current.current_receivables", return_value=snapshot), \
             patch("agent_core.tally_history.bills_current.current_payables", return_value=payable_snapshot), \
             patch("agent_core.tally_history.bills_current.balance_sheet_total", return_value=self.LEDGER), \
             patch("agent_core.tally_history.bills_current._ledger_balances_for", return_value={"Supplier": 1000.0}), \
             patch("agent_core.outstanding_intelligence.headline_source.get_headline_source", return_value=setting), \
             patch("agent_core.tally_history.balance_sheet_totals.get_group_total") as mock_group:
            from agent_core.tally_history.balance_sheet_totals import BalanceSheetTotal

            mock_group.return_value = BalanceSheetTotal(
                "Sundry Debtors", self.LEDGER, TEST_COMPANY, "2026-12-07T10:00:00+00:00", True
            )
            return smart_accounts.calculate_outstanding_analysis()

    def test_ledger_balance_setting_puts_the_ledger_balance_in_the_headline(self):
        result = self._run(hs.LEDGER_BALANCE)
        self.assertEqual(result["total_outstanding"], self.LEDGER)
        self.assertEqual(result["source"], "tally_balance_sheet_ledger_balance")

    def test_bill_wise_setting_puts_the_bill_register_in_the_headline(self):
        result = self._run(hs.BILL_WISE)
        self.assertEqual(result["total_outstanding"], self.BILL_WISE)
        self.assertEqual(result["source"], "tally_bills_register")

    def test_the_bill_wise_detail_is_present_whichever_leads(self):
        """Switching the headline must never remove the other figure —
        the whole point is that both stay visible."""
        for source in (hs.LEDGER_BALANCE, hs.BILL_WISE):
            with self.subTest(source=source):
                result = self._run(source)
                self.assertEqual(result["bill_wise_total"], self.BILL_WISE)
                self.assertEqual(result["overdue_count"], 1)
                self.assertTrue(result["ageing_available"])

    def test_the_ageing_sums_to_the_bill_wise_total_not_to_the_headline(self):
        """The invariant the Outstanding page's reconciliation banner
        depends on. Buckets describe the bill register."""
        result = self._run(hs.LEDGER_BALANCE)
        self.assertAlmostEqual(sum(result["aging"].values()), self.BILL_WISE, places=2)
        self.assertNotAlmostEqual(sum(result["aging"].values()), result["total_outstanding"], places=2)

    def test_the_result_says_which_source_is_leading(self):
        result = self._run(hs.LEDGER_BALANCE)
        self.assertEqual(result["headline_source"]["source"], hs.LEDGER_BALANCE)
        self.assertIn("Balance Sheet", result["headline_source"]["label"])

    def test_the_reconciling_line_rides_along_with_the_headline(self):
        result = self._run(hs.LEDGER_BALANCE)
        self.assertIn("= Ledger balance", result["reconciliation"]["reconciling_line"])

    def test_the_legacy_bill_wise_fields_still_describe_the_bill_register(self):
        """Existing consumers read bill_wise_total / bill_wise_aging /
        bill_wise_top_customers. Those names have always meant "the bill
        register" and must keep meaning exactly that now that the
        headline is a different figure."""
        result = self._run(hs.LEDGER_BALANCE)
        self.assertTrue(result["bill_wise_available"])
        self.assertEqual(result["bill_wise_total"], self.BILL_WISE)
        self.assertNotEqual(result["bill_wise_total"], result["total_outstanding"])
        self.assertEqual(result["bill_wise_bill_count"], 1)
        self.assertAlmostEqual(sum(result["bill_wise_aging"].values()), self.BILL_WISE, places=2)
        self.assertEqual(result["bill_wise_top_customers"][0]["client"], "Acme")

    def test_payables_carry_their_own_headline_line_and_gap_list(self):
        result = self._run(hs.LEDGER_BALANCE)
        payables = result["payables"]
        self.assertTrue(payables["reconciliation"]["materially_different"])
        self.assertEqual([g["party"] for g in payables["gap_by_party"]], ["Supplier"])
        self.assertEqual(payables["gap_by_party"][0]["gap"], 4000.0)

    def test_a_missing_headline_is_reported_never_filled_in_from_the_other_source(self):
        """The single most important property of having a setting at all:
        when the CHOSEN source has nothing, the app says so — even though
        the other source does have a figure, which is exactly when
        quietly swapping would be most tempting."""
        import smart_accounts

        smart_accounts.reset_outstanding_cache()
        snapshot = _snapshot("outstanding", [_bill("Acme", self.BILL_WISE)])
        setting = hs.HeadlineSourceSetting(source=hs.LEDGER_BALANCE, origin="stored")
        with patch("agent_core.tally_history.bills_current.current_receivables", return_value=snapshot), \
             patch("agent_core.tally_history.bills_current.current_payables", return_value=snapshot), \
             patch("agent_core.outstanding_intelligence.headline_source.get_headline_source", return_value=setting), \
             patch("agent_core.tally_history.balance_sheet_totals.get_group_total") as mock_group:
            from agent_core.tally_history.balance_sheet_totals import BalanceSheetTotal

            mock_group.return_value = BalanceSheetTotal(
                "Sundry Debtors", None, TEST_COMPANY, None, False, "never synced"
            )
            result = smart_accounts.calculate_outstanding_analysis()

        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")
        self.assertIsNone(result["total_outstanding"])
        self.assertIn("never synced", result["reason"])
        # The bill-wise figure IS available, and is still not promoted.
        self.assertEqual(result["receivables"]["total"], self.BILL_WISE)


class TestTheAgeingBannerDoesNotCryWolf(unittest.TestCase):
    """The Outstanding page shows "DATA RECONCILIATION ERROR — aging
    buckets do not sum to the authoritative total" when
    reconciles_with_total is False. With the headline now being a
    different figure from the one the buckets describe, comparing them
    would make that alarm permanent and meaningless."""

    def test_buckets_are_reconciled_against_the_bill_wise_total(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent

        result = {
            "total_outstanding": 900.0,       # headline: ledger balance
            "bill_wise_total": 1000.0,        # what the buckets describe
            "aging": {"0-30": 1000.0},
            "ageing_available": True,
            "reconciliation": {"reconciling_line": "..."},
        }
        analysis = OutstandingAgent._aging_analysis(result)
        self.assertTrue(analysis["reconciles_with_total"])
        self.assertEqual(analysis["reconciled_against"], "bill_wise_total")
        self.assertFalse(analysis["reconciles_with_headline"])

    def test_a_genuine_bucket_mismatch_is_still_caught(self):
        """The alarm must still fire for what it was built for: buckets
        that do not add up to the figure they describe."""
        from agent_core.agents.outstanding_agent import OutstandingAgent

        result = {
            "total_outstanding": 900.0,
            "bill_wise_total": 1000.0,
            "aging": {"0-30": 250.0},  # does NOT sum to bill_wise_total
            "ageing_available": True,
        }
        self.assertFalse(OutstandingAgent._aging_analysis(result)["reconciles_with_total"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
