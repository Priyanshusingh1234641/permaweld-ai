"""The 2026-11-26 Daily Business Report went to Sir with six problems.
These are the rules that stop each of them coming back.

Owner review, 2026-12-08. Every test here is hermetic: pure functions
fed fixture dicts, no Tally, no store, no network, no file writes.
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

import pytest

# Same two-entry path setup every other test touching fastapi_service
# uses (FastAPI runs with cwd=fastapi_service/, so `services.*` is a
# top-level package there).
REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "fastapi_service")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.daily_reporting import report_engine_v2 as v2  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Stale data must be a banner at the TOP, not a footnote
# ---------------------------------------------------------------------------


def _sources(sales=None, outstanding=None, stock=None, dispatch=None):
    return (
        {"data_as_of": sales},
        {"data_as_of": outstanding},
        {"stock_value_as_of": stock},
        {"as_of_date": dispatch},
    )


class TestTheStaleDataBanner:
    def test_a_source_older_than_one_day_makes_the_report_stale(self):
        s, o, st, d = _sources("2026-10-05", "2026-12-08", "2026-12-08", "2026-12-08")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 12, 8))
        assert f["is_stale"] is True
        assert "Sales" in f["stale_sources"]

    def test_the_banner_names_the_source_and_the_date_it_actually_runs_to(self):
        # The 2026-11-26 report's real failure: 52-day-old sales data,
        # with the date disclosed only in a note below the figures.
        s, o, st, d = _sources("2026-10-05", "2026-11-26", "2026-11-26", "2026-11-25")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 11, 26))
        joined = " ".join(f["banner_lines"])
        assert "2026-10-05" in joined
        assert "52 days old" in joined

    def test_everything_current_is_not_flagged(self):
        s, o, st, d = _sources("2026-12-08", "2026-12-08", "2026-12-08", "2026-12-08")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 12, 8))
        assert f["is_stale"] is False
        assert f["banner_lines"] == []

    def test_exactly_one_day_old_is_still_acceptable(self):
        # Yesterday's sync is normal; the threshold is "older than 1 day".
        s, o, st, d = _sources("2026-12-07", "2026-12-07", "2026-12-07", "2026-12-07")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 12, 8))
        assert f["is_stale"] is False

    def test_a_source_with_no_date_at_all_counts_as_stale(self):
        # An undated figure is not evidence of freshness — it must never
        # pass silently as current.
        s, o, st, d = _sources(None, "2026-12-08", "2026-12-08", "2026-12-08")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 12, 8))
        assert f["is_stale"] is True
        assert "Sales" in f["stale_sources"]
        assert "no data received" in " ".join(f["banner_lines"])

    def test_the_banner_title_counts_the_stale_sources(self):
        s, o, st, d = _sources("2026-10-05", "2026-10-05", "2026-12-08", "2026-12-08")
        f = v2.compute_data_freshness(s, o, st, d, date(2026, 12, 8))
        assert "2 of 4" in f["banner_title"]


class TestAStaleThingIsSaidOnce:
    """Requirement 5 — if data is missing, say it once, clearly."""

    def test_a_stale_source_is_not_repeated_in_the_footer_notes(self):
        sales = {"data_as_of": "2026-10-05"}
        stock = {"stock_value_as_of": "2026-12-08T00:00:00"}
        dispatch = {"as_of_date": "2026-10-01"}
        freshness = v2.compute_data_freshness(sales, {"data_as_of": "2026-10-05"}, stock, dispatch, date(2026, 12, 8))
        notes = v2.compute_data_notes(sales, stock, dispatch, freshness)
        joined = " ".join(notes)
        assert "2026-10-05" not in joined, "the banner already says this"
        assert "2026-10-01" not in joined, "the banner already says this"

    def test_a_current_source_still_gets_its_note(self):
        sales = {"data_as_of": "2026-12-08"}
        stock = {"stock_value_as_of": "2026-12-08T00:00:00"}
        dispatch = {"as_of_date": "2026-12-08"}
        freshness = v2.compute_data_freshness(sales, {"data_as_of": "2026-12-08"}, stock, dispatch, date(2026, 12, 8))
        notes = v2.compute_data_notes(sales, stock, dispatch, freshness)
        assert any("2026-12-08" in n for n in notes)

    def test_callers_that_do_not_pass_freshness_still_work(self):
        # Backwards compatible on purpose — existing callers/tests pass 3 args.
        notes = v2.compute_data_notes({"data_as_of": "2026-12-08"}, {}, {})
        assert any("2026-12-08" in n for n in notes)


# ---------------------------------------------------------------------------
# 2. Outstanding must reconcile against the ageing buckets
# ---------------------------------------------------------------------------


class TestOutstandingReconciles:
    def test_buckets_matching_the_bill_register_is_reported_as_matching(self):
        rec = v2.reconcile_outstanding(
            {"total": 12296036.68, "bill_wise_total": 12389053.08, "headline_source_label": "Tally Balance Sheet ledger balance"},
            {"aging_total": 12389053.08},
        )
        assert rec["buckets_match_bill_wise"] is True
        assert rec["buckets_vs_bill_wise_difference"] == 0.0

    def test_buckets_that_do_not_add_up_are_caught(self):
        # This is the REAL bug this check found on 2026-12-08: the daily
        # report's ageing buckets totalled Rs 3,84,97,946.31 against a
        # bill register of Rs 1,23,89,053.08, because it read the
        # append-only snapshot store across every run and company.
        rec = v2.reconcile_outstanding(
            {"total": 12296036.68, "bill_wise_total": 12389053.08},
            {"aging_total": 38497946.31},
        )
        assert rec["buckets_match_bill_wise"] is False
        assert rec["buckets_vs_bill_wise_difference"] == pytest.approx(26108893.23, abs=0.01)

    def test_the_headline_is_the_ledger_balance_and_says_so(self):
        rec = v2.reconcile_outstanding(
            {"total": 12296036.68, "bill_wise_total": 12389053.08, "headline_source_label": "Tally Balance Sheet ledger balance"},
            {"aging_total": 12389053.08},
        )
        assert rec["headline_total"] == 12296036.68
        assert rec["headline_source_label"] == "Tally Balance Sheet ledger balance"

    def test_both_totals_are_carried_when_they_differ(self):
        rec = v2.reconcile_outstanding(
            {"total": 1762601.65, "bill_wise_total": 8858383.32},
            {"aging_total": 8858383.32},
        )
        assert rec["headline_differs_from_bill_wise"] is True
        assert rec["bill_wise_total"] == 8858383.32
        assert rec["headline_total"] == 1762601.65
        assert "ledger balance" in " ".join(rec["summary_lines"]).lower()

    def test_the_reconcile_text_is_exactly_two_short_lines(self):
        """Owner requirement, 2026-12-13. This block used to emit three
        paragraphs (a reconciling line, a headline-vs-register sentence,
        and a four-line explanation) for one relationship."""
        rec = v2.reconcile_outstanding(
            {"total": 1762601.65, "bill_wise_total": 8858383.32},
            {"aging_total": 8858383.32},
        )
        assert len(rec["summary_lines"]) == 2
        for line in rec["summary_lines"]:
            assert len(line) <= 180, line

    def test_the_reconcile_text_points_at_the_buckets_above_it_not_below(self):
        """Owner report, 2026-12-13: it said "the ageing buckets below"
        about the table the PDF prints directly ABOVE it."""
        rec = v2.reconcile_outstanding(
            {"total": 1762601.65, "bill_wise_total": 8858383.32},
            {"aging_total": 8858383.32},
        )
        text = " ".join(rec["summary_lines"]).lower()
        assert "buckets above" in text
        assert "below" not in text

    def test_the_reconcile_text_is_indian_grouped_never_western(self):
        rec = v2.reconcile_outstanding(
            {"total": 1762601.65, "bill_wise_total": 8858383.32},
            {"aging_total": 8858383.32},
        )
        text = " ".join(rec["summary_lines"])
        assert "Rs 88,58,383.32" in text
        assert "Rs 17,62,601.65" in text
        assert "Rs 70,95,781.67" in text  # the difference, also grouped
        assert re.search(r"Rs \d{1,2},\d{3},\d{3}(?!\d)", text) is None

    def test_no_explanation_is_invented_when_they_agree(self):
        rec = v2.reconcile_outstanding({"total": 100.0, "bill_wise_total": 100.0}, {"aging_total": 100.0})
        assert rec["headline_differs_from_bill_wise"] is False
        assert "summary_lines" not in rec

    def test_a_missing_figure_is_never_guessed(self):
        rec = v2.reconcile_outstanding({"total": v2.NOT_AVAILABLE, "bill_wise_total": None}, {"aging_total": v2.NOT_AVAILABLE})
        assert rec["buckets_match_bill_wise"] is None
        assert rec["headline_differs_from_bill_wise"] is None


# ---------------------------------------------------------------------------
# 3. Critical stock — demand-filtered, capped, deduplicated
# ---------------------------------------------------------------------------


def _item(name, status, stock=0.0, cover=0.0, sale_days=5):
    return {
        "product_name": name,
        "status": status,
        "current_stock": stock,
        "days_of_cover": cover,
        "reorder_qty": 10.0,
        "avg_daily_qty": 1.0,
        "distinct_sale_days_in_window": sale_days,
    }


class TestCriticalStockIsActionable:
    """Requirement 3 — only items with real demand in the last 90 days."""

    def test_an_item_with_no_movement_never_reaches_the_action_list(self, monkeypatch):
        items = [_item("MOVING", "OUT_OF_STOCK", sale_days=4), _item("DEAD", "OUT_OF_STOCK", sale_days=0)]
        st = _stock_section(monkeypatch, items)
        names = [i["product_name"] for i in st["action_items"]]
        assert "MOVING" in names
        assert "DEAD" not in names

    def test_dead_items_are_a_count_with_no_list(self, monkeypatch):
        items = [_item(f"DEAD{i}", "OUT_OF_STOCK", sale_days=0) for i in range(133)]
        st = _stock_section(monkeypatch, items)
        assert st["dead_stock_count"] == 133
        assert st["action_items"] == []
        # The whole point: no 133-row table anywhere in Sir's copy.
        assert st["out_of_stock_items"] == []

    def test_the_action_list_is_capped_at_fifteen(self, monkeypatch):
        items = [_item(f"P{i}", "OUT_OF_STOCK", cover=float(i), sale_days=3) for i in range(40)]
        st = _stock_section(monkeypatch, items)
        assert len(st["action_items"]) == v2.CRITICAL_STOCK_LIST_CAP == 15
        assert st["action_items_total"] == 40
        assert st["action_items_not_shown"] == 25

    def test_the_cap_keeps_the_most_urgent_items(self, monkeypatch):
        items = [_item(f"P{i}", "CRITICAL", stock=1.0, cover=float(i), sale_days=3) for i in range(40)]
        st = _stock_section(monkeypatch, items)
        covers = [i["days_of_cover"] for i in st["action_items"]]
        assert covers == sorted(covers)
        assert covers[0] == 0.0, "least cover first"

    def test_a_negative_stock_item_is_listed_once_only(self, monkeypatch):
        # It used to appear in its own alert AND again in the
        # out-of-stock table, reading as two separate problems.
        items = [_item("BENT PIPE", "OUT_OF_STOCK", stock=-4.0, sale_days=6)]
        st = _stock_section(monkeypatch, items, negative=[{"item_name": "BENT PIPE", "qty": -4.0}])
        listed = [i["product_name"] for i in st["action_items"]]
        assert "BENT PIPE" not in listed
        assert len(st["negative_stock"]) == 1

    def test_the_annex_still_holds_everything(self, monkeypatch):
        items = [_item("MOVING", "OUT_OF_STOCK", sale_days=4), _item("DEAD", "OUT_OF_STOCK", sale_days=0)]
        st = _stock_section(monkeypatch, items)
        annex = [i["product_name"] for i in st["all_items_for_annex"]]
        assert {"MOVING", "DEAD"} <= set(annex), "nothing is deleted, only not printed by default"


def _stock_section(monkeypatch, items, negative=None):
    """Drives the real compute_stock_section() with fixture items, by
    stubbing only its two data sources."""
    import sys
    import types

    calc = types.ModuleType("agent_core.stock_intelligence.smart_stock_calculator")
    calc.build_smart_stock_plan_from_store = lambda: {
        "status": "OK",
        "items": items,
        "bucket_counts": {"critical": 0, "watch": 0},
        "out_of_stock_count": 0,
        "data_as_of": "2026-12-08",
    }
    summary = types.ModuleType("agent_core.tally_history.stock_summary")
    summary.build_stock_summary_from_store = lambda: {
        "physical_total_value": 1000.0,
        "negative_stock_items": negative or [],
    }
    store = types.ModuleType("agent_core.tally_history.store")
    store.get_tally_historical_store = lambda: types.SimpleNamespace(last_run_at_for=lambda _e: "2026-12-08T00:00:00")

    monkeypatch.setitem(sys.modules, "agent_core.stock_intelligence.smart_stock_calculator", calc)
    monkeypatch.setitem(sys.modules, "agent_core.tally_history.stock_summary", summary)
    monkeypatch.setitem(sys.modules, "agent_core.tally_history.store", store)
    return v2.compute_stock_section()


# ---------------------------------------------------------------------------
# 4. The actions heading must match what is listed
# ---------------------------------------------------------------------------


class TestTheActionsHeadingIsHonest:
    def _heading(self, n: int) -> str:
        """Calls the REAL heading function, not a copy of it.

        This test used to re-implement the f-string inline, which is
        exactly why it passed all the way through 2026-12-13 while the
        EMAIL body still hard-coded "Today's 3 actions" over a list of
        two: there was nothing asserting that the shipped code and this
        rule were the same code. They are now one function
        (report_engine_v2.todays_actions_heading) with three callers."""
        actions = [{"action": f"a{i}", "why": "w"} for i in range(n)]
        return v2.todays_actions_heading(actions)

    def test_two_actions_are_not_announced_as_three(self):
        # The 2026-11-26 report said "Today's 3 actions" over however
        # many it had actually found.
        assert self._heading(2) == "Today's 2 actions"

    def test_one_action_reads_singular(self):
        assert self._heading(1) == "Today's 1 action"

    def test_three_actions_read_as_three(self):
        assert self._heading(3) == "Today's 3 actions"

    def test_no_actions_reads_without_a_count(self):
        assert v2.todays_actions_heading([]) == "Today's actions"

    def test_every_channel_uses_the_same_heading_function(self):
        """The PDF, the plain-text email part and the HTML email part
        must all read the heading from the one function — the 2026-12-13
        bug was two of the three carrying their own copy."""
        import inspect

        from agent_core.daily_reporting import pdf_report
        from services import daily_report_service as svc

        def _code_only(fn) -> str:
            """Comments are prose about the bug, not shipped text."""
            return "\n".join(
                line for line in inspect.getsource(fn).splitlines()
                if not line.lstrip().startswith("#")
            )

        sources = {
            "pdf": _code_only(pdf_report.DailyBusinessReportPDF.generate_daily_business_report),
            "email text": _code_only(svc._email_body_text),
            "email html": _code_only(svc._email_body_html),
        }
        for name, src in sources.items():
            assert "todays_actions_heading(" in src, f"{name} does not use the shared heading"
            assert "Today's 3 action" not in src, f"{name} still hard-codes a count"

    def test_the_engine_never_returns_more_than_three(self):
        ageing = {"top_overdue_customers": [{"client_name": "A", "overdue_amount": 1.0, "days_overdue_label": "90-180 days"}]}
        stock = {"out_of_stock_items": [{"product_name": "P", "days_of_cover": 0}], "critical_items": []}
        tenders = {"deadlines_next_7_days": [{"buyer": "B", "deadline_label": "Bid", "days_remaining": 2}]}
        assert len(v2.compute_todays_actions(ageing, stock, tenders)) <= 3


# ---------------------------------------------------------------------------
# 6. Two pages for Sir — the annex is opt-in
# ---------------------------------------------------------------------------


class TestTheAnnexIsOffByDefault:
    def test_the_full_stock_list_is_not_in_the_default_report(self):
        import inspect

        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF

        sig = inspect.signature(DailyBusinessReportPDF.generate_daily_business_report)
        assert sig.parameters["include_annex"].default is False

    def test_the_overdue_shortlist_is_capped_at_five(self):
        assert v2.TOP_OVERDUE_LIST_CAP == 5
