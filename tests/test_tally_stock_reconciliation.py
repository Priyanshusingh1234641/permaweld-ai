"""Stock-vs-Tally Reconciliation — Phase 1 (backend engine) tests.

Every live Tally call this module makes is mocked here — see
agent_core/stock_intelligence/tally_stock_reconciliation.py's own module
docstring for the full empirical investigation (two disproven designs,
the real one this module implements, and the confirmed, named facts
about this real company) that this test file guards against regressing.

Patch targets: utils.tally_connector.* functions are patched on their
OWN module (the reconciliation module does `import utils.tally_connector
as tally_connector`, a module-level alias, so patching the original
always takes effect — same convention tests/test_phase27_tally_ingestion.py
already uses). classify_stock_item/get_target_companies/
verify_target_company/_month_windows are `from X import Y` bindings in
the reconciliation module itself, so they're patched on THAT module.
"""
from __future__ import annotations

import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MOD = "agent_core.stock_intelligence.tally_stock_reconciliation"


def _voucher(voucher_no: str, date: str, items: list[dict]) -> dict:
    """items: list of {"stock_item_name", "actual_qty", "amount", "direction"}"""
    return {
        "date": date, "voucher_no": voucher_no, "vch_type": "x",
        "party": "Acme", "is_cancelled": "No", "is_deleted": "No", "is_optional": "No",
        "ledger_entries": [],
        "inventory_entries": [
            {"stock_item_name": i["stock_item_name"], "actual_qty": i["actual_qty"], "amount": i["amount"], "direction": i.get("direction")}
            for i in items
        ],
    }


class TestCurrentFyStart(unittest.TestCase):
    def test_reads_the_last_configured_companys_from_date(self):
        with patch(f"{MOD}.get_target_companies", return_value=[
            {"name": "Old Co", "from": "2024-04-01", "to": "2025-03-31"},
            {"name": "Permaweld Private Limited 2026-27", "from": "2026-04-01", "to": None},
        ]):
            from agent_core.stock_intelligence.tally_stock_reconciliation import current_fy_start

            self.assertEqual(current_fy_start(), "20260401")


class TestFetchItemClosingMap(unittest.TestCase):
    def test_excludes_rows_that_are_real_stock_group_names_not_items(self):
        """Regression guard for the real finding: a blank-quantity
        heuristic alone is NOT enough (one real non-group row,
        "Commission on Sale", also has a blank quantity) — exclusion
        must be by real group name, from fetch_stock_groups_live()."""
        from agent_core.stock_intelligence.tally_stock_reconciliation import fetch_item_closing_map

        with patch(f"{MOD}.tally_connector.fetch_stock_groups_live", return_value=[{"name": "OMEGA"}, {"name": "VALVES"}]), \
             patch(f"{MOD}.tally_connector.fetch_stock_summary_item_level_live", return_value=[
                 {"name": "OMEGA", "closing_qty": 0.0, "closing_value": 0.0, "closing_rate": None},
                 {"name": "OMEGA 65 5KG", "closing_qty": 185.0, "closing_value": 552490.6, "closing_rate": 2986.44},
             ]), \
             patch(f"{MOD}.time.sleep"):
            result = fetch_item_closing_map("20261202")

        self.assertNotIn("OMEGA", result)
        self.assertEqual(result["OMEGA 65 5KG"]["closing_qty"], 185.0)


class TestFetchItemMovement(unittest.TestCase):
    def test_purchase_and_sales_are_inward_and_outward(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import fetch_item_movement

        def fetch(vtype, _from, _to):
            if vtype == "Purchase":
                return [_voucher("P-1", "20261125", [{"stock_item_name": "ITEM-A", "actual_qty": 10, "amount": 1000}])]
            if vtype == "Sales":
                return [_voucher("S-1", "20261126", [{"stock_item_name": "ITEM-A", "actual_qty": 3, "amount": 300}])]
            return []

        with patch(f"{MOD}.tally_connector.fetch_voucher_register_detail_live", side_effect=fetch), patch(f"{MOD}.time.sleep"):
            result = fetch_item_movement("20261101", "20261130")

        self.assertEqual(result["ITEM-A"]["inward_qty"], 10)
        self.assertEqual(result["ITEM-A"]["outward_qty"], 3)

    def test_credit_note_is_inward_debit_note_is_outward(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import fetch_item_movement

        def fetch(vtype, _from, _to):
            if vtype == "Credit Note":
                return [_voucher("CN-1", "20261125", [{"stock_item_name": "ITEM-B", "actual_qty": 2, "amount": 200}])]
            if vtype == "Debit Note":
                return [_voucher("DN-1", "20261125", [{"stock_item_name": "ITEM-B", "actual_qty": 1, "amount": 100}])]
            return []

        with patch(f"{MOD}.tally_connector.fetch_voucher_register_detail_live", side_effect=fetch), patch(f"{MOD}.time.sleep"):
            result = fetch_item_movement("20261101", "20261130")

        self.assertEqual(result["ITEM-B"]["inward_qty"], 2)
        self.assertEqual(result["ITEM-B"]["outward_qty"], 1)

    def test_stock_journal_direction_comes_from_the_line_itself(self):
        """Regression guard for the real parser extension: Stock Journal
        uses its own INVENTORYENTRIESIN.LIST/INVENTORYENTRIESOUT.LIST,
        not the standard ALLINVENTORYENTRIES.LIST every other voucher
        type uses — direction must be read per-line, never assumed from
        the voucher type the way Purchase/Sales/Credit/Debit Note are."""
        from agent_core.stock_intelligence.tally_stock_reconciliation import fetch_item_movement

        def fetch(vtype, _from, _to):
            if vtype == "Stock Journal":
                return [_voucher("SJ-1", "20261125", [
                    {"stock_item_name": "ITEM-C", "actual_qty": 1, "amount": -1000, "direction": "in"},
                    {"stock_item_name": "ITEM-D", "actual_qty": 1, "amount": 500, "direction": "out"},
                ])]
            return []

        with patch(f"{MOD}.tally_connector.fetch_voucher_register_detail_live", side_effect=fetch), patch(f"{MOD}.time.sleep"):
            result = fetch_item_movement("20261101", "20261130")

        self.assertEqual(result["ITEM-C"]["inward_qty"], 1)
        self.assertEqual(result["ITEM-C"]["inward_value"], 1000)  # abs() — sign is not direction
        self.assertEqual(result["ITEM-D"]["outward_qty"], 1)


class TestBuildItemReconciliation(unittest.TestCase):
    def _patch_common(self, master_rows=None, opening_rows=None, closing_rows=None, movement_vouchers=None, group_names=None,
                       real_to_date="20261130", master_opening_rows=None):
        master_rows = master_rows if master_rows is not None else []
        opening_rows = opening_rows if opening_rows is not None else []
        closing_rows = closing_rows if closing_rows is not None else []
        group_names = group_names if group_names is not None else []
        movement_vouchers = movement_vouchers or {}

        def fetch_summary(_from, to_date):
            # opening is called with to_date = day before from_date; closing with the real to_date.
            return opening_rows if to_date != real_to_date else closing_rows

        def fetch_voucher(vtype, _from, _to):
            return movement_vouchers.get(vtype, [])

        patches = [
            patch(f"{MOD}.tally_connector.is_tally_running", return_value=True),
            patch(f"{MOD}.verify_target_company", return_value="Permaweld Private Limited 2026-27"),
            patch(f"{MOD}.tally_connector.fetch_stock_item_current_balances_live", return_value=master_rows),
            patch(f"{MOD}.tally_connector.fetch_stock_groups_live", return_value=[{"name": n} for n in group_names]),
            patch(f"{MOD}.tally_connector.fetch_stock_summary_item_level_live", side_effect=fetch_summary),
            patch(f"{MOD}.tally_connector.fetch_voucher_register_detail_live", side_effect=fetch_voucher),
            patch(f"{MOD}.current_fy_start", return_value="20260401"),
            patch(f"{MOD}.time.sleep"),
        ]
        if master_opening_rows is not None:
            patches.append(patch(f"{MOD}.tally_connector.fetch_stock_item_masters_live", return_value=master_opening_rows))
        return patches

    def test_tally_unavailable_is_reported_honestly(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        with patch(f"{MOD}.tally_connector.is_tally_running", return_value=False):
            result = build_item_reconciliation("20261101", "20261130")

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")
        self.assertEqual(result["items"], [])

    def test_company_mismatch_is_reported_honestly_with_both_names(self):
        from utils.tally_company import CompanyMismatchError
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        with patch(f"{MOD}.tally_connector.is_tally_running", return_value=True), \
             patch(f"{MOD}.verify_target_company", side_effect=CompanyMismatchError(["Configured Co"], "Actually Open Co")):
            result = build_item_reconciliation("20261101", "20261130")

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(result["configured_company"], "Configured Co")
        self.assertEqual(result["actual_company"], "Actually Open Co")

    def test_an_item_with_no_movement_and_matching_open_close_is_never_flagged(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [{"name": "OMEGA 64 5KG", "parent": "OMEGA", "category": " Not Applicable", "base_units": "KGS", "costing_method": "FIFO"}]
        opening = [{"name": "OMEGA 64 5KG", "closing_qty": 5.0, "closing_value": 12983.32, "closing_rate": 2596.66}]
        closing = [{"name": "OMEGA 64 5KG", "closing_qty": 5.0, "closing_value": 12983.32, "closing_rate": 2596.66}]
        patches = self._patch_common(master_rows=master, opening_rows=opening, closing_rows=closing, group_names=["OMEGA"])
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            result = build_item_reconciliation("20261101", "20261130")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(len(result["items"]), 1)
        self.assertFalse(result["items"][0]["mismatch"])
        self.assertEqual(result["mismatches"], [])

    def test_opening_plus_inward_minus_outward_mismatching_closing_is_flagged_with_root_cause(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [{"name": "ITEM-X", "parent": "GRP", "category": "", "base_units": "NOS", "costing_method": "Avg. Cost"}]
        opening = [{"name": "ITEM-X", "closing_qty": 100.0, "closing_value": 1000.0, "closing_rate": 10.0}]
        closing = [{"name": "ITEM-X", "closing_qty": 100.0, "closing_value": 1000.0, "closing_rate": 10.0}]  # didn't actually drop despite a real sale below
        movement = {"Sales": [_voucher("S-1", "20261126", [{"stock_item_name": "ITEM-X", "actual_qty": 10, "amount": 100}])]}
        patches = self._patch_common(master_rows=master, opening_rows=opening, closing_rows=closing, movement_vouchers=movement, group_names=["GRP"])
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            result = build_item_reconciliation("20261101", "20261130")

        self.assertEqual(len(result["mismatches"]), 1)
        m = result["mismatches"][0]
        self.assertEqual(m["item"], "ITEM-X")
        self.assertEqual(m["app_value"], 90.0)   # opening 100 - outward 10
        self.assertEqual(m["tally_value"], 100.0)
        self.assertEqual(m["difference"], -10.0)
        self.assertIn("ITEM-X", m["root_cause"])

    def test_service_items_are_excluded_from_physical_reconciliation(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [{"name": "Air Leak Survey", "parent": "Services", "category": "", "base_units": "Survey", "costing_method": "Avg. Cost"}]
        patches = self._patch_common(master_rows=master, opening_rows=[], closing_rows=[], group_names=["Services"])
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            with patch(f"{MOD}.classify_stock_item", return_value={"business_unit": "SERVICES"}):
                result = build_item_reconciliation("20261101", "20261130")

        self.assertEqual(result["items"], [])

    def test_zero_and_negative_stock_are_flagged_never_hidden(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [
            {"name": "ZERO-ITEM", "parent": "GRP", "category": "", "base_units": "NOS", "costing_method": "FIFO"},
            {"name": "NEG-ITEM", "parent": "GRP", "category": "", "base_units": "NOS", "costing_method": "FIFO"},
        ]
        opening = [
            {"name": "ZERO-ITEM", "closing_qty": 0.0, "closing_value": 0.0, "closing_rate": None},
            {"name": "NEG-ITEM", "closing_qty": -5.0, "closing_value": -500.0, "closing_rate": 100.0},
        ]
        closing = opening
        patches = self._patch_common(master_rows=master, opening_rows=opening, closing_rows=closing, group_names=["GRP"])
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            result = build_item_reconciliation("20261101", "20261130")

        by_name = {i["item"]: i for i in result["items"]}
        self.assertTrue(by_name["ZERO-ITEM"]["is_zero"])
        self.assertFalse(by_name["ZERO-ITEM"]["is_negative"])
        self.assertTrue(by_name["NEG-ITEM"]["is_negative"])

    def test_reorder_level_and_batch_wise_are_honestly_not_fabricated(self):
        """Confirmed live facts for this real company: 0/283 items have a
        reorder level set in Tally, and a per-batch breakdown isn't
        built yet (even though batches ARE genuinely used by some
        items — corrected finding, see module docstring) — neither may
        ever be fabricated, even when a real value could plausibly be
        guessed."""
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [{"name": "ITEM-Y", "parent": "GRP", "category": "", "base_units": "NOS", "costing_method": "FIFO"}]
        patches = self._patch_common(master_rows=master, opening_rows=[], closing_rows=[], group_names=["GRP"])
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7]:
            result = build_item_reconciliation("20261101", "20261130")

        item = result["items"][0]
        self.assertEqual(item["reorder_level"], "DATA_NOT_AVAILABLE")
        self.assertEqual(item["batch_wise"], "DATA_NOT_AVAILABLE")

    def test_the_fy_first_month_reads_opening_from_the_item_master_not_the_report(self):
        """Real bug fix: querying the Stock Summary report for a date
        right at/before this company's own books-beginning is as
        unreliable as querying too close to "now" — confirmed live,
        "MAGNA 303 10G" read 10.00 KGS "as of 2026-03-31" via the report
        while the item master's own $OpeningBalance said 21.00 KGS, and
        49/50 April mismatches carried unchanged into May, proving the
        error sits at the opening, not an ongoing gap. The FY's first
        month must use fetch_master_opening_map() instead."""
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_item_reconciliation

        master = [{"name": "MAGNA 303 10G", "parent": "MAGNA", "category": "", "base_units": "KGS", "costing_method": "FIFO",
                   "opening_balance": "21.00 KGS", "opening_value": "3,12,553.30"}]
        closing = [{"name": "MAGNA 303 10G", "closing_qty": 25.0, "closing_value": 350000.0, "closing_rate": 14000.0}]
        # This item-level report fetch is also used to resolve opening for
        # any LATER month — stubbed to return something clearly WRONG
        # (10.0) to prove the first-month path never calls it for opening.
        wrong_report_opening = [{"name": "MAGNA 303 10G", "closing_qty": 10.0, "closing_value": 140000.0, "closing_rate": 14000.0}]
        patches = self._patch_common(
            master_rows=master, opening_rows=wrong_report_opening, closing_rows=closing, group_names=["MAGNA"],
            real_to_date="20260430", master_opening_rows=master,
        )
        with ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            result = build_item_reconciliation("20260401", "20260430")  # from_date == current_fy_start()

        item = result["items"][0]
        self.assertEqual(item["opening_qty"], 21.0)  # master's own, not the report's 10.0
        self.assertEqual(item["opening_value"], 312553.3)


class TestBuildMonthlyReconciliation(unittest.TestCase):
    """build_monthly_reconciliation() is the reliable way to reconcile a
    wide date range (see module docstring's 4th finding) — it must call
    build_item_reconciliation() once per calendar month, never one call
    spanning many months at once."""

    def test_calls_build_item_reconciliation_once_per_calendar_month(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_monthly_reconciliation

        calls = []

        def fake_build(from_date, to_date):
            calls.append((from_date, to_date))
            return {"status": "OK", "source_company": "Co", "from_date": from_date, "to_date": to_date, "items": [], "mismatches": []}

        with patch(f"{MOD}.tally_connector.is_tally_running", return_value=True), \
             patch(f"{MOD}.build_item_reconciliation", side_effect=fake_build), \
             patch(f"{MOD}.time.sleep"):
            result = build_monthly_reconciliation("20260401", "20260615")

        self.assertEqual(result["status"], "OK")
        self.assertEqual([c[0] for c in calls], ["20260401", "20260501", "20260601"])
        self.assertEqual([c[1] for c in calls], ["20260430", "20260531", "20260615"])

    def test_the_last_month_is_marked_provisional_when_it_reaches_today(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_monthly_reconciliation

        def fake_build(from_date, to_date):
            return {"status": "OK", "source_company": "Co", "from_date": from_date, "to_date": to_date, "items": [], "mismatches": []}

        with patch(f"{MOD}.tally_connector.is_tally_running", return_value=True), \
             patch(f"{MOD}.build_item_reconciliation", side_effect=fake_build), \
             patch(f"{MOD}._today_str", return_value="20261202"), \
             patch(f"{MOD}.time.sleep"):
            result = build_monthly_reconciliation("20260401", "20261202")

        self.assertFalse(result["months"][0]["provisional"])  # April — long settled
        self.assertTrue(result["months"][-1]["provisional"])  # Dec 1-2 — still in progress

    def test_a_tally_unavailable_month_short_circuits_the_whole_call(self):
        """Never partial-fabricate the remaining months once one fails."""
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_monthly_reconciliation

        with patch(f"{MOD}.tally_connector.is_tally_running", return_value=True), \
             patch(f"{MOD}.build_item_reconciliation", return_value={"status": "TALLY_UNAVAILABLE", "from_date": "x", "to_date": "y", "items": []}), \
             patch(f"{MOD}.time.sleep"):
            result = build_monthly_reconciliation("20260401", "20260615")

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")


class TestFetchMasterOpeningMap(unittest.TestCase):
    def test_parses_the_compound_opening_balance_text(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import fetch_master_opening_map

        with patch(f"{MOD}.tally_connector.fetch_stock_item_masters_live", return_value=[
            {"name": "MAGNA 303 10G", "opening_balance": "21.00 KGS", "opening_value": "3,12,553.30"},
            {"name": "ZERO-ITEM", "opening_balance": None, "opening_value": "0.00"},
        ]):
            result = fetch_master_opening_map()

        self.assertEqual(result["MAGNA 303 10G"]["closing_qty"], 21.0)
        self.assertEqual(result["MAGNA 303 10G"]["closing_value"], 312553.3)
        self.assertEqual(result["ZERO-ITEM"]["closing_qty"], 0.0)


class TestBuildTotals(unittest.TestCase):
    def test_sums_by_group_and_groups_missing_values_as_not_applicable(self):
        from agent_core.stock_intelligence.tally_stock_reconciliation import build_totals

        items = [
            {"stock_group": "OMEGA", "stock_category": None, "opening_value": 100.0, "closing_value": 90.0},
            {"stock_group": "OMEGA", "stock_category": None, "opening_value": 50.0, "closing_value": 50.0},
            {"stock_group": "VALVES", "stock_category": None, "opening_value": 10.0, "closing_value": 10.0},
        ]
        group_totals = build_totals(items, "stock_group")
        by_group = {g["stock_group"]: g for g in group_totals}
        self.assertEqual(by_group["OMEGA"]["opening_value"], 150.0)
        self.assertEqual(by_group["OMEGA"]["item_count"], 2)
        self.assertEqual(by_group["VALVES"]["closing_value"], 10.0)

        category_totals = build_totals(items, "stock_category")
        self.assertEqual(len(category_totals), 1)
        self.assertEqual(category_totals[0]["stock_category"], "NOT_APPLICABLE")
        self.assertEqual(category_totals[0]["item_count"], 3)


if __name__ == "__main__":
    unittest.main()
