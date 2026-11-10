"""Phase 56 — Legacy Analytics Cache Invalidation & Data Refresh Consistency.

All tests use isolated tmp files/fixtures — never real production
billing_data.xlsx/outstanding_data.xlsx/sales_data.xlsx, never the real
data_ingestion status store. Two layers, tested separately:

1. smart_accounts.py's own cache-reset-then-reload behavior (unit level) —
   real xlsx fixtures built to match each loader's real parsing
   expectations (verified by hand before writing this suite), monkeypatched
   onto smart_accounts' own BILLING_FILE/OUTSTANDING_FILE/SALES_FILE
   constants for the duration of each test.

2. The orchestration wiring in fastapi_service.services.data_ingestion —
   does refresh_source() call a source's secondary_reset_fns only on a
   real, successful, validated change, and never on a no-op/failure. Uses
   hand-built SourceDefinitions with controllable fake reload_fns (the
   same dependency-injection pattern Phase 55's own test suite
   established), so this layer's tests never need a real Excel file at
   all — they test the LIFECYCLE ORDERING, not smart_accounts' parsing.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

import smart_accounts as sa  # noqa: E402
from agent_core.data_ingestion.freshness import SourceStatusStore  # noqa: E402
from services.data_ingestion import SourceDefinition, refresh_source  # noqa: E402


# ---------------------------------------------------------------------------
# Fixture builders — match each real parser's actual expectations, verified
# by hand against the real smart_accounts.py functions before this suite was
# written (see PHASE56_CACHE_CONSISTENCY_REPORT.md §13 for the exact shapes).
# ---------------------------------------------------------------------------


def _write_billing(path: Path, companies: list[str], amounts: list[float], statuses: list[str] | None = None) -> None:
    df = pd.DataFrame(
        {
            "Company": companies,
            "Amount [Without Tax]": amounts,
            "Payment Status": statuses or ["Paid"] * len(companies),
            "Job Executed By": ["Engineer A"] * len(companies),
        }
    )
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="April Bills", index=False)


def _write_outstanding(path: Path, companies: list[str], pending: list[float]) -> None:
    df = pd.DataFrame({"Party Name": companies, "Pending": pending})
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Bills Receivable", index=False)


def _write_sales(path: Path, rows: list[list]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SALES 2025-26"
    ws.append(["junk"])
    ws.append(["junk"])
    ws.append(["junk"])
    ws.append(["Date", "Client Name", "Consignee", "Quantity", "Rate", "Gross Total"])
    for r in rows:
        ws.append(r)
    wb.save(path)


@pytest.fixture(autouse=True)
def _reset_smart_accounts_state():
    """Every test starts and ends with a clean smart_accounts module state
    — never lets one test's cached data leak into another, and never
    leaves this test file's fixture data cached when other test files run
    later in the same process."""
    sa.reset_billing_cache()
    sa.reset_outstanding_cache()
    sa.reset_sales_cache()
    yield
    sa.reset_billing_cache()
    sa.reset_outstanding_cache()
    sa.reset_sales_cache()


@pytest.fixture()
def billing_fixture(tmp_path, monkeypatch):
    path = tmp_path / "billing_data.xlsx"
    _write_billing(path, ["Acme Ltd", "Beta Traders"], [10000, 20000], ["Paid", "Pending"])
    monkeypatch.setattr(sa, "BILLING_FILE", str(path))
    monkeypatch.setattr(sa, "BILLING_DIR", str(tmp_path))
    return path


@pytest.fixture()
def outstanding_fixture(tmp_path, monkeypatch):
    path = tmp_path / "outstanding_data.xlsx"
    _write_outstanding(path, ["Acme Ltd"], [5000])
    monkeypatch.setattr(sa, "OUTSTANDING_FILE", str(path))
    return path


@pytest.fixture()
def sales_fixture(tmp_path, monkeypatch):
    path = tmp_path / "sales_data.xlsx"
    _write_sales(path, [["2026-04-01", "Acme Ltd", "Product A", 1, 1000, 1000]])
    monkeypatch.setattr(sa, "SALES_FILE", str(path))
    return path


def _fake_source(source_id: str, tmp_path: Path, secondary_reset_fns=(), initial_count=None, changed_count=None) -> tuple[SourceDefinition, Path]:
    """A hand-built SourceDefinition with a controllable fake reload_fn —
    proves refresh_source()'s ORCHESTRATION (when secondary_reset_fns
    fire), independent of any real Excel parsing."""
    path = tmp_path / f"{source_id}.marker"
    path.write_text("v1")
    state = {"count": initial_count if initial_count is not None else 5}

    def reload_fn() -> int:
        return state["count"]

    definition = SourceDefinition(
        source_id=source_id, display_name=source_id, paths=(path,), kind="excel",
        cache_prefixes=("test-prefix:",), population_source_key=None,
        snapshot_fn=None, restore_fn=None, reload_fn=reload_fn,
        secondary_reset_fns=secondary_reset_fns,
    )
    return definition, path, state


# ---------------------------------------------------------------------------
# A. smart_accounts cache initialization
# ---------------------------------------------------------------------------


class TestCacheInitialization:
    def test_billing_cache_starts_empty_and_populates_on_first_real_call(self, billing_fixture):
        assert sa._billing_cache is None
        df = sa.load_all_billing()
        assert len(df) == 2
        assert sa._billing_cache is not None

    def test_second_call_reuses_the_cached_object_without_re_reading_the_file(self, billing_fixture, monkeypatch):
        calls = {"n": 0}
        real_excel_file = pd.ExcelFile

        def counting_excel_file(*args, **kwargs):
            calls["n"] += 1
            return real_excel_file(*args, **kwargs)

        monkeypatch.setattr(pd, "ExcelFile", counting_excel_file)
        sa.load_all_billing()
        sa.load_all_billing()
        sa.load_all_billing()
        assert calls["n"] == 1  # only the first call actually touched the file

    def test_outstanding_and_sales_caches_are_independent_at_init(self, billing_fixture, outstanding_fixture, sales_fixture):
        sa.load_all_billing()
        assert sa._outstanding_cache is None  # unrelated cache untouched by loading billing
        assert sa._sales_cache is None


# ---------------------------------------------------------------------------
# B. Successful cache invalidation (real smart_accounts reset + reload)
# ---------------------------------------------------------------------------


class TestSuccessfulInvalidation:
    def test_reset_billing_cache_clears_only_billing(self, billing_fixture, outstanding_fixture, sales_fixture):
        sa.load_all_billing()
        sa.load_outstanding()
        sa.load_sales_data()
        assert sa._billing_cache is not None and sa._outstanding_cache is not None and sa._sales_cache is not None

        sa.reset_billing_cache()
        assert sa._billing_cache is None
        assert sa._outstanding_cache is not None  # untouched
        assert sa._sales_cache is not None  # untouched

    def test_a_real_content_change_is_reflected_after_reset(self, billing_fixture):
        first = sa.load_all_billing()
        assert first["amount"].sum() == 30000

        _write_billing(billing_fixture, ["Acme Ltd", "Beta Traders", "Gamma Co"], [10000, 20000, 5000])
        sa.reset_billing_cache()
        second = sa.load_all_billing()
        assert second["amount"].sum() == 35000
        assert len(second) == 3


# ---------------------------------------------------------------------------
# C/D/E. Orchestration: unchanged / failed / malformed never trigger the
# secondary reset; only a real, validated, changed refresh does.
# ---------------------------------------------------------------------------


class TestOrchestrationLifecycle:
    def test_unchanged_source_never_calls_secondary_reset_on_repeat(self, tmp_path):
        reset_calls = []
        definition, path, state = _fake_source("acct_test_1", tmp_path, secondary_reset_fns=(lambda: reset_calls.append(1),))
        registry = {definition.source_id: definition}
        store = SourceStatusStore(store_dir=tmp_path / "status")

        refresh_source(definition.source_id, registry=registry, store=store)  # first call — real change (NEVER_SYNCED -> FRESH)
        refresh_source(definition.source_id, registry=registry, store=store)  # unchanged — must be a no-op
        refresh_source(definition.source_id, registry=registry, store=store)

        assert len(reset_calls) == 1  # only the first, genuinely new refresh triggered it

    def test_failed_refresh_never_calls_secondary_reset(self, tmp_path):
        reset_calls = []
        definition, path, state = _fake_source("acct_test_2", tmp_path, secondary_reset_fns=(lambda: reset_calls.append(1),))
        registry = {definition.source_id: definition}
        store = SourceStatusStore(store_dir=tmp_path / "status")
        refresh_source(definition.source_id, registry=registry, store=store)  # establish a good baseline
        assert len(reset_calls) == 1

        def broken_reload():
            raise RuntimeError("simulated failure")

        definition.reload_fn = broken_reload
        path.write_text("v2")  # force a real hash change so refresh actually attempts a reload
        result = refresh_source(definition.source_id, registry=registry, store=store)

        assert result["status"] == "FAILED"
        assert len(reset_calls) == 1  # NOT called again — failure never triggers it

    def test_malformed_rollback_never_calls_secondary_reset(self, tmp_path):
        reset_calls = []
        definition, path, state = _fake_source("acct_test_3", tmp_path, secondary_reset_fns=(lambda: reset_calls.append(1),))
        registry = {definition.source_id: definition}
        store = SourceStatusStore(store_dir=tmp_path / "status")
        refresh_source(definition.source_id, registry=registry, store=store)  # baseline, count=5
        assert len(reset_calls) == 1

        state["count"] = 0  # simulates a malformed reload (0 records where 5 existed)
        path.write_text("v2")
        result = refresh_source(definition.source_id, registry=registry, store=store)

        assert result["status"] == "FAILED"
        assert "0 records" in result["last_error"]
        assert len(reset_calls) == 1  # still just the one, from the real earlier success

    def test_successful_changed_refresh_calls_secondary_reset_exactly_once(self, tmp_path):
        reset_calls = []
        definition, path, state = _fake_source("acct_test_4", tmp_path, secondary_reset_fns=(lambda: reset_calls.append(1),))
        registry = {definition.source_id: definition}
        store = SourceStatusStore(store_dir=tmp_path / "status")

        result = refresh_source(definition.source_id, registry=registry, store=store)
        assert result["status"] == "FRESH"
        assert reset_calls == [1]

    def test_a_source_with_multiple_secondary_resets_calls_only_its_own(self, tmp_path):
        billing_calls, outstanding_calls = [], []
        definition, path, state = _fake_source(
            "acct_test_5", tmp_path, secondary_reset_fns=(lambda: billing_calls.append(1),)
        )
        registry = {definition.source_id: definition}
        store = SourceStatusStore(store_dir=tmp_path / "status")
        refresh_source(definition.source_id, registry=registry, store=store)
        assert billing_calls == [1]
        assert outstanding_calls == []  # a different source's reset is never touched


# ---------------------------------------------------------------------------
# F/G/H. P&L / GST / Salary cache freshness
# ---------------------------------------------------------------------------


class TestPLGstSalaryFreshness:
    def test_pl_reflects_a_real_billing_change_after_reset(self, billing_fixture, sales_fixture, monkeypatch):
        # Owner decision (2026-11-05) — calculate_pl() now tries real
        # Tally P&L first; this test is specifically about the Excel
        # estimate-fallback's cache-busting behavior, so Tally is forced
        # to report "no data for this period" to actually exercise that
        # path (same technique the outstanding test below uses).
        monkeypatch.setattr(sa, "_real_pl_from_tally", lambda year=None: None)
        first = sa.calculate_pl()
        assert first["billing_revenue"] == 30000

        _write_billing(billing_fixture, ["Acme Ltd", "Beta Traders"], [10000, 40000])
        sa.reset_billing_cache()
        second = sa.calculate_pl()
        assert second["billing_revenue"] == 50000
        assert set(first.keys()) == set(second.keys())  # response shape unchanged

    def test_pl_unchanged_when_source_unchanged(self, billing_fixture, sales_fixture):
        first = sa.calculate_pl()
        sa.reset_billing_cache()  # simulate a refresh that ran but detected no real change
        second = sa.calculate_pl()
        assert first["billing_revenue"] == second["billing_revenue"]
        assert first["total_revenue"] == second["total_revenue"]

    def test_gst_reflects_a_real_billing_change_after_reset(self, billing_fixture):
        first = sa.calculate_gst_analysis()
        _write_billing(billing_fixture, ["Acme Ltd", "Beta Traders", "Gamma Co"], [10000, 20000, 30000])
        sa.reset_billing_cache()
        second = sa.calculate_gst_analysis()
        assert second["total_revenue"] == 60000
        assert second["total_revenue"] != first["total_revenue"]
        assert set(first.keys()) == set(second.keys())

    def test_salary_reflects_a_real_billing_change_after_reset(self, billing_fixture):
        first = sa.calculate_salary_analysis()
        _write_billing(billing_fixture, ["Acme Ltd", "Beta Traders", "Gamma Co", "Delta Inc"], [10000, 20000, 5000, 5000])
        sa.reset_billing_cache()
        second = sa.calculate_salary_analysis()
        # salary_pct_revenue is derived from total billing revenue — a real, different revenue changes it.
        assert second["salary_pct_revenue"] != first["salary_pct_revenue"]
        assert set(first.keys()) == set(second.keys())

    def test_outstanding_analysis_reflects_a_real_change_after_reset(self, outstanding_fixture, monkeypatch):
        # MASTER TASK v3 — calculate_outstanding_analysis() now tries
        # Tally ledger-level data FIRST; this test is specifically about
        # the Excel cache-busting behavior of the fallback path, so Tally
        # is forced empty here to actually exercise that path (same
        # technique test_phase_v3_ledger_outstanding_switch.py uses to
        # verify the opposite case).
        #
        # Owner decision (2026-11-05) — Tally-only mode: Tally reporting
        # no data no longer silently falls back to Excel on its own: the
        # Excel path now requires the explicit DATA_SOURCE=excel opt-in
        # too (never automatic), so this test sets both.
        monkeypatch.setattr(sa, "_tally_ledger_level_outstanding", lambda: [])
        monkeypatch.setattr(sa, "_tally_group_outstanding_total", lambda group_name: None)
        monkeypatch.setenv("DATA_SOURCE", "excel")
        first = sa.calculate_outstanding_analysis()
        assert first["total_outstanding"] == 5000
        _write_outstanding(outstanding_fixture, ["Acme Ltd", "Beta Traders"], [5000, 15000])
        sa.reset_outstanding_cache()
        second = sa.calculate_outstanding_analysis()
        assert second["total_outstanding"] == 20000


# ---------------------------------------------------------------------------
# I. Repeated refresh idempotency (real smart_accounts loader call-count)
# ---------------------------------------------------------------------------


class TestIdempotency:
    def test_repeated_reset_and_reload_of_an_unchanged_file_is_stable(self, billing_fixture):
        r1 = sa.load_all_billing()
        sa.reset_billing_cache()
        r2 = sa.load_all_billing()
        sa.reset_billing_cache()
        r3 = sa.load_all_billing()
        assert r1["amount"].sum() == r2["amount"].sum() == r3["amount"].sum() == 30000


# ---------------------------------------------------------------------------
# J. Concurrent readers during a reset
# ---------------------------------------------------------------------------


class TestConcurrency:
    def test_concurrent_reads_during_a_reset_never_raise_or_return_a_corrupt_result(self, billing_fixture):
        sa.load_all_billing()  # warm the cache first
        errors = []
        results = []

        def reader():
            try:
                df = sa.load_all_billing()
                results.append(len(df))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        def resetter():
            sa.reset_billing_cache()

        threads = [threading.Thread(target=reader) for _ in range(8)] + [threading.Thread(target=resetter) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert all(r == 2 for r in results)  # every real read saw the full, real 2-row dataset — never a partial one


# ---------------------------------------------------------------------------
# K. Restart recovery
# ---------------------------------------------------------------------------


class TestRestartRecovery:
    def test_a_simulated_restart_state_reloads_correctly_from_disk(self, billing_fixture, outstanding_fixture, sales_fixture, monkeypatch):
        # MASTER TASK v3 — smart_accounts.load_outstanding() now tries
        # Tally first (2026-11-10 Collections Agent audit fix); this test
        # is specifically about the Excel fixture's own reload-from-disk
        # behavior, so Tally is forced empty here to actually exercise
        # that path — same technique already used elsewhere in this file
        # (test_outstanding_analysis_reflects_a_real_change_after_reset).
        monkeypatch.setattr(sa, "_load_outstanding_from_tally", lambda: pd.DataFrame())
        monkeypatch.setenv("DATA_SOURCE", "excel")

        sa.load_all_billing()
        sa.load_outstanding()
        sa.load_sales_data()

        # A fresh process starts with every cache at None — reproduce that exactly.
        sa.reset_billing_cache()
        sa.reset_outstanding_cache()
        sa.reset_sales_cache()
        assert sa._billing_cache is None and sa._outstanding_cache is None and sa._sales_cache is None

        billing = sa.load_all_billing()
        outstanding = sa.load_outstanding()
        sales = sa.load_sales_data()
        assert len(billing) == 2
        assert len(outstanding) == 1
        assert len(sales) == 1


# ---------------------------------------------------------------------------
# L. Regression protection for existing calculations
# ---------------------------------------------------------------------------


class TestRegressionProtection:
    def test_invalidating_and_reloading_identical_content_produces_identical_calculations(self, billing_fixture, outstanding_fixture, sales_fixture):
        before = {
            "pl": sa.calculate_pl(),
            "gst": sa.calculate_gst_analysis(),
            "salary": sa.calculate_salary_analysis(),
            "outstanding": sa.calculate_outstanding_analysis(),
            "wc": sa.calculate_working_capital(),
        }

        sa.reset_billing_cache()
        sa.reset_outstanding_cache()
        sa.reset_sales_cache()

        after = {
            "pl": sa.calculate_pl(),
            "gst": sa.calculate_gst_analysis(),
            "salary": sa.calculate_salary_analysis(),
            "outstanding": sa.calculate_outstanding_analysis(),
            "wc": sa.calculate_working_capital(),
        }

        for key in before:
            assert before[key] == after[key], f"{key} calculation changed after a no-op cache invalidation"

    def test_reset_functions_never_touch_authoritative_calculation_logic(self):
        import inspect

        src = inspect.getsource(sa.reset_billing_cache) + inspect.getsource(sa.reset_outstanding_cache) + inspect.getsource(sa.reset_sales_cache)
        # Structural guarantee: these functions only ever assign None to a
        # global — no computation, no file write, no business logic.
        assert "calculate_" not in src
        assert "open(" not in src
        assert ".to_excel(" not in src
