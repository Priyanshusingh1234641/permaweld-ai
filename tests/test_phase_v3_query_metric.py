"""MASTER TASK v3, Part 3 — agent_core/analytics_store/query_metric.py.

A real, isolated DuckDB fixture (never the live analytics store) backs
every test here, so this suite never depends on live Tally data or the
real data/ directory.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import agent_core.analytics_store.query_metric as qm


def _fixture_connection() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("""
        CREATE TABLE sales_detail_lines (
            date VARCHAR, voucher_no VARCHAR, vch_type VARCHAR, party VARCHAR,
            canonical_customer_id VARCHAR, stock_item_name VARCHAR, actual_qty DOUBLE,
            rate_display VARCHAR, amount DOUBLE, product_group VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO sales_detail_lines VALUES
        ('2025-04-15', 'V1', 'Sales', 'Acme Ltd', 'cust_1', 'OMEGA 85 5KG', 10, '100/KGS', 1000.0, 'OMEGA'),
        ('2025-05-20', 'V2', 'Sales', 'Acme Ltd', 'cust_1', 'MAGNA 405 8G', 5, '200/TUBE', 1000.0, 'MAGNA'),
        ('2025-06-10', 'V3', 'Sales', 'Beta Traders', 'cust_2', 'OMEGA 85 5KG', 20, '100/KGS', 2000.0, 'OMEGA'),
        ('2026-04-01', 'V4', 'Sales', 'Beta Traders', 'cust_2', 'OMEGA 85 5KG', 1, '100/KGS', 100.0, 'OMEGA'),
        ('2025-07-01', 'V5', 'Sales', 'Gamma Co', 'cust_3', 'UNKNOWN ITEM', 1, '50/No', 50.0, NULL)
    """)
    # Real bug fix, 2026-12-02: voucher-level `sales` table, the one
    # query_metric's sales_amount now uses as its totals_table (mirrors
    # purchase_amount's own 2026-11-10 fix) — matches Tally's own Sales
    # Register total exactly (confirmed live). Per-voucher totals here
    # equal the sum of that voucher's own sales_detail_lines rows (V1=
    # 1000, V2=1000, V3=2000, V4=100, V5=50) so every pre-existing total
    # stays numerically identical to before; V6 is a sales voucher with
    # NO corresponding sales_detail_lines row at all (a service-only
    # invoice) — the real-world case the old line-item-only sum missed
    # entirely, exercised by the dedicated totals_table tests below.
    con.execute("""
        CREATE TABLE sales (
            date VARCHAR, voucher_no VARCHAR, party VARCHAR, vch_type VARCHAR,
            amount DOUBLE, source_company VARCHAR, canonical_customer_id VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO sales VALUES
        ('2025-04-15', 'V1', 'Acme Ltd', 'Sales', 1000.0, 'Co', 'cust_1'),
        ('2025-05-20', 'V2', 'Acme Ltd', 'Sales', 1000.0, 'Co', 'cust_1'),
        ('2025-06-10', 'V3', 'Beta Traders', 'Sales', 2000.0, 'Co', 'cust_2'),
        ('2026-04-01', 'V4', 'Beta Traders', 'Sales', 100.0, 'Co', 'cust_2'),
        ('2025-07-01', 'V5', 'Gamma Co', 'Sales', 50.0, 'Co', 'cust_3'),
        ('2025-07-15', 'V6', 'Gamma Co', 'Sales', 500.0, 'Co', 'cust_3')
    """)
    con.execute("""
        CREATE TABLE purchase_detail_lines (
            date VARCHAR, voucher_no VARCHAR, vch_type VARCHAR, party VARCHAR,
            canonical_customer_id VARCHAR, stock_item_name VARCHAR, actual_qty DOUBLE,
            rate_display VARCHAR, amount DOUBLE, product_group VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO purchase_detail_lines VALUES
        ('2025-04-10', 'P1', 'Purchase', 'Supplier A', NULL, 'OMEGA 85 5KG', 100, '80/KGS', -8000.0, 'OMEGA')
    """)
    # Real bug fix 2026-11-10 (Part 3 review): voucher-level `purchase`
    # table, the one query_metric's purchase_amount now uses as its
    # totals_table (see query_metric.py's own comment on _METRICS). P2
    # has NO corresponding row in purchase_detail_lines at all — mirrors
    # the real, confirmed-live finding that most of this business's
    # purchase vouchers carry no stock/inventory line, so the old
    # line-item-only sum undercounted badly.
    con.execute("""
        CREATE TABLE purchase (
            date VARCHAR, voucher_no VARCHAR, party VARCHAR, vch_type VARCHAR,
            amount DOUBLE, source_company VARCHAR, canonical_customer_id VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO purchase VALUES
        ('2025-04-10', 'P1', 'Supplier A', 'Purchase', 8000.0, 'Co', NULL),
        ('2025-04-20', 'P2', 'Supplier B', 'Purchase', 15000.0, 'Co', NULL),
        ('2026-04-05', 'P3', 'Supplier A', 'Purchase', 3000.0, 'Co', NULL)
    """)
    con.execute("""
        CREATE TABLE ledger_master (
            name VARCHAR, parent VARCHAR, opening_balance VARCHAR, closing_balance VARCHAR,
            gstin VARCHAR, state VARCHAR, source_company VARCHAR,
            opening_balance_value DOUBLE, closing_balance_value DOUBLE
        )
    """)
    con.execute("""
        INSERT INTO ledger_master VALUES
        ('Acme Ltd', 'Sundry Debtors', '0', '0', NULL, 'Maharashtra', 'Co', 0.0, 0.0),
        ('Beta Traders', 'Sundry Debtors', '0', '0', NULL, 'Karnataka', 'Co', 0.0, 0.0),
        ('Supplier A', 'Sundry Creditors', '0', '0', NULL, 'Gujarat', 'Co', 0.0, 0.0),
        ('Supplier B', 'Sundry Creditors', '0', '0', NULL, 'Tamil Nadu', 'Co', 0.0, 0.0)
    """)
    # Real bug fix, 2026-11-10 (Part 3 review): `debtor_creditor_bucket`
    # is the resolved-group-hierarchy column loaders.py's load_ledger_
    # outstanding() now attaches (see its own comment) — a real creditor
    # row (Gamma Supplier) is included here specifically so the fix
    # (outstanding_amount is scoped to Sundry Debtors only) is actually
    # exercised, not accidentally passing because the fixture never had
    # a creditor to wrongly include.
    con.execute("""
        CREATE TABLE ledger_outstanding (
            name VARCHAR, parent VARCHAR, opening_balance VARCHAR, closing_balance VARCHAR,
            gstin VARCHAR, state VARCHAR, source_company VARCHAR, closing_balance_value DOUBLE,
            debtor_creditor_bucket VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO ledger_outstanding VALUES
        ('Acme Ltd', 'Sundry Debtors', '5000', '5000', NULL, 'Maharashtra', 'Co', 5000.0, 'Sundry Debtors'),
        ('Beta Traders', 'Sundry Debtors', '3000', '3000', NULL, 'Karnataka', 'Co', 3000.0, 'Sundry Debtors'),
        ('Gamma Supplier', 'Sundry Creditors', '9000', '9000', NULL, 'Gujarat', 'Co', 9000.0, 'Sundry Creditors')
    """)
    con.execute("""
        CREATE TABLE stock_item_current (
            name VARCHAR, parent VARCHAR, base_units VARCHAR, closing_balance VARCHAR,
            closing_value VARCHAR, closing_rate VARCHAR, source_company VARCHAR,
            closing_balance_qty DOUBLE, closing_balance_unit VARCHAR, closing_value_amount DOUBLE
        )
    """)
    con.execute("""
        INSERT INTO stock_item_current VALUES
        ('OMEGA 85 5KG', 'OMEGA', 'KGS', '50', '5000', '100', 'Co', 50.0, 'KGS', 5000.0),
        ('MAGNA 405 8G', 'MAGNA', 'TUBE', '10', '2000', '200', 'Co', 10.0, 'TUBE', 2000.0)
    """)
    return con


class _FakeCanonicalRecord:
    def __init__(self, display_name: str) -> None:
        self.display_name = display_name


class _FakeIdentityStore:
    """MASTER TASK v3, Item 8a (2026-11-10): mirrors exactly the
    cust_1/cust_2/cust_3 -> real-name mapping the fixture's own
    sales_detail_lines rows already encode, standing in for the real
    customer_identity store (which the live app would have genuinely
    populated at ingestion time)."""

    _NAMES = {"cust_1": "Acme Ltd", "cust_2": "Beta Traders", "cust_3": "Gamma Co"}

    def get_canonical(self, canonical_customer_id: str):
        name = self._NAMES.get(canonical_customer_id)
        return _FakeCanonicalRecord(name) if name else None


class TestQueryMetricBasics(unittest.TestCase):
    def setUp(self):
        self._con = _fixture_connection()
        patcher = patch.object(qm, "get_connection", return_value=self._con)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._con.close)

        identity_patcher = patch(
            "agent_core.customer_identity.store.get_customer_identity_store",
            return_value=_FakeIdentityStore(),
        )
        identity_patcher.start()
        self.addCleanup(identity_patcher.stop)

    def test_unknown_metric_is_a_clean_error_never_raises(self):
        result = qm.query_metric("not_a_real_metric")
        self.assertEqual(result["status"], "error")
        self.assertIn("Unknown metric", result["message"])

    def test_total_sales_no_dimension(self):
        """sales_amount's "none" dimension uses the voucher-level `sales`
        totals_table (2026-12-02 fix, mirrors purchase_amount) — V6
        (500.0, a service-only sale with no sales_detail_lines row at
        all) is real revenue Tally's own Sales Register counts, so it is
        included here even though the line-item table never had it."""
        result = qm.query_metric("sales_amount", dimension="none")
        self.assertEqual(result["status"], "success")
        self.assertAlmostEqual(result["total"], 1000.0 + 1000.0 + 2000.0 + 100.0 + 50.0 + 500.0, delta=0.01)
        self.assertEqual(result["caveat"], qm._METRICS["sales_amount"].totals_caveat)
        self.assertIn("matches Tally's own Sales Register", result["caveat"])

    def test_sales_by_product_group_sums_correctly_and_unclassified_is_grouped(self):
        result = qm.query_metric("sales_amount", dimension="product_group")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 1000.0 + 2000.0 + 100.0, delta=0.01)
        self.assertAlmostEqual(by_group["MAGNA"], 1000.0, delta=0.01)
        self.assertAlmostEqual(by_group["Unclassified"], 50.0, delta=0.01)

    def test_the_exact_gate3_sample_question_omega_magna_sales_year_wise(self):
        """'Omega Magna sales year-wise' — the exact sample question named
        in the task's GATE 3 ask. FY Apr-Mar convention: 2025-04-15/
        2025-05-20/2025-06-10 are FY2025-26; 2026-04-01 is FY2026-27."""
        omega = qm.query_metric("sales_amount", dimension="fiscal_year", filters={"product_group": "OMEGA"})
        by_fy = {r["fiscal_year"]: r["value"] for r in omega["rows"]}
        self.assertAlmostEqual(by_fy["2025-26"], 3000.0, delta=0.01)
        self.assertAlmostEqual(by_fy["2026-27"], 100.0, delta=0.01)

        magna = qm.query_metric("sales_amount", dimension="fiscal_year", filters={"product_group": "MAGNA"})
        by_fy_m = {r["fiscal_year"]: r["value"] for r in magna["rows"]}
        self.assertAlmostEqual(by_fy_m["2025-26"], 1000.0, delta=0.01)

    def test_omega_magna_alias_combines_both_real_groups_in_one_filter(self):
        """Owner decision, 2026-11-10: 'Omega Magna' = OMEGA + MAGNA
        combined, as ONE filter — not the two-separate-calls pattern the
        test above uses. 2025-04-15 (OMEGA, 1000) + 2025-05-20 (MAGNA,
        1000) + 2025-06-10 (OMEGA, 2000) = 4000 for FY2025-26."""
        result = qm.query_metric("sales_amount", dimension="none", fiscal_year="2025-26", filters={"product_group": "Omega Magna"})
        self.assertAlmostEqual(result["total"], 4000.0, delta=0.01)

    def test_omega_magna_alias_is_case_and_spacing_insensitive(self):
        variants = ["Omega Magna", "OMEGA MAGNA", "omega magna", "  Omega   Magna  "]
        totals = [qm.query_metric("sales_amount", dimension="none", filters={"product_group": v})["total"] for v in variants]
        self.assertEqual(len(set(totals)), 1)  # all four spellings agree
        self.assertGreater(totals[0], 0)

    def test_omega_magna_alias_does_not_affect_the_product_group_dimension_breakdown(self):
        """Filter-only alias — grouping BY product_group must still show
        OMEGA and MAGNA as the two separate real Tally groups, never
        collapsed into one combined row (that would double-count against
        a plain 'by product group' breakdown)."""
        result = qm.query_metric("sales_amount", dimension="product_group")
        groups = {r["product_group"] for r in result["rows"]}
        self.assertIn("OMEGA", groups)
        self.assertIn("MAGNA", groups)
        self.assertNotIn("OMEGA MAGNA", groups)

    def test_a_single_real_group_name_is_unaffected_by_the_alias_table(self):
        """Regression guard: resolving through _PRODUCT_GROUP_ALIASES must
        be a no-op for any real group name that isn't an alias."""
        result = qm.query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA"})
        self.assertAlmostEqual(result["total"], 1000.0 + 2000.0 + 100.0, delta=0.01)

    def test_fiscal_year_param_resolves_to_april_march_bounds(self):
        result = qm.query_metric("sales_amount", dimension="none", fiscal_year="2025-26")
        self.assertEqual(result["period"]["from_date"], "2025-04-01")
        self.assertEqual(result["period"]["to_date"], "2026-03-31")
        # V4 (2026-04-01) is FY2026-27, excluded from FY2025-26's total.
        # V6 (2025-07-15, 500.0) is in-range and included — see
        # test_total_sales_no_dimension's own comment on the totals_table fix.
        self.assertAlmostEqual(result["total"], 1000.0 + 1000.0 + 2000.0 + 50.0 + 500.0, delta=0.01)

    def test_explicit_date_range_overrides_and_excludes_outside_rows(self):
        result = qm.query_metric("sales_amount", dimension="none", from_date="2025-04-01", to_date="2025-05-31")
        self.assertAlmostEqual(result["total"], 1000.0 + 1000.0, delta=0.01)

    def test_customer_dimension(self):
        result = qm.query_metric("sales_amount", dimension="customer")
        by_cust = {r["customer"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_cust["Acme Ltd"], 2000.0, delta=0.01)
        self.assertAlmostEqual(by_cust["Beta Traders"], 2100.0, delta=0.01)

    def test_customer_dimension_merges_two_different_raw_spellings_of_the_same_canonical_customer(self):
        """MASTER TASK v3, Item 8a (2026-11-10): the whole point of
        grouping by canonical_customer_id — two sales rows under
        DIFFERENT raw party-name spellings but the SAME real customer
        (same canonical_customer_id) must merge into one row, not two."""
        # sales_amount's "customer" dimension now uses the voucher-level
        # `sales` table (2026-12-02 totals_table fix) — the extra row
        # goes there, not sales_detail_lines, to actually exercise this
        # dimension's real query path. Voucher no "V9" (not "V6") to
        # avoid colliding with the fixture's own existing V6 row.
        self._con.execute("""
            INSERT INTO sales VALUES
            ('2025-08-01', 'V9', 'ACME LIMITED (TYPO SPELLING)', 'Sales', 500.0, 'Co', 'cust_1')
        """)
        result = qm.query_metric("sales_amount", dimension="customer")
        by_cust = {r["customer"]: r["value"] for r in result["rows"]}
        self.assertNotIn("ACME LIMITED (TYPO SPELLING)", by_cust)
        self.assertAlmostEqual(by_cust["Acme Ltd"], 2000.0 + 500.0, delta=0.01)
        self.assertEqual(sum(1 for name in by_cust if name.startswith("Acme")), 1)

    def test_customer_dimension_unresolved_customer_keeps_its_own_raw_name_never_merged(self):
        """A row with no real canonical_customer_id (not yet matched) must
        fall back to ITS OWN raw party name — never silently merged into
        a shared "unresolved" bucket with a different unresolved customer
        (purchase_detail_lines' fixture row, 'Supplier A', has NULL here
        too, confirming two different NULL-canonical rows on two
        different tables each keep their own distinct name)."""
        self._con.execute("""
            INSERT INTO sales VALUES
            ('2025-08-02', 'V10', 'Brand New Customer Co', 'Sales', 700.0, 'Co', NULL)
        """)
        result = qm.query_metric("sales_amount", dimension="customer")
        by_cust = {r["customer"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_cust["Brand New Customer Co"], 700.0, delta=0.01)

    def test_customer_dimension_display_name_resolution_never_errors_on_an_id_missing_from_the_store(self):
        """A canonical_customer_id that exists on a row but has somehow
        gone missing from the identity store (e.g. a store reset) must
        keep showing the raw ID rather than erroring or dropping the row."""
        self._con.execute("""
            INSERT INTO sales VALUES
            ('2025-08-03', 'V11', 'Orphaned ID Co', 'Sales', 300.0, 'Co', 'cust_does_not_exist')
        """)
        result = qm.query_metric("sales_amount", dimension="customer")
        by_cust = {r["customer"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_cust["cust_does_not_exist"], 300.0, delta=0.01)

    def test_ledger_outstanding_customer_dimension_is_unaffected_no_canonical_id_column(self):
        """outstanding_amount's customer dimension (ledger_outstanding) has
        no canonical_customer_id column at all — must keep grouping by the
        raw ledger name exactly as before, not attempt to resolve a
        display name for it (which would be meaningless here)."""
        result = qm.query_metric("outstanding_amount", dimension="customer")
        names = {r["customer"] for r in result["rows"]}
        self.assertEqual(names, {"Acme Ltd", "Beta Traders"})

    def test_state_dimension_joins_ledger_master(self):
        result = qm.query_metric("sales_amount", dimension="state")
        by_state = {r["state"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_state["Maharashtra"], 2000.0, delta=0.01)
        self.assertAlmostEqual(by_state["Karnataka"], 2100.0, delta=0.01)

    def test_state_filter_combined_with_product_group_dimension(self):
        result = qm.query_metric("sales_amount", dimension="product_group", filters={"state": "Karnataka"})
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 2100.0, delta=0.01)
        self.assertNotIn("MAGNA", by_group)  # Beta Traders never bought MAGNA

    def test_customer_dimension_combined_with_state_filter_no_ambiguous_column_error(self):
        """Regression guard: ledger_outstanding's own 'name' column would
        collide with ledger_master.name in a naive unqualified join —
        every column reference must be t./lm.-qualified."""
        result = qm.query_metric("outstanding_amount", dimension="customer", filters={"state": "Karnataka"})
        self.assertEqual(result["status"], "success")
        self.assertEqual([r["customer"] for r in result["rows"]], ["Beta Traders"])

    def test_purchase_amount_none_dimension_uses_the_voucher_level_totals_table(self):
        """Real bug fix, 2026-11-10 (Part 3 review): the OLD behavior
        (summing purchase_detail_lines) would have returned 8000.0 here —
        P2 has no inventory line at all, mirroring the real, live-confirmed
        finding that most real purchase vouchers carry no stock line. The
        fixed behavior must use the voucher-level `purchase` table
        (8000 + 15000 + 3000 = 26000), matching what Tally's own Purchase
        Register total would be."""
        result = qm.query_metric("purchase_amount", dimension="none")
        self.assertEqual(result["total"], 26000.0)
        self.assertEqual(result["caveat"], qm._METRICS["purchase_amount"].totals_caveat)
        self.assertIn("matches Tally's own Purchase Register", result["caveat"])

    def test_purchase_amount_fiscal_year_uses_the_totals_table_too(self):
        result = qm.query_metric("purchase_amount", dimension="none", fiscal_year="2025-26")
        self.assertEqual(result["total"], 8000.0 + 15000.0)  # P3 is FY2026-27, excluded
        result_fy27 = qm.query_metric("purchase_amount", dimension="none", fiscal_year="2026-27")
        self.assertEqual(result_fy27["total"], 3000.0)

    def test_purchase_amount_customer_and_state_dimensions_use_the_totals_table(self):
        by_cust = {r["customer"]: r["value"] for r in qm.query_metric("purchase_amount", dimension="customer")["rows"]}
        self.assertEqual(by_cust["Supplier A"], 8000.0 + 3000.0)
        self.assertEqual(by_cust["Supplier B"], 15000.0)
        by_state = {r["state"]: r["value"] for r in qm.query_metric("purchase_amount", dimension="state")["rows"]}
        self.assertEqual(by_state["Gujarat"], 8000.0 + 3000.0)
        self.assertEqual(by_state["Tamil Nadu"], 15000.0)

    def test_purchase_amount_by_product_group_still_uses_the_line_item_table_and_is_caveated_lower(self):
        """product_group has no column on the voucher-level `purchase`
        table — this dimension must fall back to purchase_detail_lines
        (the only table that was ever correct here, still a real subset:
        8000.0, not the full 26000.0), with the detail-table caveat
        explaining the gap rather than the reliable totals_caveat."""
        result = qm.query_metric("purchase_amount", dimension="product_group")
        self.assertEqual(result["rows"][0]["value"], 8000.0)
        self.assertEqual(result["rows"][0]["product_group"], "OMEGA")
        self.assertEqual(result["caveat"], qm._METRICS["purchase_amount"].caveat)
        self.assertIn("noticeably LESS than the real Purchase Register total", result["caveat"])

    def test_purchase_amount_product_group_filter_also_forces_the_line_item_table(self):
        """Even with dimension='none', a product_group FILTER needs the
        line-item table (only it has that column) — must not silently
        try to filter the voucher-level `purchase` table, which has no
        such column."""
        result = qm.query_metric("purchase_amount", dimension="none", filters={"product_group": "OMEGA"})
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 8000.0)
        self.assertEqual(result["caveat"], qm._METRICS["purchase_amount"].caveat)

    def test_purchase_amount_data_as_of_reflects_the_table_actually_used(self):
        totals_result = qm.query_metric("purchase_amount", dimension="none")
        self.assertEqual(totals_result["data_as_of"], "2026-04-05")  # MAX(date) on `purchase`
        detail_result = qm.query_metric("purchase_amount", dimension="product_group")
        self.assertEqual(detail_result["data_as_of"], "2025-04-10")  # MAX(date) on purchase_detail_lines

    def test_sales_amount_none_dimension_uses_the_voucher_level_totals_table(self):
        """Real bug fix, 2026-12-02 (MD-priority sales reconciliation):
        mirrors purchase_amount's own 2026-11-10 fix. The OLD behavior
        (summing sales_detail_lines) would have returned 4150.0 here —
        V6 has no inventory line at all (a service-only sale), mirroring
        the real, live-confirmed finding (Tally's own Sales Register
        total was ~27% higher than sales_detail_lines' sum for the
        current FY). The fixed behavior must use the voucher-level
        `sales` table (1000+1000+2000+100+50+500 = 4650)."""
        result = qm.query_metric("sales_amount", dimension="none")
        self.assertEqual(result["total"], 4650.0)
        self.assertEqual(result["caveat"], qm._METRICS["sales_amount"].totals_caveat)
        self.assertIn("matches Tally's own Sales Register", result["caveat"])

    def test_sales_amount_by_product_group_still_uses_the_line_item_table_and_is_caveated_lower(self):
        """product_group has no column on the voucher-level `sales` table
        — this dimension must fall back to sales_detail_lines (the only
        table that was ever correct here, a real subset: 4150.0, not the
        full 4650.0), with the detail-table caveat explaining the gap
        rather than the reliable totals_caveat."""
        result = qm.query_metric("sales_amount", dimension="product_group")
        self.assertAlmostEqual(sum(r["value"] for r in result["rows"]), 4150.0, delta=0.01)
        self.assertEqual(result["caveat"], qm._METRICS["sales_amount"].caveat)

    def test_sales_amount_product_group_filter_also_forces_the_line_item_table(self):
        """Even with dimension='none', a product_group FILTER needs the
        line-item table (only it has that column) — must not silently try
        to filter the voucher-level `sales` table, which has no such
        column."""
        result = qm.query_metric("sales_amount", dimension="none", filters={"product_group": "OMEGA"})
        self.assertEqual(result["status"], "success")
        self.assertAlmostEqual(result["total"], 1000.0 + 2000.0 + 100.0, delta=0.01)
        self.assertEqual(result["caveat"], qm._METRICS["sales_amount"].caveat)

    def test_sales_amount_data_as_of_reflects_the_table_actually_used(self):
        totals_result = qm.query_metric("sales_amount", dimension="none")
        self.assertEqual(totals_result["data_as_of"], "2026-04-01")  # MAX(date) on `sales`
        detail_result = qm.query_metric("sales_amount", dimension="product_group")
        self.assertEqual(detail_result["data_as_of"], "2026-04-01")  # MAX(date) on sales_detail_lines (V4)

    def test_outstanding_amount_is_ledger_level_with_an_honest_caveat(self):
        """Total is 8000.0 (Acme 5000 + Beta 3000) — Gamma Supplier's real
        9000.0 creditor balance must NOT be included, see the dedicated
        creditor-exclusion test below for the direct regression guard."""
        result = qm.query_metric("outstanding_amount", dimension="none")
        self.assertAlmostEqual(result["total"], 8000.0, delta=0.01)
        self.assertIn("AUTHORITATIVE", result["caveat"])
        self.assertIsNone(result["data_as_of"])  # current-only snapshot, no date concept

    def test_outstanding_amount_excludes_a_real_creditor_from_a_who_owes_us_ranking(self):
        """Real bug fix, 2026-11-10 (Part 3 review): mirrors the exact
        live-confirmed finding — a real creditor (here, Gamma Supplier,
        parent 'Sundry Creditors') was appearing in query_metric's own
        "top debtors" customer ranking before this fix. Must never
        appear, regardless of how large its balance is."""
        result = qm.query_metric("outstanding_amount", dimension="customer")
        names = [r["customer"] for r in result["rows"]]
        self.assertNotIn("Gamma Supplier", names)
        self.assertEqual(set(names), {"Acme Ltd", "Beta Traders"})

    def test_stock_value_is_item_level_with_an_honest_caveat(self):
        result = qm.query_metric("stock_value", dimension="none")
        self.assertAlmostEqual(result["total"], 7000.0, delta=0.01)
        self.assertIn("AUTHORITATIVE", result["caveat"])

    def test_stock_value_by_product_group_uses_its_own_parent_column_not_a_join(self):
        """Regression guard: stock_item_current carries Tally's real
        stock-group hierarchy directly as its own `parent` column (no
        product_group join like sales/purchase detail lines have) — a
        real gap found while building the golden eval set, where this
        combination returned a clean error instead of the real answer."""
        result = qm.query_metric("stock_value", dimension="product_group")
        self.assertEqual(result["status"], "success")
        by_group = {r["product_group"]: r["value"] for r in result["rows"]}
        self.assertAlmostEqual(by_group["OMEGA"], 5000.0, delta=0.01)
        self.assertAlmostEqual(by_group["MAGNA"], 2000.0, delta=0.01)

    def test_stock_qty_filter_by_product_group(self):
        result = qm.query_metric("stock_qty", dimension="none", filters={"product_group": "OMEGA"})
        self.assertEqual(result["status"], "success")
        self.assertAlmostEqual(result["total"], 50.0, delta=0.01)

    def test_period_filter_on_a_snapshot_metric_is_a_clean_error(self):
        result = qm.query_metric("stock_value", dimension="none", from_date="2025-04-01")
        self.assertEqual(result["status"], "error")
        self.assertIn("current-only snapshot", result["message"])

    def test_month_dimension_unsupported_on_snapshot_metric_is_a_clean_error(self):
        result = qm.query_metric("stock_value", dimension="month")
        self.assertEqual(result["status"], "error")
        self.assertIn("not meaningful", result["message"])

    def test_product_group_dimension_unsupported_on_outstanding_is_a_clean_error(self):
        result = qm.query_metric("outstanding_amount", dimension="product_group")
        self.assertEqual(result["status"], "error")

    def test_unknown_filter_dimension_is_a_clean_error(self):
        result = qm.query_metric("sales_amount", filters={"not_a_real_dimension": "x"})
        self.assertEqual(result["status"], "error")
        self.assertIn("Unknown filter dimension", result["message"])

    def test_is_partial_period_flagged_when_to_date_exceeds_real_data(self):
        result = qm.query_metric("sales_amount", dimension="none", from_date="2025-04-01", to_date="2099-12-31")
        self.assertTrue(result["is_partial_period"])
        self.assertEqual(result["data_as_of"], "2026-04-01")  # real MAX(date) in the fixture

    def test_data_as_of_basis_explains_what_data_as_of_actually_means(self):
        """Real inconsistency found 2026-11-10 (Part 3 review): a bare
        data_as_of date, shown with no explanation, reads as a
        contradiction next to the app's own broader 'Tally last synced'
        badge elsewhere (which can be a LATER date, since it covers every
        voucher type, not just this metric's own). This field must say so."""
        result = qm.query_metric("sales_amount", dimension="none")
        self.assertIn("SALES voucher", result["data_as_of_basis"])
        self.assertIn("can be LATER", result["data_as_of_basis"])

    def test_data_as_of_basis_is_none_for_a_current_only_snapshot_metric(self):
        result = qm.query_metric("outstanding_amount", dimension="none")
        self.assertIsNone(result["data_as_of"])
        self.assertIsNone(result["data_as_of_basis"])

    def test_data_as_of_basis_differs_for_purchase_amount_totals_vs_line_item_path(self):
        totals_result = qm.query_metric("purchase_amount", dimension="none")
        self.assertIn("voucher-level", totals_result["data_as_of_basis"])
        detail_result = qm.query_metric("purchase_amount", dimension="product_group")
        self.assertIn("stock/inventory line only", detail_result["data_as_of_basis"])

    def test_filter_values_are_parameterized_not_string_interpolated(self):
        """A value containing a SQL-meaningful character must be treated
        as a literal value, never break out of the parameter — proves
        this isn't building the query via string formatting."""
        result = qm.query_metric("sales_amount", dimension="none", filters={"customer": "Robert'); DROP TABLE sales_detail_lines;--"})
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total"], 0.0)
        # The table must still exist and be queryable afterward.
        still_works = qm.query_metric("sales_amount", dimension="none")
        self.assertGreater(still_works["total"], 0)


class TestFiscalYearBounds(unittest.TestCase):
    def test_bounds_are_april_to_march(self):
        self.assertEqual(qm.fiscal_year_bounds("2025-26"), ("2025-04-01", "2026-03-31"))

    def test_year_rollover(self):
        self.assertEqual(qm.fiscal_year_bounds("2026-27"), ("2026-04-01", "2027-03-31"))


class TestToolQueryMetricWrapper(unittest.TestCase):
    """agent_core/llm/tools.py::tool_query_metric() — the JARVIS-facing
    wrapper. Validates Claude's own inputs (enums, filter count) before
    forwarding to query_metric() itself; registration/RBAC/voice-
    eligibility are exercised directly against the real module below
    (no fixture needed — these checks never touch the analytics store)."""

    def test_registered_as_a_real_executor(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS

        self.assertIn("query_metric", AGENT_CORE_TOOL_EXECUTORS)

    def test_role_gated_to_md_only(self):
        from agent_core.llm.tools import is_tool_allowed

        self.assertTrue(is_tool_allowed("query_metric", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(is_tool_allowed("query_metric", role))

    def test_offered_on_the_voice_channel_read_only(self):
        from agent_core.llm.tools import WRITE_CAPABLE_TOOL_NAMES, tool_schemas_for_channel

        self.assertNotIn("query_metric", WRITE_CAPABLE_TOOL_NAMES)
        self.assertIn("query_metric", {s["name"] for s in tool_schemas_for_channel("voice")})

    def test_invalid_metric_is_a_clean_error_never_raises(self):
        from agent_core.llm.tools import tool_query_metric

        result = tool_query_metric({"metric": "not_real"}, role="md")
        self.assertEqual(result["status"], "error")

    def test_invalid_dimension_is_a_clean_error(self):
        from agent_core.llm.tools import tool_query_metric

        result = tool_query_metric({"metric": "sales_amount", "dimension": "not_real"}, role="md")
        self.assertEqual(result["status"], "error")

    def test_missing_metric_is_a_clean_error(self):
        from agent_core.llm.tools import tool_query_metric

        result = tool_query_metric({}, role="md")
        self.assertEqual(result["status"], "error")

    def test_too_many_filters_is_a_clean_error(self):
        from agent_core.llm.tools import tool_query_metric

        result = tool_query_metric(
            {"metric": "sales_amount", "filters": {"product_group": "A", "customer": "B", "state": "C", "extra": "D"}},
            role="md",
        )
        self.assertEqual(result["status"], "error")
        self.assertIn("at most 3", result["message"])

    def test_non_dict_filters_is_a_clean_error(self):
        from agent_core.llm.tools import tool_query_metric

        result = tool_query_metric({"metric": "sales_amount", "filters": "OMEGA"}, role="md")
        self.assertEqual(result["status"], "error")

    def test_valid_call_forwards_to_the_real_query_metric(self):
        from agent_core.llm.tools import tool_query_metric

        with patch("agent_core.analytics_store.query_metric.query_metric", return_value={"status": "success", "total": 42}) as mock_qm:
            result = tool_query_metric(
                {"metric": "sales_amount", "dimension": "fiscal_year", "fiscal_year": "2025-26", "filters": {"product_group": "OMEGA"}},
                role="md",
            )
        self.assertEqual(result, {"status": "success", "total": 42})
        mock_qm.assert_called_once_with(
            metric="sales_amount", dimension="fiscal_year", from_date=None, to_date=None,
            fiscal_year="2025-26", filters={"product_group": "OMEGA"},
        )


if __name__ == "__main__":
    unittest.main()
