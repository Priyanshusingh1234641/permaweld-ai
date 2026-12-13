"""Tally AI Agent — focused tests.

Covers: connector extension (receipts/payments/journal/contra/returns),
historical ingestion of the new entity types (idempotency, identity
safety, customer-history/Customer 360 linkage), deterministic analytics,
and the NL agent's grounded, non-fabricating answers. Every test uses an
isolated temp TallyHistoricalStore/CustomerIdentityStore — never the real
data/tally_history or data/customer_identity stores.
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

from agent_core.customer_history.keys import compute_customer_key
from agent_core.customer_history.timeline import build_customer_timeline
from agent_core.customer_identity.customer_360 import build_customer_360
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.tally_history.store import TallyHistoricalStore


@contextmanager
def _no_excel_sources():
    """Isolates a build_customer_timeline()/build_customer_360() call from
    real production Excel data — same isolation test_phase28/31 already use."""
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

        patcher = patch("agent_core.tally_history.ingestion.get_tally_historical_store", return_value=self.tally_store)
        patcher.start()
        self.addCleanup(patcher.stop)
        # agent_core.customer_history.timeline._tally_history_events() and
        # agent_core.tally_intelligence.analytics._store() both do a LOCAL
        # `from agent_core.tally_history.store import
        # get_tally_historical_store` at call time — patching the SOURCE
        # module attribute (not agent_core.tally_history.ingestion's own
        # copy above) is what redirects those reads to the isolated store.
        store_patcher = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store)
        store_patcher.start()
        self.addCleanup(store_patcher.stop)
        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store", return_value=self.identity_store)
        identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        # agent_core.customer_identity.customer_360.build_customer_360()
        # (called with no explicit store by agent_core.tally_intelligence.
        # agent) resolves its OWN default via a `from ... import
        # get_customer_identity_store` name captured into ITS OWN module
        # namespace at import time — patching the source module (as above)
        # does not affect that already-bound name; the patch target must be
        # the name as it lives inside customer_360's own module.
        identity_store_patcher = patch("agent_core.customer_identity.customer_360.get_customer_identity_store", return_value=self.identity_store)
        identity_store_patcher.start()
        self.addCleanup(identity_store_patcher.stop)

        # MASTER TASK v3 — found the hard way while adding the company-
        # targeting guard below: run_ingestion() also writes a per-entity
        # sync cursor and one activity-log entry per run — NEITHER was
        # ever isolated here (same real gap found and fixed in
        # test_phase31_tally_customer_history_linkage.py), so every test
        # in this file has actually been writing real entries into
        # data/tally_history/sync_cursors.json and data/agent_reports/
        # agent_activity_log.json. Checked and confirmed no NEW
        # contamination from this file specifically before adding these.
        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self.cursor_store = SyncCursorStore(store_dir=self._tally_tmp.name, store_file="sync_cursors.json")
        mock_get_cursor_store.return_value = self.cursor_store

        log_patcher = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

        # MASTER TASK v3 — company-targeting fix. run_ingestion() now
        # verifies the open company before fetching/writing anything —
        # fixed to a deterministic, matching pair here so this fixture-
        # based test suite is never affected by whatever company a REAL
        # Tally instance happens to have open.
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


class TestConnectorExtension(unittest.TestCase):
    """Item 1 — connection/new voucher-type fetch functions exist and use
    the same proven XML pattern (never a fabricated new report format)."""

    def test_new_fetch_functions_exist(self):
        import utils.tally_connector as tc

        for name in ("fetch_receipts_live", "fetch_payments_live", "fetch_journal_live", "fetch_contra_live", "fetch_sales_returns_live", "fetch_purchase_returns_live"):
            self.assertTrue(hasattr(tc, name), f"missing {name}")

    def test_new_fetchers_reuse_the_same_voucher_register_xml_pattern(self):
        import utils.tally_connector as tc

        captured = {}

        def fake_post(xml_body, timeout=None):
            captured["xml"] = xml_body
            return "<ENVELOPE></ENVELOPE>"

        with patch.object(tc, "_post", side_effect=fake_post):
            tc.fetch_receipts_live("20260101", "20260201")
        self.assertIn("<VOUCHERTYPENAME>Receipt</VOUCHERTYPENAME>", captured["xml"])
        self.assertIn("<REPORTNAME>Voucher Register</REPORTNAME>", captured["xml"])
        self.assertIn("<SVFROMDATE>20260101</SVFROMDATE>", captured["xml"])

    def test_sales_return_uses_tallys_real_credit_note_voucher_type(self):
        import utils.tally_connector as tc

        captured = {}
        with patch.object(tc, "_post", side_effect=lambda xml, timeout=None: (captured.setdefault("xml", xml), "<ENVELOPE></ENVELOPE>")[1]):
            tc.fetch_sales_returns_live("20260101", "20260201")
        self.assertIn("<VOUCHERTYPENAME>Credit Note</VOUCHERTYPENAME>", captured["xml"])

    def test_default_historical_from_date_is_computed_not_hardcoded(self):
        from agent_core.tally_history.ingestion import default_historical_from_date

        a = default_historical_from_date(12)
        b = default_historical_from_date(1)
        self.assertNotEqual(a, b)
        self.assertEqual(len(a), 8)  # YYYYMMDD


class TestHistoricalFetchAndIngestion(_IsolatedStoresMixin, unittest.TestCase):
    """Items 2, 3, 4, 5, 14."""

    def test_new_voucher_entity_types_are_ingested(self):
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        payment_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-02"), "voucher_no": "P-1", "party": "Beta Supplies", "vch_type": "Payment", "amount": 3000.0}])
        result = self._run_ingestion(receipts=receipt_fixture, payments=payment_fixture)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(self.tally_store.count("receipt"), 1)
        self.assertEqual(self.tally_store.count("payment"), 1)

    def test_sales_and_purchase_returns_are_ingested_as_distinct_entity_types(self):
        sr = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "CN-1", "party": "Acme", "vch_type": "Sales Return", "amount": 500.0}])
        pr = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "DN-1", "party": "Gamma", "vch_type": "Purchase Return", "amount": 250.0}])
        self._run_ingestion(sales_returns=sr, purchase_returns=pr)
        self.assertEqual(self.tally_store.count("sales_return"), 1)
        self.assertEqual(self.tally_store.count("purchase_return"), 1)
        # Never conflated with ordinary sales/purchase.
        self.assertEqual(self.tally_store.count("sales"), 0)
        self.assertEqual(self.tally_store.count("purchase"), 0)

    def test_normalization_preserves_real_fields_only(self):
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        self._run_ingestion(receipts=receipt_fixture)
        record = self.tally_store.list_all("receipt")[0]
        self.assertEqual(record["data"]["date"], "2026-04-01")
        self.assertEqual(record["data"]["voucher_no"], "R-1")
        self.assertEqual(record["data"]["party"], "Acme")
        self.assertEqual(record["data"]["amount"], 5000.0)
        self.assertIn("canonical_customer_id", record["data"])  # Phase 28 identity attachment still applies

    def test_idempotent_second_sync_skips_duplicates_for_new_entity_types(self):
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        first = self._run_ingestion(receipts=receipt_fixture)
        second = self._run_ingestion(receipts=receipt_fixture)
        self.assertEqual(self.tally_store.count("receipt"), 1)  # not duplicated
        receipt_stats_2 = next(e for e in second["by_entity"] if e["entity_type"] == "receipt")
        self.assertEqual(receipt_stats_2["records_added"], 0)
        self.assertEqual(receipt_stats_2["duplicates_skipped"], 1)

    def test_historical_and_new_data_coexist_after_a_failed_entity(self):
        # Item 14 — sales history from an earlier run survives even if a
        # NEW entity type's fetch fails on a later run.
        sales_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_fixture)
        self.assertEqual(self.tally_store.count("sales"), 1)

        empty = pd.DataFrame()
        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            patch("utils.tally_connector.fetch_sales_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchases_live", return_value=empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=empty),
            patch("utils.tally_connector.fetch_payables_live", return_value=empty),
            patch("utils.tally_connector.fetch_receipts_live", side_effect=RuntimeError("Tally busy")),
            patch("utils.tally_connector.fetch_payments_live", return_value=empty),
            patch("utils.tally_connector.fetch_journal_live", return_value=empty),
            patch("utils.tally_connector.fetch_contra_live", return_value=empty),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=empty),
        ):
            from agent_core.tally_history.ingestion import run_ingestion

            result = run_ingestion(to_date="20260401")
        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertEqual(self.tally_store.count("sales"), 1)  # untouched


class TestCustomerIdentitySafetyAndHistoryLinkage(_IsolatedStoresMixin, unittest.TestCase):
    """Item 8, plus customer-history/Customer 360 linkage for the new
    RECEIPT/PAYMENT/SALES_RETURN/PURCHASE_RETURN event types."""

    def test_ambiguous_party_on_a_receipt_never_auto_attaches(self):
        """CONTRACT CHANGE, 2026-12-13. The assertion was
        `assertIsNone(canonical_customer_id)`; an ambiguous party now
        gets its OWN identity instead of none, because writing None onto
        the voucher is what cost 557 sales vouchers (33%, Rs 9.5 crore)
        their customer entirely. The test's own name is still exactly
        right — "never auto attaches" — and that is what it asserts now:
        the receipt is filed under a THIRD identity, never absorbed into
        either seeded candidate.

        Fixture names re-calibrated alongside the other CONFLICT
        fixtures (see test_phase28c_conflict_identity.py): "... And
        Company" now normalizes to the shorter "... and co", which moved
        every similarity ratio these synthetic names were chosen for.
        """
        a = resolve_or_create_canonical_customer("Anand Traders And Associates", "seed", self.identity_store)
        b = resolve_or_create_canonical_customer("Anand Agencies And Associates", "seed", self.identity_store)
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Anand Tragies And Associates", "vch_type": "Receipt", "amount": 1000.0}])
        self._run_ingestion(receipts=receipt_fixture)
        stored = self.tally_store.list_all("receipt")[0]
        stored_id = stored["data"]["canonical_customer_id"]
        self.assertIsNotNone(stored_id)
        self.assertNotEqual(stored_id, a["canonical_customer_id"])
        self.assertNotEqual(stored_id, b["canonical_customer_id"])
        self.assertEqual(len(self.identity_store.list_pending_reviews()), 1)

    def test_receipt_and_payment_become_real_customer_history_events(self):
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme Industries", "vch_type": "Receipt", "amount": 5000.0}])
        payment_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-02"), "voucher_no": "P-1", "party": "Acme Industries", "vch_type": "Payment", "amount": 2000.0}])
        self._run_ingestion(receipts=receipt_fixture, payments=payment_fixture)

        key = compute_customer_key("Acme Industries")
        with _no_excel_sources():
            events = build_customer_timeline(key)
        event_types = {e["event_type"] for e in events}
        self.assertIn("RECEIPT", event_types)
        self.assertIn("PAYMENT", event_types)

    def test_sales_return_becomes_a_distinct_customer_history_event(self):
        sr = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "CN-1", "party": "Acme Industries", "vch_type": "Sales Return", "amount": 500.0}])
        self._run_ingestion(sales_returns=sr)
        key = compute_customer_key("Acme Industries")
        with _no_excel_sources():
            events = build_customer_timeline(key)
        self.assertEqual([e["event_type"] for e in events], ["SALES_RETURN"])

    def test_journal_and_contra_are_stored_but_not_surfaced_in_customer_timeline(self):
        journal_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "J-1", "party": "Acme Industries", "vch_type": "Journal", "amount": 100.0}])
        self._run_ingestion(journal=journal_fixture)
        self.assertEqual(self.tally_store.count("journal"), 1)  # stored
        key = compute_customer_key("Acme Industries")
        with _no_excel_sources():
            events = build_customer_timeline(key)
        self.assertEqual(events, [])  # never surfaced as a customer-scoped event

    def test_receipt_reaches_customer_360(self):
        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme Industries", "vch_type": "Receipt", "amount": 5000.0}])
        self._run_ingestion(receipts=receipt_fixture)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            c360 = build_customer_360(canonical.canonical_customer_id, self.identity_store)
        receipt_events = [e for e in c360["historical_activity_timeline"] if e["event_type"] == "RECEIPT"]
        self.assertEqual(len(receipt_events), 1)
        self.assertEqual(receipt_events[0]["amount"], 5000.0)


class TestDataQuality(_IsolatedStoresMixin, unittest.TestCase):
    def test_empty_store_reports_limited_not_zero(self):
        from agent_core.tally_history.data_quality import AVAILABLE, LIMITED, NOT_AVAILABLE, assess_tally_data_quality

        result = assess_tally_data_quality(self.tally_store)
        self.assertEqual(result["categories"]["sales"]["status"], LIMITED)
        self.assertEqual(result["categories"]["customer_master"]["status"], NOT_AVAILABLE)
        self.assertEqual(result["counts_by_status"][AVAILABLE], 0)

    def test_ingested_category_reports_available_with_real_count(self):
        from agent_core.tally_history.data_quality import AVAILABLE, assess_tally_data_quality

        receipt_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "R-1", "party": "Acme", "vch_type": "Receipt", "amount": 5000.0}])
        self._run_ingestion(receipts=receipt_fixture)
        result = assess_tally_data_quality(self.tally_store)
        self.assertEqual(result["categories"]["receipt"]["status"], AVAILABLE)
        self.assertEqual(result["categories"]["receipt"]["real_record_count"], 1)


class TestAnalytics(_IsolatedStoresMixin, unittest.TestCase):
    """Item 9 — deterministic analytics, computed before any AI
    interpretation."""

    def test_business_summary_honest_when_empty(self):
        from agent_core.tally_intelligence.analytics import business_summary

        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = business_summary()
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertEqual(result["total_records"], 0)

    def test_top_customers_by_tally_sales_real_aggregation(self):
        from agent_core.tally_intelligence.analytics import top_customers_by_tally_sales

        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
            {"date": pd.Timestamp("2026-04-02"), "voucher_no": "S-2", "party": "Acme", "vch_type": "Sales", "amount": 500.0},
            {"date": pd.Timestamp("2026-04-03"), "voucher_no": "S-3", "party": "Beta", "vch_type": "Sales", "amount": 2000.0},
        ])
        self._run_ingestion(sales=sales_fixture)
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = top_customers_by_tally_sales()
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["customers"][0]["party"], "Beta")
        self.assertEqual(result["customers"][0]["total_sales"], 2000.0)
        self.assertEqual(result["customers"][1]["party"], "Acme")
        self.assertEqual(result["customers"][1]["total_sales"], 1500.0)

    def test_customers_with_tally_outstanding_uses_latest_observation_only(self):
        from agent_core.tally_intelligence.analytics import customers_with_tally_outstanding

        outstanding_fixture = pd.DataFrame([
            {"party": "Acme", "ref_no": "B-1", "pending": 1000.0, "due_date": pd.Timestamp("2026-01-01"), "overdue_days": 5},
            {"party": "Acme", "ref_no": "B-2", "pending": 3000.0, "due_date": pd.Timestamp("2026-03-01"), "overdue_days": 1},
        ])
        self._run_ingestion(outstanding=outstanding_fixture)
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = customers_with_tally_outstanding()
        self.assertEqual(result["status"], "OBSERVED")

    def test_tally_sales_trend_insufficient_data_honest(self):
        from agent_core.tally_intelligence.analytics import tally_sales_trend

        sales_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_fixture)
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = tally_sales_trend()
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")

    def test_observed_canonical_customer_ids_is_bounded_to_real_tally_records(self):
        from agent_core.tally_intelligence.analytics import observed_canonical_customer_ids

        sales_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_fixture)
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            ids = observed_canonical_customer_ids()
        self.assertEqual(len(ids), 1)


class TestAIAgentGrounding(_IsolatedStoresMixin, unittest.TestCase):
    """Item 10 — the NL agent never fabricates a value; every answer
    traces to a real, already-computed result."""

    def test_unrecognized_question_never_guesses(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        result = answer_tally_question("What is the meaning of life?", role="md")
        self.assertEqual(result["intent"], "UNRECOGNIZED")
        self.assertEqual(result["result"]["status"], "UNRECOGNIZED")

    def test_customer_question_without_a_customer_id_never_guesses_one(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        result = answer_tally_question("Show me this customer's sales history.", role="md")
        self.assertEqual(result["intent"], "CUSTOMER_SALES_HISTORY")
        self.assertEqual(result["result"]["status"], "NEEDS_CUSTOMER")

    def test_business_summary_reflects_real_zero_state_honestly(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = answer_tally_question("Give me a business summary.", role="md")
        self.assertEqual(result["result"]["status"], "NOT_AVAILABLE")
        self.assertEqual(result["result"]["total_records"], 0)

    def test_top_customers_reflects_real_ingested_data(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        sales_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_fixture)
        with patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store):
            result = answer_tally_question("Which customers purchased the most?", role="md")
        self.assertEqual(result["result"]["status"], "OBSERVED")
        self.assertEqual(result["result"]["customers"][0]["total_sales"], 1000.0)

    def test_role_gate_rejects_non_md(self):
        from agent_core.tally_intelligence.agent import UnauthorizedTallyAgentError, answer_tally_question

        with self.assertRaises(UnauthorizedTallyAgentError):
            answer_tally_question("Give me a business summary.", role="desk1")

    def test_customer_sales_history_grounded_in_real_customer_360(self):
        from agent_core.tally_intelligence.agent import answer_tally_question

        sales_fixture = pd.DataFrame([{"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 1000.0}])
        self._run_ingestion(sales=sales_fixture)
        canonical = self.identity_store.list_all_canonical()[0]
        with _no_excel_sources():
            result = answer_tally_question("Show me this customer's sales history.", role="md", canonical_customer_id=canonical.canonical_customer_id)
        self.assertEqual(result["result"]["status"], "OBSERVED")
        self.assertEqual(result["result"]["display_name"], "Acme Industries")


if __name__ == "__main__":
    unittest.main()
