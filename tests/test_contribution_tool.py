"""The get_contribution PermaBot tool — gate, payload shape, honesty.

HERMETIC: the period builder is injected, so no test here opens the real
Tally store, the analytics store or a template file. Each class also
fingerprints the real audit log and fails in teardown if it moved.

The point of most of these tests is not the arithmetic (that is
tests/test_contribution_engine.py) but the PROMISES the payload makes to
the model: that coverage is always present, that no figure ever appears
without its method, and that an uncosted product is named rather than
quietly dropped.
"""
from __future__ import annotations

import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

from agent_core.contribution.config import REPO_ROOT
from agent_core.llm.contribution_tool import VIEWS, build_contribution_payload
from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_ROLE_REQUIREMENTS, is_tool_allowed

REAL_LOG = REPO_ROOT / "data" / "audit_log" / "audit_log.jsonl"


def _fp() -> tuple[int, str]:
    if not REAL_LOG.exists():
        return (-1, "")
    data = REAL_LOG.read_bytes()
    return (len(data), hashlib.sha256(data).hexdigest())


class _Hermetic(unittest.TestCase):
    def setUp(self):
        self._before = _fp()
        self.addCleanup(lambda: self.assertEqual(
            _fp(), self._before, "the real audit log changed during a contribution-tool test"
        ))


def _fake_period(start, end, *, label=None, as_of=None, **_):
    """A complete period payload with one costed product, one uncosted
    product, one service, one shipment and no contracts — every branch
    the tool has to describe, in one fixture."""
    return {
        "period": {"label": label or f"{start} to {end}", "start": start, "end": end},
        "products": [
            {
                "product_name": "TESTPROD A", "product_group": "OMEGA", "qty_sold": 40.0,
                "sales_value": 600000.0, "cost_of_goods_sold": 400000.0, "contribution": 200000.0,
                "contribution_pct": 33.33, "cost_per_unit": 10000.0,
                "cost_method": "landed_cost_template", "cost_method_label": "from the sheet",
                "is_estimate": True, "is_service": False, "invoice_lines": 1,
                "source_note": "1 shipment(s)",
            },
            {
                "product_name": "TESTPROD Z", "product_group": "MAGNA", "qty_sold": 2.0,
                "sales_value": 300000.0, "cost_of_goods_sold": None, "contribution": None,
                "contribution_pct": None, "cost_per_unit": None,
                "cost_method": "not_available", "cost_method_label": "not available",
                "is_estimate": False, "is_service": False, "invoice_lines": 1,
                "source_note": "No cost for this item",
            },
            {
                "product_name": "Test Survey", "product_group": "Services", "qty_sold": 1.0,
                "sales_value": 100000.0, "cost_of_goods_sold": None, "contribution": None,
                "contribution_pct": None, "cost_per_unit": None,
                "cost_method": "service_no_cogs", "cost_method_label": "service",
                "is_estimate": False, "is_service": True, "invoice_lines": 1,
                "source_note": "service",
            },
        ],
        "totals": {
            "sales_total_from_lines": 1000000.0, "sales_costed": 600000.0,
            "sales_uncosted_goods": 300000.0, "sales_services": 100000.0,
            "cost_of_goods_sold": 400000.0, "contribution": 200000.0,
            "contribution_pct_of_costed_sales": 33.33, "products_costed": 1,
            "products_uncosted": 1, "products_service": 1,
            "coverage_pct_of_line_sales": 60.0, "estimated_products": 1,
        },
        "shipments": [{
            "order_no": "9001", "voucher_no": "PV-1", "shipment_date": "2026-05-01",
            "supplier_name": "TEST FOREIGN SUPPLIER LTD.", "usd_amount": 10000.0,
            "exchange_rate": 96.0, "invoice_inr": 960000.0, "customs_duty": 40000.0,
            "freight": 0.0, "clearing_and_carriage": 0.0, "landed_cost": 1000000.0,
            "items_declared": 1, "units_landed": 100.0, "landed_cost_per_unit": 10000.0,
            "units_sold_in_period": 40.0, "sales_from_items": 600000.0,
            "contribution": 200000.0, "contribution_pct": 33.33,
            "cost_method": "landed_cost_template", "cost_method_label": "from the sheet",
            "is_estimate": True, "note": "not sales traced to this lot",
        }],
        "shipment_coverage": {"shipments": 1, "with_exchange_rate": 1, "with_usd_amount": 1,
                              "with_order_no": 1, "with_clearing_matched": 0, "with_stock_lines": 0},
        "unmatched_clearing": {"amount": 15000.0, "voucher_count": 1},
        "currency": {
            "available": True, "reason": "", "shipment_count": 2,
            "first_rate": 84.0, "last_rate": 96.6, "rate_change_pct": 15.0,
            "total_usd": 20000.0, "cost_at_actual_rates": 1806000.0,
            "cost_if_all_at_first_rate": 1680000.0, "cost_if_all_at_last_rate": 1932000.0,
            "extra_inr_at_latest_rate": 126000.0, "basis": "not a forecast", "shipments": [],
        },
        "reference_rate": 96.6,
        "contracts": {"available": False, "reason": "contracts.xlsx has not been filled in.",
                      "contracts": [], "summary": {}},
        "inputs": {
            "landed_costs": {"available": True, "reason": "", "rows": 1, "path": "injected"},
            "contracts": {"available": False, "reason": "not filled in", "rows": 0, "path": "injected"},
        },
        "sales_line_count": 3,
    }


class TestTheGate(_Hermetic):
    def test_the_tool_is_md_only(self):
        self.assertEqual(TOOL_ROLE_REQUIREMENTS["get_contribution"], ("md",))

    def test_no_desk_may_call_it(self):
        self.assertTrue(is_tool_allowed("get_contribution", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4", "", "unknown"):
            self.assertFalse(is_tool_allowed("get_contribution", role), role)

    def test_the_permissions_matrix_mirrors_the_code(self):
        matrix = json.loads((REPO_ROOT / "docs" / "permissions_matrix.json").read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(matrix["ai_tools"]["get_contribution"]["may_call"]),
            sorted(TOOL_ROLE_REQUIREMENTS["get_contribution"]),
        )

    def test_the_benchmark_mirror_agrees_too(self):
        import sys

        sys.path.insert(0, str(REPO_ROOT / "tests" / "accuracy_benchmark"))
        try:
            import schema  # type: ignore
        finally:
            sys.path.pop(0)
        self.assertEqual(
            schema.REAL_TOOL_ROLES["get_contribution"],
            set(TOOL_ROLE_REQUIREMENTS["get_contribution"]),
        )

    def test_the_prompt_section_appears_only_for_md(self):
        from agent_core.llm.system_prompt import build_system_prompt

        marker = "CONTRIBUTION — WHAT A PRODUCT"
        self.assertIn(marker, build_system_prompt("md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertNotIn(marker, build_system_prompt(role), role)

    def test_the_tool_declares_a_provenance_source(self):
        # Without this a Phase 1 provenance block would report "source
        # not declared" on every contribution answer.
        from agent_core.llm.provenance import TOOL_SOURCES, VALID_SOURCES

        self.assertIn("get_contribution", TOOL_SOURCES)
        self.assertIn(TOOL_SOURCES["get_contribution"], VALID_SOURCES)

    def test_the_schema_is_registered_with_an_executor(self):
        names = {s["name"] for s in __import__("agent_core.llm.tools", fromlist=["TOOL_SCHEMAS"]).TOOL_SCHEMAS}
        self.assertIn("get_contribution", names)
        self.assertIn("get_contribution", AGENT_CORE_TOOL_EXECUTORS)


class TestPayloadHonesty(_Hermetic):
    def payload(self, view, **kw):
        return build_contribution_payload(
            view, period_builder=_fake_period, as_of=date(2026, 12, 14), **kw
        )

    def test_every_view_carries_the_coverage_block(self):
        for view in VIEWS:
            p = self.payload(view)
            self.assertEqual(p["status"], "success", view)
            self.assertIn("coverage", p, view)
            self.assertEqual(p["coverage"]["coverage_pct_of_line_sales"], 60.0, view)

    def test_coverage_names_the_uncosted_and_service_slices(self):
        c = self.payload("summary")["coverage"]
        self.assertEqual(c["sales_we_could_cost"], 600000.0)
        self.assertEqual(c["sales_we_could_not_cost"], 300000.0)
        self.assertEqual(c["sales_that_are_services"], 100000.0)

    def test_the_must_say_line_states_the_percentage(self):
        self.assertIn("60.0%", self.payload("summary")["coverage"]["must_say"])

    def test_an_uncosted_product_is_named_not_dropped(self):
        p = self.payload("products")
        names = [r["product_name"] for r in p["products"]]
        self.assertIn("TESTPROD Z", names)
        self.assertIn("TESTPROD Z", [r["product_name"] for r in p["not_available"]])

    def test_every_product_row_carries_a_method(self):
        for row in self.payload("products")["products"]:
            self.assertTrue(row["cost_method"], row["product_name"])

    def test_the_method_mix_is_reported(self):
        self.assertEqual(
            self.payload("products")["cost_methods"],
            {"landed_cost_template": 1, "not_available": 1, "service_no_cogs": 1},
        )

    def test_products_can_be_filtered(self):
        p = self.payload("products", product="omega")
        self.assertEqual([r["product_name"] for r in p["products"]], ["TESTPROD A"])

    def test_a_filter_matching_nothing_returns_an_empty_list_not_everything(self):
        self.assertEqual(self.payload("products", product="zzzz")["products"], [])

    def test_the_shipment_view_admits_sales_are_not_lot_traced(self):
        p = self.payload("shipments")
        self.assertIn("cannot be traced to a shipment", p["must_say"])
        self.assertEqual(p["clearing_not_linked_to_any_shipment"]["amount"], 15000.0)

    def test_the_currency_view_reports_the_recorded_movement(self):
        m = self.payload("currency")["rate_movement"]
        self.assertEqual((m["first_rate"], m["last_rate"]), (84.0, 96.6))

    def test_a_what_if_is_only_computed_when_asked_for(self):
        self.assertNotIn("what_if", self.payload("currency"))
        self.assertIn("what_if", self.payload("currency", what_if_pct=5))

    def test_the_what_if_declares_its_basis(self):
        w = self.payload("currency", what_if_pct=5)["what_if"]
        self.assertTrue(w["available"])
        self.assertIn("HYPOTHETICAL", w["basis"])
        self.assertEqual(w["stock_cost_change"], 20000.0)   # 40 units x 10,000 x 5%

    def test_contracts_report_what_is_needed_when_the_sheet_is_empty(self):
        p = self.payload("contracts")
        self.assertFalse(p["contracts_available"])
        self.assertIn("contracts.xlsx", p["what_is_needed"])

    def test_an_unknown_view_is_refused_rather_than_defaulted(self):
        p = build_contribution_payload("profit", period_builder=_fake_period)
        self.assertEqual(p["status"], "INVALID_VIEW")
        self.assertIn("summary", p["reason"])

    def test_the_default_period_is_the_last_full_quarter(self):
        p = self.payload("summary")
        self.assertEqual(p["coverage"]["period"]["label"], "Jul-Sep 2026")
        self.assertEqual(p["coverage"]["period"]["start"], "2026-07-01")

    def test_an_explicit_period_is_honoured(self):
        p = self.payload("summary", period_start="2026-04-01", period_end="2026-06-30")
        self.assertEqual(p["coverage"]["period"]["start"], "2026-04-01")

    def test_the_summary_ranks_worst_contributors_for_the_md(self):
        p = self.payload("summary")
        self.assertEqual(p["lowest_contributors"][0]["product_name"], "TESTPROD A")
        self.assertEqual(p["top_contributors"][0]["product_name"], "TESTPROD A")

    def test_top_contributors_is_ranked_by_contribution_not_by_sales(self):
        """A high-turnover, near-zero-margin product must not be called a
        top contributor — which is what happened when this list was the
        first five of a sales-ranked array. Real data made it obvious: a
        product with Rs 10.3 lakh of sales and Rs 3,329 of contribution
        (0.32%) sat third in 'top contributors'."""

        def two_products(start, end, *, label=None, as_of=None, **_):
            base = _fake_period(start, end, label=label, as_of=as_of)
            base["products"] = [
                {**base["products"][0], "product_name": "BIG SALES THIN MARGIN",
                 "sales_value": 1_000_000.0, "contribution": 3_000.0, "contribution_pct": 0.3},
                {**base["products"][0], "product_name": "SMALL SALES FAT MARGIN",
                 "sales_value": 200_000.0, "contribution": 90_000.0, "contribution_pct": 45.0},
            ]
            return base

        p = build_contribution_payload("summary", period_builder=two_products)
        self.assertEqual(p["top_contributors"][0]["product_name"], "SMALL SALES FAT MARGIN")
        self.assertEqual(p["lowest_contributors"][0]["product_name"], "BIG SALES THIN MARGIN")

    def test_input_status_travels_with_every_view(self):
        for view in VIEWS:
            self.assertIn("inputs", self.payload(view), view)


class TestExecutorArgumentHandling(_Hermetic):
    """The executor's own validation, exercised through the registry."""

    def call(self, args, role="md"):
        return AGENT_CORE_TOOL_EXECUTORS["get_contribution"](args, role)

    def test_a_non_numeric_what_if_is_refused(self):
        res = self.call({"view": "currency", "what_if_pct": "a lot"})
        self.assertEqual(res["status"], "INVALID_ARGUMENT")

    def test_an_absurd_what_if_is_refused_rather_than_extrapolated(self):
        for value in (500, -500, 51):
            self.assertEqual(self.call({"view": "currency", "what_if_pct": value})["status"], "OUT_OF_RANGE", value)

    def test_the_boundary_is_accepted(self):
        res = self.call({"view": "currency", "what_if_pct": 50})
        self.assertNotEqual(res.get("status"), "OUT_OF_RANGE")


class TestAbsoluteRateWhatIf(_Hermetic):
    """'If the dollar goes to 90' — the owner asks it this way as often as
    he asks for a percentage, and converting it by hand is where the
    answer went wrong. 96.6 -> 90 is -6.8323%, and a hand-rounded "-7%"
    moves the rupee figure by thousands on this fixture alone.

    Hermetic: the injected period fixture's reference_rate is 96.6.
    """

    def payload(self, view, **kw):
        return build_contribution_payload(
            view, period_builder=_fake_period, as_of=date(2026, 12, 14), **kw
        )

    def test_a_target_rate_produces_a_what_if(self):
        self.assertIn("what_if", self.payload("currency", what_if_rate=90))

    def test_the_move_is_derived_exactly_from_our_own_recorded_rate(self):
        w = self.payload("currency", what_if_rate=90)["what_if"]
        self.assertTrue(w["available"])
        self.assertEqual(w["reference_rate"], 96.6)
        self.assertEqual(w["hypothetical_rate"], 90.0)
        # (90 - 96.6) / 96.6 * 100, to four places. NOT -7, NOT -6.8.
        self.assertEqual(w["move_pct"], -6.8323)
        self.assertEqual(w["asked_as"], "target_rate")
        self.assertEqual(w["target_rate"], 90.0)

    def test_the_rupee_figure_matches_the_exact_move_not_a_rounded_one(self):
        w = self.payload("currency", what_if_rate=90)["what_if"]
        # 40 units x Rs 10,000 x (90 - 96.6)/96.6 = -27,329.19...
        self.assertEqual(w["stock_cost_change"], -27329.19)
        # What a hand-rounded "-7%" would have produced, for the record.
        self.assertNotEqual(w["stock_cost_change"], -28000.0)

    def test_the_basis_names_the_rate_the_figure_was_computed_at(self):
        w = self.payload("currency", what_if_rate=90)["what_if"]
        self.assertIn("HYPOTHETICAL", w["basis"])
        self.assertIn("90", w["basis"])
        self.assertIn("96.6", w["basis"])

    def test_a_percentage_move_still_reports_how_it_was_asked(self):
        w = self.payload("currency", what_if_pct=5)["what_if"]
        self.assertEqual(w["asked_as"], "move_pct")
        self.assertIsNone(w["target_rate"])
        self.assertEqual(w["stock_cost_change"], 20000.0)

    def test_a_rate_far_from_the_recorded_one_is_refused_not_extrapolated(self):
        w = self.payload("currency", what_if_rate=200)["what_if"]
        self.assertFalse(w["available"])
        self.assertIn("50%", w["reason"])

    def test_the_currency_module_refuses_both_forms_at_once(self):
        from agent_core.contribution import currency as currency_mod

        res = currency_mod.what_if(5, target_rate=90, reference_rate=96.6)
        self.assertFalse(res["available"])
        res = currency_mod.what_if(reference_rate=96.6)
        self.assertFalse(res["available"])


class TestAbsoluteRateExecutorValidation(_Hermetic):
    def call(self, args, role="md"):
        return AGENT_CORE_TOOL_EXECUTORS["get_contribution"](args, role)

    def test_a_non_numeric_rate_is_refused(self):
        res = self.call({"view": "currency", "what_if_rate": "ninety"})
        self.assertEqual(res["status"], "INVALID_ARGUMENT")

    def test_a_non_positive_rate_is_refused(self):
        self.assertEqual(self.call({"view": "currency", "what_if_rate": 0})["status"], "INVALID_ARGUMENT")
        self.assertEqual(self.call({"view": "currency", "what_if_rate": -5})["status"], "INVALID_ARGUMENT")

    def test_both_forms_at_once_is_refused_rather_than_one_silently_winning(self):
        res = self.call({"view": "currency", "what_if_pct": 5, "what_if_rate": 90})
        self.assertEqual(res["status"], "INVALID_ARGUMENT")

    def test_the_schema_offers_the_rate_form(self):
        from agent_core.llm.tools import TOOL_SCHEMAS

        schema = next(s for s in TOOL_SCHEMAS if s["name"] == "get_contribution")
        self.assertIn("what_if_rate", schema["input_schema"]["properties"])
        self.assertIn("goes to 90", schema["input_schema"]["properties"]["what_if_rate"]["description"])


if __name__ == "__main__":
    unittest.main()
