"""Daily Business Report redesign (2026-11-25 owner request) —
agent_core.daily_reporting.report_engine_v2.

All tests mock the real loaders this module reuses — never real
production data files/stores. Follows the same monkeypatch-the-source-
module convention tests/test_phase57_daily_business_reporting.py already
established.
"""
from __future__ import annotations

import sys
from datetime import date
from types import SimpleNamespace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from agent_core.daily_reporting import report_engine_v2 as v2  # noqa: E402


class _FakeStore:
    def __init__(self, records_by_entity: dict[str, list[dict]] | None = None, run_at_by_entity: dict[str, str] | None = None):
        self._records_by_entity = records_by_entity or {}
        self._run_at_by_entity = run_at_by_entity or {}

    def list_all(self, entity_type: str) -> list[dict]:
        return [{"data": d} for d in self._records_by_entity.get(entity_type, [])]

    def last_run_at_for(self, entity_type: str) -> str | None:
        return self._run_at_by_entity.get(entity_type)


def _mock_store(monkeypatch, records_by_entity: dict[str, list[dict]] | None = None, run_at_by_entity: dict[str, str] | None = None):
    import agent_core.tally_history.store as store_module

    fake = _FakeStore(records_by_entity, run_at_by_entity)
    monkeypatch.setattr(store_module, "get_tally_historical_store", lambda: fake)
    return fake


def _mock_data_as_of(monkeypatch, value: str | None):
    import agent_core.tally_history.data_as_of as data_as_of_module

    monkeypatch.setattr(data_as_of_module, "get_tally_data_as_of_date", lambda: value)


def _mock_sales_detail_lines(monkeypatch, rows: list[dict]):
    import agent_core.analytics_store.loaders as loaders_module

    monkeypatch.setattr(loaders_module, "load_sales_detail_lines", lambda: (rows, {}))


# ---------------------------------------------------------------------------
# Period helpers
# ---------------------------------------------------------------------------


class TestFYHelpers:
    def test_fy_start_is_april_1_of_the_same_year_when_month_is_april_or_later(self):
        assert v2._fy_start(date(2026, 11, 25)) == date(2026, 4, 1)

    def test_fy_start_is_april_1_of_the_previous_year_when_month_is_before_april(self):
        assert v2._fy_start(date(2026, 2, 10)) == date(2025, 4, 1)

    def test_shift_one_year_back_handles_feb_29_with_no_leap_year(self):
        assert v2._shift_one_year_back(date(2028, 2, 29)) == date(2027, 2, 28)


class TestMaxRecordDate:
    def test_returns_the_latest_real_date(self):
        rows = [{"date": "2026-10-05"}, {"date": "2026-09-01"}, {"date": "2026-10-09"}]
        assert v2._max_record_date(rows) == date(2026, 10, 9)

    def test_returns_none_for_no_rows(self):
        assert v2._max_record_date([]) is None

    def test_ignores_unparseable_dates(self):
        assert v2._max_record_date([{"date": "not-a-date"}]) is None


class TestPeriodFigure:
    """The exact bug found and fixed while building this module: a
    cross-entity shared as-of date can be newer than one specific
    entity's own real latest record, which would silently report a
    fabricated zero for a period that entity hasn't actually synced."""

    def test_not_available_when_this_entitys_own_data_is_behind_the_period(self):
        rows = [{"date": "2026-10-05", "amount": 500.0}]
        fig = v2._period_figure(rows, date(2026, 11, 1), date(2026, 11, 25), entity_as_of=date(2026, 10, 5), display_as_of="2026-10-09")
        assert fig == {"total": "NOT_AVAILABLE", "count": 0, "data_as_of": "2026-10-09"}

    def test_real_partial_period_sum_when_entity_as_of_falls_inside_the_period(self):
        # entity_as_of is itself the real max row date (how every real
        # caller derives it via _max_record_date) — no row exists past it.
        rows = [{"date": "2026-10-02", "amount": 100.0}, {"date": "2026-10-05", "amount": 50.0}]
        fig = v2._period_figure(rows, date(2026, 10, 1), date(2026, 10, 25), entity_as_of=date(2026, 10, 5), display_as_of="2026-10-09")
        assert fig["total"] == 150.0
        assert fig["count"] == 2
        assert fig["data_as_of"] == "2026-10-09"  # the shared display date, not the entity-specific one

    def test_not_available_when_entity_as_of_is_none(self):
        fig = v2._period_figure([], date(2026, 11, 1), date(2026, 11, 25), entity_as_of=None, display_as_of=None)
        assert fig["total"] == "NOT_AVAILABLE"


# ---------------------------------------------------------------------------
# Sales section
# ---------------------------------------------------------------------------


class TestSalesSection:
    def test_month_to_date_not_available_when_no_sales_in_the_current_month(self, monkeypatch):
        _mock_store(monkeypatch, {"sales": [{"date": "2026-10-05", "amount": 1000.0, "party": "Acme"}]})
        _mock_data_as_of(monkeypatch, "2026-10-09")
        _mock_sales_detail_lines(monkeypatch, [])

        section = v2.compute_sales_section(date(2026, 11, 25))
        assert section["month_to_date"]["total"] == "NOT_AVAILABLE"

    def test_top_customers_ranked_by_amount_within_the_current_month(self, monkeypatch):
        _mock_store(monkeypatch, {"sales": [
            {"date": "2026-11-02", "amount": 1000.0, "party": "Acme"},
            {"date": "2026-11-05", "amount": 5000.0, "party": "Bharat Steel"},
            {"date": "2026-11-10", "amount": 500.0, "party": "Acme"},
        ]})
        _mock_data_as_of(monkeypatch, "2026-11-20")
        _mock_sales_detail_lines(monkeypatch, [])

        section = v2.compute_sales_section(date(2026, 11, 25))
        assert section["top_customers"][0] == {"name": "Bharat Steel", "amount": 5000.0}
        assert section["top_customers"][1] == {"name": "Acme", "amount": 1500.0}

    def test_top_products_from_sales_detail_lines_within_the_current_month(self, monkeypatch):
        _mock_store(monkeypatch, {"sales": []})
        _mock_data_as_of(monkeypatch, "2026-11-20")
        _mock_sales_detail_lines(monkeypatch, [
            {"date": "2026-11-03", "amount": 2000.0, "stock_item_name": "OMEGA 77"},
            {"date": "2026-11-04", "amount": 3000.0, "stock_item_name": "OMEGA 77"},
        ])

        section = v2.compute_sales_section(date(2026, 11, 25))
        assert section["top_products"] == [{"name": "OMEGA 77", "amount": 5000.0}]


# ---------------------------------------------------------------------------
# Outstanding total
# ---------------------------------------------------------------------------


class TestOutstandingTotal:
    def test_real_total_from_the_canonical_source(self, monkeypatch):
        import smart_accounts as sa

        monkeypatch.setattr(sa, "calculate_outstanding_analysis", lambda: {"total_outstanding": 160000.0, "source": "tally_balance_sheet_group"})
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_outstanding_total(date(2026, 11, 25))
        # Updated 2026-12-07: this section now also carries the headline
        # source label, the reconciling line and the bill-wise total, so
        # the daily report never prints the headline figure alone (owner
        # instruction). Asserting the fields under test rather than an
        # exact dict, which would break on every honest addition.
        assert result["total"] == 160000.0
        assert result["data_as_of"] == "2026-10-09"
        assert result["source"] == "tally_balance_sheet_group"
        assert "reconciling_line" in result

    def test_not_available_never_zero_when_the_canonical_source_has_no_figure(self, monkeypatch):
        import smart_accounts as sa

        monkeypatch.setattr(sa, "calculate_outstanding_analysis", lambda: {"total_outstanding": None})
        _mock_data_as_of(monkeypatch, None)

        result = v2.compute_outstanding_total(date(2026, 11, 25))
        assert result["total"] == "NOT_AVAILABLE"


# ---------------------------------------------------------------------------
# Ageing + overdue
# ---------------------------------------------------------------------------


class TestAgeingAndOverdue:
    """Repointed 2026-12-08. compute_ageing_and_overdue() used to read
    utils.outstanding_loader.load_outstanding(), which sums the
    append-only snapshot store across EVERY sync run and EVERY company.
    Live, that made the daily report's ageing buckets total
    Rs 3,84,97,946.31 against a true bill-register total of
    Rs 1,23,89,053.08 — a Rs 2.61 crore overstatement in the report that
    goes to Sir. It now reads the same snapshot-correct source
    (agent_core.tally_history.bills_current) as the Outstanding page and
    PermaBot, so the three can never disagree again.

    These cases are the originals, re-expressed against that source."""

    @staticmethod
    def _snapshot(monkeypatch, buckets, parties):
        import agent_core.tally_history.bills_current as bc

        snap = SimpleNamespace(
            available=True,
            reason=None,
            buckets=lambda: buckets,
            by_party=lambda: parties,
        )
        monkeypatch.setattr(bc, "current_receivables", lambda *a, **k: snap)

    def test_overdue_total_sums_only_the_90_plus_buckets(self, monkeypatch):
        self._snapshot(
            monkeypatch,
            {"days_0_30": 100.0, "days_30_60": 0.0, "days_60_90": 0.0, "days_90_180": 200.0, "days_180_360": 0.0, "days_360_plus": 0.0},
            [{"party": "Acme", "days_90_180": 200.0, "days_180_360": 0.0, "days_360_plus": 0.0}],
        )
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_ageing_and_overdue(date(2026, 11, 25))
        assert result["overdue_total_90_plus"] == 200.0
        assert result["aging"]["0-30 days"] == 100.0

    def test_the_bucket_total_is_exposed_so_it_can_be_reconciled(self, monkeypatch):
        # New 2026-12-08 — this is the field that caught the bug above.
        self._snapshot(
            monkeypatch,
            {"days_0_30": 100.0, "days_30_60": 50.0, "days_60_90": 0.0, "days_90_180": 200.0, "days_180_360": 0.0, "days_360_plus": 0.0},
            [],
        )
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_ageing_and_overdue(date(2026, 11, 25))
        assert result["aging_total"] == 350.0
        assert result["aging_total"] == sum(result["aging"].values())

    def test_top_overdue_customers_ranked_by_overdue_amount_with_the_worst_bucket_label(self, monkeypatch):
        self._snapshot(
            monkeypatch,
            {"days_0_30": 0.0, "days_30_60": 0.0, "days_60_90": 0.0, "days_90_180": 100.0, "days_180_360": 0.0, "days_360_plus": 5000.0},
            [
                {"party": "Small Overdue Co", "days_90_180": 100.0, "days_180_360": 0.0, "days_360_plus": 0.0},
                {"party": "Big Old Overdue Co", "days_90_180": 0.0, "days_180_360": 0.0, "days_360_plus": 5000.0},
                {"party": "Not Overdue Co", "days_90_180": 0.0, "days_180_360": 0.0, "days_360_plus": 0.0},
            ],
        )
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_ageing_and_overdue(date(2026, 11, 25))
        names = [c["client_name"] for c in result["top_overdue_customers"]]
        assert names == ["Big Old Overdue Co", "Small Overdue Co"]  # ranked by amount, non-overdue excluded
        assert result["top_overdue_customers"][0]["days_overdue_label"] == "360+ days"

    def test_the_shortlist_is_capped_at_five_with_the_real_count_kept(self, monkeypatch):
        # Owner requirement, 2026-12-08: two pages for Sir.
        parties = [
            {"party": f"Co {i}", "days_90_180": float(100 - i), "days_180_360": 0.0, "days_360_plus": 0.0}
            for i in range(9)
        ]
        self._snapshot(
            monkeypatch,
            {"days_0_30": 0.0, "days_30_60": 0.0, "days_60_90": 0.0, "days_90_180": 1.0, "days_180_360": 0.0, "days_360_plus": 0.0},
            parties,
        )
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_ageing_and_overdue(date(2026, 11, 25))
        assert len(result["top_overdue_customers"]) == 5
        assert result["overdue_party_count"] == 9
        assert result["overdue_parties_not_shown"] == 4

    def test_not_available_when_the_bill_wise_register_has_no_rows(self, monkeypatch):
        import agent_core.tally_history.bills_current as bc

        monkeypatch.setattr(
            bc, "current_receivables",
            lambda *a, **k: SimpleNamespace(available=False, reason="no snapshot on file", buckets=dict, by_party=list),
        )
        _mock_data_as_of(monkeypatch, "2026-10-09")

        result = v2.compute_ageing_and_overdue(date(2026, 11, 25))
        assert result["overdue_total_90_plus"] == "NOT_AVAILABLE"
        assert result["top_overdue_customers"] == []


# ---------------------------------------------------------------------------
# Stock section
# ---------------------------------------------------------------------------


class TestStockSection:
    def test_value_counts_and_items_assembled_from_smart_stock_and_stock_summary(self, monkeypatch):
        import agent_core.stock_intelligence.smart_stock_calculator as ssc
        import agent_core.tally_history.stock_summary as stock_summary_module

        monkeypatch.setattr(stock_summary_module, "build_stock_summary_from_store", lambda: {
            "physical_total_value": 9378258.66,
            "negative_stock_items": [{"product_name": "Widget", "current_stock": -3.0}],
        })
        monkeypatch.setattr(ssc, "build_smart_stock_plan_from_store", lambda: {
            "status": "OK",
            "data_as_of": "2026-10-09",
            "out_of_stock_count": 1,
            "bucket_counts": {"critical": 2, "watch": 1},
            "items": [
                # distinct_sale_days_in_window added 2026-12-08: only items
                # with real demand in the last 90 days reach the critical
                # list now (owner requirement). These three all move.
                {"product_name": "A", "status": "OUT_OF_STOCK", "current_stock": 0.0, "days_of_cover": 0.0, "reorder_qty": None, "distinct_sale_days_in_window": 4},
                {"product_name": "B", "status": "CRITICAL", "current_stock": 2.0, "days_of_cover": 1.5, "reorder_qty": 20.0, "distinct_sale_days_in_window": 6},
                {"product_name": "C", "status": "WATCH", "current_stock": 5.0, "days_of_cover": 6.0, "reorder_qty": 10.0, "distinct_sale_days_in_window": 2},
            ],
        })
        _mock_store(monkeypatch, run_at_by_entity={"stock_item_current": "2026-11-09T18:55:49+00:00"})

        result = v2.compute_stock_section()
        assert result["stock_value"] == 9378258.66
        assert result["stock_value_as_of"] == "2026-11-09T18:55:49+00:00"
        # Changed 2026-12-13 (owner report): "critical" now means what
        # the report's own list means -- zero stock OR <= 3 days of
        # cover, with demand -- so A (OUT_OF_STOCK) and B (CRITICAL) both
        # count. The headline said "1 Critical stock item" over a list of
        # 14 before this. `low_cover_count` keeps the narrower figure.
        assert result["critical_count"] == 2
        assert result["low_cover_count"] == 1  # only B has stock at all
        assert result["watch_count"] == 1
        assert result["out_of_stock_count"] == 1
        assert result["critical_count"] == result["action_items_total"]
        assert [i["product_name"] for i in result["critical_items"]] == ["B"]
        assert [i["product_name"] for i in result["watch_items"]] == ["C"]
        assert [i["product_name"] for i in result["out_of_stock_items"]] == ["A"]
        assert result["negative_stock"] == [{"product_name": "Widget", "current_stock": -3.0}]

    def test_honest_failure_when_smart_stock_itself_is_unavailable(self, monkeypatch):
        import agent_core.stock_intelligence.smart_stock_calculator as ssc
        import agent_core.tally_history.stock_summary as stock_summary_module

        monkeypatch.setattr(stock_summary_module, "build_stock_summary_from_store", lambda: {"physical_total_value": 0.0, "negative_stock_items": []})
        monkeypatch.setattr(ssc, "build_smart_stock_plan_from_store", lambda: {"status": "DATA_NOT_AVAILABLE", "reason": "no Tally data-as-of date available"})
        _mock_store(monkeypatch)

        result = v2.compute_stock_section()
        assert result["critical_count"] == "NOT_AVAILABLE"
        assert result["low_cover_count"] == "NOT_AVAILABLE"
        assert "exception" in result


# ---------------------------------------------------------------------------
# Dispatch section
# ---------------------------------------------------------------------------


class TestDispatchSection:
    def test_uses_the_most_recent_available_dispatch_day_not_todays_date(self, monkeypatch):
        import agent_core.stock_manager_reports.dispatch_store as dispatch_store_module

        class _FakeDispatchStore:
            def list_all(self):
                return [
                    {"inv_date": "2026-11-20", "inv_no": "O-1", "customer": "Acme", "destination": "Hyderabad",
                     "qty_raw": "20 Kgs", "line_items": [{"product_text": "Omega 77", "qty_text": "20 Kgs"}],
                     "transporter": "VRL", "lr_no": "123"},
                    {"inv_date": "2026-11-18", "inv_no": "O-0", "customer": "Old Co", "destination": "Chennai",
                     "qty_raw": "5 Kgs", "line_items": [], "transporter": None, "lr_no": None},
                ]

        monkeypatch.setattr(dispatch_store_module, "get_dispatch_store", lambda: _FakeDispatchStore())

        result = v2.compute_dispatch_section()
        assert result["as_of_date"] == "2026-11-20"
        assert len(result["rows"]) == 1
        assert result["rows"][0]["customer"] == "Acme"
        assert result["rows"][0]["items"] == "Omega 77 (20 Kgs)"

    def test_honest_exception_when_no_dispatch_data_exists_at_all(self, monkeypatch):
        import agent_core.stock_manager_reports.dispatch_store as dispatch_store_module

        class _EmptyDispatchStore:
            def list_all(self):
                return []

        monkeypatch.setattr(dispatch_store_module, "get_dispatch_store", lambda: _EmptyDispatchStore())

        result = v2.compute_dispatch_section()
        assert result["as_of_date"] is None
        assert result["rows"] == []
        assert "exception" in result


# ---------------------------------------------------------------------------
# Today's 3 actions
# ---------------------------------------------------------------------------


class TestTodaysActions:
    def test_picks_at_most_one_action_per_category_capped_at_3(self):
        ageing = {"top_overdue_customers": [{"client_name": "Acme", "overdue_amount": 50000.0, "days_overdue_label": "90-180 days"}]}
        stock = {"out_of_stock_items": [{"product_name": "Widget", "days_of_cover": 0.0}], "critical_items": [{"product_name": "Gadget", "days_of_cover": 2.0}]}
        tenders = {"deadlines_next_7_days": [{"buyer": "NTPC", "deadline_label": "Bid submission", "days_remaining": 3}]}

        actions = v2.compute_todays_actions(ageing, stock, tenders)
        assert len(actions) == 3
        assert actions[0]["action"] == "Chase payment from Acme"
        assert actions[1]["action"] == "Reorder Widget"
        assert actions[2]["action"] == "Tender deadline: NTPC"

    def test_empty_when_no_category_has_anything_actionable(self):
        actions = v2.compute_todays_actions({"top_overdue_customers": []}, {"out_of_stock_items": [], "critical_items": []}, {"deadlines_next_7_days": []})
        assert actions == []


# ---------------------------------------------------------------------------
# Data notes
# ---------------------------------------------------------------------------


def _mock_tally_connection(monkeypatch, result: dict):
    import agent_core.data_accuracy.service as data_accuracy_module

    monkeypatch.setattr(data_accuracy_module, "check_tally_connection", lambda: result)


class TestDataNotes:
    def test_plain_english_notes_with_real_dates(self, monkeypatch):
        _mock_tally_connection(monkeypatch, {"status": "OK"})
        notes = v2.compute_data_notes(
            sales={"data_as_of": "2026-10-09"},
            stock={"stock_value_as_of": "2026-11-09T18:55:49+00:00"},
            dispatch={"as_of_date": "2026-11-24"},
        )
        assert notes == [
            "Sales and outstanding: Tally data up to 2026-10-09.",
            "Stock value: Tally stock data refreshed on 2026-11-09.",
            "Dispatch: stock manager's report of 2026-11-24.",
        ]

    def test_dispatch_exception_shown_when_no_dispatch_date_exists(self, monkeypatch):
        _mock_tally_connection(monkeypatch, {"status": "OK"})
        notes = v2.compute_data_notes(sales={}, stock={}, dispatch={"as_of_date": None, "exception": "No dispatch data has been received from the stock manager yet."})
        assert notes == ["Dispatch: No dispatch data has been received from the stock manager yet."]

    def test_non_default_company_open_is_surfaced_as_a_note(self, monkeypatch):
        # Real bug fix, 2026-12-06 — the 7 PM report must never imply
        # today's figures are current without surfacing an unexpected
        # (even if valid) Tally company.
        _mock_tally_connection(monkeypatch, {
            "status": "NON_DEFAULT_COMPANY_OPEN",
            "message": "NON_DEFAULT_COMPANY_OPEN: Tally is open as X, not the configured default Y.",
        })
        notes = v2.compute_data_notes(sales={}, stock={}, dispatch={})
        assert notes == ["NON_DEFAULT_COMPANY_OPEN: Tally is open as X, not the configured default Y."]

    def test_company_mismatch_is_surfaced_as_a_note(self, monkeypatch):
        _mock_tally_connection(monkeypatch, {
            "status": "COMPANY_MISMATCH",
            "message": "Tally: wrong company open (configured ['Y'], Tally answered 'Z')",
        })
        notes = v2.compute_data_notes(sales={}, stock={}, dispatch={})
        assert notes == ["Tally: wrong company open (configured ['Y'], Tally answered 'Z')"]

    def test_tally_unavailable_is_not_surfaced_as_a_note(self, monkeypatch):
        # Routine (Tally closed outside office hours) — not actionable,
        # same convention as ingestion.py's own TALLY_UNAVAILABLE handling.
        _mock_tally_connection(monkeypatch, {"status": "TALLY_UNAVAILABLE"})
        notes = v2.compute_data_notes(sales={}, stock={}, dispatch={})
        assert notes == []

    def test_a_failed_company_check_never_breaks_report_generation(self, monkeypatch):
        import agent_core.data_accuracy.service as data_accuracy_module

        def _raise():
            raise RuntimeError("boom")

        monkeypatch.setattr(data_accuracy_module, "check_tally_connection", _raise)
        notes = v2.compute_data_notes(sales={}, stock={}, dispatch={})
        assert notes == []
