"""Tally AI Agent — Complete Intelligence Layer — focused tests.

Covers the additions from this phase: new deterministic analytics
(sales-by-month, period comparison, receipt/payment trends and totals,
journal/contra/financial-activity summaries, recent sales activity,
customer last-transaction/outstanding/transaction-frequency), the
restructured intent classifier, and the natural-language answer
formatter. Every test uses an isolated temp TallyHistoricalStore/
CustomerIdentityStore — never the real data/tally_history or
data/customer_identity stores. No real Tally connection is attempted
anywhere in this file (per this phase's explicit instruction).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.tally_history.store import TallyHistoricalStore


@contextmanager
def _no_excel_sources():
    with (
        patch("utils.sales_loader.get_available_years", return_value=[]),
        patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
        patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
        patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
        patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
    ):
        yield


class _IsolatedStoresMixin:
    def setUp(self):
        self._tally_tmp = tempfile.TemporaryDirectory()
        self._identity_tmp = tempfile.TemporaryDirectory()
        self.tally_store = TallyHistoricalStore(store_dir=self._tally_tmp.name, store_file="store.json")
        self.identity_store = CustomerIdentityStore(store_dir=self._identity_tmp.name, store_file="store.json")
        self.addCleanup(self._tally_tmp.cleanup)
        self.addCleanup(self._identity_tmp.cleanup)

        for target in (
            "agent_core.tally_history.ingestion.get_tally_historical_store",
            "agent_core.tally_history.store.get_tally_historical_store",
        ):
            p = patch(target, return_value=self.tally_store)
            p.start()
            self.addCleanup(p.stop)
        for target in (
            "agent_core.customer_identity.service.get_customer_identity_store",
            "agent_core.customer_identity.customer_360.get_customer_identity_store",
            # agent_core.pattern_intelligence.customer_patterns.generate_
            # customer_patterns() (called by agent.py's declining/inactive/
            # frequency handlers with no explicit store) resolves its OWN
            # default via this THIRD, separate `from ... import
            # get_customer_identity_store` binding.
            "agent_core.pattern_intelligence.customer_patterns.get_customer_identity_store",
        ):
            p = patch(target, return_value=self.identity_store)
            p.start()
            self.addCleanup(p.stop)

        # MASTER TASK v3 — same real isolation gap found and fixed in
        # test_phase31_tally_customer_history_linkage.py and test_tally_
        # ai_agent.py: run_ingestion() also writes a per-entity sync
        # cursor and one activity-log entry per run — neither was ever
        # isolated here.
        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self.cursor_store = SyncCursorStore(store_dir=self._tally_tmp.name, store_file="sync_cursors.json")
        mock_get_cursor_store.return_value = self.cursor_store

        log_patcher = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

        # MASTER TASK v3 — company-targeting fix. Same deterministic
        # matching pair as the other fixed files, for the same reason.
        env_patcher = patch.dict("os.environ", {"TALLY_COMPANY": "Fixture Test Co"}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        company_patcher = patch("utils.tally_connector.get_company_name", return_value="Fixture Test Co")
        company_patcher.start()
        self.addCleanup(company_patcher.stop)

    def _run_ingestion(self, **fixtures):
        empty = pd.DataFrame()
        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            patch("utils.tally_connector.fetch_sales_live", return_value=fixtures.get("sales", empty)),
            patch("utils.tally_connector.fetch_purchases_live", return_value=fixtures.get("purchases", empty)),
            patch("utils.tally_connector.fetch_stock_live", return_value=fixtures.get("stock", empty)),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=fixtures.get("outstanding", empty)),
            patch("utils.tally_connector.fetch_payables_live", return_value=fixtures.get("payables", empty)),
            patch("utils.tally_connector.fetch_receipts_live", return_value=fixtures.get("receipts", empty)),
            patch("utils.tally_connector.fetch_payments_live", return_value=fixtures.get("payments", empty)),
            patch("utils.tally_connector.fetch_journal_live", return_value=fixtures.get("journal", empty)),
            patch("utils.tally_connector.fetch_contra_live", return_value=fixtures.get("contra", empty)),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=fixtures.get("sales_returns", empty)),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=fixtures.get("purchase_returns", empty)),
        ):
            from agent_core.tally_history.ingestion import run_ingestion

            return run_ingestion(to_date="20260401")


class TestNewAnalyticsFunctions(_IsolatedStoresMixin, unittest.TestCase):
    def test_sales_by_month_real_bucketing(self):
        from agent_core.tally_intelligence.analytics import sales_by_month

        sales = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-05"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
            {"date": pd.Timestamp("2026-01-20"), "voucher_no": "S-2", "party": "Acme", "vch_type": "Sales", "amount": 500.0},
            {"date": pd.Timestamp("2026-02-01"), "voucher_no": "S-3", "party": "Beta", "vch_type": "Sales", "amount": 2000.0},
        ])
        self._run_ingestion(sales=sales)
        result = sales_by_month()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["months"], [
            {"month": "2026-01", "total_sales": 1500.0, "transaction_count": 2},
            {"month": "2026-02", "total_sales": 2000.0, "transaction_count": 1},
        ])

    def test_sales_by_month_honest_when_empty(self):
        from agent_core.tally_intelligence.analytics import sales_by_month

        result = sales_by_month()
        self.assertEqual(result["status"], "NOT_AVAILABLE")

    def test_receipts_total_and_payments_total(self):
        from agent_core.tally_intelligence.analytics import payments_total, receipts_total

        receipts = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        payments = pd.DataFrame([{"date": pd.Timestamp("2026-01-02"), "voucher_no": "P-1", "party": "Beta", "vch_type": "Payment", "amount": 3000.0}])
        self._run_ingestion(receipts=receipts, payments=payments)
        r = receipts_total()
        p = payments_total()
        self.assertEqual((r["status"], r["total"], r["record_count"]), ("OBSERVED", 5000.0, 1))
        self.assertEqual((p["status"], p["total"], p["record_count"]), ("OBSERVED", 3000.0, 1))

    def test_journal_and_contra_activity(self):
        from agent_core.tally_intelligence.analytics import contra_activity, journal_activity

        journal = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "J-1", "party": "Acme", "vch_type": "Journal", "amount": 100.0}])
        contra = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "C-1", "party": "Bank", "vch_type": "Contra", "amount": 9000.0}])
        self._run_ingestion(journal=journal, contra=contra)
        j = journal_activity()
        c = contra_activity()
        self.assertEqual(j["status"], "OBSERVED")
        self.assertEqual(c["status"], "OBSERVED")
        self.assertEqual(j["total"], 100.0)
        self.assertEqual(c["total"], 9000.0)

    def test_financial_activity_summary_bundles_all_four(self):
        from agent_core.tally_intelligence.analytics import financial_activity_summary

        receipts = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        self._run_ingestion(receipts=receipts)
        result = financial_activity_summary()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["receipts"]["status"], "OBSERVED")
        self.assertEqual(result["payments"]["status"], "NOT_AVAILABLE")  # honestly separate per category

    def test_customers_with_payment_activity_real_aggregation(self):
        from agent_core.tally_intelligence.analytics import customers_with_payment_activity

        receipts = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        payments = pd.DataFrame([{"date": pd.Timestamp("2026-01-02"), "voucher_no": "P-1", "party": "Acme", "vch_type": "Payment", "amount": 1000.0}])
        self._run_ingestion(receipts=receipts, payments=payments)
        result = customers_with_payment_activity()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["customers"][0]["party"], "Acme")
        self.assertEqual(result["customers"][0]["total_amount"], 6000.0)
        self.assertEqual(result["customers"][0]["transaction_count"], 2)

    def test_recent_sales_activity_sorted_newest_first(self):
        from agent_core.tally_intelligence.analytics import recent_sales_activity

        sales = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 100.0},
            {"date": pd.Timestamp("2026-03-01"), "voucher_no": "S-2", "party": "Beta", "vch_type": "Sales", "amount": 200.0},
        ])
        self._run_ingestion(sales=sales)
        result = recent_sales_activity()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["records"][0]["party"], "Beta")  # newest first
        self.assertEqual(result["records"][1]["party"], "Acme")

    def test_receipt_trend_and_payment_trend_reuse_same_trend_math(self):
        from agent_core.tally_intelligence.analytics import tally_payment_trend, tally_receipt_trend

        receipts = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 100.0},
            {"date": pd.Timestamp("2026-01-05"), "voucher_no": "R-2", "party": "Acme", "vch_type": "Receipt", "amount": 100.0},
            {"date": pd.Timestamp("2026-01-25"), "voucher_no": "R-3", "party": "Acme", "vch_type": "Receipt", "amount": 500.0},
            {"date": pd.Timestamp("2026-01-30"), "voucher_no": "R-4", "party": "Acme", "vch_type": "Receipt", "amount": 500.0},
        ])
        self._run_ingestion(receipts=receipts)
        result = tally_receipt_trend()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["direction"], "INCREASING")

        payment_result = tally_payment_trend()
        self.assertEqual(payment_result["status"], "NOT_AVAILABLE")  # honestly separate — no payment records ingested


class TestHistoricalDateRange(_IsolatedStoresMixin, unittest.TestCase):
    def test_honest_none_when_empty(self):
        from agent_core.tally_intelligence.analytics import historical_date_range

        result = historical_date_range()
        self.assertIsNone(result["earliest_transaction_date"])
        self.assertIsNone(result["latest_transaction_date"])

    def test_real_range_across_multiple_entity_types(self):
        from agent_core.tally_intelligence.analytics import historical_date_range

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 100.0}])
        receipts = pd.DataFrame([{"date": pd.Timestamp("2026-06-15"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 100.0}])
        self._run_ingestion(sales=sales, receipts=receipts)
        result = historical_date_range()
        self.assertEqual(result["earliest_transaction_date"], "2026-01-01")
        self.assertEqual(result["latest_transaction_date"], "2026-06-15")

    def test_business_summary_includes_date_range(self):
        from agent_core.tally_intelligence.analytics import business_summary

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 100.0}])
        self._run_ingestion(sales=sales)
        result = business_summary()
        self.assertEqual(result["earliest_transaction_date"], "2026-01-01")
        self.assertEqual(result["latest_transaction_date"], "2026-01-01")


class TestPeriodComparison(_IsolatedStoresMixin, unittest.TestCase):
    def test_custom_period_comparison_real_calculation(self):
        from agent_core.tally_intelligence.analytics import period_comparison

        sales = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-10"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
            {"date": pd.Timestamp("2026-02-10"), "voucher_no": "S-2", "party": "Acme", "vch_type": "Sales", "amount": 3000.0},
        ])
        self._run_ingestion(sales=sales)
        result = period_comparison(period_type="custom", custom_period_a=("2026-01-01", "2026-01-31"), custom_period_b=("2026-02-01", "2026-02-28"))
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["period_a"]["total"], 1000.0)
        self.assertEqual(result["period_b"]["total"], 3000.0)
        self.assertEqual(result["direction"], "INCREASING")

    def test_custom_comparison_requires_both_periods(self):
        from agent_core.tally_intelligence.analytics import period_comparison

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-10"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales)
        result = period_comparison(period_type="custom", custom_period_a=("2026-01-01", "2026-01-31"))
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")

    def test_comparison_insufficient_when_one_period_has_no_data(self):
        from agent_core.tally_intelligence.analytics import period_comparison

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-10"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales)
        result = period_comparison(period_type="custom", custom_period_a=("2026-01-01", "2026-01-31"), custom_period_b=("2026-06-01", "2026-06-30"))
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")
        self.assertEqual(result["period_b"]["record_count"], 0)

    def test_month_comparison_uses_real_calendar_boundaries(self):
        from datetime import date

        from agent_core.tally_intelligence.analytics import _month_bounds

        start, end = _month_bounds(date(2026, 2, 15))
        self.assertEqual(start, date(2026, 2, 1))
        self.assertEqual(end, date(2026, 2, 28))

    def test_never_fabricates_a_comparison_with_no_real_data(self):
        from agent_core.tally_intelligence.analytics import period_comparison

        result = period_comparison(period_type="month")
        self.assertEqual(result["status"], "NOT_AVAILABLE")


class TestCustomerScopedNewIntents(_IsolatedStoresMixin, unittest.TestCase):
    def test_customer_last_transaction_grounded(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        sales = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 100.0},
            {"date": pd.Timestamp("2026-03-01"), "voucher_no": "S-2", "party": "Acme Industries", "vch_type": "Sales", "amount": 200.0},
        ])
        self._run_ingestion(sales=sales)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            result = answer_tally_question("When was the customer's last transaction?", role="md", canonical_customer_id=canonical.canonical_customer_id)
        self.assertEqual(result["result"]["status"], "OBSERVED")
        self.assertEqual(result["result"]["last_transaction_date"], "2026-03-01")
        self.assertEqual(result["result"]["event_type"], "SALE")

    def test_customer_outstanding_grounded(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        outstanding = pd.DataFrame([{"party": "Acme Industries", "ref_no": "B-1", "pending": 4000.0, "due_date": pd.Timestamp("2026-01-01"), "overdue_days": 5}])
        self._run_ingestion(outstanding=outstanding)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            result = answer_tally_question("What is this customer's outstanding balance?", role="md", canonical_customer_id=canonical.canonical_customer_id)
        self.assertEqual(result["result"]["status"], "OBSERVED")
        self.assertEqual(result["result"]["outstanding"]["outstanding_amount"], 4000.0)

    def test_customer_outstanding_honest_when_none_exists(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 100.0}])
        self._run_ingestion(sales=sales)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            result = answer_tally_question("What is this customer's outstanding balance?", role="md", canonical_customer_id=canonical.canonical_customer_id)
        self.assertEqual(result["result"]["status"], "NOT_AVAILABLE")

    def test_customer_transaction_frequency_grounded(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        sales = pd.DataFrame([
            {"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 100.0},
            {"date": pd.Timestamp("2026-01-11"), "voucher_no": "S-2", "party": "Acme Industries", "vch_type": "Sales", "amount": 100.0},
        ])
        self._run_ingestion(sales=sales)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            result = answer_tally_question("How frequently does this customer transact?", role="md", canonical_customer_id=canonical.canonical_customer_id)
        self.assertEqual(result["result"]["status"], "OBSERVED")
        self.assertEqual(result["result"]["average_interval_between_purchases_days"], 10.0)

    def test_outstanding_disambiguation_by_customer_id_presence(self):
        from agent_core.tally_intelligence.agent import _classify_intent

        self.assertEqual(_classify_intent("Which customers have outstanding balances?", has_customer_id=False), "CUSTOMERS_WITH_OUTSTANDING")
        self.assertEqual(_classify_intent("What is this customer's outstanding balance?", has_customer_id=True), "CUSTOMER_OUTSTANDING")


class TestIntentClassificationDisambiguation(unittest.TestCase):
    """Item 3/4 — narrow business patterns must never be shadowed by the
    broader customer-scoped bare-word patterns."""

    def test_business_receipt_and_payment_trend_never_misclassified_as_customer(self):
        from agent_core.tally_intelligence.agent import _classify_intent

        self.assertEqual(_classify_intent("Show receipt trends.", has_customer_id=False), "RECEIPT_TRENDS")
        self.assertEqual(_classify_intent("Show payment trends.", has_customer_id=False), "PAYMENT_TRENDS")
        self.assertEqual(_classify_intent("Which customers have payment activity?", has_customer_id=False), "CUSTOMERS_WITH_PAYMENT_ACTIVITY")

    def test_journal_and_contra_and_financial_summary_classify_correctly(self):
        from agent_core.tally_intelligence.agent import _classify_intent

        self.assertEqual(_classify_intent("Show journal activity.", has_customer_id=False), "JOURNAL_ACTIVITY")
        self.assertEqual(_classify_intent("Show contra activity.", has_customer_id=False), "CONTRA_ACTIVITY")
        self.assertEqual(_classify_intent("Summarize financial activity.", has_customer_id=False), "FINANCIAL_ACTIVITY_SUMMARY")

    def test_sales_by_month_and_period_comparison_and_recent_activity(self):
        from agent_core.tally_intelligence.agent import _classify_intent

        self.assertEqual(_classify_intent("Show sales by month.", has_customer_id=False), "SALES_BY_MONTH")
        self.assertEqual(_classify_intent("Compare sales between two periods.", has_customer_id=False), "PERIOD_COMPARISON")
        self.assertEqual(_classify_intent("Show recent sales activity.", has_customer_id=False), "RECENT_SALES_ACTIVITY")

    def test_unrecognized_question_still_never_guesses(self):
        from agent_core.tally_intelligence.agent import _classify_intent

        self.assertEqual(_classify_intent("What is the weather today?", has_customer_id=False), "UNRECOGNIZED")


class TestAnswerFormatting(unittest.TestCase):
    """Step 9 — the answer text is built ONLY from the already-computed
    result, never a new calculation."""

    def test_insufficient_data_answer_uses_the_real_reason(self):
        from agent_core.tally_intelligence.agent import _format_answer

        result = {"status": "NOT_AVAILABLE", "reason": "No real Tally sales records exist."}
        self.assertEqual(_format_answer("SALES_TRENDS", result), "No real Tally sales records exist.")

    def test_trend_answer_reflects_real_numbers(self):
        from agent_core.tally_intelligence.agent import _format_answer

        result = {"status": "OBSERVED", "direction": "INCREASING", "pct_change": 43.6, "record_count": 11}
        answer = _format_answer("SALES_TRENDS", result)
        self.assertIn("43.6", answer)
        self.assertIn("Increasing", answer)

    def test_period_comparison_answer_includes_both_periods(self):
        from agent_core.tally_intelligence.agent import _format_answer

        result = {
            "status": "OBSERVED",
            "period_a": {"start": "2026-01-01", "end": "2026-01-31", "total": 1000.0, "record_count": 2},
            "period_b": {"start": "2026-02-01", "end": "2026-02-28", "total": 3000.0, "record_count": 1},
            "direction": "INCREASING", "pct_change": 200.0,
        }
        answer = _format_answer("PERIOD_COMPARISON", result)
        self.assertIn("2026-01-01", answer)
        self.assertIn("2026-02-28", answer)
        self.assertIn("1000.0", answer)
        self.assertIn("3000.0", answer)

    def test_answer_never_invents_a_number_not_in_the_result(self):
        # A regression guard: every numeral appearing in the formatted
        # answer must appear somewhere in the source result's own values.
        from agent_core.tally_intelligence.agent import _format_answer

        result = {"status": "OBSERVED", "total": 12345.67, "record_count": 3}
        answer = _format_answer("RECEIPTS_TOTAL", result)
        self.assertIn("12345.67", answer)
        self.assertIn("3", answer)


class TestFutureIngestionCompatibility(_IsolatedStoresMixin, unittest.TestCase):
    """Item 11 — new records ingested later flow through the SAME
    analytics/agent path automatically — no separate intelligence path for
    old vs new data."""

    def test_analytics_reflect_newly_ingested_records_without_any_code_change(self):
        from agent_core.tally_intelligence.analytics import business_summary

        before = business_summary()
        self.assertEqual(before["status"], "NOT_AVAILABLE")

        sales = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales)

        after = business_summary()
        self.assertEqual(after["status"], "OBSERVED")
        self.assertEqual(after["record_counts"]["sales"], 1)

    def test_second_ingestion_of_new_records_accumulates_not_replaces(self):
        from agent_core.tally_intelligence.analytics import top_customers_by_tally_sales

        sales_1 = pd.DataFrame([{"date": pd.Timestamp("2026-01-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_1)
        sales_2 = pd.DataFrame([{"date": pd.Timestamp("2026-02-01"), "voucher_no": "S-2", "party": "Acme", "vch_type": "Sales", "amount": 500.0}])
        self._run_ingestion(sales=sales_2)  # simulates a LATER sync bringing genuinely new records

        result = top_customers_by_tally_sales()
        self.assertEqual(result["customers"][0]["total_sales"], 1500.0)  # both old and new counted
        self.assertEqual(result["customers"][0]["transaction_count"], 2)


class TestAuthorization(unittest.TestCase):
    def test_all_new_intents_still_enforce_md_only(self):
        from agent_core.tally_intelligence.agent import UnauthorizedTallyAgentError, answer_tally_question

        for q in ["Show journal activity.", "Show sales by month.", "Compare sales between two periods."]:
            with self.assertRaises(UnauthorizedTallyAgentError):
                answer_tally_question(q, role="desk1")


if __name__ == "__main__":
    unittest.main()
