"""Phase 57 — Daily Business Intelligence & Automated PDF Reporting.

All tests use isolated tmp directories/fixtures and mocked real loaders —
never real production sales_data.xlsx/outstanding_data.xlsx/
stock_data.xlsx, never the real data/daily_reporting/ store, and no real
email/WhatsApp send is ever attempted (report_sender.send_email_with_pdf
and utils.whatsapp_sender.send_whatsapp are monkeypatched to fakes in
every test that reaches a delivery attempt).
"""
from __future__ import annotations

import io
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.daily_reporting.config_store import DailyReportConfigStore, UnauthorizedConfigChangeError  # noqa: E402
from agent_core.daily_reporting.delivery_log import DeliveryLogStore, recipients_key  # noqa: E402
from agent_core.daily_reporting.opening_balances import (  # noqa: E402
    OpeningBalanceOverwriteRequiresConfirmationError,
    OpeningBalanceStore,
    UnauthorizedOpeningBalanceChangeError,
)
from agent_core.daily_reporting.report_engine import compute_daily_report  # noqa: E402
from agent_core.daily_reporting.report_store import DailyReportStore, today_ist  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def opening_store(tmp_path):
    return OpeningBalanceStore(store_dir=tmp_path / "opening")


@pytest.fixture()
def report_store(tmp_path):
    return DailyReportStore(store_dir=tmp_path / "reports")


@pytest.fixture()
def config_store(tmp_path):
    return DailyReportConfigStore(store_dir=tmp_path / "config")


@pytest.fixture()
def delivery_store(tmp_path):
    return DeliveryLogStore(store_dir=tmp_path / "delivery")


def _mock_outstanding(monkeypatch, rows: list[dict]):
    """Mocks the BILL-WISE detail source only (utils/outstanding_loader.py)
    — per-customer breakdown and ageing. Since Fix 1 (F9), closing_total
    itself comes from a separate, independently-mocked source — see
    _mock_canonical_outstanding() below. Callers that care about
    closing_total must mock that too."""
    df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["client_name", "total_outstanding"])

    def fake_load_outstanding():
        return {"sheet1": df, "sheet2": pd.DataFrame()}

    import utils.outstanding_loader as ol

    monkeypatch.setattr(ol, "load_outstanding", fake_load_outstanding)


def _mock_canonical_outstanding(monkeypatch, total: float | None, source: str = "tally_balance_sheet_group"):
    """Mocks the ONE shared authoritative outstanding function (Fix 1 /
    F9) — smart_accounts.calculate_outstanding_analysis() — which is now
    report_engine.compute_outstanding_section()'s source for closing_total.
    `total=None` simulates it being genuinely unavailable (e.g. Tally
    unreachable), matching that function's own real NOT_AVAILABLE shape."""
    import smart_accounts as sa

    def fake():
        return {"total_outstanding": total, "source": source, "ageing_available": False}

    monkeypatch.setattr(sa, "calculate_outstanding_analysis", fake)


def _mock_sales(monkeypatch, years, rows_by_year: dict[str, list[dict]]):
    import utils.sales_loader as sl

    monkeypatch.setattr(sl, "get_available_years", lambda: years)

    def fake_load(year):
        rows = rows_by_year.get(year, [])
        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["date", "client_name", "gross_total"])

    monkeypatch.setattr(sl, "load_register_by_year", fake_load)


def _mock_stock(monkeypatch, stock_rows: list[dict], dispatch_rows: list[dict]):
    import utils.stock_loader as stl

    stock_df = pd.DataFrame(stock_rows) if stock_rows else pd.DataFrame(columns=["product_name", "current_stock"])
    dispatch_df = pd.DataFrame(dispatch_rows) if dispatch_rows else pd.DataFrame(columns=["inv_date", "customer", "product", "qty"])

    monkeypatch.setattr(stl, "load_stock_data", lambda force_relearn=False: stock_df)
    monkeypatch.setattr(stl, "get_dispatch_df", lambda: dispatch_df)


# ---------------------------------------------------------------------------
# A. Opening outstanding and stock balances
# ---------------------------------------------------------------------------


class TestOpeningBalances:
    def test_set_and_get_a_real_opening_balance(self, opening_store):
        rec = opening_store.set_opening_balances(
            effective_date="2026-09-29", outstanding_total=17000000.0,
            outstanding_by_customer={"Acme Ltd": 500000.0}, stock_by_product={"Omega 95": 25.0},
            source="Tally export 2026-09-28", verified=True, username="md1", role="md",
        )
        assert rec.verified is True
        assert rec.outstanding_total == 17000000.0
        fetched = opening_store.get()
        assert fetched.effective_date == "2026-09-29"
        assert fetched.outstanding_by_customer["Acme Ltd"] == 500000.0

    def test_non_md_cannot_set_opening_balances(self, opening_store):
        with pytest.raises(UnauthorizedOpeningBalanceChangeError):
            opening_store.set_opening_balances(
                effective_date="2026-09-29", outstanding_total=1.0, outstanding_by_customer={}, stock_by_product={},
                source="x", verified=True, username="desk1_user", role="desk1",
            )

    def test_a_blank_source_is_rejected_never_silently_accepted(self, opening_store):
        with pytest.raises(ValueError):
            opening_store.set_opening_balances(
                effective_date="2026-09-29", outstanding_total=1.0, outstanding_by_customer={}, stock_by_product={},
                source="   ", verified=True, username="md1", role="md",
            )

    def test_overwriting_a_verified_record_requires_explicit_confirmation(self, opening_store):
        opening_store.set_opening_balances(
            effective_date="2026-09-29", outstanding_total=1.0, outstanding_by_customer={}, stock_by_product={},
            source="first", verified=True, username="md1", role="md",
        )
        with pytest.raises(OpeningBalanceOverwriteRequiresConfirmationError):
            opening_store.set_opening_balances(
                effective_date="2026-09-30", outstanding_total=2.0, outstanding_by_customer={}, stock_by_product={},
                source="accidental", verified=True, username="md1", role="md",
            )

    def test_confirmed_overwrite_is_a_real_audited_correction(self, opening_store):
        opening_store.set_opening_balances(
            effective_date="2026-09-29", outstanding_total=1.0, outstanding_by_customer={}, stock_by_product={},
            source="first", verified=True, username="md1", role="md",
        )
        corrected = opening_store.set_opening_balances(
            effective_date="2026-09-30", outstanding_total=2.0, outstanding_by_customer={}, stock_by_product={},
            source="corrected", verified=True, username="md2", role="md", confirm_overwrite=True,
        )
        assert corrected.outstanding_total == 2.0
        assert len(corrected.history) == 2
        assert corrected.history[-1]["event"] == "correction"
        assert corrected.history[-1]["previous_outstanding_total"] == 1.0

    def test_an_unverified_record_can_be_replaced_without_confirmation(self, opening_store):
        opening_store.set_opening_balances(
            effective_date="2026-09-29", outstanding_total=1.0, outstanding_by_customer={}, stock_by_product={},
            source="draft", verified=False, username="md1", role="md",
        )
        # No confirm_overwrite needed since the existing record was never verified.
        rec = opening_store.set_opening_balances(
            effective_date="2026-09-30", outstanding_total=2.0, outstanding_by_customer={}, stock_by_product={},
            source="verified now", verified=True, username="md1", role="md",
        )
        assert rec.outstanding_total == 2.0


# ---------------------------------------------------------------------------
# B/C. Outstanding calculation — customer-wise, total, honesty about
# payments/adjustments (implied residual, never fabricated).
# ---------------------------------------------------------------------------


class TestOutstandingCalculation:
    def test_real_closing_outstanding_and_customer_breakdown(self, monkeypatch):
        # Fix 1 (F9) — closing_total (the canonical Balance Sheet figure)
        # and the bill-wise per-customer breakdown are independently
        # sourced and deliberately given DIFFERENT numbers here to prove
        # neither masquerades as the other.
        _mock_canonical_outstanding(monkeypatch, 160000.0)
        _mock_outstanding(monkeypatch, [
            {"client_name": "Acme Ltd", "total_outstanding": 100000.0, "aging_category": "0-30"},
            {"client_name": "Beta Traders", "total_outstanding": 50000.0, "aging_category": "30-60"},
        ])
        _mock_sales(monkeypatch, [], {})
        report_date = date(2026, 9, 30)
        report = compute_daily_report(report_date, None, None, None)
        out = report["outstanding"]
        assert out["closing_total"] == 160000.0
        assert out["closing_total_source"] == "tally_balance_sheet_group"
        assert out["bill_wise_total"] == 150000.0
        assert out["closing_by_customer"]["Acme Ltd"] == 100000.0
        assert out["closing_by_customer"]["Beta Traders"] == 50000.0

    def test_opening_unavailable_makes_net_movement_honestly_unavailable(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 100000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 100000.0}])
        _mock_sales(monkeypatch, [], {})
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["outstanding"]["implied_payments_and_adjustments"] == "NOT_AVAILABLE"
        assert any("opening" in e.lower() for e in report["outstanding"]["exceptions"])

    def test_implied_payments_is_a_labeled_residual_never_a_fabricated_independent_figure(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 120000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 120000.0}])
        _mock_sales(monkeypatch, ["2026-27"], {"2026-27": [
            {"date": pd.Timestamp("2026-09-30"), "client_name": "Acme Ltd", "gross_total": 20000.0},
        ]})
        opening = {"outstanding_total": 100000.0, "outstanding_by_customer": {}, "stock_by_product": {}, "verified": True}
        report = compute_daily_report(date(2026, 9, 30), opening, None, None)
        out = report["outstanding"]
        # closing(120000) - opening(100000) - invoices(20000) = 0
        assert out["implied_payments_and_adjustments"] == 0.0
        assert "residual" in out["implied_payments_note"].lower()
        assert "not" in out["implied_payments_note"].lower()

    def test_todays_invoices_are_real_date_filtered_not_a_guess(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, ["2026-27"], {"2026-27": [
            {"date": pd.Timestamp("2026-09-30"), "client_name": "Acme Ltd", "gross_total": 5000.0},
            {"date": pd.Timestamp("2026-09-29"), "client_name": "Acme Ltd", "gross_total": 9999.0},  # different day — excluded
        ]})
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["outstanding"]["today_invoices_total"] == 5000.0
        assert report["outstanding"]["today_invoices_count"] == 1

    def test_a_canonical_outstanding_failure_is_not_available_never_zero(self, monkeypatch):
        # Fix 1 (F9) — closing_total now comes from smart_accounts.
        # calculate_outstanding_analysis(), not the bill-wise loader, so
        # it is that function's unavailability (not outstanding_loader's)
        # that must leave closing_total honestly NOT_AVAILABLE.
        _mock_canonical_outstanding(monkeypatch, None)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["outstanding"]["closing_total"] == "NOT_AVAILABLE"
        assert any("NOT_AVAILABLE" in e or "not_available" in e.lower() for e in report["outstanding"]["exceptions"])

    def test_bill_wise_detail_failure_does_not_take_down_closing_total(self, monkeypatch):
        # Fix 1 (F9) — the two sources are independent: a broken bill-wise
        # loader must not make the authoritative closing_total
        # unavailable, and must not be silently treated as zero either.
        _mock_canonical_outstanding(monkeypatch, 160000.0)

        def broken():
            raise RuntimeError("simulated failure")

        import utils.outstanding_loader as ol

        monkeypatch.setattr(ol, "load_outstanding", broken)
        _mock_sales(monkeypatch, [], {})
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        out = report["outstanding"]
        assert out["closing_total"] == 160000.0
        assert out["bill_wise_total"] == "NOT_AVAILABLE"
        assert out["closing_by_customer"] == {}
        assert any("bill-wise" in e.lower() and "could not be loaded" in e.lower() for e in out["exceptions"])


# ---------------------------------------------------------------------------
# D. Stock — inward (implied), physical dispatch, returns/adjustments
# ---------------------------------------------------------------------------


class TestStockCalculation:
    def test_real_closing_stock_and_low_stock_alert(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [
            {"product_name": "Omega 95", "current_stock": 25.0},
            {"product_name": "Omega 22", "current_stock": 3.0},
        ], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None, low_stock_threshold=10.0)
        stk = report["stock"]
        assert stk["closing_total_units"] == 28.0
        assert {r["product_name"] for r in stk["low_stock"]} == {"Omega 22"}

    def test_negative_stock_is_flagged_separately_from_low_stock(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": -5.0}], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert len(report["stock"]["negative_stock"]) == 1
        assert len(report["stock"]["low_stock"]) == 0

    def test_todays_dispatch_is_real_and_date_filtered(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [], [
            {"inv_date": pd.Timestamp("2026-09-30"), "customer": "Acme Ltd", "product": "Omega 95", "qty": 20, "dkt_no": "D1", "delivery_place": "Chennai", "qty_display": "20 Kgs"},
            {"inv_date": pd.Timestamp("2026-09-29"), "customer": "Beta Traders", "product": "Omega 22", "qty": 5, "dkt_no": "D2", "delivery_place": "Pune", "qty_display": "5 Kgs"},
        ])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        stk = report["stock"]
        assert stk["dispatch_today_total_qty"] == 20.0
        assert len(stk["dispatch_today"]) == 1
        assert stk["dispatch_today"][0]["customer"] == "Acme Ltd"
        assert stk["dispatch_today"][0]["reference"] == "D1"

    def test_a_genuinely_empty_dispatch_log_is_a_real_zero_not_unavailable(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": 10.0}], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["stock"]["dispatch_today_total_qty"] == 0.0

    def test_implied_inward_is_a_labeled_residual(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": 120.0}], [
            {"inv_date": pd.Timestamp("2026-09-30"), "customer": "Acme Ltd", "product": "Omega 95", "qty": 20, "dkt_no": "D1", "delivery_place": "Chennai", "qty_display": "20 Kgs"},
        ])
        opening = {"outstanding_total": 0.0, "outstanding_by_customer": {}, "stock_by_product": {"Omega 95": 100.0}, "verified": True}
        report = compute_daily_report(date(2026, 9, 30), opening, None, None)
        # closing(120) - opening(100) + dispatch(20) = 40
        assert report["stock"]["implied_inward_today"] == 40.0
        assert "residual" in report["stock"]["implied_inward_note"].lower()

    def test_a_stock_load_failure_is_not_available_never_zero(self, monkeypatch):
        import utils.stock_loader as stl

        def broken(force_relearn=False):
            raise RuntimeError("simulated failure")

        monkeypatch.setattr(stl, "load_stock_data", broken)
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["stock"]["closing_total_units"] == "NOT_AVAILABLE"


class TestStockCalculationExcludesServiceItems:
    """MASTER TASK v3, Item 6 (2026-11-10): a service item (survey/audit/
    demo/maintenance charge) showing 0 or negative Tally closing_balance
    must never appear in the daily report's negative/low-stock sections —
    is_service_item is already on the Tally-sourced df (see
    utils/stock_loader.py's _load_stock_from_tally), this function just
    never checked it."""

    def test_negative_service_item_excluded_from_negative_stock(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [
            {"product_name": "Omega 95", "current_stock": -5.0, "is_service_item": False},
            {"product_name": "System Sustenance Audit", "current_stock": -1.0, "is_service_item": True},
        ], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        names = {r["product_name"] for r in report["stock"]["negative_stock"]}
        assert names == {"Omega 95"}

    def test_low_stock_service_item_excluded_from_low_stock(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [
            {"product_name": "Omega 22", "current_stock": 3.0, "is_service_item": False},
            {"product_name": "Charges for Mobilisation & Demo", "current_stock": 2.0, "is_service_item": True},
        ], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None, low_stock_threshold=10.0)
        names = {r["product_name"] for r in report["stock"]["low_stock"]}
        assert names == {"Omega 22"}

    def test_no_is_service_item_column_behaves_exactly_as_before_the_fix(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": -5.0}], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert len(report["stock"]["negative_stock"]) == 1


# ---------------------------------------------------------------------------
# F. Asia/Kolkata reporting date
# ---------------------------------------------------------------------------


class TestReportingTimezone:
    def test_today_ist_returns_a_real_date_object(self):
        result = today_ist()
        assert isinstance(result, date)

    def test_report_date_is_stamped_asia_kolkata(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)
        assert report["timezone"] == "Asia/Kolkata"
        assert report["report_date"] == "2026-09-30"


# ---------------------------------------------------------------------------
# H/I. Stale/incomplete data handling and reconciliation discrepancies
# ---------------------------------------------------------------------------


class TestFreshnessAndDiscrepancies:
    def test_a_failed_source_is_recorded_as_an_exception(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [], [])
        freshness = [{"source_id": "outstanding_data.xlsx", "display_name": "Outstanding Register", "status": "FAILED", "last_error": "reload failed"}]
        report = compute_daily_report(date(2026, 9, 30), None, None, freshness)
        assert report["all_sources_fresh"] is False
        assert any("FAILED" in e for e in report["exceptions"])

    def test_a_stale_source_is_flagged_but_not_treated_as_failed(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 0.0)
        _mock_outstanding(monkeypatch, [])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [], [])
        freshness = [{"source_id": "sales_data.xlsx", "display_name": "Sales Register", "status": "STALE"}]
        report = compute_daily_report(date(2026, 9, 30), None, None, freshness)
        assert report["all_sources_fresh"] is False
        assert any("STALE" in e for e in report["exceptions"])

    def test_all_fresh_sources_report_clean_freshness(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 1000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 1000.0}])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [], [])
        freshness = [{"source_id": "outstanding_data.xlsx", "display_name": "Outstanding", "status": "FRESH"}]
        report = compute_daily_report(date(2026, 9, 30), None, None, freshness)
        assert report["all_sources_fresh"] is True


# ---------------------------------------------------------------------------
# G. PDF content, totals, multi-page reports
# ---------------------------------------------------------------------------


def _full_v2_fixture(**overrides: Any) -> dict[str, Any]:
    """A complete report["v2"] shape — every key pdf_report.py's
    redesigned generate_daily_business_report() reads. Defaults are the
    honest "nothing to show" shape (empty lists, NOT_AVAILABLE where a
    real source has no data); callers override just the parts they're
    testing, same convention as _v2_fixture() above."""
    base: dict[str, Any] = {
        "report_date": "2026-09-30",
        "headline": {
            "sales_month_to_date": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "sales_same_days_last_month": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "sales_fy_to_date": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "sales_last_fy_same_period": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "outstanding_total": 100000.0,
            "outstanding_data_as_of": "2026-09-30",
            "overdue_90_plus": 0.0,
            "stock_value": "NOT_AVAILABLE",
            "stock_value_as_of": None,
            "critical_stock_items": 0,
        },
        "todays_actions": [],
        "sales": {
            "yesterday": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "month_to_date": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "same_days_last_month": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "fy_to_date": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "last_fy_same_period": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "top_customers": [], "top_products": [], "data_as_of": None,
        },
        "collections": {
            "receipts_last_7_days": {"total": "NOT_AVAILABLE", "data_as_of": None},
            "aging": {}, "overdue_total_90_plus": "NOT_AVAILABLE", "top_overdue_customers": [], "data_as_of": None,
        },
        "stock": {
            "stock_value": "NOT_AVAILABLE", "stock_value_as_of": None,
            "critical_count": 0, "watch_count": 0, "out_of_stock_count": 0,
            "critical_items": [], "watch_items": [], "out_of_stock_items": [], "negative_stock": [],
        },
        "dispatch": {"as_of_date": None, "rows": [], "exception": "No dispatch data has been received from the stock manager yet."},
        "tenders": {"deadlines_next_7_days": [], "new_gem_leads": []},
        "approvals_and_quotations": {
            "pending_approvals_count": 0, "pending_approvals_top5": [],
            "pending_quotations_count": 0, "pending_quotations_top5": [],
        },
        "data_notes": [],
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = {**base[key], **value}
        else:
            base[key] = value
    return base


class TestPdfGeneration:
    def test_pdf_is_real_valid_multi_page_output(self):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

        report = {"v2": _full_v2_fixture()}
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "30 September 2026, 09:00 AM IST")
        assert pdf_bytes[:5] == b"%PDF-"

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 1

    def test_pdf_contains_the_real_outstanding_figure_with_indian_grouping(self):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = {"v2": _full_v2_fixture(headline={"outstanding_total": 20280671.03})}
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "30 September 2026, 09:00 AM IST")
        reader = PdfReader(io.BytesIO(pdf_bytes))
        full_text = "".join(p.extract_text() for p in reader.pages)
        assert "2,02,80,671" in full_text

    def test_pdf_generation_never_writes_to_any_authoritative_source_file(self):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

        report = {"v2": _full_v2_fixture()}
        # No file path is passed anywhere — output is bytes only.
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "now")
        assert isinstance(pdf_bytes, (bytes, bytearray))

    def test_no_section_is_truncated_with_a_hard_character_cut(self):
        """Owner request, 2026-11-25 — the old shared _data_table()
        truncated every cell to 35 characters; the redesigned PDF must
        show a long customer name in full (wrapped, never cut)."""
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        long_name = "A Very Long Customer Name That Exceeds Thirty Five Characters Easily Pvt Ltd"
        report = {"v2": _full_v2_fixture(collections={"top_overdue_customers": [
            {"client_name": long_name, "overdue_amount": 50000.0, "days_overdue_label": "90-180 days"}
        ], "overdue_total_90_plus": 50000.0})}
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "now")
        full_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert long_name in full_text.replace("\n", " ")


class TestPdfShowsDataAsOfNextToEachFigure:
    """Owner request, 2026-11-20 (carried into the 2026-11-25 redesign):
    a figure that isn't available must say so in plain English with the
    real data date — never a developer word, never a silent zero."""

    def test_rendered_pdf_shows_the_real_not_available_phrasing_with_date(self):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = {"v2": _full_v2_fixture(headline={
            "sales_month_to_date": {"total": "NOT_AVAILABLE", "data_as_of": "2026-10-09"},
        })}
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "20 November 2026, 05:00 PM IST")
        full_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
        # The tile's own narrow column can visually word-wrap this phrase
        # across lines in the extracted text — check the real words are
        # present (not exact contiguous wrapping), never the raw ISO date.
        flat = full_text.replace("\n", " ")
        assert "Not available" in flat
        assert "9 Oct 2026" in flat
        assert "NOT_AVAILABLE" not in full_text
        assert "2026-10-09" not in full_text  # the ISO form never reaches the reader

    def test_shows_the_real_figure_and_date_when_available_not_a_fabricated_placeholder(self):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = {"v2": _full_v2_fixture(headline={"stock_value": 9378258.66, "stock_value_as_of": "2026-11-09T18:55:49+00:00"})}
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "now")
        full_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert "93,78,259" in full_text or "93,78,258" in full_text


class TestEmailBodyHTMLHeadlineAndActions:
    """Owner request, 2026-11-25: the email body is clean HTML (not a
    code block) showing the 6 headline numbers + today's 3 actions,
    plus "Full report attached" — not a dump of every figure in the PDF."""

    def test_html_body_includes_the_six_headline_tiles_and_actions(self, monkeypatch):
        import services.daily_report_service as svc

        captured = {}

        def fake_send_email_with_pdf(to_emails, subject, body, pdf_bytes, filename, body_html):
            captured["body_html"] = body_html
            return {"success": True, "message": "sent"}

        monkeypatch.setattr("report_sender.send_email_with_pdf", fake_send_email_with_pdf)

        report = {"v2": _full_v2_fixture(
            headline={
                "sales_month_to_date": {"total": "NOT_AVAILABLE", "data_as_of": "2026-10-09"},
                "outstanding_total": 20280671.03, "outstanding_data_as_of": "2026-10-09",
            },
            todays_actions=[{"action": "Chase payment from Acme", "why": "Rs 50,000 overdue, 90-180 days."}],
        )}
        svc._send_email(report, b"%PDF-1.4", ["md@example.com"], "2026-11-20")

        html = captured["body_html"]
        assert "<pre" not in html  # never a code block
        assert "Rs 2,02,80,671" in html  # outstanding total, Indian grouping
        assert "Not available (Tally data up to 9 Oct 2026)" in html  # sales month-to-date — honestly unavailable
        assert "Chase payment from Acme" in html
        assert "Full report attached." in html

    def test_plain_text_fallback_never_available_data_is_sentence_case_not_a_developer_word(self, monkeypatch):
        import services.daily_report_service as svc

        captured = {}
        monkeypatch.setattr("report_sender.send_email_with_pdf", lambda *a, **k: captured.setdefault("body_text", a[2]) or {"success": True})

        report = {"v2": _full_v2_fixture(
            headline={"sales_month_to_date": {"total": "NOT_AVAILABLE", "data_as_of": "2026-10-09"}},
            todays_actions=[],
        )}
        svc._send_email(report, b"%PDF-1.4", ["md@example.com"], "2026-11-20")

        body = captured["body_text"]
        assert "NOT_AVAILABLE" not in body
        assert "Not available" in body
        assert "No specific action items stand out today." in body


# ---------------------------------------------------------------------------
# J. Duplicate report prevention and delivery retry behavior
# ---------------------------------------------------------------------------


class TestReportStoreIdempotency:
    def test_upserting_the_same_date_twice_never_duplicates(self, report_store):
        report_store.upsert("2026-09-30", {"report_date": "2026-09-30", "value": 1})
        report_store.upsert("2026-09-30", {"report_date": "2026-09-30", "value": 2})
        assert report_store.get("2026-09-30")["value"] == 2
        assert report_store.list_dates() == ["2026-09-30"]

    def test_get_closing_as_of_never_looks_into_the_future(self, report_store):
        report_store.upsert("2026-09-29", {"outstanding": {"closing_total": 100}})
        report_store.upsert("2026-09-30", {"outstanding": {"closing_total": 200}})
        prior = report_store.get_closing_as_of("2026-09-30")
        assert prior["outstanding"]["closing_total"] == 100  # the 29th, not the 30th itself
        assert report_store.get_closing_as_of("2026-09-29") is None  # nothing before the very first date


class TestDeliveryLogIdempotency:
    def test_a_second_identical_send_is_recognized_as_already_delivered(self, delivery_store):
        delivery_store.record("2026-09-30", "email", ["md@example.com"], "SENT", None, "scheduler")
        assert delivery_store.already_delivered("2026-09-30", "email", ["md@example.com"]) is True

    def test_a_failed_attempt_never_blocks_a_retry(self, delivery_store):
        delivery_store.record("2026-09-30", "email", ["md@example.com"], "FAILED", "SMTP timeout", "scheduler")
        assert delivery_store.already_delivered("2026-09-30", "email", ["md@example.com"]) is False

    def test_recipients_key_is_order_and_case_independent(self):
        assert recipients_key(["A@x.com", "b@x.com"]) == recipients_key(["b@X.com", "a@x.com"])

    def test_a_test_send_and_a_live_send_are_tracked_independently(self, delivery_store):
        delivery_store.record("2026-09-30", "email", ["md@example.com"], "SENT", None, "md1", is_test=True)
        assert delivery_store.already_delivered("2026-09-30", "email", ["md@example.com"], is_test=True) is True
        assert delivery_store.already_delivered("2026-09-30", "email", ["md@example.com"], is_test=False) is False

    def test_a_correction_appends_to_history_never_replaces_it(self, delivery_store):
        delivery_store.record("2026-09-30", "email", ["md@example.com"], "FAILED", "first attempt", "scheduler")
        rec = delivery_store.record("2026-09-30", "email", ["md@example.com"], "SENT", None, "scheduler")
        assert len(rec.history) == 2


# ---------------------------------------------------------------------------
# K. Mocked email/WhatsApp delivery — orchestration level
# ---------------------------------------------------------------------------


class TestDeliveryOrchestration:
    def _setup(self, monkeypatch, tmp_path):
        import services.daily_report_service as svc

        monkeypatch.setattr("agent_core.daily_reporting.opening_balances.get_opening_balance_store", lambda: OpeningBalanceStore(store_dir=tmp_path / "ob"))
        monkeypatch.setattr("agent_core.daily_reporting.report_store.get_daily_report_store", lambda: DailyReportStore(store_dir=tmp_path / "rs"))
        monkeypatch.setattr("agent_core.daily_reporting.config_store.get_daily_report_config_store", lambda: DailyReportConfigStore(store_dir=tmp_path / "cfg"))
        monkeypatch.setattr("agent_core.daily_reporting.delivery_log.get_delivery_log_store", lambda: DeliveryLogStore(store_dir=tmp_path / "dl"))
        # Real bug fix, 2026-11-20 — _freshness_snapshot() no longer
        # calls services.data_ingestion.check_status() at all (it used
        # to check two permanently-absent, pre-Tally-migration Excel
        # files); mock its real replacements instead, at the same
        # "always FRESH" intent this fixture always had.
        monkeypatch.setattr(
            svc,
            "_tally_sync_freshness",
            lambda display_name: {"source_id": display_name.lower().replace(" ", "_"), "display_name": display_name, "status": "FRESH", "data_as_of": "2026-09-30", "last_error": None},
        )
        monkeypatch.setattr(
            svc,
            "_stock_manager_report_freshness",
            lambda: {"source_id": "stock_manager_report", "display_name": "Stock (stock-manager report)", "status": "FRESH", "data_as_of": "2026-09-30", "last_error": None},
        )
        return svc

    def test_send_is_skipped_when_kill_switch_is_active_never_bypassed(self, monkeypatch, tmp_path):
        """Unchanged guarantee: switch ACTIVE and this job NOT allowed ->
        skipped, email never attempted.

        2026-12-13: the stub gained is_job_allowed() because the service
        now asks that instead of reading is_active (the Kill Switch grew a
        per-job allow-list). Returning False here is the no-exception
        case, so this test still asserts exactly what it always did."""
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = True

            def is_job_allowed(self, job_key):
                return False

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        email_spy = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: email_spy.append(1) or {"success": True})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"])
        assert result["status"] == "skipped"
        assert "kill switch" in result["reason"].lower()
        assert email_spy == []  # never even attempted

    def test_send_proceeds_when_the_switch_is_active_but_this_job_is_allowed(self, monkeypatch, tmp_path):
        """The new path, 2026-12-13 (owner request): the 7 PM report runs
        while the switch stays ACTIVE for everything else. Asserted HERE,
        beside the skip case, so the two can never silently diverge."""
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = True

            def is_job_allowed(self, job_key):
                assert job_key == svc.DAILY_REPORT_JOB_KEY
                return True

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        email_spy = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: email_spy.append(1) or {"success": True})

        # is_test=True so the *next* gate (reporting disabled in config)
        # cannot mask the thing under test — this asserts the KILL SWITCH
        # let it through, not that the whole pipeline is enabled.
        result = svc.send_daily_report(
            date(2026, 9, 30), "md", "md1",
            recipients=["x@example.com"], channels=["email"], is_test=True,
        )
        assert result["status"] != "skipped", result
        assert email_spy == [1]  # the allow actually let it through

    def test_send_is_skipped_when_disabled_and_not_a_test(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        email_spy = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: email_spy.append(1) or {"success": True})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"])
        assert result["status"] == "skipped"
        assert email_spy == []

    def test_a_mocked_successful_email_send_is_recorded_as_sent(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: {"success": True, "message": "sent"})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"], is_test=True)
        assert result["status"] == "completed"
        assert result["channels"]["email"]["status"] == "sent"

    def test_a_mocked_failed_email_send_is_recorded_as_failed_never_silently_dropped(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: {"success": False, "message": "SMTP auth failed"})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"], is_test=True)
        assert result["channels"]["email"]["status"] == "failed"
        assert result["channels"]["email"]["detail"] == "SMTP auth failed"

    def test_a_mocked_failed_whatsapp_send_is_recorded_as_failed(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        monkeypatch.setattr(svc, "_send_whatsapp", lambda *a, **k: {"success": False, "message": "Twilio credentials not configured"})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["+911234567890"], channels=["whatsapp"], is_test=True)
        assert result["channels"]["whatsapp"]["status"] == "failed"

    def test_a_repeat_send_for_the_same_date_and_recipients_is_skipped_never_resent(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        send_calls = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: send_calls.append(1) or {"success": True, "message": "sent"})

        svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"], is_test=True)
        svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"], is_test=True)

        assert len(send_calls) == 1  # the real send only happened once


# ---------------------------------------------------------------------------
# K2. Real bug fix, 2026-11-20 — freshness must check REAL sources (Tally
# sync date for outstanding/sales, the stock-manager report store for
# stock), never the two permanently-absent pre-Tally-migration Excel
# files, and genuine staleness must never silently block a real send.
# ---------------------------------------------------------------------------


class TestRealFreshnessSources:
    def test_tally_sync_freshness_fresh_within_a_day(self, monkeypatch):
        import services.daily_report_service as svc
        from datetime import date

        today = date.today().isoformat()
        monkeypatch.setattr("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", lambda: today)
        result = svc._tally_sync_freshness("Outstanding (Tally sync)")
        assert result["status"] == "FRESH"
        assert result["data_as_of"] == today
        assert result["display_name"] == "Outstanding (Tally sync)"

    def test_tally_sync_freshness_stale_between_2_and_7_days(self, monkeypatch):
        import services.daily_report_service as svc
        from datetime import date, timedelta

        old = (date.today() - timedelta(days=5)).isoformat()
        monkeypatch.setattr("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", lambda: old)
        result = svc._tally_sync_freshness("Sales (Tally sync)")
        assert result["status"] == "STALE"
        assert result["data_as_of"] == old

    def test_tally_sync_freshness_failed_past_7_days_but_still_has_a_real_date(self, monkeypatch):
        import services.daily_report_service as svc
        from datetime import date, timedelta

        old = (date.today() - timedelta(days=40)).isoformat()
        monkeypatch.setattr("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", lambda: old)
        result = svc._tally_sync_freshness("Outstanding (Tally sync)")
        assert result["status"] == "FAILED"
        assert result["data_as_of"] == old  # the real date is still disclosed, never dropped

    def test_tally_sync_freshness_never_synced_when_no_voucher_exists(self, monkeypatch):
        import services.daily_report_service as svc

        monkeypatch.setattr("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", lambda: None)
        result = svc._tally_sync_freshness("Outstanding (Tally sync)")
        assert result["status"] == "NEVER_SYNCED"
        assert result["data_as_of"] is None

    def test_stock_manager_report_freshness_fresh_when_ingested_today(self, monkeypatch):
        import services.daily_report_service as svc
        from datetime import date, datetime, timezone

        class FakeStore:
            def get_latest_report(self):
                return {"report_date": date.today(), "ingested_at": datetime.now(timezone.utc).isoformat()}

        monkeypatch.setattr("agent_core.stock_manager_reports.store.get_stock_report_store", lambda: FakeStore())
        result = svc._stock_manager_report_freshness()
        assert result["status"] == "FRESH"
        assert result["data_as_of"] == date.today().isoformat()

    def test_stock_manager_report_freshness_never_synced_when_no_report_exists(self, monkeypatch):
        import services.daily_report_service as svc

        class FakeStore:
            def get_latest_report(self):
                return None

        monkeypatch.setattr("agent_core.stock_manager_reports.store.get_stock_report_store", lambda: FakeStore())
        result = svc._stock_manager_report_freshness()
        assert result["status"] == "NEVER_SYNCED"
        assert result["data_as_of"] is None

    def test_freshness_snapshot_no_longer_references_the_legacy_excel_files(self, monkeypatch):
        import services.daily_report_service as svc
        from datetime import date, datetime, timezone

        monkeypatch.setattr("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", lambda: date.today().isoformat())

        class FakeStore:
            def get_latest_report(self):
                return {"report_date": date.today(), "ingested_at": datetime.now(timezone.utc).isoformat()}

        monkeypatch.setattr("agent_core.stock_manager_reports.store.get_stock_report_store", lambda: FakeStore())
        snapshot = svc._freshness_snapshot()
        display_names = [s["display_name"] for s in snapshot]
        assert not any("xlsx" in d.lower() for d in display_names)
        assert any("tally" in d.lower() for d in display_names)
        assert any("stock-manager" in d.lower() for d in display_names)
        assert all(s["status"] == "FRESH" for s in snapshot)


class TestReportEngineShowsDatedWarningInsteadOfBlocking:
    def test_exception_text_includes_the_real_as_of_date_when_stale(self):
        from agent_core.daily_reporting.report_engine import compute_daily_report
        from datetime import date

        freshness = [{"source_id": "outstanding", "display_name": "Outstanding (Tally sync)", "status": "STALE", "data_as_of": "2026-10-09"}]
        report = compute_daily_report(date(2026, 11, 20), None, None, freshness)
        assert any("2026-10-09" in e for e in report["exceptions"])
        assert any("Data as of 2026-10-09" in e for e in report["exceptions"])

    def test_data_freshness_field_is_keyed_by_display_name(self):
        from agent_core.daily_reporting.report_engine import compute_daily_report
        from datetime import date

        freshness = [
            {"source_id": "outstanding", "display_name": "Outstanding (Tally sync)", "status": "STALE", "data_as_of": "2026-10-09"},
            {"source_id": "stock_manager_report", "display_name": "Stock (stock-manager report)", "status": "FRESH", "data_as_of": "2026-11-20"},
        ]
        report = compute_daily_report(date(2026, 11, 20), None, None, freshness)
        assert report["data_freshness"]["Outstanding (Tally sync)"] == {"status": "STALE", "data_as_of": "2026-10-09"}
        assert report["data_freshness"]["Stock (stock-manager report)"] == {"status": "FRESH", "data_as_of": "2026-11-20"}

    def test_data_freshness_is_empty_dict_with_no_freshness_summary(self):
        from agent_core.daily_reporting.report_engine import compute_daily_report
        from datetime import date

        report = compute_daily_report(date(2026, 11, 20), None, None, None)
        assert report["data_freshness"] == {}


class TestStaleDataNeverSilentlyBlocksARealSend:
    """Owner's own explicit instruction, 2026-11-20: "If a source is
    genuinely stale, still send but show a clear 'data as of <date>'
    warning instead of silently blocking." The old code refused every
    real send whenever any source wasn't fresh — this is the regression
    test for that removed behavior."""

    def _wire_stores(self, monkeypatch, tmp_path, enabled: bool = True):
        import services.daily_report_service as svc

        monkeypatch.setattr("agent_core.daily_reporting.opening_balances.get_opening_balance_store", lambda: OpeningBalanceStore(store_dir=tmp_path / "ob"))
        monkeypatch.setattr("agent_core.daily_reporting.report_store.get_daily_report_store", lambda: DailyReportStore(store_dir=tmp_path / "rs"))
        cfg_store = DailyReportConfigStore(store_dir=tmp_path / "cfg")
        cfg_store.update("md", "test_setup", enabled=enabled, recipient_emails=["placeholder@example.com"])
        monkeypatch.setattr("agent_core.daily_reporting.config_store.get_daily_report_config_store", lambda: cfg_store)
        monkeypatch.setattr("agent_core.daily_reporting.delivery_log.get_delivery_log_store", lambda: DeliveryLogStore(store_dir=tmp_path / "dl"))
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

            def is_job_allowed(self, job_key):
                return True  # switch off -> every job allowed

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        return svc

    def test_a_stale_source_still_sends_with_a_dated_warning_not_a_skip(self, monkeypatch, tmp_path):
        svc = self._wire_stores(monkeypatch, tmp_path)
        monkeypatch.setattr(svc, "_tally_sync_freshness", lambda display_name: {"source_id": "x", "display_name": display_name, "status": "FAILED", "data_as_of": "2026-10-09", "last_error": None})
        monkeypatch.setattr(svc, "_stock_manager_report_freshness", lambda: {"source_id": "stock_manager_report", "display_name": "Stock (stock-manager report)", "status": "FRESH", "data_as_of": "2026-11-20", "last_error": None})
        sent = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: sent.append(1) or {"success": True, "message": "sent"})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"], is_test=False)

        assert result["status"] == "completed"
        assert result["channels"]["email"]["status"] == "sent"
        assert len(sent) == 1  # genuinely attempted the real send — never silently skipped
        assert any("2026-10-09" in e for e in result["report"]["exceptions"])  # the dated warning is present

    def test_real_current_production_freshness_does_not_block_todays_real_send(self, monkeypatch, tmp_path):
        """Owner's own explicit request: "Verify tonight's 7 PM live run
        will send." Deliberately does NOT mock _tally_sync_freshness/
        _stock_manager_report_freshness or the business-data loaders —
        this exercises the REAL current Tally/stock-manager state and
        real current sales/outstanding/stock data (read-only). Only the
        storage layer (tmp_path) and the actual SMTP call are isolated,
        so this can never touch the real data/daily_reporting/ store or
        send a real email."""
        svc = self._wire_stores(monkeypatch, tmp_path)
        sent = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: sent.append(1) or {"success": True, "message": "sent"})

        result = svc.send_daily_report(date.today(), "md", "test_user", recipients=["placeholder@example.com"], channels=["email"], is_test=False)

        assert result["status"] == "completed"
        assert result["channels"]["email"]["status"] == "sent"
        assert len(sent) == 1  # today's real send is never silently skipped by staleness


# ---------------------------------------------------------------------------
# L. RBAC, Kill Switch, config authorization
# ---------------------------------------------------------------------------


class TestRBACAndKillSwitch:
    def test_non_md_cannot_update_config(self, config_store):
        with pytest.raises(UnauthorizedConfigChangeError):
            config_store.update("desk1", "desk1_user", enabled=True)

    def test_config_defaults_to_disabled_and_no_hardcoded_recipients(self, config_store):
        cfg = config_store.get()
        assert cfg.enabled is False
        assert cfg.recipient_emails == []
        assert cfg.whatsapp_recipient is None

    def test_md_can_update_config_and_it_is_audited(self, config_store):
        cfg = config_store.update("md", "md1", enabled=True, recipient_emails=["md@example.com"])
        assert cfg.enabled is True
        assert cfg.recipient_emails == ["md@example.com"]
        assert len(cfg.history) == 1
        assert cfg.history[0]["username"] == "md1"

    def test_daily_report_service_functions_reject_non_md_role(self, monkeypatch, tmp_path):
        import services.daily_report_service as svc

        with pytest.raises(PermissionError):
            svc.compute_and_persist_report(date(2026, 9, 30), "desk1")
        with pytest.raises(PermissionError):
            svc.get_daily_report_status("desk1")
        with pytest.raises(PermissionError):
            svc.send_daily_report(date(2026, 9, 30), "desk1", "desk1_user")
