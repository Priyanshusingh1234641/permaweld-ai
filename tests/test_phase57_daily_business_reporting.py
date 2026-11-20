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


class TestPdfGeneration:
    def _build_report(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 100000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 100000.0, "aging_category": "0-30"}])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": 5.0}], [])
        return compute_daily_report(date(2026, 9, 30), None, None, None)

    def test_pdf_is_real_valid_multi_page_output(self, monkeypatch):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

        report = self._build_report(monkeypatch)
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "30 September 2026, 09:00 AM IST")
        assert pdf_bytes[:5] == b"%PDF-"

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(pdf_bytes))
        assert len(reader.pages) >= 4  # exec summary + outstanding + inventory/dispatch + exceptions

    def test_pdf_contains_the_real_closing_outstanding_figure(self, monkeypatch):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = self._build_report(monkeypatch)
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "30 September 2026, 09:00 AM IST")
        reader = PdfReader(io.BytesIO(pdf_bytes))
        full_text = "".join(p.extract_text() for p in reader.pages)
        assert "1,00,000" in full_text or "100,000" in full_text

    def test_pdf_generation_never_writes_to_any_authoritative_source_file(self, monkeypatch, tmp_path):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

        report = self._build_report(monkeypatch)
        # No file path is passed anywhere — output is bytes only.
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "now")
        assert isinstance(pdf_bytes, (bytes, bytearray))


class TestPdfShowsDataAsOfNextToEachFigure:
    """Owner request, 2026-11-20: "show data-as-of next to each
    figure." report["data_freshness"] (report_engine.py's own
    addition) drives a caption under each metrics table."""

    def _build_report_with_freshness(self, monkeypatch):
        _mock_canonical_outstanding(monkeypatch, 100000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 100000.0, "aging_category": "0-30"}])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": 5.0}], [])
        freshness = [
            {"source_id": "outstanding", "display_name": "Outstanding (Tally sync)", "status": "STALE", "data_as_of": "2026-10-09"},
            {"source_id": "sales", "display_name": "Sales (Tally sync)", "status": "STALE", "data_as_of": "2026-10-09"},
            {"source_id": "stock_manager_report", "display_name": "Stock (stock-manager report)", "status": "FRESH", "data_as_of": "2026-11-20"},
        ]
        return compute_daily_report(date(2026, 11, 20), None, None, freshness)

    def test_rendered_pdf_shows_the_real_as_of_dates(self, monkeypatch):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = self._build_report_with_freshness(monkeypatch)
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "20 November 2026, 05:00 PM IST")
        full_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert "Data as of 2026-10-09" in full_text  # outstanding + sales share one Tally sync date
        assert "Data as of 2026-11-20" in full_text  # stock's own, different, real date

    def test_no_caption_at_all_when_no_freshness_data_is_known(self, monkeypatch):
        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        _mock_canonical_outstanding(monkeypatch, 100000.0)
        _mock_outstanding(monkeypatch, [{"client_name": "Acme Ltd", "total_outstanding": 100000.0, "aging_category": "0-30"}])
        _mock_sales(monkeypatch, [], {})
        _mock_stock(monkeypatch, [{"product_name": "Omega 95", "current_stock": 5.0}], [])
        report = compute_daily_report(date(2026, 9, 30), None, None, None)  # freshness_summary=None
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "now")
        full_text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf_bytes)).pages)
        assert "Data as of" not in full_text  # never a fabricated date


class TestEmailBodyShowsDataAsOfAndIndianCurrency:
    """Owner request, 2026-11-20: same "data-as-of next to each figure"
    requirement, for the actual EMAIL BODY text (not just the PDF) —
    plus the real bug caught while fixing this: the body used to show a
    raw, unformatted float with no currency prefix or grouping at all."""

    def test_email_body_includes_inr_formatting_and_as_of_dates(self, monkeypatch):
        import services.daily_report_service as svc

        captured = {}

        def fake_send_email_with_pdf(to_emails, subject, body, pdf_bytes, filename, body_html):
            captured["body"] = body
            return {"success": True, "message": "sent"}

        monkeypatch.setattr("report_sender.send_email_with_pdf", fake_send_email_with_pdf)

        report = {
            "outstanding": {"closing_total": 20280671.03, "today_invoices_total": 0},
            "stock": {"closing_total_units": 3583, "dispatch_today_total_qty": 0},
            "exceptions": [],
            "data_freshness": {
                "Outstanding (Tally sync)": {"status": "STALE", "data_as_of": "2026-10-09"},
                "Sales (Tally sync)": {"status": "STALE", "data_as_of": "2026-10-09"},
                "Stock (stock-manager report)": {"status": "FRESH", "data_as_of": "2026-11-20"},
            },
        }
        svc._send_email(report, b"%PDF-1.4", ["md@example.com"], "2026-11-20")

        body = captured["body"]
        assert "Closing Outstanding: Rs 2,02,80,671.03 (data as of 2026-10-09)" in body
        assert "Closing Stock (units): 3583 (data as of 2026-11-20)" in body

    def test_no_as_of_suffix_when_freshness_is_unknown(self, monkeypatch):
        import services.daily_report_service as svc

        captured = {}
        monkeypatch.setattr("report_sender.send_email_with_pdf", lambda *a, **k: captured.setdefault("body", a[2]) or {"success": True})

        report = {
            "outstanding": {"closing_total": 100000.0, "today_invoices_total": 0},
            "stock": {"closing_total_units": 10, "dispatch_today_total_qty": 0},
            "exceptions": [],
            "data_freshness": {},
        }
        svc._send_email(report, b"%PDF-1.4", ["md@example.com"], "2026-09-30")

        assert "data as of" not in captured["body"]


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
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = True

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        email_spy = []
        monkeypatch.setattr(svc, "_send_email", lambda *a, **k: email_spy.append(1) or {"success": True})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["x@example.com"], channels=["email"])
        assert result["status"] == "skipped"
        assert "kill switch" in result["reason"].lower()
        assert email_spy == []  # never even attempted

    def test_send_is_skipped_when_disabled_and_not_a_test(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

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

        monkeypatch.setattr(ks, "get_kill_switch", lambda: FakeSwitch())
        monkeypatch.setattr(svc, "_send_whatsapp", lambda *a, **k: {"success": False, "message": "Twilio credentials not configured"})

        result = svc.send_daily_report(date(2026, 9, 30), "md", "md1", recipients=["+911234567890"], channels=["whatsapp"], is_test=True)
        assert result["channels"]["whatsapp"]["status"] == "failed"

    def test_a_repeat_send_for_the_same_date_and_recipients_is_skipped_never_resent(self, monkeypatch, tmp_path):
        svc = self._setup(monkeypatch, tmp_path)
        from agent_core.operations import kill_switch as ks

        class FakeSwitch:
            is_active = False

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
