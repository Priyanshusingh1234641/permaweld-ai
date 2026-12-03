"""TASK BATCH item 1, 2026-12-04 — "Permaweld Mumbai A/c" (our own
bank ledger) was misclassified as a customer. Covers every layer of the
fix against isolated tmp_path stores — never the real data/ stores:

1. non_customer_ledgers.NON_CUSTOMER_LEDGER_GROUPS now also covers
   "Branch / Divisions" (the real group "Permaweld Mumbai A/c" rolls up
   to, confirmed via a live Tally fetch).
2. CanonicalCustomerRecord.record_type ("customer" | "internal") +
   CustomerIdentityStore.list_customers() — every consumer that should
   never see an internal ledger as a "customer" filters on this.
3. agent_core.customer_identity.population's name-collection pathway now
   also consults non_customer_ledgers (it never did before — a second,
   independent way an internal ledger could become a "customer").
4. TallyHistoricalStore.correct_canonical_customer_id() — the narrow,
   documented exception used to retroactively null out an
   already-ingested voucher record's canonical_customer_id.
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

from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.tally_history.keys import compute_stable_key
from agent_core.tally_history.non_customer_ledgers import NON_CUSTOMER_LEDGER_GROUPS, build_non_customer_ledger_names
from agent_core.tally_history.store import TallyHistoricalStore


class TestNonCustomerLedgerGroupsCoversBranchDivisions(unittest.TestCase):
    def test_branch_divisions_group_is_covered(self):
        self.assertIn("Branch / Divisions", NON_CUSTOMER_LEDGER_GROUPS)

    def test_a_ledger_under_branch_divisions_is_excluded(self):
        rows = [{"name": "Permaweld Mumbai A/c", "parent": "Branch / Divisions"}]
        self.assertEqual(build_non_customer_ledger_names(rows), {"Permaweld Mumbai A/c"})

    def test_a_real_customer_under_an_unrelated_group_is_not_excluded(self):
        rows = [{"name": "Acme Corp", "parent": "Sundry Debtors"}]
        self.assertEqual(build_non_customer_ledger_names(rows), set())


class TestRecordTypeAndListCustomers(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = CustomerIdentityStore(store_dir=self._tmp.name)

    def _make(self, cid, name, record_type="customer"):
        rec = CanonicalCustomerRecord(
            canonical_customer_id=cid,
            display_name=name,
            normalized_customer_name=name.lower(),
            record_type=record_type,
        )
        self.store.save_canonical(rec)
        return rec

    def test_default_record_type_is_customer(self):
        rec = CanonicalCustomerRecord(canonical_customer_id="c1", display_name="Acme", normalized_customer_name="acme")
        self.assertEqual(rec.record_type, "customer")

    def test_a_dict_missing_record_type_reads_as_customer_backward_compatible(self):
        raw = {"canonical_customer_id": "c1", "display_name": "Acme", "normalized_customer_name": "acme"}
        rec = CanonicalCustomerRecord.from_dict(raw)
        self.assertEqual(rec.record_type, "customer")

    def test_list_customers_excludes_internal_but_list_all_canonical_still_sees_it(self):
        self._make("c1", "Acme Corp")
        self._make("c2", "Permaweld Mumbai A/c", record_type="internal")

        all_records = self.store.list_all_canonical()
        customers_only = self.store.list_customers()

        self.assertEqual({r.canonical_customer_id for r in all_records}, {"c1", "c2"})
        self.assertEqual({r.canonical_customer_id for r in customers_only}, {"c1"})

    def test_list_customers_round_trips_through_persistence(self):
        self._make("c1", "Acme Corp")
        self._make("c2", "HDFC BANK", record_type="internal")

        reloaded = CustomerIdentityStore(store_dir=self._tmp.name)
        self.assertEqual({r.canonical_customer_id for r in reloaded.list_customers()}, {"c1"})
        self.assertEqual({r.canonical_customer_id for r in reloaded.list_all_canonical()}, {"c1", "c2"})


class TestCorrectCanonicalCustomerId(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = TallyHistoricalStore(store_dir=self._tmp.name)

    def _append(self, entity_type, rows):
        keys = [compute_stable_key(entity_type, r) for r in rows]
        self.store.append_records(entity_type, rows, keys)
        return keys

    def test_nulls_canonical_customer_id_and_records_reason(self):
        keys = self._append("payment", [
            {"date": "2026-01-01", "voucher_no": "P1", "party": "Permaweld Mumbai A/c", "vch_type": "Payment", "amount": 100, "canonical_customer_id": "cust_internal"},
        ])
        corrected = self.store.correct_canonical_customer_id({keys[0]: "Bank/cash ledger — internal, not a customer."})
        self.assertEqual(corrected, 1)
        record = self.store.get_record(keys[0])
        self.assertIsNone(record["data"]["canonical_customer_id"])
        self.assertEqual(record["data"]["identity_excluded_reason"], "Bank/cash ledger — internal, not a customer.")

    def test_a_key_not_present_is_silently_skipped(self):
        corrected = self.store.correct_canonical_customer_id({"does-not-exist": "reason"})
        self.assertEqual(corrected, 0)

    def test_a_record_already_null_is_skipped_not_double_counted(self):
        keys = self._append("payment", [
            {"date": "2026-01-01", "voucher_no": "P1", "party": "Real Co", "vch_type": "Payment", "amount": 100, "canonical_customer_id": None},
        ])
        corrected = self.store.correct_canonical_customer_id({keys[0]: "reason"})
        self.assertEqual(corrected, 0)

    def test_every_other_field_is_left_untouched(self):
        keys = self._append("payment", [
            {"date": "2026-01-01", "voucher_no": "P1", "party": "Permaweld Mumbai A/c", "vch_type": "Payment", "amount": 999, "canonical_customer_id": "cust_internal"},
        ])
        self.store.correct_canonical_customer_id({keys[0]: "reason"})
        record = self.store.get_record(keys[0])
        self.assertEqual(record["data"]["amount"], 999)
        self.assertEqual(record["data"]["party"], "Permaweld Mumbai A/c")

    def test_correction_persists_to_disk(self):
        keys = self._append("payment", [
            {"date": "2026-01-01", "voucher_no": "P1", "party": "Permaweld Mumbai A/c", "vch_type": "Payment", "amount": 100, "canonical_customer_id": "cust_internal"},
        ])
        self.store.correct_canonical_customer_id({keys[0]: "reason"})
        reloaded = TallyHistoricalStore(store_dir=self._tmp.name)
        self.assertIsNone(reloaded.get_record(keys[0])["data"]["canonical_customer_id"])


class TestPopulationConsultsNonCustomerLedgers(unittest.TestCase):
    """agent_core.customer_identity.population never consulted
    non_customer_ledgers before this fix — a second, independent pathway
    by which "Cash"/"Permaweld Mumbai A/c" etc. could become a
    "customer" if a desk sheet happened to record one by its real ledger
    name. Patches the live-store loader so this test never touches the
    real data/tally_history store."""

    def test_unique_by_normalized_drops_a_name_in_the_exclusion_set(self):
        from agent_core.customer_identity.population import _unique_by_normalized

        result = _unique_by_normalized(["Acme Corp", "Permaweld Mumbai A/c", "Cash"], {"Permaweld Mumbai A/c", "Cash"})
        self.assertEqual(result, {"acme corp": "Acme Corp"})

    def test_unique_by_normalized_loads_the_live_set_when_not_passed(self):
        from agent_core.customer_identity import population

        # population.py imports the loader lazily inside the function, so
        # patch the real source module it imports from.
        with patch("agent_core.tally_history.non_customer_ledgers.load_non_customer_ledger_names_from_store", return_value={"Cash"}):
            result = population._unique_by_normalized(["Acme Corp", "Cash"])
        self.assertEqual(result, {"acme corp": "Acme Corp"})

    def test_run_population_never_resolves_an_excluded_name(self):
        from agent_core.customer_identity import population

        store = CustomerIdentityStore(store_dir=tempfile.mkdtemp())
        with patch.object(population, "collect_source_names", return_value={"sales_data.xlsx": ["Acme Corp", "Permaweld Mumbai A/c"]}), \
             patch("agent_core.tally_history.non_customer_ledgers.load_non_customer_ledger_names_from_store", return_value={"Permaweld Mumbai A/c"}):
            result = population.run_population(store=store, role="md")

        names = {r.display_name for r in store.list_all_canonical()}
        self.assertIn("Acme Corp", names)
        self.assertNotIn("Permaweld Mumbai A/c", names)
        self.assertEqual(result["by_source"]["sales_data.xlsx"]["unique_customer_names"], 1)


if __name__ == "__main__":
    unittest.main()
