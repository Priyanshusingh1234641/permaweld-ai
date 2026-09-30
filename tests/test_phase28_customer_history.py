"""Phase 28 — Canonical Customer History & Tally Learning Foundation tests.

Every loader is mocked with synthetic, clearly-labeled fixture data (never
real business data) via unittest.mock.patch, matching Phase 27's own test
convention. Uses temporary store directories for every persisted-store
test — never the real data/agent_reports/ or data/tally_history/.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from agent_core.customer_history.keys import compute_customer_key, same_customer
from agent_core.customer_history.profile import build_customer_profile
from agent_core.customer_history.timeline import build_customer_timeline
from agent_core.customer_history.context import build_customer_context
from agent_core.learning.evidence_store import LearningEvidenceRecord, LearningEvidenceStore
from agent_core.learning.validator import _validate_one
from agent_core.tally_history.store import TallyHistoricalStore


class TestCustomerKey(unittest.TestCase):
    def test_same_customer_same_key(self):
        self.assertEqual(compute_customer_key("Acme Industries"), compute_customer_key("  ACME industries  "))

    def test_different_customers_different_key(self):
        self.assertNotEqual(compute_customer_key("Acme Industries"), compute_customer_key("Acme Traders"))

    def test_parent_vs_branch_not_automatically_merged(self):
        # Phase 13's own confirmed real case, shape-preserved here.
        parent = compute_customer_key("Demo Customer 51 Technopack Limited")
        branch = compute_customer_key("Demo Customer 04")
        self.assertNotEqual(parent, branch)
        self.assertFalse(same_customer("Demo Customer 51 Technopack Limited", "Demo Customer 04"))

    def test_missing_identifier_handled_safely(self):
        self.assertIsNone(compute_customer_key(None))
        self.assertIsNone(compute_customer_key(""))
        self.assertIsNone(compute_customer_key("   "))


class TestTimelineDeterminism(unittest.TestCase):
    def _mock_sales(self, key: str):
        return pd.DataFrame([
            {"date": pd.Timestamp("2026-05-01"), "client_name": "Acme Industries", "gross_total": 2000.0, "voucher_no": "S-2"},
            {"date": pd.Timestamp("2026-04-01"), "client_name": "Acme Industries", "gross_total": 1000.0, "voucher_no": "S-1"},
        ])

    def test_events_ordered_oldest_first_deterministically(self):
        key = compute_customer_key("Acme Industries")
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=self._mock_sales(key)),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            events = build_customer_timeline(key)

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_date"], "2026-04-01")
        self.assertEqual(events[1]["event_date"], "2026-05-01")

    def test_running_twice_produces_identical_ordering(self):
        key = compute_customer_key("Acme Industries")
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=self._mock_sales(key)),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            first = build_customer_timeline(key)
            second = build_customer_timeline(key)
        self.assertEqual(first, second)

    def test_unmatched_customer_gets_no_events(self):
        key = compute_customer_key("Acme Industries")
        other_key = compute_customer_key("A Totally Different Company")
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=self._mock_sales(key)),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            events = build_customer_timeline(other_key)
        self.assertEqual(events, [])

    def test_every_event_carries_source_traceability(self):
        key = compute_customer_key("Acme Industries")
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=self._mock_sales(key)),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            events = build_customer_timeline(key)
        for e in events:
            self.assertIn("source", e)
            self.assertTrue(e["source"])


class TestProfileAndContextOnlyRealData(unittest.TestCase):
    def test_profile_for_unknown_customer_has_no_fabricated_metrics(self):
        key = compute_customer_key("Nobody Ever Heard Of This Company")
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            profile = build_customer_profile(key)

        self.assertEqual(profile["metrics"], {})
        self.assertIsNone(profile["first_seen"])
        self.assertIsNone(profile["display_name"])

    def test_blank_name_returns_no_customer_key(self):
        profile = build_customer_profile(None)
        self.assertIsNone(profile["customer_key"])
        self.assertEqual(profile["metrics"], {})

    def test_profile_metrics_only_present_when_source_has_data(self):
        key = compute_customer_key("Acme Industries")
        sales_df = pd.DataFrame([
            {"date": pd.Timestamp("2026-04-01"), "client_name": "Acme Industries", "gross_total": 1000.0, "voucher_no": "S-1"},
        ])
        with (
            patch("utils.sales_loader.get_available_years", return_value=["2026-27"]),
            patch("utils.sales_loader.load_register_by_year", return_value=sales_df),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            profile = build_customer_profile(key)

        self.assertIn("total_sales", profile["metrics"])
        self.assertEqual(profile["metrics"]["total_sales"], 1000.0)
        # No outstanding/quotation/visit source data was ever fed in, so
        # those metrics must NOT appear (never fabricated as 0).
        self.assertNotIn("outstanding_amount", profile["metrics"])
        self.assertNotIn("quotation_count", profile["metrics"])
        self.assertNotIn("visit_count", profile["metrics"])
        self.assertEqual(profile["display_name"], "Acme Industries")

    def test_context_is_bounded_and_traceable(self):
        key = compute_customer_key("Acme Industries")
        with (
            patch("utils.sales_loader.get_available_years", return_value=[]),
            patch("agents.accounts_agent._load_billing", return_value=pd.DataFrame()),
            patch("utils.outstanding_loader.load_outstanding", return_value={"sheet1": pd.DataFrame()}),
            patch("utils.tender_loader.get_combined_tender_df", return_value=pd.DataFrame()),
            patch("visit_tracker.load_visits", return_value=pd.DataFrame()),
        ):
            context = build_customer_context(key)

        self.assertEqual(context["customer_key"], key)
        self.assertLessEqual(len(context["recent_events"]), 10)
        self.assertIn("data_completeness_note", context)


class TestEvidenceStoreCustomerKeyBackwardCompat(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _store(self) -> LearningEvidenceStore:
        return LearningEvidenceStore(store_dir=self._tmp.name)

    def test_pre_phase28_record_without_customer_key_field_loads_fine(self):
        # Simulates one of the real 11 existing records: no "customer_key"
        # key at all in the stored JSON.
        raw = {
            "evidence_id": "abc123",
            "evidence_type": "recommendation",
            "source": "OutstandingAgent",
            "summary": "Review these accounts: A, B, C",
            "data_quality": "REAL",
        }
        record = LearningEvidenceRecord.from_dict(raw)
        self.assertIsNone(record.customer_key)
        # Round-trips cleanly with the new field present-but-null.
        self.assertIn("customer_key", record.to_dict())
        self.assertIsNone(record.to_dict()["customer_key"])

    def test_set_customer_key_only_accepts_an_already_normalized_key(self):
        store = self._store()
        record = store.record_observation("recommendation", "OutstandingAgent", "Follow up with Acme Industries", "REAL")
        key = compute_customer_key("Acme Industries")

        updated = store.set_customer_key(record.evidence_id, key)
        self.assertEqual(updated.customer_key, key)

        with self.assertRaises(ValueError):
            store.set_customer_key(record.evidence_id, "")

    def test_setting_customer_key_never_touches_feedback_or_outcome(self):
        store = self._store()
        record = store.record_observation("recommendation", "OutstandingAgent", "Follow up with Acme Industries", "REAL")
        store.apply_feedback(record.evidence_id, "md_user", "md", "ACCEPTED")
        before_feedback = store.get(record.evidence_id).feedback_status
        before_outcome = store.get(record.evidence_id).outcome_status

        store.set_customer_key(record.evidence_id, compute_customer_key("Acme Industries"))

        after = store.get(record.evidence_id)
        self.assertEqual(after.feedback_status, before_feedback)
        self.assertEqual(after.outcome_status, before_outcome)

    def test_existing_records_survive_a_reload_after_customer_key_field_added(self):
        store1 = self._store()
        record = store1.record_observation("recommendation", "SalesAgent", "Revenue dropped", "REAL")
        store2 = self._store()
        reloaded = store2.get(record.evidence_id)
        self.assertIsNotNone(reloaded)
        self.assertIsNone(reloaded.customer_key)


class TestValidatorCatchesUnnormalizedCustomerKey(unittest.TestCase):
    def test_normalized_key_passes(self):
        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="s", summary="sum", data_quality="REAL",
            customer_key=compute_customer_key("Acme Industries"),
        )
        errors, _ = _validate_one("x", record)
        self.assertEqual([e for e in errors if "customer_key" in e], [])

    def test_unnormalized_key_flagged_as_invalid(self):
        record = LearningEvidenceRecord(
            evidence_id="x", evidence_type="recommendation", source="s", summary="sum", data_quality="REAL",
            customer_key="  Acme Industries  ",  # raw, not normalized
        )
        errors, _ = _validate_one("x", record)
        self.assertTrue(any("customer_key" in e for e in errors))


class TestTallyHistoryStoreListAll(unittest.TestCase):
    def test_list_all_filters_by_entity_type_without_mutating(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TallyHistoricalStore(store_dir=tmp)
            sales = [{"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 100.0}]
            from agent_core.tally_history.keys import compute_stable_key

            store.append_records("sales", sales, [compute_stable_key("sales", sales[0])])
            result = store.list_all("sales")
            self.assertEqual(len(result), 1)
            self.assertEqual(store.list_all("purchase"), [])
            # Read-only: count is unaffected by list_all() calls.
            self.assertEqual(store.count(), 1)


if __name__ == "__main__":
    unittest.main()
