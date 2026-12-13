"""Phase 31 — Tally -> Historical Store -> Customer Identity -> Customer
History -> Customer 360 pipeline integration.

Focused on two things:
1. A real broken handoff this phase found and fixed: Tally-sourced
   `outstanding` records were stored (agent_core/tally_history/normalize.py
   already normalizes them, ingestion.py already tags them with a
   canonical_customer_id) but agent_core/customer_history/timeline.py never
   read them back, so they could never become an OUTSTANDING_OBSERVATION
   event or reach Customer 360.
2. Integration coverage `test_phase27_tally_ingestion.py` didn't have yet:
   how `_attach_canonical_identity` (ingestion.py) actually behaves across
   exact match / new customer / MATCH_REVIEW_REQUIRED / CONFLICT, using the
   real resolve_or_create_canonical_customer() — never a second identity
   engine.

All fixtures are synthetic TEST DATA in isolated temp stores — never
presented as real Tally or business data, never written to the real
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
    whatever real data happens to exist in sales_data.xlsx/billing_data.xlsx/
    outstanding_data.xlsx/tenders/visits — the same isolation
    test_phase28_customer_history.py's TestTimelineDeterminism already uses
    — so this test's synthetic party names can never coincidentally collide
    with, or be masked by, real production rows."""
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
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        tally_patcher = patch("agent_core.tally_history.ingestion.get_tally_historical_store")
        mock_get_tally_store = tally_patcher.start()
        self.addCleanup(tally_patcher.stop)
        self.tally_store = TallyHistoricalStore(store_dir=self._tmp.name, store_file="tally.json")
        mock_get_tally_store.return_value = self.tally_store

        identity_patcher = patch("agent_core.customer_identity.service.get_customer_identity_store")
        mock_get_identity_store = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)
        self.identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")
        mock_get_identity_store.return_value = self.identity_store

        # timeline.py's _tally_history_events() calls
        # agent_core.tally_history.store.get_tally_historical_store()
        # directly (not through ingestion.py) — patch it too so a read
        # after ingestion sees the same isolated store this test wrote to.
        timeline_patcher = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self.tally_store)
        timeline_patcher.start()
        self.addCleanup(timeline_patcher.stop)

        # MASTER TASK v3 — found the hard way while fixing the company-
        # targeting guard below: this file's own docstring claims nothing
        # here ever touches the real data/tally_history store, but
        # run_ingestion() ALSO writes a per-entity sync cursor (added
        # later, Part 2) and one activity-log entry per run (also added
        # later) — NEITHER was ever isolated here, so every test in this
        # file has actually been writing real entries into
        # data/tally_history/sync_cursors.json and data/agent_reports/
        # agent_activity_log.json this whole time. Confirmed and cleaned
        # up the real contamination this caused before adding these two
        # patches (same convention as test_phase27_tally_ingestion.py's
        # own setUp).
        from agent_core.tally_history.sync_cursor import SyncCursorStore

        cursor_patcher = patch("agent_core.tally_history.ingestion.get_sync_cursor_store")
        mock_get_cursor_store = cursor_patcher.start()
        self.addCleanup(cursor_patcher.stop)
        self.cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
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

    def _run_ingestion(self, sales=None, purchases=None, stock=None, outstanding=None, to_date="20260401"):
        empty = pd.DataFrame()
        with (
            patch("utils.tally_connector.is_tally_running", return_value=True),
            patch("utils.tally_connector.fetch_sales_live", return_value=sales if sales is not None else empty),
            patch("utils.tally_connector.fetch_purchases_live", return_value=purchases if purchases is not None else empty),
            patch("utils.tally_connector.fetch_stock_live", return_value=stock if stock is not None else empty),
            patch("utils.tally_connector.fetch_outstanding_live", return_value=outstanding if outstanding is not None else empty),
            patch("utils.tally_connector.fetch_payables_live", return_value=empty),
            patch("utils.tally_connector.fetch_receipts_live", return_value=empty),
            patch("utils.tally_connector.fetch_payments_live", return_value=empty),
            patch("utils.tally_connector.fetch_journal_live", return_value=empty),
            patch("utils.tally_connector.fetch_contra_live", return_value=empty),
            patch("utils.tally_connector.fetch_sales_returns_live", return_value=empty),
            patch("utils.tally_connector.fetch_purchase_returns_live", return_value=empty),
        ):
            from agent_core.tally_history.ingestion import run_ingestion

            return run_ingestion(to_date=to_date)


class TestTallyOutstandingLinkageToCustomerHistory(_IsolatedStoresMixin, unittest.TestCase):
    def test_outstanding_record_becomes_an_outstanding_observation_event(self):
        outstanding_fixture = pd.DataFrame([
            {"party": "Acme Industries", "ref_no": "B-1", "pending": 5000.0, "due_date": pd.Timestamp("2026-03-01"), "overdue_days": 10},
        ])
        result = self._run_ingestion(outstanding=outstanding_fixture)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(self.tally_store.count("outstanding"), 1)

        key = compute_customer_key("Acme Industries")
        with _no_excel_sources():
            events = build_customer_timeline(key)
        outstanding_events = [e for e in events if e["event_type"] == "OUTSTANDING_OBSERVATION"]
        self.assertEqual(len(outstanding_events), 1)
        self.assertEqual(outstanding_events[0]["amount"], 5000.0)
        self.assertEqual(outstanding_events[0]["source"], "tally_history")
        self.assertEqual(outstanding_events[0]["source_reference"], "B-1")

    def test_sales_and_outstanding_from_tally_both_reach_customer_360(self):
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 20000.0},
        ])
        outstanding_fixture = pd.DataFrame([
            {"party": "Acme Industries", "ref_no": "B-1", "pending": 5000.0, "due_date": pd.Timestamp("2026-03-01"), "overdue_days": 10},
        ])
        self._run_ingestion(sales=sales_fixture, outstanding=outstanding_fixture)

        resolved = resolve_or_create_canonical_customer("Acme Industries", "manual_check", self.identity_store)
        with _no_excel_sources():
            c360 = build_customer_360(resolved["canonical_customer_id"], self.identity_store)

        self.assertIn("SALE", c360["available_categories"])
        self.assertIn("OUTSTANDING_OBSERVATION", c360["available_categories"])
        self.assertEqual(c360["outstanding_history"]["outstanding_amount"], 5000.0)
        self.assertEqual(c360["sales_history"]["total_sales"], 20000.0)


class TestTallyIngestionCustomerIdentityLinkage(_IsolatedStoresMixin, unittest.TestCase):
    def test_exact_match_reuses_the_existing_canonical_customer_never_a_duplicate(self):
        existing = resolve_or_create_canonical_customer("Acme Industries", "sales", self.identity_store)
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-1", "party": "Acme Industries", "vch_type": "Sales", "amount": 1000.0},
        ])
        self._run_ingestion(sales=sales_fixture)

        stored = self.tally_store.list_all("sales")[0]
        self.assertEqual(stored["data"]["canonical_customer_id"], existing["canonical_customer_id"])
        # Still exactly one canonical customer — ingestion never created a duplicate.
        self.assertEqual(len(self.identity_store.list_all_canonical()), 1)

    def test_genuinely_new_party_gets_a_new_canonical_customer_not_left_blank(self):
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-2", "party": "Brand New Customer Ltd", "vch_type": "Sales", "amount": 2000.0},
        ])
        self._run_ingestion(sales=sales_fixture)

        stored = self.tally_store.list_all("sales")[0]
        self.assertIsNotNone(stored["data"]["canonical_customer_id"])
        canonical = self.identity_store.get_canonical(stored["data"]["canonical_customer_id"])
        self.assertEqual(canonical.normalized_customer_name, compute_customer_key("Brand New Customer Ltd"))

    def test_ambiguous_party_gets_its_own_canonical_id_and_creates_a_pending_review(self):
        """CONTRACT CHANGE, 2026-12-13 — renamed from
        test_ambiguous_party_gets_no_canonical_id_and_creates_a_pending_review.

        An ambiguous party used to have canonical_customer_id=None
        written onto its voucher. That is precisely what cost 557 of
        1,678 sales vouchers (33.2%, Rs 9.5 crore) their customer: a
        voucher with no identity does not merely fail to merge, it drops
        out of every customer-level answer.

        It now gets its OWN identity — never the candidate's — and the
        review is still raised for a human. Both halves are asserted.

        Fixture also re-calibrated: the old near-miss doubled the final
        letter of the legal form ("Limitedd"), which stopped scoring
        above the review threshold once "Private Limited" canonicalises
        to "pvt ltd" while "Limitedd" does not. The typo now sits in the
        name instead.
        """
        existing = resolve_or_create_canonical_customer("Zeta Traders Private Limited", "sales", self.identity_store)
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-3", "party": "Zeta Tradars Private Limited", "vch_type": "Sales", "amount": 3000.0},
        ])
        self._run_ingestion(sales=sales_fixture)

        stored = self.tally_store.list_all("sales")[0]
        stored_id = stored["data"]["canonical_customer_id"]
        self.assertIsNotNone(stored_id, "a real party on a real invoice must never be left without a customer")
        self.assertNotEqual(stored_id, existing["canonical_customer_id"], "and it must never be merged into the candidate")

        pending = self.identity_store.list_pending_reviews()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].conflicting_canonical_id, None)  # single-candidate MATCH_REVIEW_REQUIRED, not a CONFLICT

    def test_conflict_between_two_close_canonical_customers_gets_a_third_identity(self):
        """CONTRACT CHANGE, 2026-12-13 — renamed from
        test_conflict_between_two_close_canonical_customers_leaves_canonical_id_unset.
        Same reasoning as the ambiguous-party test above: a CONFLICT means
        "we cannot tell WHICH of these two it is", not "this is nobody".

        The safety property this was really protecting is unchanged and
        is asserted below: the party is never absorbed into EITHER
        candidate, and a human still has to choose.
        """
        # Same fixture difflib has already confirmed produces CONFLICT
        # (see test_phase28c_conflict_identity.py), re-calibrated there
        # for the 2026-12-13 normalizer and mirrored here.
        a = resolve_or_create_canonical_customer("Anand Traders And Associates", "sales", self.identity_store)
        b = resolve_or_create_canonical_customer("Anand Agencies And Associates", "sales", self.identity_store)
        sales_fixture = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "voucher_no": "S-4", "party": "Anand Tragies And Associates", "vch_type": "Sales", "amount": 4000.0},
        ])
        self._run_ingestion(sales=sales_fixture)

        stored = self.tally_store.list_all("sales")[0]
        stored_id = stored["data"]["canonical_customer_id"]
        self.assertIsNotNone(stored_id)
        self.assertNotEqual(stored_id, a["canonical_customer_id"])
        self.assertNotEqual(stored_id, b["canonical_customer_id"])

        pending = self.identity_store.list_pending_reviews()
        self.assertEqual(len(pending), 1)
        self.assertIsNotNone(pending[0].conflicting_canonical_id)
        self.assertNotEqual(pending[0].matched_canonical_id, pending[0].conflicting_canonical_id)

    def test_stock_records_are_never_tagged_with_a_customer_identity(self):
        stock_fixture = pd.DataFrame([{"product": "Widget", "quantity": 10.0, "rate": 5.0, "value": 50.0}])
        self._run_ingestion(stock=stock_fixture)
        stored = self.tally_store.list_all("stock")[0]
        self.assertNotIn("canonical_customer_id", stored["data"])


if __name__ == "__main__":
    unittest.main()
