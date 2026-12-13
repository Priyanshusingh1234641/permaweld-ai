"""The 13-Dec-2026 7 PM report went to Sir with six inconsistencies.
These are the rules that stop each of them coming back.

Owner review, 2026-12-13:

  1. The email body said "Today's 3 actions" and listed 2.
  2. The headline said "1 Critical stock item" over a Stock section
     listing 13 items at zero stock with real 90-day demand.
  3. The actions line and the outstanding reconcile line used Western
     grouping (Rs 444,208 / Rs 12,105,264.51) beside Indian-grouped
     tiles in the same report.
  4. The reconcile text said "buckets below" about a table printed
     above it, in four paragraphs.
  5. "98 quotations awaiting follow-up" out of 111 ever written, led by
     a Rs 1.02 Cr CPCL quotation from 15 July.
  6. Payables showed two competing totals with no statement of which
     one is the headline.

Every test here is hermetic: fixture dicts and temp-dir stores, no
Tally, no network, no live service, no writes to any real data file.
"""
from __future__ import annotations

import io
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "fastapi_service")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.daily_reporting import report_engine_v2 as v2  # noqa: E402

# Western 3-digit grouping on a rupee figure: "Rs 1,234,567". Indian
# grouping of the same number is "Rs 12,34,567", which cannot match.
WESTERN_GROUPING = re.compile(r"Rs \d{1,2},\d{3},\d{3}(?!\d)")


# ---------------------------------------------------------------------------
# 1. The actions heading counts what is listed — in EVERY channel
# ---------------------------------------------------------------------------


class TestTheActionsCountMatchesTheListInEveryChannel:
    """The PDF already counted correctly; both email bodies hard-coded
    three. The heading lives in one function now."""

    @pytest.mark.parametrize(
        ("count", "expected"),
        [(0, "Today's actions"), (1, "Today's 1 action"), (2, "Today's 2 actions"), (3, "Today's 3 actions")],
    )
    def test_the_shared_heading_counts_what_it_is_given(self, count, expected):
        actions = [{"action": f"a{i}", "why": "w"} for i in range(count)]
        assert v2.todays_actions_heading(actions) == expected

    def test_the_email_bodies_announce_two_actions_when_two_are_listed(self):
        """The real regression: the 13-Dec email said three over two."""
        from services.daily_report_service import _email_body_html, _email_body_text

        report_v2 = _minimal_v2(todays_actions=[
            {"action": "Chase payment from Acme", "why": "Rs 4,44,208 overdue, 180-360 days."},
            {"action": "Reorder CORIUM 127", "why": "Already out of stock."},
        ])

        for body in (_email_body_text(report_v2, "2026-12-13"), _email_body_html(report_v2, "2026-12-13")):
            assert "Today's 2 actions" in body
            assert "Today's 3 actions" not in body
            # Both actions are still actually listed under that heading.
            assert "Chase payment from Acme" in body
            assert "Reorder CORIUM 127" in body

    def test_the_email_bodies_read_singular_for_one_action(self):
        from services.daily_report_service import _email_body_html, _email_body_text

        report_v2 = _minimal_v2(todays_actions=[{"action": "Only one", "why": "w"}])
        for body in (_email_body_text(report_v2, "2026-12-13"), _email_body_html(report_v2, "2026-12-13")):
            assert "Today's 1 action" in body
            assert "Today's 1 actions" not in body

    def test_the_email_bodies_drop_the_count_when_there_are_no_actions(self):
        from services.daily_report_service import _email_body_html, _email_body_text

        report_v2 = _minimal_v2(todays_actions=[])
        for body in (_email_body_text(report_v2, "2026-12-13"), _email_body_html(report_v2, "2026-12-13")):
            assert "Today's actions" in body
            assert "Today's 0 actions" not in body


# ---------------------------------------------------------------------------
# 2. Critical stock count == the critical stock list
# ---------------------------------------------------------------------------


def _item(name, status, stock=0.0, cover=0.0, sale_days=5, reorder=10.0):
    return {
        "product_name": name, "status": status, "current_stock": stock,
        "days_of_cover": cover, "reorder_qty": reorder,
        "distinct_sale_days_in_window": sale_days,
    }


def _stock_section(monkeypatch, items, negative=None):
    """Drives the real compute_stock_section() with fixture items, by
    stubbing only its two data sources."""
    import types

    calc = types.ModuleType("agent_core.stock_intelligence.smart_stock_calculator")
    calc.build_smart_stock_plan_from_store = lambda: {
        "status": "OK", "items": items, "bucket_counts": {"critical": 0, "watch": 0},
        "out_of_stock_count": 0, "data_as_of": "2026-12-13",
    }
    summary = types.ModuleType("agent_core.tally_history.stock_summary")
    summary.build_stock_summary_from_store = lambda: {
        "physical_total_value": 12305021.82, "negative_stock_items": negative or [],
    }
    store = types.ModuleType("agent_core.tally_history.store")
    store.get_tally_historical_store = lambda: types.SimpleNamespace(
        last_run_at_for=lambda _e: "2026-12-13T06:14:36+00:00"
    )
    monkeypatch.setitem(sys.modules, "agent_core.stock_intelligence.smart_stock_calculator", calc)
    monkeypatch.setitem(sys.modules, "agent_core.tally_history.stock_summary", summary)
    monkeypatch.setitem(sys.modules, "agent_core.tally_history.store", store)
    return v2.compute_stock_section()


class TestTheCriticalCountMatchesTheCriticalList:
    def test_zero_stock_with_demand_counts_as_critical(self, monkeypatch):
        """Owner's rule, stated directly: "0 stock + demand = critical".
        The live 13-Dec shape — one low-cover item and 13 at zero stock
        — reported "1 Critical stock item" over a list of 14."""
        items = [_item("LOW", "CRITICAL", stock=2.0, cover=1.5)] + [
            _item(f"ZERO{i}", "OUT_OF_STOCK", stock=0.0, cover=0.0) for i in range(13)
        ]
        st = _stock_section(monkeypatch, items)

        assert st["critical_count"] == 14
        assert st["out_of_stock_count"] == 13
        assert st["low_cover_count"] == 1

    def test_the_count_is_the_length_of_the_list_the_report_prints(self, monkeypatch):
        """Not "close to" it — identical, by construction, for any mix."""
        items = [
            _item("A", "OUT_OF_STOCK"), _item("B", "OUT_OF_STOCK"),
            _item("C", "CRITICAL", stock=1.0, cover=2.0),
            _item("D", "WATCH", stock=9.0, cover=6.0),
            _item("E", "OK", stock=99.0, cover=90.0),
        ]
        st = _stock_section(monkeypatch, items)
        assert st["critical_count"] == st["action_items_total"] == 3
        assert st["critical_count"] == len(st["action_items"]) + st["action_items_not_shown"]

    def test_zero_stock_with_no_demand_is_still_not_critical(self, monkeypatch):
        """The 2026-12-08 rule is untouched: a catalogue entry nobody has
        ordered in 90 days is not an action for Sir."""
        items = [_item("DEAD", "OUT_OF_STOCK", sale_days=0), _item("MOVING", "OUT_OF_STOCK", sale_days=4)]
        st = _stock_section(monkeypatch, items)
        assert st["critical_count"] == 1
        assert st["dead_stock_count"] == 1

    def test_negative_stock_is_not_double_counted_as_critical(self, monkeypatch):
        """Negative stock is reported once, in its own block."""
        items = [_item("BROKEN", "OUT_OF_STOCK", stock=-3.0), _item("REAL", "OUT_OF_STOCK")]
        st = _stock_section(monkeypatch, items, negative=[{"product_name": "BROKEN", "current_stock": -3.0}])
        assert st["critical_count"] == 1

    def test_the_headline_tile_reads_the_same_count(self, monkeypatch):
        items = [_item("A", "OUT_OF_STOCK"), _item("B", "CRITICAL", stock=1.0, cover=2.0)]
        st = _stock_section(monkeypatch, items)
        headline = v2.compute_headline(
            {"month_to_date": {}, "same_days_last_month": {}, "fy_to_date": {}, "last_fy_same_period": {}},
            {"total": 1.0, "data_as_of": "2026-12-13"},
            {"overdue_total_90_plus": 0.0},
            st,
        )
        assert headline["critical_stock_items"] == st["critical_count"] == 2


# ---------------------------------------------------------------------------
# 3. Indian grouping in the strings the ENGINE composes
# ---------------------------------------------------------------------------


class TestTheEngineComposedStringsAreIndianGrouped:
    def test_the_overdue_action_line_is_indian_grouped(self):
        """It read "Rs 444,208 overdue" in the 13-Dec report."""
        actions = v2.compute_todays_actions(
            {"top_overdue_customers": [{
                "client_name": "TAMILNADU NEWSPRINT AND PAPERS LIMITED",
                "overdue_amount": 444208.0, "days_overdue_label": "180-360 days",
            }]},
            {"out_of_stock_items": [], "critical_items": []},
            {"deadlines_next_7_days": []},
        )
        assert actions[0]["why"] == "Rs 4,44,208 overdue, 180-360 days."
        assert WESTERN_GROUPING.search(actions[0]["why"]) is None

    def test_a_crore_scale_overdue_figure_groups_correctly(self):
        actions = v2.compute_todays_actions(
            {"top_overdue_customers": [{"client_name": "X", "overdue_amount": 12105264.51, "days_overdue_label": "360+ days"}]},
            {"out_of_stock_items": [], "critical_items": []}, {"deadlines_next_7_days": []},
        )
        assert "Rs 1,21,05,265" in actions[0]["why"]

    def test_small_figures_are_left_alone(self):
        """apply_indian_number_grouping()'s own documented behaviour."""
        actions = v2.compute_todays_actions(
            {"top_overdue_customers": [{"client_name": "X", "overdue_amount": 9500.0, "days_overdue_label": "90-180 days"}]},
            {"out_of_stock_items": [], "critical_items": []}, {"deadlines_next_7_days": []},
        )
        assert "Rs 9,500" in actions[0]["why"]

    def test_the_bills_reconciling_line_is_indian_grouped_at_its_source(self):
        """bills_current builds this sentence for the 7 PM report, the
        Outstanding page and PermaBot alike — so it is grouped there,
        once, not re-formatted by each consumer."""
        from agent_core.tally_history import bills_current as bc

        line = bc.RECONCILING_LINE_TEMPLATE.format(
            bill_wise=12105264.51, unadjusted=200516.84, ledger=11904747.67
        )
        grouped = bc._indian(line)
        assert "Rs 1,21,05,264.51" in grouped
        assert "Rs 2,00,516.84" in grouped
        assert "Rs 1,19,04,747.67" in grouped
        assert WESTERN_GROUPING.search(grouped) is None


# ---------------------------------------------------------------------------
# 4. The reconcile text: two short lines, pointing the right way
# ---------------------------------------------------------------------------


class TestTheOutstandingReconcileText:
    def _rec(self):
        return v2.reconcile_outstanding(
            {"total": 11904747.67, "bill_wise_total": 12105264.51,
             "headline_source_label": "Tally Balance Sheet ledger balance"},
            {"aging_total": 12105264.51},
        )

    def test_it_is_two_lines(self):
        assert len(self._rec()["summary_lines"]) == 2

    def test_it_says_the_buckets_are_above(self):
        text = " ".join(self._rec()["summary_lines"]).lower()
        assert "buckets above" in text
        assert "below" not in text

    def test_it_names_the_difference_and_its_cause(self):
        second = self._rec()["summary_lines"][1]
        assert "Rs 2,00,516.84" in second
        assert "on account" in second
        assert "not allocated to bills in Tally" in second

    def test_the_arithmetic_in_the_text_actually_reconciles(self):
        """Bill register - difference = headline, to the paise, so a
        reader can check it against Tally rather than trust it."""
        rec = self._rec()
        assert rec["bill_wise_total"] - rec["headline_vs_bill_wise_difference"] == pytest.approx(
            rec["headline_total"], abs=0.01
        )

    def test_no_lines_are_invented_when_the_two_totals_agree(self):
        rec = v2.reconcile_outstanding({"total": 100.0, "bill_wise_total": 100.0}, {"aging_total": 100.0})
        assert "summary_lines" not in rec


# ---------------------------------------------------------------------------
# 5. Pending quotations — what "really open" means
# ---------------------------------------------------------------------------


@pytest.fixture
def quotation_world(tmp_path, monkeypatch):
    """A complete, isolated quotation world: quote_log, the follow-up
    overlay, the task store, the award register. Nothing touches the
    real data/ directory."""
    from agent_core.portal import config as portal_config
    from agent_core.quotation_followup import followup_config_store, followup_task_store
    from agent_core.quotation_followup import quotation_source, quotation_status_store

    quotes_dir = tmp_path / "quotations"
    quotes_dir.mkdir()
    quote_log = quotes_dir / "quote_log.json"
    awarded = tmp_path / "awarded.json"

    monkeypatch.setattr(quotation_source, "QUOTE_LOG_PATH", quote_log)
    monkeypatch.setattr(portal_config, "DEFAULT_PATHS", portal_config.PortalPaths.under(tmp_path))

    status_store = quotation_status_store.QuotationStatusStore(store_dir=tmp_path / "followup")
    task_store = followup_task_store.FollowUpTaskStore(store_dir=tmp_path / "followup")
    config = followup_config_store.FollowUpConfig()

    def write(quotes, awards=None):
        quote_log.write_text(json.dumps(quotes), encoding="utf-8")
        awarded.write_text(json.dumps(awards or []), encoding="utf-8")

    return {
        "write": write, "status_store": status_store,
        "task_store": task_store, "config": config, "quote_log": quote_log,
    }


def _quote(no, days_ago, amount, client="Acme", status="draft", today=date(2026, 12, 13)):
    from datetime import timedelta

    d = (today - timedelta(days=days_ago)).isoformat()
    return {
        "quote_no": no, "date": d, "client": client, "client_name": client,
        "grand_total": amount, "status": status, "created_at": f"{d} 10:00",
    }


class TestOnlyReallyOpenQuotationsAreCounted:
    """Owner report: 98 of 111 quotations "awaiting follow-up", led by a
    Rs 1.02 Cr CPCL quotation from 15 July."""

    def _dashboard(self, world):
        from agent_core.quotation_followup.followup_engine import build_followup_dashboard

        return build_followup_dashboard(
            world["config"], date(2026, 12, 13), world["status_store"], world["task_store"]
        )

    def test_a_quotation_past_its_30_day_validity_is_not_open(self, quotation_world):
        """The CPCL case: real, big, and 151 days old."""
        quotation_world["write"]([
            _quote("Q-032", 151, 10193468.0, client="CHENNAI PETROLEUM CORPORATION LIMITED"),
            _quote("Q-074", 4, 3963913.0, client="Hindustan Petroleum Corporation Limited"),
        ])
        dash = self._dashboard(quotation_world)

        assert [q["quote_no"] for q in dash["pending"]] == ["Q-074"]
        assert [q["quote_no"] for q in dash["expired_unresolved"]] == ["Q-032"]

    def test_the_age_cutoff_is_the_quotations_own_printed_validity(self, quotation_world):
        """30 days — the same 30 days every generated quotation's terms
        print. Day 30 is still open; day 31 is not."""
        quotation_world["write"]([_quote("Q-ON", 30, 1000.0), _quote("Q-OFF", 31, 1000.0, client="Other")])
        dash = self._dashboard(quotation_world)
        assert [q["quote_no"] for q in dash["pending"]] == ["Q-ON"]

    def test_an_awarded_quotation_is_not_open(self, quotation_world):
        quotation_world["write"]([_quote("Q-005", 3, 50000.0, status="Awarded")])
        dash = self._dashboard(quotation_world)
        assert dash["pending"] == []
        assert dash["excluded_closed_count"] == 1

    def test_a_lost_or_cancelled_quotation_is_not_open(self, quotation_world):
        quotation_world["write"]([
            _quote("Q-L", 3, 1000.0, client="L", status="Lost"),
            _quote("Q-C", 3, 1000.0, client="C", status="Cancelled"),
            _quote("Q-W", 3, 1000.0, client="W", status="won"),  # Portal alias for Awarded
        ])
        dash = self._dashboard(quotation_world)
        assert dash["pending"] == []
        assert dash["excluded_closed_count"] == 3

    def test_an_award_register_entry_closes_the_quotation_it_names(self, quotation_world):
        """data/awarded.json's offer_no IS the quote_no of the winner."""
        quotation_world["write"](
            [_quote("Q-001", 3, 22000.0)],
            awards=[{"offer_no": "Q-001", "awarded_value": 22000.0, "po_no": "IN206482"}],
        )
        dash = self._dashboard(quotation_world)
        assert dash["pending"] == []
        assert dash["excluded_closed_count"] == 1

    def test_a_quotation_with_no_status_field_is_not_assumed_closed(self, quotation_world):
        """13 live records carry no status at all. Absence of evidence is
        not evidence of closure."""
        q = _quote("Q-NOSTATUS", 3, 1000.0)
        del q["status"]
        quotation_world["write"]([q])
        dash = self._dashboard(quotation_world)
        assert [x["quote_no"] for x in dash["pending"]] == ["Q-NOSTATUS"]

    def test_a_recorded_human_decision_closes_it(self, quotation_world):
        quotation_world["write"]([_quote("Q-100", 3, 1000.0)])
        quotation_world["status_store"].set_status("Q-100", "REJECTED", "someone", "md")
        dash = self._dashboard(quotation_world)
        assert dash["pending"] == []

    def test_a_duplicate_reissue_is_counted_once(self, quotation_world):
        quotation_world["write"]([
            _quote("Q-A", 3, 1000.0, client="Same Co"),
            _quote("Q-B", 3, 1000.0, client="Same Co"),
        ])
        dash = self._dashboard(quotation_world)
        assert len(dash["pending"]) == 1
        assert dash["excluded_duplicate_count"] == 1

    def test_the_expiry_sweep_never_stamps_expired_on_an_awarded_quotation(self, quotation_world):
        """A false outcome on a won order is worse than no outcome."""
        from agent_core.quotation_followup.followup_engine import sweep_expire_stale_quotations

        quotation_world["write"]([_quote("Q-OLD-WON", 200, 50000.0, status="Awarded")])
        newly_expired = sweep_expire_stale_quotations(
            quotation_world["config"], date(2026, 12, 13), quotation_world["status_store"]
        )
        assert newly_expired == []
        assert quotation_world["status_store"].get("Q-OLD-WON") is None


class TestTheReportsQuotationSectionUsesThatRule:
    def test_the_count_and_the_top_list_come_from_the_open_set(self, monkeypatch):
        """The report used to hand-roll a weaker filter of its own
        instead of calling the one function that already knew the rule."""
        import agent_core.quotation_followup.followup_engine as engine

        fake_pending = [
            {"quote_no": "Q-074", "client_name": "HPCL", "grand_total": 3963913.0,
             "date": "2026-12-09", "days_to_expiry": 26},
            {"quote_no": "Q-060", "client_name": "Muthiah", "grand_total": 129800.0,
             "date": "2026-11-24", "days_to_expiry": 11},
        ]
        monkeypatch.setattr(engine, "build_followup_dashboard", lambda *a, **k: {
            "pending": fake_pending, "expired_unresolved": [{"quote_no": "Q-032"}] * 98,
            "accepted_awaiting_conversion": [], "excluded_closed_count": 3,
            "excluded_duplicate_count": 1,
        })

        result = v2.compute_approvals_and_quotations_section()

        assert result["pending_quotations_count"] == 2
        assert [q["client"] for q in result["pending_quotations_top5"]] == ["HPCL", "Muthiah"]
        # Biggest first, and each carries the date that makes "open"
        # checkable rather than something to be taken on trust.
        assert result["pending_quotations_top5"][0]["quote_date"] == "2026-12-09"
        assert result["pending_quotations_top5"][0]["days_to_expiry"] == 26
        # What was excluded is reported, not silently dropped.
        assert result["pending_quotations_excluded"]["expired_past_validity"] == 98
        assert result["pending_quotations_excluded"]["awarded_lost_or_cancelled"] == 3
        assert "30 days" in result["pending_quotations_basis"]

    def test_only_the_top_three_are_itemised(self, monkeypatch):
        import agent_core.quotation_followup.followup_engine as engine

        pending = [{"quote_no": f"Q-{i}", "client_name": f"C{i}", "grand_total": float(i),
                    "date": "2026-12-01", "days_to_expiry": 18} for i in range(10)]
        monkeypatch.setattr(engine, "build_followup_dashboard", lambda *a, **k: {
            "pending": pending, "expired_unresolved": [], "accepted_awaiting_conversion": [],
            "excluded_closed_count": 0, "excluded_duplicate_count": 0,
        })
        result = v2.compute_approvals_and_quotations_section()
        assert result["pending_quotations_count"] == 10
        assert len(result["pending_quotations_top5"]) == 3
        assert [q["client"] for q in result["pending_quotations_top5"]] == ["C9", "C8", "C7"]

    def test_a_broken_quotation_source_is_honest_never_a_fabricated_zero(self, monkeypatch):
        import agent_core.quotation_followup.followup_engine as engine

        def boom(*a, **k):
            raise OSError("quote_log.json is unreadable")

        monkeypatch.setattr(engine, "build_followup_dashboard", boom)
        result = v2.compute_approvals_and_quotations_section()
        assert result["pending_quotations_count"] == v2.NOT_AVAILABLE
        assert result["pending_quotations_top5"] == []


# ---------------------------------------------------------------------------
# 6. Payables — one headline, one note
# ---------------------------------------------------------------------------


def _minimal_v2(**overrides):
    """A complete v2 block in the real shape, with the live 13-Dec
    figures. Every consumer (PDF + both email bodies) must render it."""
    base = {
        "report_date": "2026-12-13",
        "data_freshness": {"is_stale": False, "banner_title": "All data sources are current", "banner_lines": []},
        "outstanding_reconciliation": v2.reconcile_outstanding(
            {"total": 11904747.67, "bill_wise_total": 12105264.51,
             "headline_source_label": "Tally Balance Sheet ledger balance"},
            {"aging_total": 12105264.51},
        ),
        "headline": {
            "sales_month_to_date": {"total": 1256124.81, "data_as_of": "2026-12-09"},
            "sales_same_days_last_month": {"total": 2525109.0, "data_as_of": "2026-12-09"},
            "sales_fy_to_date": {"total": 86391585.02, "data_as_of": "2026-12-09"},
            "sales_last_fy_same_period": {"total": 79817926.0, "data_as_of": "2026-12-09"},
            "outstanding_total": 11904747.67, "outstanding_data_as_of": "2026-12-09",
            "overdue_90_plus": 1019278.52,
            "stock_value": 12305021.82, "stock_value_as_of": "2026-12-13T06:14:36+00:00",
            "critical_stock_items": 14,
        },
        "todays_actions": [
            {"action": "Chase payment from TAMILNADU NEWSPRINT AND PAPERS LIMITED",
             "why": "Rs 4,44,208 overdue, 180-360 days."},
            {"action": "Reorder CORIUM 127", "why": "Already out of stock."},
        ],
        "sales": {
            "yesterday": {"total": 123456.78, "data_as_of": "2026-12-09"},
            "month_to_date": {"total": 1256124.81, "data_as_of": "2026-12-09"},
            "same_days_last_month": {"total": 2525109.0, "data_as_of": "2026-12-09"},
            "fy_to_date": {"total": 86391585.02, "data_as_of": "2026-12-09"},
            "last_fy_same_period": {"total": 79817926.0, "data_as_of": "2026-12-09"},
            "top_customers": [{"name": "KARNATAKA POWER CORPN - RAICHUR", "amount": 420198.0}],
            "top_products": [{"name": "OMEGA 77 5KG", "amount": 567750.0}],
            "data_as_of": "2026-12-09",
        },
        "collections": {
            "receipts_last_7_days": {"total": 984335.0, "data_as_of": "2026-12-09"},
            "aging": {"0-30 days": 8326608.0, "30-60 days": 1900626.0, "60-90 days": 858752.0,
                      "90-180 days": 164723.0, "180-360 days": 486328.0, "360+ days": 368228.0},
            "overdue_total_90_plus": 1019278.52,
            "top_overdue_customers": [{"client_name": "TAMILNADU NEWSPRINT AND PAPERS LIMITED",
                                       "overdue_amount": 444208.0, "days_overdue_label": "180-360 days"}],
            "overdue_party_count": 11, "overdue_parties_not_shown": 6, "data_as_of": "2026-12-09",
        },
        "payables": {
            "total": 1791403.84, "total_source": "Tally Balance Sheet ledger balance",
            "data_as_of": "2026-12-13T06:14:36+00:00",
            "bill_wise_total": 6495946.58, "bill_count": 225, "supplier_count": 55,
            "top_suppliers": [{"name": "TLV India Private Limited", "amount": 1389191.0,
                               "bill_count": 4, "max_overdue_days": 160.0}],
            "top_suppliers_basis": "Tally Bills Payable register (party-wise).",
            "snapshot_is_exact": True,
        },
        "pnl": {"net_profit": 3797879.02, "revenue": 71341062.49, "gross_profit": 32651919.12,
                "np_margin": 5.32, "data_source": "tally", "is_real_tally_data": True},
        "stock": {
            "stock_value": 12305021.82, "stock_value_as_of": "2026-12-13T06:14:36+00:00",
            "critical_count": 14, "low_cover_count": 1, "watch_count": 1, "out_of_stock_count": 13,
            "critical_items": [], "watch_items": [], "out_of_stock_items": [],
            "action_items": [{"product_name": "CORIUM 127", "current_stock": 0.0,
                              "days_of_cover": 0.0, "reorder_qty": 12.0, "avg_daily_qty": 0.4}],
            "action_items_total": 14, "action_items_not_shown": 0,
            "dead_stock_count": 127, "no_movement_count": 127,
            "negative_stock": [], "all_items_for_annex": [],
        },
        "dispatch": {"as_of_date": "2026-12-10", "rows": []},
        "tenders": {"deadlines_next_7_days": [], "new_gem_leads": []},
        "approvals_and_quotations": {
            "pending_approvals_count": 0, "pending_approvals_top5": [],
            "pending_quotations_count": 9,
            "pending_quotations_top5": [{"client": "Hindustan Petroleum Corporation Limited",
                                         "amount": 3963913.0, "quote_no": "Q-074",
                                         "quote_date": "2026-12-09", "days_to_expiry": 26}],
            "pending_quotations_basis": "Open = not awarded/lost/cancelled, no follow-up decision "
                                        "recorded, not a duplicate, and within 30 days of the quotation date.",
            "pending_quotations_excluded": {"expired_past_validity": 98},
        },
        "data_notes": ["Stock value: Tally stock data refreshed on 2026-12-13."],
    }
    base.update(overrides)
    return base


def _pdf_text(report_v2, include_annex: bool = False) -> str:
    from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
    from pypdf import PdfReader

    pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(
        {"v2": report_v2}, "13 December 2026, 07:00 PM IST", include_annex=include_annex
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() for page in reader.pages), len(reader.pages)


def _flat(text: str) -> str:
    """One space between words, so an assertion about a SENTENCE is not
    defeated by wherever reportlab happened to wrap the line."""
    return re.sub(r"\s+", " ", text)


class TestPayablesLeadsWithTheBalanceSheetFigure:
    def test_the_headline_tile_is_the_balance_sheet_group_balance(self):
        text, _ = _pdf_text(_minimal_v2())
        assert "We owe (Sundry Creditors)" in text
        assert "Rs 17,91,404" in text  # the tile, rounded like every tile

    def test_the_bill_wise_figure_is_a_note_not_a_competing_headline(self):
        text, _ = _pdf_text(_minimal_v2())
        assert "Bill-wise register: Rs 64,95,946.58" in _flat(text)
        assert "Difference = supplier payments on account, not allocated to bills in Tally." in _flat(text)

    def test_the_note_says_which_figure_leads(self):
        text, _ = _pdf_text(_minimal_v2())
        assert "the headline above is Tally's Balance Sheet Sundry Creditors balance" in _flat(text)

    def test_the_reconciling_figures_are_shown_to_the_paise_so_they_can_be_checked(self):
        """17,91,403.84 + 64,95,946.58 are a reconciliation claim; three
        independently rounded rupees need not add up."""
        text, _ = _pdf_text(_minimal_v2())
        assert "Rs 17,91,403.84" in _flat(text)
        assert "Rs 64,95,946.58" in _flat(text)

    def test_a_missing_bill_register_does_not_invent_a_difference(self):
        report_v2 = _minimal_v2()
        report_v2["payables"] = {**report_v2["payables"], "bill_wise_total": v2.NOT_AVAILABLE}
        text, _ = _pdf_text(report_v2)
        assert "Difference =" not in _flat(text)
        assert "bill-wise register is not available" in _flat(text)


# ---------------------------------------------------------------------------
# The whole document, end to end
# ---------------------------------------------------------------------------


class TestTheRenderedReportIsInternallyConsistent:
    def test_no_western_grouped_rupee_figure_survives_anywhere(self):
        """The owner's own check, on the real rendered document rather
        than on helpers in isolation."""
        text, _ = _pdf_text(_minimal_v2())
        assert WESTERN_GROUPING.search(text) is None, WESTERN_GROUPING.findall(text)

    def test_the_actions_heading_matches_the_actions_printed(self):
        text, _ = _pdf_text(_minimal_v2())
        assert "Today's 2 actions" in text
        assert "Today's 3 actions" not in text

    def test_the_critical_count_is_stated_identically_in_both_places(self):
        """Headline tile and Stock tile read the same number, and the
        Stock label no longer promises only "<= 3 days cover" items."""
        text, _ = _pdf_text(_minimal_v2())
        assert "Critical stock items" in text
        assert "Critical (0 stock or" in text
        assert text.count("14") >= 2

    def test_the_report_still_fits_the_three_page_budget(self):
        _, pages = _pdf_text(_minimal_v2())
        assert pages <= 3, f"report grew to {pages} pages"

    def test_the_email_bodies_carry_no_western_grouping_either(self):
        from services.daily_report_service import _email_body_html, _email_body_text

        report_v2 = _minimal_v2()
        for body in (_email_body_text(report_v2, "2026-12-13"), _email_body_html(report_v2, "2026-12-13")):
            assert WESTERN_GROUPING.search(body) is None, WESTERN_GROUPING.findall(body)

    def test_the_email_headline_count_matches_the_pdf_headline_count(self):
        from services.daily_report_service import _email_body_text

        report_v2 = _minimal_v2()
        body = _email_body_text(report_v2, "2026-12-13")
        assert "Critical stock items: 14" in body


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
