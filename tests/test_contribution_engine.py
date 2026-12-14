"""Contribution engine — the MD's brief, 2026-12-14.

HERMETIC. Every test builds its own fixture dicts and its own tmpdir.
Nothing here opens the real Tally store, the real analytics store, or the
real template files: `build_period` takes every input by injection
exactly so this is possible, and the template directory is redirected by
env var. Per CLAUDE.md, each test class also fingerprints the real audit
log and fails loudly in teardown if it moved — this suite has no code
path that could write to it, and that assertion is what proves it rather
than asserting it in prose.

The fixtures are SYNTHETIC: invented party names and round numbers. They
copy the real record SHAPES (verified against the live store, read-only,
in private_docs/CONTRIBUTION_DATA_CHECK.md) without copying a real
customer name or amount into a committed file.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from agent_core.contribution import contracts as contracts_mod
from agent_core.contribution import currency as currency_mod
from agent_core.contribution import engine as engine_mod
from agent_core.contribution import templates as templates_mod
from agent_core.contribution.config import (
    ALLOCATION_BY_VALUE,
    ALLOCATION_EXACT,
    ENV_TEMPLATE_DIR,
    METHOD_LANDED_TEMPLATE,
    METHOD_PURCHASE_LINE_WAVG,
    METHOD_TALLY_STOCK_RATE,
    METHOD_UNAVAILABLE,
    REPO_ROOT,
)
from agent_core.contribution.service import build_period, last_full_quarter, quarter_bounds
from agent_core.contribution.shipments import (
    build_shipments,
    clearing_by_order,
    coverage,
    parse_exchange_rate,
    parse_family_split_usd,
    parse_order_no,
    parse_usd,
    rate_history,
    unmatched_clearing_total,
)

REAL_LOG = REPO_ROOT / "data" / "audit_log" / "audit_log.jsonl"


def _log_fingerprint() -> tuple[int, str]:
    if not REAL_LOG.exists():
        return (-1, "")
    data = REAL_LOG.read_bytes()
    return (len(data), hashlib.sha256(data).hexdigest())


class _Hermetic(unittest.TestCase):
    """A tmpdir for the templates, and proof the real log did not move."""

    def setUp(self):
        self._before = _log_fingerprint()
        self.addCleanup(self._assert_log_untouched)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self._saved_env = os.environ.get(ENV_TEMPLATE_DIR)
        os.environ[ENV_TEMPLATE_DIR] = str(self.tmp)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        if self._saved_env is None:
            os.environ.pop(ENV_TEMPLATE_DIR, None)
        else:
            os.environ[ENV_TEMPLATE_DIR] = self._saved_env

    def _assert_log_untouched(self):
        self.assertEqual(
            _log_fingerprint(), self._before,
            "the real audit log changed during a contribution test — nothing here may write to data/",
        )


# ---------------------------------------------------------------------------
# Narration parsing — the only way an exchange rate exists in this data
# ---------------------------------------------------------------------------
class TestNarrationParsing(_Hermetic):
    """Shapes taken verbatim from the real narrations (names changed)."""

    def test_usd_amount_with_and_without_a_comma(self):
        self.assertEqual(parse_usd("for USD 31223.12 @ 84.35"), 31223.12)
        self.assertEqual(parse_usd("of USD  34,347.62 (less bonus)"), 34347.62)

    def test_rate_is_anchored_to_the_at_sign(self):
        self.assertEqual(parse_exchange_rate("USD 100 @ 84.35"), 84.35)
        self.assertEqual(parse_exchange_rate("USD 100 @  97.05 (less rebate)"), 97.05)

    def test_a_missing_rate_is_none_not_a_guess(self):
        # Two of the twenty real imports state no rate. Inventing one
        # would silently change that shipment's contribution.
        self.assertIsNone(parse_exchange_rate("Import of material of USD 38291.67"))
        self.assertIsNone(parse_exchange_rate(None))

    def test_an_implausible_rate_is_refused(self):
        # '@ 18' after a narration is a GST percentage, not a USD/INR rate.
        self.assertIsNone(parse_exchange_rate("IGST @ 18"))
        self.assertIsNone(parse_exchange_rate("qty @ 5000"))

    def test_all_three_real_order_spellings(self):
        self.assertEqual(parse_order_no("against Order No. O 1003 for USD 1"), "1003")
        self.assertEqual(parse_order_no("against Order No O  2002 USD 1"), "2002")
        self.assertEqual(parse_order_no("against order no. 2008 of USD  1"), "2008")
        self.assertEqual(parse_order_no("O 3003 USD 40130.24 @ 97.05"), "3003")

    def test_no_order_number_is_none(self):
        self.assertIsNone(parse_order_no("Import of material for USD 8805 @ 97.20"))

    def test_the_family_split_is_read_when_present(self):
        split = parse_family_split_usd("USD 32806.74 ( O 28659.54 + M 4147.20) @ 84.45")
        self.assertEqual(split, {"OMEGA": 28659.54, "MAGNA": 4147.20})

    def test_no_family_split_is_none_rather_than_an_assumed_half(self):
        self.assertIsNone(parse_family_split_usd("USD 32806.74 @ 84.45"))


# ---------------------------------------------------------------------------
# Shipments
# ---------------------------------------------------------------------------
def _purchase(voucher, dt, party, narration, *, invoice, duty=0.0, freight=0.0, fx=0.0,
              inv_lines=None, tax_on_freight=0.0):
    entries = [{"ledger_name": party, "amount": invoice, "is_party_ledger": "Yes"}]
    if duty:
        entries.append({"ledger_name": "Customs Duty - ECL A/c", "amount": duty, "is_party_ledger": "No"})
    if freight:
        entries.append({"ledger_name": "Freight", "amount": freight, "is_party_ledger": "No"})
    if fx:
        entries.append({"ledger_name": "Exchange Fluctuation - Profit/Loss", "amount": fx, "is_party_ledger": "No"})
    # Recoverable tax is always present on a real import and must never
    # be counted as a cost. Note the SIGN: a plain negative "IGST 18%"
    # is already skipped by _ledger_sum's sign filter, so it proves
    # nothing on its own. `tax_on_freight` below is the case that
    # actually exercises the tax filter — a POSITIVE entry whose name
    # also matches the freight pattern.
    entries.append({"ledger_name": "IGST 18%", "amount": -99999.0, "is_party_ledger": "No"})
    if tax_on_freight:
        entries.append({"ledger_name": "IGST 18% on Freight", "amount": tax_on_freight, "is_party_ledger": "No"})
    return {
        "voucher_no": voucher, "date": dt, "party": party, "vch_type": "Purchase",
        "narration": narration, "ledger_entries": entries,
        "inventory_entries": inv_lines or [],
    }


def _clearing_journal(voucher, dt, narration, amount):
    return {
        "voucher_no": voucher, "date": dt, "narration": narration,
        "ledger_entries": [
            {"ledger_name": "O&M Customs Clearance & Carriage Inward Exp", "amount": -amount, "is_party_ledger": "No"},
            {"ledger_name": "IGST 18%", "amount": -1000.0, "is_party_ledger": "No"},
            {"ledger_name": "Test Logistics Pvt Ltd", "amount": amount + 1000.0, "is_party_ledger": "Yes"},
        ],
    }


class TestShipmentBuilding(_Hermetic):
    def setUp(self):
        super().setUp()
        self.purchases = [
            _purchase("PV-1", "2025-04-16", "TEST FOREIGN SUPPLIER LTD.",
                      "Import of material against Order No. O 9001 for USD 10000.00 @ 85.00",
                      invoice=850000.0, duty=255000.0, fx=1000.0),
            _purchase("PV-2", "2026-06-03", "TEST FOREIGN SUPPLIER LTD.",
                      "O 9002 USD 10000.00 @ 97.00", invoice=970000.0, duty=291000.0),
            # Domestic: no USD, must not be treated as an import at all.
            _purchase("PV-3", "2026-07-01", "TEST DOMESTIC SUPPLIER PVT LTD",
                      "Local purchase of spares", invoice=50000.0),
        ]
        self.journals = [
            _clearing_journal("J-1", "2025-04-20", "Sea freight of material, Order No. O 9001", 40000.0),
            _clearing_journal("J-2", "2025-04-25", "LCL handling, Order No. O 9001", 20000.0),
            _clearing_journal("J-3", "2026-06-10", "Clearing with no order reference at all", 15000.0),
        ]
        self.ships = build_shipments(self.purchases, self.journals)

    def test_only_usd_narrated_purchases_are_imports(self):
        self.assertEqual([s.voucher_no for s in self.ships], ["PV-1", "PV-2"])

    def test_clearing_is_summed_from_every_journal_naming_the_order(self):
        first = self.ships[0]
        self.assertEqual(first.clearing_from_journals, 60000.0)
        self.assertEqual(len(first.clearing_journal_vouchers), 2)

    def test_landed_cost_is_invoice_plus_duty_plus_freight_plus_clearing(self):
        self.assertEqual(self.ships[0].landed_cost, 850000.0 + 255000.0 + 60000.0)

    def test_recoverable_gst_is_never_part_of_landed_cost(self):
        """Input GST is credited back, so it is not a cost of the goods.

        The case that matters is a tax ledger whose NAME also matches a
        landed-cost pattern — 'IGST 18% on Freight' matches the freight
        pattern. Without the tax filter its Rs 7,000 lands in `freight`
        and inflates landed cost, and therefore understates contribution,
        on every import. (Mutation-checked: removing the filter fails
        this test. An earlier version of this test used a plain negative
        'IGST 18%' entry and passed with the filter removed, because the
        sign filter alone already excluded it — it proved nothing.)
        """
        ships = build_shipments(
            [_purchase("PV-T", "2025-04-16", "TEST FOREIGN SUPPLIER LTD.",
                       "Import against Order No. O 9005 for USD 100.00 @ 85.00",
                       invoice=8500.0, duty=2000.0, freight=3000.0, tax_on_freight=7000.0)],
            [],
        )
        self.assertEqual(ships[0].freight, 3000.0, "the GST on freight must not be counted as freight")
        self.assertEqual(ships[0].landed_cost, 8500.0 + 2000.0 + 3000.0)
        self.assertEqual(self.ships[0].customs_duty, 255000.0)

    def test_an_unreferenced_clearing_journal_is_reported_not_spread(self):
        # Spreading it across shipments by value would move real money
        # onto lots that may not have incurred it.
        self.assertEqual(unmatched_clearing_total(self.journals), {"amount": 15000.0, "voucher_count": 1})
        self.assertEqual(sum(s.clearing_from_journals for s in self.ships), 60000.0)

    def test_clearing_by_order_keys_on_the_bare_digits(self):
        self.assertEqual(set(clearing_by_order(self.journals)), {"9001"})

    def test_implied_rate_cross_checks_the_stated_one(self):
        self.assertEqual(self.ships[0].implied_rate, 85.0)

    def test_coverage_states_what_is_missing(self):
        cov = coverage(self.ships)
        self.assertEqual(cov["shipments"], 2)
        self.assertEqual(cov["with_exchange_rate"], 2)
        self.assertEqual(cov["with_stock_lines"], 0)
        self.assertEqual(cov["with_clearing_matched"], 1)

    def test_rate_history_excludes_shipments_with_no_rate(self):
        ships = build_shipments(
            [_purchase("PV-9", "2026-01-22", "X", "Import of USD 100", invoice=10000.0)], []
        )
        self.assertEqual(rate_history(ships), [])


# ---------------------------------------------------------------------------
# Unit costs
# ---------------------------------------------------------------------------
class TestUnitCosts(_Hermetic):
    def setUp(self):
        super().setUp()
        self.shipment_rows = [{
            "order_no": "9001", "landed_cost": 1_000_000.0, "voucher_no": "PV-1",
            "shipment_date": "2025-04-16", "supplier_name": "TEST FOREIGN SUPPLIER LTD.",
        }]

    def test_quantity_split_is_flagged_as_an_estimate(self):
        landed = [
            {"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100},
            {"order_no": "9001", "item_name": "TESTPROD B", "qty_received": 100},
        ]
        costs = engine_mod.landed_unit_costs(landed, self.shipment_rows)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 5000.0)
        self.assertEqual(costs["TESTPROD A"].allocation, ALLOCATION_BY_VALUE)
        self.assertTrue(costs["TESTPROD A"].to_row()["is_estimate"])

    def test_a_usd_split_supplied_by_the_company_is_exact(self):
        landed = [
            {"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100, "item_usd_value": 8000},
            {"order_no": "9001", "item_name": "TESTPROD B", "qty_received": 100, "item_usd_value": 2000},
        ]
        costs = engine_mod.landed_unit_costs(landed, self.shipment_rows)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 8000.0)
        self.assertEqual(costs["TESTPROD B"].cost_per_unit, 2000.0)
        self.assertEqual(costs["TESTPROD A"].allocation, ALLOCATION_EXACT)
        self.assertFalse(costs["TESTPROD A"].to_row()["is_estimate"])

    def test_a_row_with_no_quantity_yields_no_cost_at_all(self):
        costs = engine_mod.landed_unit_costs(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": None}], self.shipment_rows
        )
        self.assertEqual(costs, {})

    def test_a_landed_row_for_an_unknown_shipment_is_ignored(self):
        costs = engine_mod.landed_unit_costs(
            [{"order_no": "NOPE", "item_name": "TESTPROD A", "qty_received": 10}], self.shipment_rows
        )
        self.assertEqual(costs, {})

    def test_one_item_across_two_shipments_is_weighted_not_overwritten(self):
        rows = self.shipment_rows + [{"order_no": "9002", "landed_cost": 3_000_000.0}]
        landed = [
            {"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100},
            {"order_no": "9002", "item_name": "TESTPROD A", "qty_received": 100},
        ]
        costs = engine_mod.landed_unit_costs(landed, rows)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 20000.0)  # 4,000,000 / 200
        self.assertEqual(costs["TESTPROD A"].units_basis, 200.0)

    def test_purchase_lines_give_a_weighted_average_excluding_duty(self):
        costs = engine_mod.purchase_line_unit_costs([
            {"product_name": "TESTPROD C", "qty": 10, "line_value": 1000},
            {"product_name": "TESTPROD C", "qty": 30, "line_value": 6000},
        ])
        self.assertEqual(costs["TESTPROD C"].cost_per_unit, 175.0)  # 7000/40
        self.assertEqual(costs["TESTPROD C"].method, METHOD_PURCHASE_LINE_WAVG)
        self.assertIn("Excludes duty and freight", costs["TESTPROD C"].source_note)

    def test_landed_cost_beats_a_purchase_line_for_the_same_item(self):
        # Duty alone is ~30% of invoice value on these imports, so the
        # fuller figure must win.
        costs = engine_mod.resolve_unit_costs(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}],
            self.shipment_rows,
            [{"product_name": "TESTPROD A", "qty": 100, "line_value": 100_000}],
        )
        self.assertEqual(costs["TESTPROD A"].method, METHOD_LANDED_TEMPLATE)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 10000.0)

    def test_a_zero_or_negative_quantity_cannot_divide(self):
        self.assertEqual(engine_mod.purchase_line_unit_costs(
            [{"product_name": "X", "qty": 0, "line_value": 100}]
        ), {})
        self.assertEqual(engine_mod.purchase_line_unit_costs(
            [{"product_name": "X", "qty": -5, "line_value": 100}]
        ), {})


# ---------------------------------------------------------------------------
# Product contribution
# ---------------------------------------------------------------------------
class TestProductContribution(_Hermetic):
    def setUp(self):
        super().setUp()
        self.sales = [
            {"product_name": "TESTPROD A", "qty": 10, "line_value": 100_000},
            {"product_name": "TESTPROD A", "qty": 5, "line_value": 50_000},
            {"product_name": "TESTPROD Z", "qty": 2, "line_value": 20_000},
            {"product_name": "Test Survey Service", "qty": 1, "line_value": 30_000},
        ]
        self.groups = {
            "TESTPROD A": "OMEGA", "TESTPROD Z": "MAGNA",
            "Test Survey Service": "Services",
        }
        self.costs = engine_mod.resolve_unit_costs(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}],
            [{"order_no": "9001", "landed_cost": 500_000.0}],
            [],
        )

    def rows(self):
        return engine_mod.product_contribution(self.sales, self.costs, group_of=self.groups)

    def test_contribution_is_sales_minus_cost_of_goods(self):
        a = next(r for r in self.rows() if r["product_name"] == "TESTPROD A")
        self.assertEqual(a["sales_value"], 150_000.0)
        self.assertEqual(a["cost_of_goods_sold"], 75_000.0)   # 15 units x 5000
        self.assertEqual(a["contribution"], 75_000.0)
        self.assertEqual(a["contribution_pct"], 50.0)

    def test_an_uncosted_product_reports_not_available_never_zero(self):
        z = next(r for r in self.rows() if r["product_name"] == "TESTPROD Z")
        self.assertIsNone(z["cost_of_goods_sold"])
        self.assertIsNone(z["contribution"])
        self.assertIsNone(z["contribution_pct"])
        self.assertEqual(z["cost_method"], METHOD_UNAVAILABLE)

    def test_a_service_is_not_reported_as_100pct_contribution(self):
        s = next(r for r in self.rows() if r["product_name"] == "Test Survey Service")
        self.assertTrue(s["is_service"])
        self.assertIsNone(s["contribution"])
        self.assertEqual(s["cost_method"], "service_no_cogs")

    def test_every_row_carries_a_method(self):
        for row in self.rows():
            self.assertTrue(row["cost_method"], row["product_name"])
            self.assertTrue(row["cost_method_label"], row["product_name"])

    def test_totals_separate_costed_uncosted_and_services(self):
        t = engine_mod.contribution_totals(self.rows())
        self.assertEqual(t["sales_costed"], 150_000.0)
        self.assertEqual(t["sales_uncosted_goods"], 20_000.0)
        self.assertEqual(t["sales_services"], 30_000.0)
        self.assertEqual(t["contribution"], 75_000.0)
        # The percentage is of COSTED sales, never of everything.
        self.assertEqual(t["contribution_pct_of_costed_sales"], 50.0)
        self.assertEqual(t["coverage_pct_of_line_sales"], 75.0)

    def test_totals_never_imply_coverage_it_does_not_have(self):
        t = engine_mod.contribution_totals(self.rows())
        self.assertLess(t["coverage_pct_of_line_sales"], 100.0)
        self.assertEqual(t["products_uncosted"], 1)
        self.assertEqual(t["products_service"], 1)

    def test_rows_are_ranked_by_sales_so_the_md_sees_the_big_ones_first(self):
        self.assertEqual(self.rows()[0]["product_name"], "TESTPROD A")


# ---------------------------------------------------------------------------
# Shipment contribution
# ---------------------------------------------------------------------------
class TestShipmentContribution(_Hermetic):
    def setUp(self):
        super().setUp()
        self.ship_rows = [{
            "order_no": "9001", "voucher_no": "PV-1", "shipment_date": "2025-04-16",
            "supplier_name": "TEST FOREIGN SUPPLIER LTD.", "usd_amount": 10000.0,
            "exchange_rate": 85.0, "invoice_inr": 850000.0, "customs_duty": 150000.0,
            "freight": 0.0, "clearing_and_carriage": 0.0, "landed_cost": 1_000_000.0,
        }]
        self.landed = [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}]
        self.sales = [{"product_name": "TESTPROD A", "qty": 40, "line_value": 600_000}]
        self.costs = engine_mod.resolve_unit_costs(self.landed, self.ship_rows, [])

    def test_landed_cost_per_unit_and_contribution(self):
        row = engine_mod.shipment_contribution(self.ship_rows, self.landed, self.sales, self.costs)[0]
        self.assertEqual(row["units_landed"], 100.0)
        self.assertEqual(row["landed_cost_per_unit"], 10000.0)
        self.assertEqual(row["units_sold_in_period"], 40.0)
        self.assertEqual(row["sales_from_items"], 600_000.0)
        self.assertEqual(row["contribution"], 200_000.0)   # 600k - 40 x 10k
        self.assertEqual(row["contribution_pct"], 33.33)

    def test_a_shipment_with_no_filled_rows_still_shows_its_tally_figures(self):
        row = engine_mod.shipment_contribution(self.ship_rows, [], self.sales, {})[0]
        self.assertEqual(row["landed_cost"], 1_000_000.0)
        self.assertEqual(row["exchange_rate"], 85.0)
        self.assertIsNone(row["units_landed"])
        self.assertIsNone(row["contribution"])
        self.assertEqual(row["cost_method"], METHOD_UNAVAILABLE)
        self.assertIn("landed_costs.xlsx", row["note"])

    def test_the_row_admits_sales_are_not_traced_to_the_lot(self):
        row = engine_mod.shipment_contribution(self.ship_rows, self.landed, self.sales, self.costs)[0]
        self.assertIn("not sales traced to this lot", row["note"])
        self.assertIn("no batch or bill-of-entry", row["note"])


# ---------------------------------------------------------------------------
# Currency
# ---------------------------------------------------------------------------
class TestCurrencyEffect(_Hermetic):
    def setUp(self):
        super().setUp()
        self.rows = [
            {"shipment_date": "2024-04-16", "order_no": "9001", "usd_amount": 10000.0,
             "exchange_rate": 84.0, "invoice_inr": 840000.0, "landed_cost": 1_000_000.0},
            {"shipment_date": "2026-06-03", "order_no": "9002", "usd_amount": 10000.0,
             "exchange_rate": 96.6, "invoice_inr": 966000.0, "landed_cost": 1_200_000.0},
        ]

    def test_the_movement_is_read_from_our_own_vouchers(self):
        m = currency_mod.rate_movement(self.rows)
        self.assertTrue(m["available"])
        self.assertEqual(m["first_rate"], 84.0)
        self.assertEqual(m["last_rate"], 96.6)
        self.assertEqual(m["rate_change_pct"], 15.0)
        self.assertEqual(m["total_usd"], 20000.0)
        self.assertEqual(m["cost_at_actual_rates"], 1_806_000.0)
        self.assertEqual(m["cost_if_all_at_last_rate"], 1_932_000.0)
        self.assertEqual(m["extra_inr_at_latest_rate"], 126_000.0)

    def test_it_says_plainly_that_this_is_not_a_forecast(self):
        self.assertIn("not a forecast", currency_mod.rate_movement(self.rows)["basis"])

    def test_shipments_with_no_rate_are_excluded_not_treated_as_zero(self):
        rows = self.rows + [{"shipment_date": "2026-07-01", "usd_amount": 5000.0, "exchange_rate": None}]
        self.assertEqual(currency_mod.rate_movement(rows)["shipment_count"], 2)

    def test_no_rates_at_all_is_unavailable_rather_than_a_default(self):
        m = currency_mod.rate_movement([{"shipment_date": "2026-01-01", "usd_amount": 100}])
        self.assertFalse(m["available"])
        self.assertIn("no import voucher states an exchange rate", m["reason"].lower())

    def test_reference_rate_is_the_latest_recorded_one(self):
        self.assertEqual(currency_mod.rate_for_reference(self.rows), 96.6)
        self.assertIsNone(currency_mod.rate_for_reference([]))

    def test_what_if_moves_stock_cost_by_the_asked_percentage(self):
        res = currency_mod.what_if(
            5.0, reference_rate=96.6,
            stock_rows=[{"product_name": "TESTPROD A", "closing_qty": 100, "cost_per_unit": 10000.0}],
        )
        self.assertTrue(res["available"])
        self.assertEqual(res["stock_cost_change"], 50_000.0)   # 1,000,000 x 5%
        self.assertEqual(res["hypothetical_rate"], 101.43)

    def test_what_if_on_a_fixed_contract_reduces_contribution_by_the_cost_rise(self):
        res = currency_mod.what_if(
            5.0, reference_rate=96.6,
            contract_rows=[{
                "customer_name": "TEST CUSTOMER", "product_name": "TESTPROD A",
                "qty_sold": 100, "cost_per_unit": 10000.0, "contract_rate": 12000.0,
                "price_revision_allowed": False,
            }],
        )
        self.assertEqual(res["contract_contribution_change"], -50_000.0)
        self.assertEqual(res["contract_detail"][0]["contribution_change"], -50_000.0)

    def test_a_negative_move_is_handled_symmetrically(self):
        res = currency_mod.what_if(
            -5.0, reference_rate=100.0,
            stock_rows=[{"product_name": "A", "closing_qty": 10, "cost_per_unit": 1000.0}],
        )
        self.assertEqual(res["stock_cost_change"], -500.0)

    def test_what_if_refuses_without_a_recorded_rate(self):
        res = currency_mod.what_if(5.0, reference_rate=None)
        self.assertFalse(res["available"])
        self.assertIn("state none", res["reason"])

    def test_what_if_always_declares_itself_hypothetical(self):
        res = currency_mod.what_if(5.0, reference_rate=96.6)
        self.assertIn("HYPOTHETICAL", res["basis"])
        self.assertIn("not a forecast", res["basis"])


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------
class TestContractMargin(_Hermetic):
    def setUp(self):
        super().setUp()
        self.costs = engine_mod.resolve_unit_costs(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}],
            [{"order_no": "9001", "landed_cost": 1_000_000.0}], [],
        )

    def test_no_sheet_means_unavailable_with_the_reason(self):
        res = contracts_mod.contract_margin([], self.costs)
        self.assertFalse(res["available"])
        self.assertIn("contracts.xlsx has not been filled in", res["reason"])
        self.assertEqual(res["contracts"], [])

    def test_margin_is_contract_rate_minus_todays_landed_cost(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "TEST CUSTOMER", "product_name": "TESTPROD A",
              "contract_rate": 12000, "start_date": "2025-04-01", "end_date": "2027-03-31",
              "price_revision_allowed": "no"}],
            self.costs, as_of=date(2026, 12, 14),
        )
        c = res["contracts"][0]
        self.assertEqual(c["cost_per_unit_now"], 10000.0)
        self.assertEqual(c["margin_per_unit"], 2000.0)
        self.assertEqual(c["margin_pct"], 16.67)
        self.assertEqual(c["months_remaining"], 3)
        self.assertIs(c["price_revision_allowed"], False)

    def test_a_contract_below_cost_is_flagged_loss_making(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "TEST CUSTOMER", "product_name": "TESTPROD A",
              "contract_rate": 8000, "start_date": "2025-04-01", "end_date": "2027-03-31",
              "price_revision_allowed": "no"}],
            self.costs, as_of=date(2026, 12, 14),
        )
        c = res["contracts"][0]
        self.assertTrue(c["is_loss_making"])
        self.assertEqual(c["margin_per_unit"], -2000.0)
        self.assertEqual(res["summary"]["loss_making"], 1)
        self.assertEqual(res["summary"]["locked_no_revision"], 1)

    def test_a_thin_margin_is_flagged_low_not_loss_making(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "C", "product_name": "TESTPROD A", "contract_rate": 10500,
              "start_date": "2025-04-01", "end_date": "2027-03-31", "price_revision_allowed": "yes"}],
            self.costs, as_of=date(2026, 12, 14),
        )
        c = res["contracts"][0]
        self.assertFalse(c["is_loss_making"])
        self.assertTrue(c["is_low_margin"])

    def test_a_contract_for_an_uncosted_product_says_so(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "C", "product_name": "NOT IMPORTED", "contract_rate": 500,
              "start_date": "2025-04-01", "end_date": "2027-03-31"}],
            self.costs, as_of=date(2026, 12, 14),
        )
        c = res["contracts"][0]
        self.assertIsNone(c["margin_per_unit"])
        self.assertEqual(c["cost_method"], METHOD_UNAVAILABLE)
        self.assertEqual(res["summary"]["contracts_without_cost"], 1)

    def test_months_remaining_is_zero_not_negative_once_expired(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "C", "product_name": "TESTPROD A", "contract_rate": 12000,
              "start_date": "2023-04-01", "end_date": "2024-03-31"}],
            self.costs, as_of=date(2026, 12, 14),
        )
        c = res["contracts"][0]
        self.assertTrue(c["is_expired"])
        self.assertEqual(c["months_remaining"], 0)

    def test_contribution_in_rupees_uses_the_quantity_actually_sold(self):
        res = contracts_mod.contract_margin(
            [{"customer_name": "TEST CUSTOMER", "product_name": "TESTPROD A", "contract_rate": 12000,
              "start_date": "2025-04-01", "end_date": "2027-03-31"}],
            self.costs,
            sales_by_customer_product={("TEST CUSTOMER", "TESTPROD A"): {"qty": 25.0, "value": 300000.0}},
            as_of=date(2026, 12, 14),
        )
        self.assertEqual(res["contracts"][0]["contribution_total"], 50_000.0)  # 25 x 2000

    def test_several_date_formats_are_accepted(self):
        for value in ("2027-03-31", "31-03-2027", "31/03/2027"):
            res = contracts_mod.contract_margin(
                [{"customer_name": "C", "product_name": "TESTPROD A", "contract_rate": 12000,
                  "start_date": "2025-04-01", "end_date": value}],
                self.costs, as_of=date(2026, 12, 14),
            )
            self.assertEqual(res["contracts"][0]["end_date"], "2027-03-31", value)

    def test_worst_margin_is_listed_first(self):
        res = contracts_mod.contract_margin(
            [
                {"customer_name": "GOOD", "product_name": "TESTPROD A", "contract_rate": 20000,
                 "start_date": "2025-04-01", "end_date": "2027-03-31"},
                {"customer_name": "BAD", "product_name": "TESTPROD A", "contract_rate": 9000,
                 "start_date": "2025-04-01", "end_date": "2027-03-31"},
            ],
            self.costs, as_of=date(2026, 12, 14),
        )
        self.assertEqual(res["contracts"][0]["customer_name"], "BAD")


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
class TestTemplates(_Hermetic):
    def test_a_missing_sheet_is_unavailable_with_a_plain_reason(self):
        read = templates_mod.read_landed_costs()
        self.assertFalse(read.available)
        self.assertIn("has not been filled in yet", read.reason)

    def test_a_generated_template_reads_back_as_empty_not_as_one_row(self):
        # The bug this pins: the first generated template put the column
        # help text in row 2, which read back as one complete row of
        # nonsense because every required cell held text.
        rows = [{"order_no": "9001", "voucher_no": "PV-1", "landed_cost": 1000.0}]
        templates_mod.write_landed_cost_template(templates_mod.landed_costs_path(), rows)
        read = templates_mod.read_landed_costs()
        self.assertFalse(read.available)
        self.assertEqual(read.row_count, 0)
        self.assertEqual(read.skipped_rows, 1)
        self.assertIn("no completed rows", read.reason)

    def test_a_filled_row_is_read(self):
        import pandas as pd

        path = templates_mod.landed_costs_path()
        pd.DataFrame([{
            "order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100,
            "voucher_no": "PV-1",
        }]).to_excel(path, index=False)
        read = templates_mod.read_landed_costs()
        self.assertTrue(read.available)
        self.assertEqual(read.rows[0]["item_name"], "TESTPROD A")

    def test_a_half_filled_row_is_skipped_and_counted_never_completed(self):
        import pandas as pd

        pd.DataFrame([
            {"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100},
            {"order_no": "9001", "item_name": "TESTPROD B", "qty_received": None},
        ]).to_excel(templates_mod.landed_costs_path(), index=False)
        read = templates_mod.read_landed_costs()
        self.assertEqual(read.row_count, 1)
        self.assertEqual(read.skipped_rows, 1)

    def test_a_missing_required_column_is_named(self):
        import pandas as pd

        pd.DataFrame([{"order_no": "9001", "item_name": "A"}]).to_excel(
            templates_mod.landed_costs_path(), index=False
        )
        read = templates_mod.read_landed_costs()
        self.assertFalse(read.available)
        self.assertIn("qty_received", read.reason)

    def test_columns_are_matched_by_name_not_position(self):
        import pandas as pd

        pd.DataFrame([{
            "qty_received": 50, "item_name": "TESTPROD A", "order_no": "9001",
        }]).to_excel(templates_mod.landed_costs_path(), index=False)
        read = templates_mod.read_landed_costs()
        self.assertTrue(read.available)
        self.assertEqual(read.rows[0]["qty_received"], 50)

    def test_a_corrupt_file_does_not_raise(self):
        templates_mod.contracts_path().write_text("this is not a workbook", encoding="utf-8")
        read = templates_mod.read_contracts()
        self.assertFalse(read.available)
        self.assertIn("could not be read", read.reason)

    def test_the_contracts_template_is_written_empty(self):
        templates_mod.write_contracts_template(templates_mod.contracts_path())
        read = templates_mod.read_contracts()
        self.assertFalse(read.available)
        self.assertEqual(read.row_count, 0)


# ---------------------------------------------------------------------------
# Periods
# ---------------------------------------------------------------------------
class TestPeriods(_Hermetic):
    def test_last_full_quarter_never_returns_a_part_quarter(self):
        label, start, end = last_full_quarter(date(2026, 12, 14))
        self.assertEqual((label, start, end), ("Jul-Sep 2026", "2026-07-01", "2026-09-30"))

    def test_the_first_days_of_a_quarter_still_look_back_a_whole_one(self):
        self.assertEqual(last_full_quarter(date(2026, 10, 1))[1:], ("2026-07-01", "2026-09-30"))

    def test_january_looks_back_into_the_previous_year(self):
        self.assertEqual(last_full_quarter(date(2027, 1, 5))[1:], ("2026-10-01", "2026-12-31"))

    def test_quarter_bounds_cover_the_indian_fiscal_shape(self):
        self.assertEqual(quarter_bounds(2026, "Q1"), ("2026-04-01", "2026-06-30"))
        self.assertEqual(quarter_bounds(2026, "Q2"), ("2026-07-01", "2026-09-30"))
        self.assertEqual(quarter_bounds(2026, "Q3"), ("2026-10-01", "2026-12-31"))
        self.assertEqual(quarter_bounds(2026, "Q4"), ("2027-01-01", "2027-03-31"))

    def test_an_unknown_quarter_is_refused(self):
        with self.assertRaises(ValueError):
            quarter_bounds(2026, "Q9")


# ---------------------------------------------------------------------------
# End to end, with every input injected
# ---------------------------------------------------------------------------
class TestBuildPeriodEndToEnd(_Hermetic):
    def setUp(self):
        super().setUp()
        self.tally = {
            "purchase_detail": [
                _purchase("PV-1", "2026-05-01", "TEST FOREIGN SUPPLIER LTD.",
                          "Import against Order No. O 9001 for USD 10000.00 @ 96.00",
                          invoice=960_000.0, duty=40_000.0),
            ],
            "journal_detail": [_clearing_journal("J-1", "2026-05-05", "Freight, Order No. O 9001", 0.0)],
            "sales_detail": [
                {"date": "2026-08-10", "voucher_no": "SV-1", "party": "TEST CUSTOMER",
                 "is_cancelled": "No",
                 "inventory_entries": [
                     {"stock_item_name": "TESTPROD A", "actual_qty": 40, "amount": 600_000},
                     {"stock_item_name": "Test Survey Service", "actual_qty": 1, "amount": 50_000},
                 ]},
                # Out of period — must not appear.
                {"date": "2026-06-10", "voucher_no": "SV-0", "party": "TEST CUSTOMER",
                 "is_cancelled": "No",
                 "inventory_entries": [{"stock_item_name": "TESTPROD A", "actual_qty": 999, "amount": 9_999_999}]},
                # Cancelled — must not appear.
                {"date": "2026-08-11", "voucher_no": "SV-X", "party": "TEST CUSTOMER",
                 "is_cancelled": "Yes",
                 "inventory_entries": [{"stock_item_name": "TESTPROD A", "actual_qty": 500, "amount": 5_000_000}]},
            ],
            "stock_item_master": [
                {"name": "TESTPROD A", "parent": "OMEGA"},
                {"name": "Test Survey Service", "parent": "Services"},
            ],
            "stock_item_current": [],
        }
        self.landed = templates_mod.SheetRead(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}],
            True, "", "injected",
        )
        self.contracts = templates_mod.SheetRead([], False, "contracts.xlsx has not been filled in yet", "injected")

    def run_period(self):
        return build_period(
            "2026-07-01", "2026-09-30", tally=self.tally,
            landed=self.landed, contract_sheet=self.contracts,
            label="Jul-Sep 2026", as_of=date(2026, 12, 14),
        )

    def test_the_period_filter_excludes_other_quarters_and_cancelled_vouchers(self):
        res = self.run_period()
        self.assertEqual(res["sales_line_count"], 2)
        a = next(r for r in res["products"] if r["product_name"] == "TESTPROD A")
        self.assertEqual(a["sales_value"], 600_000.0)

    def test_contribution_flows_through_from_the_landed_sheet(self):
        res = self.run_period()
        a = next(r for r in res["products"] if r["product_name"] == "TESTPROD A")
        self.assertEqual(a["cost_per_unit"], 10000.0)       # 1,000,000 / 100
        self.assertEqual(a["cost_of_goods_sold"], 400_000.0)
        self.assertEqual(a["contribution"], 200_000.0)
        self.assertEqual(a["cost_method"], METHOD_LANDED_TEMPLATE)

    def test_services_are_separated_in_the_totals(self):
        t = self.run_period()["totals"]
        self.assertEqual(t["sales_services"], 50_000.0)
        self.assertEqual(t["sales_costed"], 600_000.0)
        self.assertEqual(t["contribution"], 200_000.0)

    def test_the_shipment_view_is_built_for_the_same_period(self):
        ships = self.run_period()["shipments"]
        self.assertEqual(len(ships), 1)
        self.assertEqual(ships[0]["units_landed"], 100.0)
        self.assertEqual(ships[0]["contribution"], 200_000.0)

    def test_contracts_report_unavailable_without_the_sheet(self):
        self.assertFalse(self.run_period()["contracts"]["available"])

    def test_the_input_status_is_reported_for_both_sheets(self):
        inputs = self.run_period()["inputs"]
        self.assertTrue(inputs["landed_costs"]["available"])
        self.assertFalse(inputs["contracts"]["available"])
        self.assertIn("has not been filled in", inputs["contracts"]["reason"])

    def test_a_period_with_no_sales_does_not_crash(self):
        res = build_period("2020-01-01", "2020-03-31", tally=self.tally,
                           landed=self.landed, contract_sheet=self.contracts)
        self.assertEqual(res["products"], [])
        self.assertIsNone(res["totals"]["contribution_pct_of_costed_sales"])

    def test_the_engine_never_differences_purchases_against_sales(self):
        # The trap from the data check: Jul-Sep 2026 holds one import, so
        # a purchases-minus-sales 'contribution' would be nonsense. The
        # totals must be built from COGS, not from period purchases.
        res = self.run_period()
        self.assertEqual(
            res["totals"]["contribution"],
            res["totals"]["sales_costed"] - res["totals"]["cost_of_goods_sold"],
        )


class TestTallyStockValuationRate(_Hermetic):
    """Tally's own per-item rate — the source the first data check wrongly
    reported as absent.

    The miss was a parsing bug in the CHECK, not missing data:
    float("3 No's") raises, the check swallowed it and skipped every row,
    so 149 populated rates read as zero. These tests pin the parsing that
    broke, because that is where it broke.
    """

    def rows(self):
        return [
            {"name": "TESTPROD A", "closing_rate": "3,716.43/KGS",
             "closing_balance": "40.00 KGS", "costing_method": "FIFO"},
            {"name": "TESTPROD B", "closing_rate": "2,54,662.90/No's",
             "closing_balance": "3 No's", "costing_method": "Avg. Cost"},
            {"name": "TESTPROD NONE", "closing_rate": None,
             "closing_balance": "0 KGS", "costing_method": "FIFO"},
            {"name": "TESTPROD ZERO", "closing_rate": "0.00/CAN",
             "closing_balance": "0.00 CAN", "costing_method": "FIFO"},
        ]

    def test_an_indian_grouped_rate_with_a_unit_suffix_parses(self):
        costs = engine_mod.tally_stock_unit_costs(self.rows())
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 3716.43)
        self.assertEqual(costs["TESTPROD B"].cost_per_unit, 254662.90)

    def test_a_quantity_string_is_never_parsed_as_a_number(self):
        # "3 No's" is a QUANTITY, not a rate. float() on it raises, and an
        # exception swallowed here is exactly how 149 real rates were
        # reported as absent.
        self.assertIsNone(engine_mod._rate_per_unit("3 No's"))
        self.assertIsNone(engine_mod._rate_per_unit("40.00 KGS"))

    def test_a_missing_or_zero_rate_yields_no_cost(self):
        costs = engine_mod.tally_stock_unit_costs(self.rows())
        self.assertNotIn("TESTPROD NONE", costs)
        self.assertNotIn("TESTPROD ZERO", costs)

    def test_the_method_tally_used_is_carried_into_the_note(self):
        costs = engine_mod.tally_stock_unit_costs(self.rows())
        self.assertIn("FIFO", costs["TESTPROD A"].source_note)
        self.assertIn("Avg. Cost", costs["TESTPROD B"].source_note)

    def test_the_note_says_duty_is_excluded(self):
        costs = engine_mod.tally_stock_unit_costs(self.rows())
        self.assertIn("Excludes customs duty", costs["TESTPROD A"].source_note)

    def test_it_beats_a_purchase_line_average(self):
        """The correction that mattered. An item with only two purchase
        lines got a weighted average over 3 units while Tally's own rate
        was computed over the whole stock ledger — which took one real
        product from a reported 0.32% margin to 26.0%."""
        costs = engine_mod.resolve_unit_costs(
            [], [],
            [{"product_name": "TESTPROD A", "qty": 3, "line_value": 1_029_518}],
            stock_rows=self.rows(),
        )
        self.assertEqual(costs["TESTPROD A"].method, METHOD_TALLY_STOCK_RATE)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 3716.43)

    def test_but_a_landed_cost_still_beats_it(self):
        # Tally's rate excludes duty; the landed-cost sheet does not.
        costs = engine_mod.resolve_unit_costs(
            [{"order_no": "9001", "item_name": "TESTPROD A", "qty_received": 100}],
            [{"order_no": "9001", "landed_cost": 1_000_000.0}],
            [], stock_rows=self.rows(),
        )
        self.assertEqual(costs["TESTPROD A"].method, METHOD_LANDED_TEMPLATE)
        self.assertEqual(costs["TESTPROD A"].cost_per_unit, 10000.0)

    def test_stock_rows_are_optional(self):
        self.assertEqual(engine_mod.resolve_unit_costs([], [], []), {})


class TestCurrencyReconstructionIsLabelled(_Hermetic):
    """USD x rate is NOT what Tally booked, and the gap is material."""

    def rows(self):
        return [
            # Narration USD gross of a rebate that was never paid: the
            # invoice is lower than usd x rate. Real shape, order 1007.
            {"shipment_date": "2024-04-16", "order_no": "9001", "usd_amount": 10000.0,
             "exchange_rate": 84.0, "invoice_inr": 800000.0, "landed_cost": 1_000_000.0},
            {"shipment_date": "2026-06-03", "order_no": "9002", "usd_amount": 10000.0,
             "exchange_rate": 96.6, "invoice_inr": 960000.0, "landed_cost": 1_200_000.0},
        ]

    def test_both_the_reconstruction_and_the_booked_total_are_reported(self):
        m = currency_mod.rate_movement(self.rows())
        self.assertEqual(m["cost_at_actual_rates"], 1_806_000.0)      # usd x rate
        self.assertEqual(m["invoice_inr_actually_booked"], 1_760_000.0)
        self.assertEqual(m["reconstruction_gap"], 46_000.0)

    def test_the_basis_warns_which_figure_is_which(self):
        basis = currency_mod.rate_movement(self.rows())["basis"]
        self.assertIn("RECONSTRUCTION", basis)
        self.assertIn("gross of a rebate", basis)
        self.assertIn("Quote the booked figure", basis)

    def test_the_repricing_stays_like_for_like_on_the_gross_dollars(self):
        # The extra-cost headline compares gross USD at one rate against
        # gross USD at another. Mixing the booked figure into one side
        # would overstate it by the whole rebate.
        m = currency_mod.rate_movement(self.rows())
        self.assertEqual(m["extra_inr_at_latest_rate"],
                         round(m["total_usd"] * m["last_rate"] - m["cost_at_actual_rates"], 2))


if __name__ == "__main__":
    unittest.main()
