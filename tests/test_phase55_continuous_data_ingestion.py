"""Phase 55 — Continuous Business Data Ingestion & Freshness Management.

All tests use isolated tmp directories/fixtures — never the real
production data files, never the real data/data_ingestion/ or
data/customer_identity/ stores. Two layers are tested separately:

1. agent_core.data_ingestion.freshness (the status store) and
   fastapi_service.services.data_ingestion's refresh MECHANICS (change
   detection, idempotency, malformed/missing/failed/recovery, cache
   invalidation, concurrency) — exercised via hand-built SourceDefinition
   fixtures pointing at real tmp files, so the actual hashing/comparison/
   validation code runs for real, just never against production data.

2. Customer identity linkage (new customer handling, ambiguous identity)
   — exercised directly against agent_core.customer_identity.population's
   real, unmodified functions with an isolated CustomerIdentityStore and a
   monkeypatched SOURCE_LOADERS entry, proving Section 4's "use existing
   identity-resolution rules" without touching real customer data.
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.data_ingestion.freshness import (  # noqa: E402
    FAILED,
    FRESH,
    NEVER_SYNCED,
    NOT_AVAILABLE,
    STALE,
    SourceStatusStore,
    compute_file_hash,
)
from services.data_ingestion import (  # noqa: E402
    SourceDefinition,
    _combined_hash,
    check_status,
    refresh_source,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def status_store(tmp_path):
    return SourceStatusStore(store_dir=tmp_path / "status")


@pytest.fixture()
def excel_source(tmp_path):
    """A minimal, isolated Excel source with a fake reload_fn — the same
    injection point real SourceDefinitions use, just backed by a tmp file
    instead of a real one."""
    path = tmp_path / "fixture_source.xlsx"
    pd.DataFrame({"client_name": ["Acme Ltd", "Beta Traders"], "amount": [100, 200]}).to_excel(path, index=False)

    state = {"count": 2}

    def reload_fn() -> int:
        # Re-reads the real file for real (proves this isn't a stub that
        # always reports success) and returns the real row count.
        df = pd.read_excel(path)
        state["count"] = len(df)
        return len(df)

    definition = SourceDefinition(
        source_id="fixture_source",
        display_name="Fixture Source",
        paths=(path,),
        kind="excel",
        cache_prefixes=("fixture-test:",),
        population_source_key=None,
        snapshot_fn=None,
        restore_fn=None,
        reload_fn=reload_fn,
    )
    return path, definition


def _write_rows(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_excel(path, index=False)


# ---------------------------------------------------------------------------
# A. New source records
# ---------------------------------------------------------------------------


class TestNewSource:
    def test_never_synced_before_first_check(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        result = check_status(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == NEVER_SYNCED
        assert result["last_successful_hash"] is None

    def test_first_refresh_of_a_brand_new_source_succeeds_and_records_count(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        result = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == FRESH
        assert result["last_record_count"] == 2
        assert result["last_successful_hash"] is not None
        assert result["newly_changed"] is True


# ---------------------------------------------------------------------------
# B. Modified source records
# ---------------------------------------------------------------------------


class TestModifiedSource:
    def test_a_real_content_change_is_detected_and_refreshed(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        first = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert first["last_record_count"] == 2

        _write_rows(path, [{"client_name": "Acme Ltd", "amount": 100}, {"client_name": "Beta Traders", "amount": 200}, {"client_name": "Gamma Co", "amount": 300}])
        status_after_edit = check_status(definition.source_id, registry=registry, store=status_store)
        assert status_after_edit["status"] == STALE  # detected, not yet refreshed

        second = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert second["status"] == FRESH
        assert second["last_record_count"] == 3
        assert second["last_successful_hash"] != first["last_successful_hash"]
        assert second["newly_changed"] is True


# ---------------------------------------------------------------------------
# C. Unchanged sources
# ---------------------------------------------------------------------------


class TestUnchangedSource:
    def test_repeated_status_check_of_an_unchanged_file_stays_fresh(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)

        for _ in range(3):
            result = check_status(definition.source_id, registry=registry, store=status_store)
            assert result["status"] == FRESH


# ---------------------------------------------------------------------------
# D. Duplicate / repeated refresh (idempotency)
# ---------------------------------------------------------------------------


class TestDuplicateRefresh:
    def test_a_second_refresh_of_an_unchanged_source_is_a_no_op(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        calls = {"n": 0}
        real_reload = definition.reload_fn

        def counting_reload():
            calls["n"] += 1
            return real_reload()

        definition.reload_fn = counting_reload

        first = refresh_source(definition.source_id, registry=registry, store=status_store)
        second = refresh_source(definition.source_id, registry=registry, store=status_store)
        third = refresh_source(definition.source_id, registry=registry, store=status_store)

        assert calls["n"] == 1  # the loader was only ever really invoked once
        assert first["last_successful_refresh_at"] == second["last_successful_refresh_at"] == third["last_successful_refresh_at"]
        assert "newly_changed" not in second
        assert "newly_changed" not in third

    def test_repeated_refresh_never_duplicates_a_cache_invalidation_call(self, excel_source, status_store, monkeypatch):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        invalidate_calls = []
        monkeypatch.setattr("services.cache.invalidate", lambda prefix: invalidate_calls.append(prefix))

        refresh_source(definition.source_id, registry=registry, store=status_store)
        refresh_source(definition.source_id, registry=registry, store=status_store)

        assert invalidate_calls == ["fixture-test:"]  # only the first, real change triggered it


# ---------------------------------------------------------------------------
# E. Malformed files (Section 9 validation)
# ---------------------------------------------------------------------------


class TestMalformedFiles:
    def test_a_reload_that_produces_zero_records_after_real_data_existed_is_rejected(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        good = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert good["last_record_count"] == 2

        # Simulate a malformed replacement: file exists, but the trusted
        # loader now parses zero rows from it (e.g. wrong sheet/shape).
        empty_reload_calls = {"n": 0}

        def empty_reload():
            empty_reload_calls["n"] += 1
            return 0

        definition.reload_fn = empty_reload
        # A real byte change must exist for this to even reach the reload
        # step (otherwise it would just be treated as unchanged/idempotent).
        path.write_bytes(path.read_bytes() + b"\x00")

        result = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == FAILED
        assert "0 records" in result["last_error"]
        assert empty_reload_calls["n"] == 1
        # The last GOOD hash/count must be preserved, never overwritten by the bad reload.
        assert result["last_successful_hash"] == good["last_successful_hash"]
        assert result["last_record_count"] == 2

    def test_a_brand_new_source_that_starts_empty_is_not_treated_as_malformed(self, tmp_path, status_store):
        # No prior successful count exists — an empty result here is a
        # real, honest fact, not evidence of corruption.
        path = tmp_path / "new_but_empty.xlsx"
        pd.DataFrame({"client_name": []}).to_excel(path, index=False)
        definition = SourceDefinition(
            source_id="empty_new_source", display_name="Empty New Source", paths=(path,), kind="excel",
            cache_prefixes=(), population_source_key=None, snapshot_fn=None, restore_fn=None,
            reload_fn=lambda: 0,
        )
        registry = {definition.source_id: definition}
        result = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == FRESH
        assert result["last_record_count"] == 0

    def test_malformed_reload_restores_a_snapshotted_in_memory_cache(self, tmp_path, status_store):
        """Mirrors how outstanding_loader/stock_loader/tender_loader's real
        module-level caches are protected — snapshot before reload,
        restore on failure, so a live concurrent reader is never served
        the malformed result."""
        path = tmp_path / "cached_source.xlsx"
        _write_rows(path, [{"client_name": "Real Customer"}])
        live_cache = {"value": "GOOD_DATA_5_ROWS"}

        def reload_fn():
            live_cache["value"] = "BAD_DATA_0_ROWS"  # simulates the loader clobbering its own cache
            return 0

        definition = SourceDefinition(
            source_id="cached_source", display_name="Cached Source", paths=(path,), kind="excel",
            cache_prefixes=(), population_source_key=None,
            snapshot_fn=lambda: live_cache["value"],
            restore_fn=lambda snap: live_cache.__setitem__("value", snap),
            reload_fn=reload_fn,
        )
        registry = {definition.source_id: definition}
        # Prime a "previous good" record count of 5 without touching the live cache path.
        store_record = status_store.record_refresh_result(definition.source_id, "cached_source.xlsx", "seed-hash", success=True, record_count=5)
        assert store_record.last_record_count == 5

        result = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == FAILED
        assert live_cache["value"] == "GOOD_DATA_5_ROWS"  # restored, never left as BAD_DATA


# ---------------------------------------------------------------------------
# F. Missing files
# ---------------------------------------------------------------------------


class TestMissingFiles:
    def test_a_source_whose_file_does_not_exist_is_not_available(self, tmp_path, status_store):
        path = tmp_path / "does_not_exist.xlsx"
        definition = SourceDefinition(
            source_id="missing_source", display_name="Missing Source", paths=(path,), kind="excel",
            cache_prefixes=(), population_source_key=None, snapshot_fn=None, restore_fn=None,
            reload_fn=lambda: (_ for _ in ()).throw(AssertionError("reload_fn must never be called for a missing file")),
        )
        registry = {definition.source_id: definition}
        status = check_status(definition.source_id, registry=registry, store=status_store)
        assert status["status"] == NOT_AVAILABLE

        refreshed = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert refreshed["status"] == NOT_AVAILABLE
        assert refreshed["last_error"] == "Source file not found"

    def test_a_source_that_later_disappears_after_being_fresh_is_reported_not_available_not_fresh(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)
        path.unlink()

        status = check_status(definition.source_id, registry=registry, store=status_store)
        assert status["status"] == NOT_AVAILABLE
        assert status["status"] != FRESH


# ---------------------------------------------------------------------------
# G. Failed refresh + recovery
# ---------------------------------------------------------------------------


class TestFailedRefreshAndRecovery:
    def test_an_exception_during_reload_is_recorded_as_failed_never_fresh(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)  # establish a good baseline

        def broken_reload():
            raise RuntimeError("simulated parser crash")

        path.write_bytes(path.read_bytes() + b"\x00")  # force a real hash change
        definition.reload_fn = broken_reload

        result = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert result["status"] == FAILED
        assert "simulated parser crash" in result["last_error"]

    def test_never_reports_fresh_after_a_failed_refresh_on_a_subsequent_status_check(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)

        def broken_reload():
            raise RuntimeError("boom")

        path.write_bytes(path.read_bytes() + b"\x00")
        definition.reload_fn = broken_reload
        refresh_source(definition.source_id, registry=registry, store=status_store)

        # Status check (no reload attempted) must not silently say FRESH.
        status = check_status(definition.source_id, registry=registry, store=status_store)
        assert status["status"] != FRESH

    def test_recovery_after_a_fix_reaches_fresh_again(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)

        broken = {"on": True}

        def maybe_broken_reload():
            if broken["on"]:
                raise RuntimeError("still broken")
            df = pd.read_excel(path)
            return len(df)

        path.write_bytes(path.read_bytes() + b"\x00")
        definition.reload_fn = maybe_broken_reload
        failed = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert failed["status"] == FAILED

        # A real fix: the source is corrected (new real content) and the
        # loader works again.
        broken["on"] = False
        _write_rows(path, [{"client_name": "Acme Ltd"}, {"client_name": "Beta Traders"}, {"client_name": "Delta Inc"}])
        recovered = refresh_source(definition.source_id, registry=registry, store=status_store)
        assert recovered["status"] == FRESH
        assert recovered["last_record_count"] == 3


# ---------------------------------------------------------------------------
# H. Cache invalidation
# ---------------------------------------------------------------------------


class TestCacheInvalidation:
    def test_a_successful_refresh_invalidates_exactly_its_own_declared_prefixes(self, excel_source, status_store, monkeypatch):
        path, definition = excel_source
        definition.cache_prefixes = ("sales:", "overview:")
        registry = {definition.source_id: definition}
        invalidated = []
        monkeypatch.setattr("services.cache.invalidate", lambda prefix: invalidated.append(prefix))

        refresh_source(definition.source_id, registry=registry, store=status_store)
        assert set(invalidated) == {"sales:", "overview:"}

    def test_a_no_op_refresh_never_invalidates_any_cache(self, excel_source, status_store, monkeypatch):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)

        invalidated = []
        monkeypatch.setattr("services.cache.invalidate", lambda prefix: invalidated.append(prefix))
        refresh_source(definition.source_id, registry=registry, store=status_store)
        assert invalidated == []

    def test_a_failed_refresh_never_invalidates_any_cache(self, excel_source, status_store, monkeypatch):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)

        def broken_reload():
            raise RuntimeError("boom")

        path.write_bytes(path.read_bytes() + b"\x00")
        definition.reload_fn = broken_reload
        invalidated = []
        monkeypatch.setattr("services.cache.invalidate", lambda prefix: invalidated.append(prefix))
        refresh_source(definition.source_id, registry=registry, store=status_store)
        assert invalidated == []


# ---------------------------------------------------------------------------
# I. Concurrent refresh
# ---------------------------------------------------------------------------


class TestConcurrentRefresh:
    def test_two_concurrent_refresh_calls_never_double_apply_a_real_change(self, excel_source, status_store, monkeypatch):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        refresh_source(definition.source_id, registry=registry, store=status_store)  # baseline

        _write_rows(path, [{"client_name": "Acme Ltd"}, {"client_name": "Beta Traders"}, {"client_name": "New Co"}])
        invalidate_calls = []
        monkeypatch.setattr("services.cache.invalidate", lambda prefix: invalidate_calls.append(prefix))

        results = []

        def worker():
            results.append(refresh_source(definition.source_id, registry=registry, store=status_store))

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # data_ingestion's module-level _lock (Section 16) serializes real
        # refresh work — the underlying real change is applied exactly
        # once, never partially or duplicated, regardless of how many
        # threads raced to call refresh_source at once.
        changed = [r for r in results if r.get("newly_changed")]
        assert len(changed) == 1
        assert invalidate_calls.count("fixture-test:") == 1
        final = check_status(definition.source_id, registry=registry, store=status_store)
        assert final["last_record_count"] == 3


# ---------------------------------------------------------------------------
# J. RBAC — enforced at the FastAPI/Express router layers; verified here
#    structurally (this module contains no role/auth logic of its own to
#    bypass) and via the reused population.py role gate it calls into.
# ---------------------------------------------------------------------------


class TestRBAC:
    def test_router_module_enforces_md_only_on_both_endpoints(self):
        import inspect

        from routers import data_ingestion as router_module

        source = inspect.getsource(router_module)
        assert '_require_md' in source
        assert source.count('_require_md(') >= 2  # both /status and /refresh check it

    def test_population_linkage_still_goes_through_the_real_md_only_gate(self, tmp_path, monkeypatch):
        from agent_core.customer_identity import population
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=tmp_path / "identity")
        monkeypatch.setitem(population.SOURCE_LOADERS, "fixture_customers", lambda: ["New Real Customer"])

        with pytest.raises(population.UnauthorizedPopulationError):
            population.run_population(source_systems=["fixture_customers"], store=store, role="desk1")

        # The store must remain untouched by the rejected attempt.
        assert len(store.list_all_canonical()) == 0


# ---------------------------------------------------------------------------
# K. Data integrity — this module's own new store never touches any real
#    authoritative business file.
# ---------------------------------------------------------------------------


class TestDataIntegrity:
    def test_freshness_checks_and_refreshes_never_write_to_the_source_file_itself(self, excel_source, status_store):
        path, definition = excel_source
        registry = {definition.source_id: definition}
        before = path.read_bytes()

        check_status(definition.source_id, registry=registry, store=status_store)
        refresh_source(definition.source_id, registry=registry, store=status_store)
        refresh_source(definition.source_id, registry=registry, store=status_store)  # idempotent repeat

        after = path.read_bytes()
        assert before == after

    def test_hash_is_computed_from_real_bytes_not_modification_time(self, tmp_path):
        p1 = tmp_path / "a.xlsx"
        p2 = tmp_path / "b.xlsx"
        _write_rows(p1, [{"client_name": "Same Content"}])
        _write_rows(p2, [{"client_name": "Same Content"}])
        # Force different mtimes; content-derived hash must still be comparable
        # (this loader's hash is over raw bytes, and pandas' own xlsx writer
        # embeds a fresh timestamp per file, so we instead assert the
        # function is a real byte hash, not an mtime read, by confirming it
        # changes when — and only when — the real bytes change).
        h1a = compute_file_hash(p1)
        h1b = compute_file_hash(p1)
        assert h1a == h1b  # same bytes -> same hash, deterministic
        p1.write_bytes(p1.read_bytes() + b"\x00")
        h1c = compute_file_hash(p1)
        assert h1c != h1a  # real byte change -> real hash change

    def test_combined_hash_reflects_every_file_in_a_multi_file_source(self, tmp_path):
        p1 = tmp_path / "part1.xlsx"
        p2 = tmp_path / "part2.xlsx"
        _write_rows(p1, [{"client_name": "A"}])
        _write_rows(p2, [{"client_name": "B"}])
        before = _combined_hash((p1, p2))
        p2.write_bytes(p2.read_bytes() + b"\x00")
        after = _combined_hash((p1, p2))
        assert before != after  # a change in EITHER file changes the combined hash


# ---------------------------------------------------------------------------
# L. Customer identity — Section 4/5/16 ("new customer handling", "ambiguous
#    identity"). Exercised directly against the real, unmodified
#    population.py + identity engine, isolated CustomerIdentityStore only.
# ---------------------------------------------------------------------------


class TestCustomerIdentityLinkage:
    def test_a_genuinely_new_customer_name_becomes_a_new_verified_canonical_customer(self, tmp_path, monkeypatch):
        from agent_core.customer_identity import population
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=tmp_path / "identity")
        monkeypatch.setitem(population.SOURCE_LOADERS, "fixture_customers", lambda: ["Brand New Customer Pvt Ltd"])

        result = population.run_population(source_systems=["fixture_customers"], store=store, role="md")
        assert result["newly_created_canonical_customers"] == 1
        assert result["combined_counts"]["verified"] == 1

        # Idempotent: running it again with the SAME name must not create a second customer.
        again = population.run_population(source_systems=["fixture_customers"], store=store, role="md")
        assert again["newly_created_canonical_customers"] == 0

    def test_an_ambiguous_name_is_never_auto_merged_it_requires_review(self, tmp_path, monkeypatch):
        from agent_core.customer_identity import population
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=tmp_path / "identity")
        # First, a real, distinct customer exists.
        monkeypatch.setitem(population.SOURCE_LOADERS, "fixture_customers", lambda: ["Demo Customer 48", "Hikal Unit 2"])
        population.run_population(source_systems=["fixture_customers"], store=store, role="md")

        # Now a genuinely ambiguous new name appears — this must land as
        # MATCH_REVIEW_REQUIRED or CONFLICT, never silently resolved to
        # either existing customer.
        monkeypatch.setitem(population.SOURCE_LOADERS, "fixture_customers", lambda: ["Hikal Unit"])
        result = population.run_population(source_systems=["fixture_customers"], store=store, role="md")
        status = result["by_source"]["fixture_customers"]
        assert status["verified"] == 0
        assert (status["match_review_required"] + status["conflict"]) >= 1

    def test_preview_population_never_mutates_the_store(self, tmp_path, monkeypatch):
        from agent_core.customer_identity import population
        from agent_core.customer_identity.store import CustomerIdentityStore

        store = CustomerIdentityStore(store_dir=tmp_path / "identity")
        monkeypatch.setitem(population.SOURCE_LOADERS, "fixture_customers", lambda: ["Preview Only Customer"])

        preview = population.preview_population(source_systems=["fixture_customers"], store=store, role="md")
        assert preview["mutates_store"] is False
        assert len(store.list_all_canonical()) == 0  # genuinely never wrote anything


# ---------------------------------------------------------------------------
# M. Status classification (Section 8)
# ---------------------------------------------------------------------------


class TestStatusClassification:
    def test_never_synced_before_any_refresh(self, tmp_path, status_store):
        path = tmp_path / "x.xlsx"
        _write_rows(path, [{"client_name": "A"}])
        rec = status_store.record_check("x", str(path), compute_file_hash(path))
        assert rec.status == NEVER_SYNCED

    def test_stale_when_a_real_change_is_pending_refresh(self, tmp_path, status_store):
        path = tmp_path / "x.xlsx"
        _write_rows(path, [{"client_name": "A"}])
        h1 = compute_file_hash(path)
        status_store.record_refresh_result("x", str(path), h1, success=True, record_count=1)
        path.write_bytes(path.read_bytes() + b"\x00")
        rec = status_store.record_check("x", str(path), compute_file_hash(path))
        assert rec.status == STALE

    def test_failed_status_never_silently_becomes_fresh_on_a_plain_status_check(self, tmp_path, status_store):
        path = tmp_path / "x.xlsx"
        _write_rows(path, [{"client_name": "A"}])
        h1 = compute_file_hash(path)
        status_store.record_refresh_result("x", str(path), h1, success=True, record_count=1)
        path.write_bytes(path.read_bytes() + b"\x00")
        h2 = compute_file_hash(path)
        status_store.record_refresh_result("x", str(path), h2, success=False, error="simulated failure")
        rec = status_store.record_check("x", str(path), h2)
        assert rec.status != FRESH
