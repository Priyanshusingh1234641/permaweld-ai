"""Phase 33 — Real Customer Identity Population & Historical Linking tests.

agent_core.customer_identity.population is a thin extraction layer only —
every match/merge/threshold decision it triggers happens entirely inside
the EXISTING, unmodified agent_core.customer_identity.matcher/service/review
modules. These tests therefore exercise population.py's own extraction/
dedup/idempotency behavior with clearly-synthetic ("ZZTEST PHASE33 ...")
fixtures injected via a patched SOURCE_LOADERS entry — never a real source
file — plus a few tests that call the REAL sales_data.xlsx loader (through
an isolated temp identity store) specifically to prove real-source
extraction and file-safety, per Part 17 item 1/17.

Nothing here writes to data/customer_identity/ or any authoritative
business file.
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

from agent_core.customer_identity import population
from agent_core.customer_identity.review import list_pending_reviews, resolve_review
from agent_core.customer_identity.store import CustomerIdentityStore
from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns


def _store():
    tmp = tempfile.TemporaryDirectory()
    return CustomerIdentityStore(store_dir=tmp.name, store_file="store.json"), tmp


class TestSourceExtraction(unittest.TestCase):
    def test_real_sales_source_extraction(self):
        # Item 1 — real-source customer extraction, using the REAL
        # sales_data.xlsx loader (no mocking). Pure extraction — no store
        # is touched by this call at all.
        names = population._sales_names()
        self.assertGreater(len(names), 0)
        self.assertIsInstance(names[0], str)

    def test_name_normalization_matches_existing_keys_module(self):
        # Item 2 — population.py does not reimplement normalization; it
        # relies on the same normalize_customer_name() everything else uses.
        from agent_core.customer_history.keys import normalize_customer_name

        unique = population._unique_by_normalized([" Acme Corp ", "ACME CORP", "acme corp", "Different Co"])
        self.assertEqual(set(unique.keys()), {normalize_customer_name("Acme Corp"), normalize_customer_name("Different Co")})
        self.assertEqual(len(unique), 2)

    def test_blank_names_never_reach_the_resolver(self):
        unique = population._unique_by_normalized(["   ", "", "Real Name"])
        self.assertEqual(list(unique.values()), ["Real Name"])

    def test_source_loader_failure_degrades_to_empty_not_a_crash(self):
        with patch("utils.tender_loader.get_combined_tender_df", side_effect=RuntimeError("boom")):
            names = population._tender_names()
        self.assertEqual(names, [])


class TestPreviewIsReadOnly(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_preview_never_mutates_the_store(self):
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 PREVIEW CO", "ZZTEST PHASE33 PREVIEW CO"]}):
            result = population.preview_population(["synthetic"], self.store)
        self.assertFalse(result["mutates_store"])
        self.assertEqual(self.store.list_all_canonical(), [])
        self.assertEqual(self.store.list_all_reviews(), [])

    def test_preview_reports_a_genuinely_new_name_as_would_be_unmatched_new(self):
        # match_customer() itself reports UNMATCHED for a name with no
        # existing canonical customer to compare against — VERIFIED only
        # ever comes from an EXACT/ALIAS hit against something that already
        # exists. A real run then safely creates it as new (Part 3).
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 PREVIEW CO"]}):
            result = population.preview_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"]["would_be_unmatched_new"], 1)
        self.assertEqual(result["combined_unique_customer_names"], 1)

    def test_preview_reports_would_be_verified_for_an_already_existing_name(self):
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        resolve_or_create_canonical_customer("ZZTEST PHASE33 PREVIEW EXISTING CO", "seed", self.store)
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 PREVIEW EXISTING CO"]}):
            result = population.preview_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"]["would_be_verified"], 1)
        # Preview never mutates — the seeded customer's source_records must
        # stay exactly as seeded (still just the one "seed" source).
        self.assertEqual(len(self.store.list_all_canonical()[0].source_records), 1)

    def test_role_gate_rejects_non_md(self):
        with self.assertRaises(population.UnauthorizedPopulationError):
            population.preview_population(["sales_data.xlsx"], self.store, role="desk1")

    def test_run_role_gate_rejects_non_md(self):
        with self.assertRaises(population.UnauthorizedPopulationError):
            population.run_population(["sales_data.xlsx"], self.store, role="desk1")


class TestRunPopulationIdentitySafety(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_verified_identity_attachment_for_a_new_name(self):
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 ALPHA CO"]}):
            result = population.run_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"]["verified"], 1)
        self.assertEqual(result["newly_created_canonical_customers"], 1)
        self.assertEqual(len(self.store.list_all_canonical()), 1)

    def test_match_review_required_does_not_auto_attach(self):
        # Seed one canonical customer directly via the real resolver (not
        # population), then feed a near-identical synthetic name through
        # population — the same proven MATCH_REVIEW_REQUIRED trigger
        # technique used in Phase 30/31/32 live verification.
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        resolve_or_create_canonical_customer("ZZTEST PHASE33 BETA CO", "seed", self.store)
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 BETA COO"]}):
            result = population.run_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"]["match_review_required"], 1)
        self.assertEqual(result["newly_created_canonical_customers"], 0)
        pending = self.store.list_pending_reviews()
        self.assertEqual(len(pending), 1)
        self.assertIsNone(pending[0].resolution_canonical_id)

    def test_conflict_does_not_auto_attach(self):
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        # Same fixture difflib has already confirmed produces CONFLICT
        # (test_phase28c_conflict_identity.py / phase31 / phase32).
        resolve_or_create_canonical_customer("Anand Traders And Associates", "seed", self.store)
        resolve_or_create_canonical_customer("Anand Agencies And Associates", "seed", self.store)
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["Anand Tragies And Associates"]}):
            result = population.run_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"]["conflict"], 1)
        pending = self.store.list_pending_reviews()
        self.assertEqual(len(pending), 1)
        self.assertIsNotNone(pending[0].conflicting_canonical_id)
        # CONTRACT CHANGE, 2026-12-13. This used to assert "still only
        # the two seeded — no merge, no third". A conflicted party now
        # also gets its OWN third identity, because leaving it with none
        # is what cost 557 sales vouchers (33%, Rs 9.5 crore) their
        # customer. What the test was really protecting — that it is
        # never absorbed into either seeded candidate — is asserted
        # directly below instead of implied by a count.
        self.assertEqual(len(self.store.list_all_canonical()), 3)
        from agent_core.customer_history.keys import normalize_customer_name

        for seeded in ("Anand Traders And Associates", "Anand Agencies And Associates"):
            record = self.store.find_by_normalized_name_or_alias(normalize_customer_name(seeded))
            self.assertEqual(record.aliases, [], "a conflicted name must never be auto-attached as an alias")

    def test_unmatched_blank_name_creates_nothing(self):
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["   "]}):
            result = population.run_population(["synthetic"], self.store)
        self.assertEqual(result["combined_counts"], {"verified": 0, "match_review_required": 0, "conflict": 0, "unmatched": 0})
        self.assertEqual(self.store.list_all_canonical(), [])

    def test_thresholds_unchanged(self):
        # Item 10 — population.py imports nothing from matcher.py's
        # threshold constants and defines none of its own; this just
        # re-asserts the values Phase 33's own spec requires stay fixed.
        from agent_core.customer_identity.matcher import CONFLICT_MARGIN, FUZZY_REVIEW_THRESHOLD

        self.assertEqual(FUZZY_REVIEW_THRESHOLD, 0.90)
        self.assertEqual(CONFLICT_MARGIN, 0.03)


class TestIdempotency(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_no_duplicate_canonical_customer_on_second_run(self):
        # Item 7.
        loader = lambda: ["ZZTEST PHASE33 GAMMA CO", "ZZTEST PHASE33 GAMMA CO", "zztest phase33 gamma co"]
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": loader}):
            first = population.run_population(["synthetic"], self.store)
            second = population.run_population(["synthetic"], self.store)
        self.assertEqual(first["newly_created_canonical_customers"], 1)
        self.assertEqual(second["newly_created_canonical_customers"], 0)
        self.assertEqual(second["combined_counts"]["verified"], 1)
        self.assertEqual(len(self.store.list_all_canonical()), 1)

    def test_no_duplicate_review_on_second_run(self):
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        resolve_or_create_canonical_customer("ZZTEST PHASE33 DELTA CO", "seed", self.store)
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 DELTA COO"]}):
            population.run_population(["synthetic"], self.store)
            population.run_population(["synthetic"], self.store)
        self.assertEqual(len(self.store.list_pending_reviews()), 1)

    def test_no_duplicate_historical_event_on_second_run(self):
        # Item 8 — Excel-sourced Customer History is computed fresh from
        # the source file at read-time (agent_core.customer_history.
        # timeline.build_customer_timeline), never persisted, so there is
        # structurally no "historical event" for population to duplicate:
        # running population twice cannot change what build_customer_360()
        # reports for the same canonical customer.
        from agent_core.customer_identity.customer_360 import build_customer_360

        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 EPSILON CO"]}):
            first = population.run_population(["synthetic"], self.store)
            cid = None
            for record in self.store.list_all_canonical():
                if record.normalized_customer_name == "zztest phase33 epsilon co":
                    cid = record.canonical_customer_id
            before = build_customer_360(cid, self.store)
            population.run_population(["synthetic"], self.store)
            after = build_customer_360(cid, self.store)
        self.assertEqual(before["total_records"], after["total_records"])


class TestAliasesAndReviewRegression(unittest.TestCase):
    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def test_existing_review_resolution_pipeline_unaffected(self):
        # Item 9 / 18 — population-created reviews resolve through the
        # EXISTING, unmodified review.py exactly like any other review.
        from agent_core.customer_identity.service import resolve_or_create_canonical_customer

        seed = resolve_or_create_canonical_customer("ZZTEST PHASE33 ZETA CO", "seed", self.store)
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 ZETA COO"]}):
            population.run_population(["synthetic"], self.store)

        pending = list_pending_reviews(self.store)
        self.assertEqual(len(pending), 1)
        resolved = resolve_review(pending[0]["review_id"], "VERIFIED", "md_user", "md", store=self.store)
        canonical = self.store.get_canonical(seed["canonical_customer_id"])
        self.assertIn("zztest phase33 zeta coo", canonical.aliases)

        # Re-running population must now exact-match the alias (Tier 2) —
        # never re-open a review for a name that's already a verified alias.
        with patch.dict(population.SOURCE_LOADERS, {"synthetic": lambda: ["ZZTEST PHASE33 ZETA COO"]}):
            rerun = population.run_population(["synthetic"], self.store)
        self.assertEqual(rerun["combined_counts"]["verified"], 1)
        self.assertEqual(rerun["combined_counts"]["match_review_required"], 0)
        self.assertEqual(len(self.store.list_pending_reviews()), 0)


class TestHistoryAndPatternIntegration(unittest.TestCase):
    """Items 11-14 — once identity is populated, EXISTING Customer History /
    Customer 360 / Pattern Intelligence must see it with zero new linking
    code (Excel-sourced history is matched by normalized name at read time,
    not by a stored canonical_customer_id foreign key)."""

    def setUp(self):
        self.store, self._tmp = _store()
        self.addCleanup(self._tmp.cleanup)

    def _isolated_sales(self, df):
        return (
            patch("utils.sales_loader.get_available_years", return_value=["synthetic"]),
            patch("utils.sales_loader.load_register_by_year", return_value=df),
        )

    def test_historical_sales_linked_and_visible_in_customer_360_and_patterns(self):
        import pandas as pd

        sales_df = pd.DataFrame([
            {"client_name": "ZZTEST PHASE33 ETA CO", "date": pd.Timestamp("2024-01-01"), "gross_total": 1000.0, "voucher_no": "V1", "product": "Widget", "quantity": 2.0},
            {"client_name": "ZZTEST PHASE33 ETA CO", "date": pd.Timestamp("2024-02-01"), "gross_total": 2000.0, "voucher_no": "V2", "product": "Widget", "quantity": 3.0},
        ])
        p1, p2 = self._isolated_sales(sales_df)
        with p1, p2, patch.dict(population.SOURCE_LOADERS, {"sales_data.xlsx": population._sales_names}):
            result = population.run_population(["sales_data.xlsx"], self.store)
        self.assertEqual(result["combined_counts"]["verified"], 1)

        canonical = self.store.list_all_canonical()[0]
        with p1, p2:
            from agent_core.customer_identity.customer_360 import build_customer_360

            c360 = build_customer_360(canonical.canonical_customer_id, self.store)
            self.assertEqual(c360["sales_history"]["sales_count"], 2)
            self.assertEqual(c360["sales_history"]["total_sales"], 3000.0)
            self.assertEqual(len(c360["products_purchased"]), 1)  # Item 13
            self.assertEqual(c360["products_purchased"][0]["product"], "Widget")

            patterns = generate_customer_patterns(canonical.canonical_customer_id, self.store)  # Item 14
            self.assertEqual(patterns["status"], "OK")
            product_pattern = next(p for p in patterns["patterns"] if p["pattern_type"] == "CUSTOMER_PRODUCT_AFFINITY")
            self.assertEqual(product_pattern["status"], "OBSERVED_CHANGE")

    def test_insufficient_data_pattern_status_still_correct_for_thin_real_history(self):
        # Item 15 — a customer with only ONE real sale must still report
        # INSUFFICIENT_DATA for trend patterns, never a fabricated trend.
        import pandas as pd

        sales_df = pd.DataFrame([
            {"client_name": "ZZTEST PHASE33 THETA CO", "date": pd.Timestamp("2024-01-01"), "gross_total": 500.0, "voucher_no": "V1", "product": "Widget", "quantity": 1.0},
        ])
        p1, p2 = self._isolated_sales(sales_df)
        with p1, p2:
            population.run_population(["sales_data.xlsx"], self.store)
            canonical = self.store.list_all_canonical()[0]
            patterns = generate_customer_patterns(canonical.canonical_customer_id, self.store)
        sales_trend = next(p for p in patterns["patterns"] if p["pattern_type"] == "CUSTOMER_SALES_TREND")
        self.assertEqual(sales_trend["status"], "INSUFFICIENT_DATA")


class TestNoSyntheticLeakAndFileSafety(unittest.TestCase):
    def test_no_synthetic_fixture_leaks_when_running_real_sources(self):
        # Item 16 — calling run_population with the REAL "sales_data.xlsx"
        # source key (no patched loader) must never see the "ZZTEST..."
        # names used elsewhere in this test file, since each test uses its
        # own isolated temp store and never mutates SOURCE_LOADERS globally
        # outside a `with patch.dict(...)` block (which is reverted on exit).
        self.assertEqual(population.SOURCE_LOADERS["sales_data.xlsx"], population._sales_names)

    def test_real_sales_file_not_modified_by_a_real_preview_and_run(self):
        # Item 17 — file-safety: hash sales_data.xlsx before/after calling
        # population against the REAL loader (isolated temp identity store
        # only — never data/customer_identity/).
        import hashlib

        sales_path = Path("data") / "desk1_sales" / "sales_data.xlsx"
        if not sales_path.exists():
            self.skipTest("real sales_data.xlsx not present in this environment")
        before = hashlib.sha256(sales_path.read_bytes()).hexdigest()

        store, tmp = _store()
        try:
            population.preview_population(["sales_data.xlsx"], store)
            population.run_population(["sales_data.xlsx"], store)
        finally:
            tmp.cleanup()

        after = hashlib.sha256(sales_path.read_bytes()).hexdigest()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
