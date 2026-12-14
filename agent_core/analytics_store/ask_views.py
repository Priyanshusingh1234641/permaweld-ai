"""The clean, documented, read-only analytical layer PermaBot queries.

Owner goal, 2026-12-06: "PermaBot must answer ANY business question about
Permaweld's data ... accurately, from the synced Tally data ... Not
limited to fixed tools or fixed questions. Rules: code calculates, AI
explains; read-only; never invent numbers."

That needs a surface a general SQL query can be written against safely,
which the raw tables are not: they carry Tally's own sign conventions
(purchase line amounts are negative, a creditor's balance is negative),
dates as plain `YYYY-MM-DD` strings with no fiscal-year or month column,
and a `canonical_customer_id` that only Python could turn into a name.
Every one of those is a trap a correct-looking query would silently fall
into.

So this module defines VIEWS — one documented view per business concept,
with signs normalised, fiscal year and month precomputed, and customer/
supplier/product names already joined in. Three deliberate properties:

1. **Views, not new tables.** A view cannot drift from the table it
   reads, and adding one costs no storage and no rebuild step. The raw
   tables remain exactly as they were; nothing here rewrites history.

2. **Created as TEMP views on a READ-ONLY connection** (verified against
   DuckDB 2.0.0 on this machine — a temp view works fine on a read_only
   database, since it lives in the session's own temporary schema, not
   the file). This means the view definitions live only in this module,
   always match the code that is running, and need no rebuild to take
   effect — while the database file itself stays physically unwritable
   for every caller of get_connection(). Nothing here can mutate
   business data even if it tried.

3. **Every view and column is documented here, once**, and that same
   documentation is what the model is given (see data_dictionary_text()).
   The prompt and the database cannot disagree about what a column means,
   because there is only one copy of the answer.

What is deliberately NOT done here: no figure is reconciled, smoothed, or
"corrected". Where the underlying data has a known, confirmed limitation
(voucher-level vs. line-item sales totals; current-only stock and
outstanding snapshots with no history; GST held per voucher rather than
per line), the view exposes the real shape and the limitation is stated
in the dictionary text, exactly as agent_core/analytics_store/
query_metric.py already does for the same data. See
reference/PERMABOT_DATA_DICTIONARY.md for the generated, human-readable
copy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import duckdb

# ---------------------------------------------------------------------------
# Shared SQL fragments
# ---------------------------------------------------------------------------
# Tally dates are plain 'YYYY-MM-DD' strings throughout this store (every
# loader passes them through unchanged). Fiscal year is April-March, the
# same convention smart_accounts.py::_fiscal_year_bounds(), utils/
# sales_loader.py::_fiscal_year_string() and query_metric.py::
# fiscal_year_bounds() already use — not re-invented here, just expressed
# as SQL so a query can GROUP BY it.
_FY_EXPR = """
CASE
  WHEN SUBSTR({d}, 6, 2) >= '04'
    THEN CAST(SUBSTR({d}, 1, 4) AS INTEGER) || '-' || LPAD(CAST((CAST(SUBSTR({d}, 1, 4) AS INTEGER) + 1) % 100 AS VARCHAR), 2, '0')
  ELSE CAST(SUBSTR({d}, 1, 4) AS INTEGER) - 1 || '-' || LPAD(CAST(CAST(SUBSTR({d}, 1, 4) AS INTEGER) % 100 AS VARCHAR), 2, '0')
END
"""


def _fy(date_col: str) -> str:
    return _FY_EXPR.format(d=date_col).strip()


def _month(date_col: str) -> str:
    return f"SUBSTR({date_col}, 1, 7)"


# The ONE ageing ladder, matching agent_core/tally_history/
# outstanding_rollup.py's `_AGEING_BUCKETS` exactly — six buckets, each
# `low <= days < high`, with a negative (not yet due) value clamped to 0
# by `_bucket_for()`. Written once here, used by both bill views, so a
# SQL answer and a Python answer can never put the same bill in two
# different buckets. Before 2026-12-06 these views had their own
# five-band ladder with a "Not yet due" band, which disagreed with every
# other ageing figure in the app.
_AGEING_BUCKET_SQL = """
CASE
  WHEN COALESCE({d}, 0) < 30  THEN '0-30'
  WHEN {d} < 60               THEN '30-60'
  WHEN {d} < 90               THEN '60-90'
  WHEN {d} < 180              THEN '90-180'
  WHEN {d} < 360              THEN '180-360'
  ELSE                             '360+'
END
"""

# Sort order for the buckets above — a plain alphabetical ORDER BY puts
# "0-30" after "180-360", which reads as a broken report.
_AGEING_BUCKET_SORT_SQL = """
CASE
  WHEN COALESCE({d}, 0) < 30  THEN 1
  WHEN {d} < 60               THEN 2
  WHEN {d} < 90               THEN 3
  WHEN {d} < 180              THEN 4
  WHEN {d} < 360              THEN 5
  ELSE                             6
END
"""


def _ageing_bucket(days_col: str) -> str:
    return _AGEING_BUCKET_SQL.format(d=f"GREATEST(COALESCE({days_col}, 0), 0)").strip()


def _ageing_sort(days_col: str) -> str:
    return _AGEING_BUCKET_SORT_SQL.format(d=f"GREATEST(COALESCE({days_col}, 0), 0)").strip()


def _customer_name_expr(alias: str = "t") -> str:
    """The customer's real display name, resolved through the `customers`
    dimension table, falling back to the voucher's OWN raw party name
    when that voucher's customer was never resolved to a canonical
    identity. Never a shared "unresolved" bucket — an unmatched party
    keeps its own name, same rule query_metric.py's own customer
    dimension already follows."""
    return f"COALESCE(c.customer_name, {alias}.party)"


@dataclass(frozen=True)
class AskView:
    name: str
    grain: str
    purpose: str
    sql: str
    columns: dict[str, str]
    requires: tuple[str, ...]
    notes: tuple[str, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------------------
# View definitions
# ---------------------------------------------------------------------------
# Order matters: a view may reference an earlier one.
ASK_VIEWS: tuple[AskView, ...] = (
    AskView(
        name="v_customers",
        grain="one row per real customer",
        purpose="The customer dimension. Join any voucher view to this on canonical_customer_id to get a real name.",
        requires=("customers",),
        sql="""
        SELECT
          canonical_customer_id,
          customer_name,
          state,
          gstin,
          first_seen,
          last_seen
        FROM customers
        """,
        columns={
            "canonical_customer_id": "Stable internal id for this customer. Join key only — never show it to the user.",
            "customer_name": "The customer's real name, as first recorded. This is what an answer should show.",
            "state": "State from the matching Tally ledger; NULL when no ledger matched exactly (never guessed).",
            "gstin": "GSTIN from the matching Tally ledger; NULL when unknown.",
            "first_seen": "When this customer first appeared in our data (ISO timestamp).",
            "last_seen": "When this customer was last seen in our data (ISO timestamp).",
        },
        notes=(
            "Excludes our own bank/cash/internal ledgers, so a 'top customers' ranking can never include one.",
        ),
    ),
    AskView(
        name="v_suppliers",
        grain="one row per supplier/vendor ledger",
        purpose="The supplier dimension. Use this for any 'who are our suppliers/vendors' question.",
        requires=("suppliers",),
        sql="""
        SELECT
          supplier_name,
          tally_group,
          state,
          gstin,
          ABS(COALESCE(closing_balance_value, 0)) AS amount_we_owe
        FROM suppliers
        """,
        columns={
            "supplier_name": "The supplier's real ledger name in Tally.",
            "tally_group": "The supplier's immediate Tally group (a named trade-creditor sub-group, usually).",
            "state": "State from the Tally ledger; NULL when unknown.",
            "gstin": "GSTIN from the Tally ledger; NULL when unknown.",
            "amount_we_owe": "Current amount we owe this supplier, in rupees, as a POSITIVE number (Tally stores a creditor balance as negative; normalised here).",
        },
        notes=(
            "Membership resolves the full Tally group hierarchy, so a supplier nested under a sub-group is included and a customer is always excluded.",
            "amount_we_owe is a CURRENT balance only — it has no history and cannot answer 'as of a past date'.",
            "For 'top suppliers by purchase value' use v_purchase_vouchers (purchases actually booked), NOT this balance.",
        ),
    ),
    AskView(
        name="v_products",
        grain="one row per stock item (SKU)",
        purpose="The product dimension, including the product GROUP/family (OMEGA, MAGNA, VALVES, ...).",
        requires=("products",),
        sql="""
        SELECT
          product_name,
          COALESCE(product_group, 'Unclassified') AS product_group,
          base_units,
          opening_qty,
          opening_value,
          closing_qty,
          closing_value
        FROM products
        """,
        columns={
            "product_name": "The stock item's real name in Tally, e.g. 'OMEGA 85 5KG'.",
            "product_group": "Tally's own stock group — the product family (OMEGA, MAGNA, VELPLEX, Finalloy, TLV Traps, VALVES, CTRL, CORIUM, ZETA LUBE, COATING PAINT, Primary, Services). 'Unclassified' when Tally has no group for the item.",
            "base_units": "The item's unit of measure (KGS, No's, TUBE, ...). Quantities of different units must never be summed together.",
            "opening_qty": "Quantity on hand when the books opened.",
            "opening_value": "Value of the opening quantity, in rupees.",
            "closing_qty": "Current quantity on hand.",
            "closing_value": "Current value on hand, in rupees.",
        },
        notes=(
            "'Omega Magna' is not a Tally group — it means OMEGA and MAGNA combined (owner decision). Filter product_group IN ('OMEGA','MAGNA').",
            "Service items (product_group = 'Services') have no real physical stock; their closing value is zero or null by design.",
        ),
    ),
    AskView(
        name="v_sales_lines",
        grain="one row per sales-invoice LINE ITEM",
        purpose="Product-level sales. Use for any question about WHICH products sold, to whom, in what quantity.",
        requires=("sales_detail_lines",),
        sql=f"""
        SELECT
          t.date                                        AS sale_date,
          {_fy('t.date')}                               AS fiscal_year,
          {_month('t.date')}                            AS month,
          t.voucher_no,
          {_customer_name_expr()}                       AS customer_name,
          t.canonical_customer_id,
          t.stock_item_name                             AS product_name,
          COALESCE(p.product_group, t.product_group, 'Unclassified') AS product_group,
          p.base_units,
          t.actual_qty                                  AS qty,
          t.rate_display                                AS rate,
          ABS(COALESCE(t.amount, 0))                    AS line_value,
          tx.taxable_value                              AS voucher_taxable_value,
          tx.total_tax_amount                           AS voucher_gst,
          CASE WHEN COALESCE(tx.taxable_value, 0) > 0
               THEN tx.total_tax_amount * ABS(COALESCE(t.amount, 0)) / tx.taxable_value
          END                                           AS line_gst_allocated,
          tx.place_of_supply
        FROM sales_detail_lines t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        LEFT JOIN products  p ON p.product_name = t.stock_item_name
        LEFT JOIN sales_tax tx ON tx.voucher_no = t.voucher_no AND tx.date = t.date
        -- A CANCELLED voucher is not a sale. Found while building the
        -- golden eval, 2026-12-06: the voucher-level `sales` table
        -- excludes cancelled vouchers but the voucher DETAIL entity does
        -- not, so sales_detail_lines carried 7 real rows belonging to
        -- cancelled invoices. In today's data each of those rows happens
        -- to have a NULL product, quantity and amount, so no rupee
        -- figure was ever wrong because of them — but they still showed
        -- up in any line COUNT, and nothing guarantees a future
        -- cancelled voucher will be as harmless. Excluded here, at the
        -- view, rather than left to each query to remember.
        WHERE COALESCE(tx.is_cancelled, 'No') <> 'Yes'
        """,
        columns={
            "sale_date": "Invoice date, 'YYYY-MM-DD'.",
            "fiscal_year": "Indian fiscal year this date falls in, e.g. '2026-27' (April-March).",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally invoice/voucher number.",
            "customer_name": "The customer's real name.",
            "canonical_customer_id": "Join key only — never shown to the user.",
            "product_name": "Stock item sold.",
            "product_group": "Product family (see v_products.product_group).",
            "base_units": "Unit of measure for qty.",
            "qty": "Quantity sold on this line, in base_units.",
            "rate": "Rate as Tally displays it, e.g. '6598.00/KGS'. Text, not a number — do not sum it.",
            "line_value": "Line value in rupees, positive. Generally GST-exclusive.",
            "voucher_taxable_value": "Total taxable value of the WHOLE voucher this line belongs to.",
            "voucher_gst": "Total GST on the WHOLE voucher (CGST+SGST+IGST+cess).",
            "line_gst_allocated": "This line's share of voucher_gst, allocated in proportion to line_value. EXACT only when every line on the voucher carries the same GST rate; an approximation otherwise. Tally does not store GST per line.",
            "place_of_supply": "State of supply recorded on the voucher.",
        },
        notes=(
            "For a TOTAL SALES figure use v_sales_vouchers instead — this line table omits service-only invoices that have no stock line, and so under-reports a period total.",
            "This view IS the right source for 'which product', 'which customer bought which product', quantity, and product-group breakdowns.",
            "Never sum qty across different base_units — group by product or product_group first.",
        ),
    ),
    AskView(
        name="v_sales_vouchers",
        grain="one row per sales voucher (invoice)",
        purpose="THE authoritative total-sales source. Use for every 'how much did we sell' / 'top customers' / period-comparison question.",
        requires=("sales",),
        sql=f"""
        SELECT
          t.date                                        AS sale_date,
          {_fy('t.date')}                               AS fiscal_year,
          {_month('t.date')}                            AS month,
          t.voucher_no,
          t.vch_type                                    AS voucher_type,
          {_customer_name_expr()}                       AS customer_name,
          t.canonical_customer_id,
          c.state                                       AS customer_state,
          ABS(COALESCE(t.amount, 0))                    AS sales_value,
          tx.taxable_value,
          tx.cgst_amount,
          tx.sgst_amount,
          tx.igst_amount,
          tx.total_tax_amount                           AS gst_amount,
          tx.place_of_supply
        FROM sales t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        LEFT JOIN sales_tax tx ON tx.voucher_no = t.voucher_no AND tx.date = t.date
        """,
        columns={
            "sale_date": "Invoice date, 'YYYY-MM-DD'.",
            "fiscal_year": "Indian fiscal year, e.g. '2026-27'.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally invoice/voucher number.",
            "voucher_type": "Tally voucher type, e.g. 'Sales'.",
            "customer_name": "The customer's real name. ALWAYS populated — it falls back to the voucher's own party name when identity matching found nothing. Safe to group and match customers on.",
            "canonical_customer_id": "Join key only — never shown to the user. Populated for every voucher with a real customer since the 2026-12-13 identity fix; NULL only where there genuinely is no customer, e.g. a cash sale whose party is the Cash ledger.",
            "customer_state": "Customer's state, where known.",
            "sales_value": "Invoice value in rupees, positive. This is the figure that matches Tally's own Sales Register.",
            "taxable_value": "Taxable value of this voucher; NULL when the voucher has no detail record.",
            "cgst_amount": "CGST on this voucher.",
            "sgst_amount": "SGST/UTGST on this voucher.",
            "igst_amount": "IGST on this voucher.",
            "gst_amount": "Total GST on this voucher (CGST+SGST+IGST+cess).",
            "place_of_supply": "State of supply recorded on the voucher.",
        },
        notes=(
            "sales_value was independently verified live against Tally's own Sales Register (2026-12-02) and matches exactly for a given period/customer/state.",
            "This view has NO product breakdown — for product questions use v_sales_lines.",
            "CUSTOMER COHORTS (lost / new / reduced customers): canonical_customer_id and customer_name now agree, so either may be used to compare two periods' customer sets. This was NOT true before the identity mapping was fixed on 2026-12-13, when 557 of 1,678 sales vouchers (33%) carried a NULL id and an id-based cohort reported 132 lost customers against the correct 96 — including one of the largest accounts, which was actively buying at the time. Verified after the fix: the lost and gained cohorts are identical computed either way, to the rupee.",
            "CUSTOMER COHORTS, the trap that remains: use NOT EXISTS, never NOT IN (SELECT ...). A handful of vouchers legitimately have no customer — a cash sale's party is the Cash ledger, not a customer — and NOT IN against a column holding even one NULL returns ZERO ROWS, silently. The query looks like it ran and appears to prove nobody was lost. Verified 2026-12-13 on this exact data, both before and after the fix.",
            "Branch and location suffixes are SEPARATE customers, deliberately. The example is written with a MADE-UP name on purpose (this text is generated into a committed document): 'EXAMPLE CHEMICALS LIMITED - PLANT A' and '- PLANT B' are two customers, not one, and the same holds for every real group in this data that has several sites. Only spelling is normalised (LTD/LIMITED, PVT/PRIVATE, punctuation, '&'/'and'), never a location. Do not sum branches into a parent company unless the question explicitly asks for the group total, and say so when you do.",
            "Sales returns (credit notes) are NOT deducted here. v_sales_returns holds them separately.",
            "The tax columns here (taxable_value, cgst/sgst/igst, gst_amount, place_of_supply) are joined from the voucher's detail record and are NULL for a voucher that has none — so a GST TOTAL built from this view is incomplete. Use v_sales_tax for any GST figure; these columns are here only so a per-invoice answer can show tax alongside the invoice value.",
        ),
    ),
    AskView(
        name="v_sales_tax",
        grain="one row per sales voucher that has a detail record",
        purpose="THE authoritative GST source for sales. Use for any question about GST, CGST/SGST/IGST, taxable value, or place of supply.",
        requires=("sales_tax",),
        sql=f"""
        SELECT
          t.date                                        AS sale_date,
          {_fy('t.date')}                               AS fiscal_year,
          {_month('t.date')}                            AS month,
          t.voucher_no,
          {_customer_name_expr()}                       AS customer_name,
          t.canonical_customer_id,
          t.party_gstin,
          t.place_of_supply,
          t.taxable_value,
          t.cgst_amount,
          t.sgst_amount,
          t.igst_amount,
          t.cess_amount,
          t.total_tax_amount                            AS gst_amount,
          t.voucher_total,
          t.line_count
        FROM sales_tax t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        WHERE COALESCE(t.is_cancelled, 'No') <> 'Yes'
        """,
        columns={
            "sale_date": "Invoice date, 'YYYY-MM-DD'.",
            "fiscal_year": "Indian fiscal year, e.g. '2026-27'.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally invoice/voucher number.",
            "customer_name": "The customer's real name.",
            "canonical_customer_id": "Join key only — never shown to the user.",
            "party_gstin": "The customer's GSTIN as recorded on this invoice.",
            "place_of_supply": "State of supply recorded on this invoice.",
            "taxable_value": "Taxable value of this invoice, in rupees (the sum of its stock lines).",
            "cgst_amount": "CGST charged on this invoice.",
            "sgst_amount": "SGST/UTGST charged on this invoice.",
            "igst_amount": "IGST charged on this invoice.",
            "cess_amount": "Cess charged on this invoice.",
            "gst_amount": "Total GST on this invoice (CGST+SGST+IGST+cess).",
            "voucher_total": "The party-ledger total of this invoice, in rupees (taxable value plus tax plus any rounding).",
            "line_count": "How many stock lines this invoice has. Zero means a service-only or cancelled-shaped voucher.",
        },
        notes=(
            "Tally holds GST per VOUCHER, never per stock line — these are the real recorded ledger amounts, never derived from a tax rate.",
            "Cancelled vouchers are excluded.",
            "Covers only vouchers that have a detail record. Confirmed live 2026-12-06: this is 1,570 of 1,655 sales vouchers, and ONE non-cancelled detail record has no voucher-level counterpart at all (PMB/26-27/CM-012) — so a GST total from here can differ slightly from one built by joining v_sales_vouchers. Use THIS view for a GST figure, and say it is GST on invoices that carry tax detail.",
            "For a total SALES figure use v_sales_vouchers — not voucher_total here, which covers the narrower population above.",
        ),
    ),
    AskView(
        name="v_purchase_tax",
        grain="one row per purchase voucher that has a detail record",
        purpose="THE authoritative input-GST source. Use for any question about input GST or GST credit on purchases.",
        requires=("purchase_tax",),
        sql=f"""
        SELECT
          t.date                      AS purchase_date,
          {_fy('t.date')}             AS fiscal_year,
          {_month('t.date')}          AS month,
          t.voucher_no,
          t.party                     AS supplier_name,
          t.party_gstin,
          t.place_of_supply,
          t.taxable_value,
          t.cgst_amount,
          t.sgst_amount,
          t.igst_amount,
          t.total_tax_amount          AS gst_amount,
          t.voucher_total,
          t.line_count
        FROM purchase_tax t
        WHERE COALESCE(t.is_cancelled, 'No') <> 'Yes'
        """,
        columns={
            "purchase_date": "Purchase voucher date.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally voucher number.",
            "supplier_name": "The supplier's ledger name on the voucher.",
            "party_gstin": "The supplier's GSTIN as recorded on this voucher.",
            "place_of_supply": "State of supply recorded on this voucher.",
            "taxable_value": "Taxable value of this voucher, in rupees.",
            "cgst_amount": "Input CGST on this voucher.",
            "sgst_amount": "Input SGST/UTGST on this voucher.",
            "igst_amount": "Input IGST on this voucher.",
            "gst_amount": "Total input GST on this voucher.",
            "voucher_total": "The party-ledger total of this voucher, in rupees.",
            "line_count": "How many stock lines this voucher has. Zero is common for purchases here — see v_purchase_lines' warning.",
        },
        notes=(
            "Covers only purchase vouchers that have a detail record (90 of 105, confirmed live 2026-12-06), and three of those have no voucher-level counterpart in v_purchase_vouchers. Use THIS view for an input-GST figure and say it covers vouchers carrying tax detail.",
            "For a total PURCHASES figure use v_purchase_vouchers.",
        ),
    ),
    AskView(
        name="v_sales_returns",
        grain="one row per credit note (sales return)",
        purpose="Sales returns. Subtract from v_sales_vouchers only when the question explicitly asks for net sales.",
        requires=("sales_return",),
        sql=f"""
        SELECT
          t.date                      AS return_date,
          {_fy('t.date')}             AS fiscal_year,
          {_month('t.date')}          AS month,
          t.voucher_no,
          {_customer_name_expr()}     AS customer_name,
          t.canonical_customer_id,
          ABS(COALESCE(t.amount, 0))  AS return_value
        FROM sales_return t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        """,
        columns={
            "return_date": "Credit note date.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Credit note number.",
            "customer_name": "The customer's real name.",
            "canonical_customer_id": "Join key only.",
            "return_value": "Value returned, in rupees, positive.",
        },
        notes=("Few in number — state the count alongside any net-sales figure built from these.",),
    ),
    AskView(
        name="v_purchase_vouchers",
        grain="one row per purchase voucher",
        purpose="THE authoritative total-purchases source, and the right source for 'top suppliers by purchase value'.",
        requires=("purchase",),
        sql=f"""
        SELECT
          t.date                                        AS purchase_date,
          {_fy('t.date')}                               AS fiscal_year,
          {_month('t.date')}                            AS month,
          t.voucher_no,
          t.vch_type                                    AS voucher_type,
          t.party                                       AS supplier_name,
          ABS(COALESCE(t.amount, 0))                    AS purchase_value,
          tx.taxable_value,
          tx.total_tax_amount                           AS gst_amount
        FROM purchase t
        LEFT JOIN purchase_tax tx ON tx.voucher_no = t.voucher_no AND tx.date = t.date
        """,
        columns={
            "purchase_date": "Purchase voucher date.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally voucher number.",
            "voucher_type": "Tally voucher type, e.g. 'Purchase'.",
            "supplier_name": "The supplier's real ledger name, exactly as Tally holds it on the voucher.",
            "purchase_value": "Voucher value in rupees, positive. Matches Tally's own Purchase Register.",
            "taxable_value": "Taxable value of this voucher; NULL when the voucher has no detail record.",
            "gst_amount": "Total input GST on this voucher.",
        },
        notes=(
            "purchase_value was independently verified against a live Tally Purchase Register pull (2026-11-10) and matches exactly.",
            "supplier_name here is the raw voucher party name. Join to v_suppliers on supplier_name for group/state/GSTIN, but do NOT inner-join for a ranking — a real supplier can be absent from that dimension and would be silently dropped.",
            "This view has NO product breakdown — use v_purchase_lines, and read its warning first.",
        ),
    ),
    AskView(
        name="v_purchase_lines",
        grain="one row per purchase-voucher LINE ITEM",
        purpose="Product-level purchases. READ THE WARNING: this covers only a minority of real purchase vouchers.",
        requires=("purchase_detail_lines",),
        sql=f"""
        SELECT
          t.date                                        AS purchase_date,
          {_fy('t.date')}                               AS fiscal_year,
          {_month('t.date')}                            AS month,
          t.voucher_no,
          t.party                                       AS supplier_name,
          t.stock_item_name                             AS product_name,
          COALESCE(p.product_group, t.product_group, 'Unclassified') AS product_group,
          p.base_units,
          t.actual_qty                                  AS qty,
          ABS(COALESCE(t.amount, 0))                    AS line_value
        FROM purchase_detail_lines t
        LEFT JOIN products p ON p.product_name = t.stock_item_name
        LEFT JOIN purchase_tax tx ON tx.voucher_no = t.voucher_no AND tx.date = t.date
        -- Same cancelled-voucher exclusion as v_sales_lines — see its own
        -- comment. No purchase voucher is currently cancelled; applied
        -- anyway so the two sides behave identically when one is.
        WHERE COALESCE(tx.is_cancelled, 'No') <> 'Yes'
        """,
        columns={
            "purchase_date": "Purchase voucher date.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally voucher number.",
            "supplier_name": "The supplier's raw ledger name on the voucher.",
            "product_name": "Stock item purchased.",
            "product_group": "Product family.",
            "base_units": "Unit of measure for qty.",
            "qty": "Quantity purchased, in base_units.",
            "line_value": "Line value in rupees, positive (Tally stores purchase line amounts as negative; normalised here).",
        },
        notes=(
            "WARNING, confirmed live: a MAJORITY of this business's real purchase vouchers are booked as plain ledger entries with no stock line at all, so a total built from this view under-reported a full fiscal year by about 77%. Never use this view for a purchase TOTAL — use v_purchase_vouchers.",
            "Only use this view when the question genuinely needs purchased-product detail, and say plainly that it covers only vouchers that carry a stock line.",
        ),
    ),
    AskView(
        name="v_receipts",
        grain="one row per receipt voucher (money received)",
        purpose="Collections received from customers.",
        requires=("receipt",),
        sql=f"""
        SELECT
          t.date                      AS receipt_date,
          {_fy('t.date')}             AS fiscal_year,
          {_month('t.date')}          AS month,
          t.voucher_no,
          {_customer_name_expr()}     AS customer_name,
          t.canonical_customer_id,
          ABS(COALESCE(t.amount, 0))  AS receipt_value
        FROM receipt t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        """,
        columns={
            "receipt_date": "Date money was received.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally voucher number.",
            "customer_name": "Who paid. Falls back to the raw party name when unresolved.",
            "canonical_customer_id": "Join key only.",
            "receipt_value": "Amount received, in rupees, positive.",
        },
        notes=("A receipt is not tied to a specific invoice in this data — never claim which invoice a receipt settled.",),
    ),
    AskView(
        name="v_payments",
        grain="one row per payment voucher (money paid out)",
        purpose="Payments we made (to suppliers, expenses, statutory dues).",
        requires=("payment",),
        sql=f"""
        SELECT
          t.date                      AS payment_date,
          {_fy('t.date')}             AS fiscal_year,
          {_month('t.date')}          AS month,
          t.voucher_no,
          t.party                     AS paid_to,
          ABS(COALESCE(t.amount, 0))  AS payment_value
        FROM payment t
        """,
        columns={
            "payment_date": "Date money was paid.",
            "fiscal_year": "Indian fiscal year.",
            "month": "Calendar month, 'YYYY-MM'.",
            "voucher_no": "Tally voucher number.",
            "paid_to": "The ledger paid — a supplier, an expense head, or a statutory ledger. Not necessarily a supplier.",
            "payment_value": "Amount paid, in rupees, positive.",
        },
        notes=("paid_to mixes suppliers, expenses and statutory dues. Join to v_suppliers on paid_to = supplier_name when the question is specifically about supplier payments.",),
    ),
    AskView(
        name="v_outstanding_bills",
        grain="one row per outstanding customer bill",
        purpose="THE receivables source. Tally's own Bills Receivable report, bill-wise and party-wise with Tally's own ageing. Use for every 'who owes us' / 'outstanding' / 'overdue' / 'ageing' question.",
        requires=("outstanding",),
        sql=f"""
        SELECT
          COALESCE(c.customer_name, t.party) AS customer_name,
          t.canonical_customer_id,
          t.ref_no                           AS bill_reference,
          ABS(COALESCE(t.pending, 0))        AS amount_pending,
          t.due_date,
          GREATEST(COALESCE(t.overdue_days, 0), 0) AS overdue_days,
          {_ageing_bucket('t.overdue_days')} AS ageing_bucket,
          {_ageing_sort('t.overdue_days')}   AS ageing_sort
        FROM outstanding t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        """,
        columns={
            "customer_name": "Who owes the money.",
            "canonical_customer_id": "Join key only.",
            "bill_reference": "The bill/invoice reference the amount is pending against.",
            "amount_pending": "Amount still pending on this bill, in rupees, positive.",
            "due_date": "When this bill was due.",
            "overdue_days": "Days overdue, as Tally itself computed it for the report. Clamped at 0 for a bill not yet due.",
            "ageing_bucket": "One of '0-30', '30-60', '60-90', '90-180', '180-360', '360+'. Every bill is in exactly one.",
            "ageing_sort": "1-6, matching ageing_bucket. ORDER BY this, never by the label (alphabetical order puts '0-30' after '180-360').",
        },
        notes=(
            "This is Tally's own Bills Receivable report, reduced to the latest sync of the CURRENT company — it ties back to that report to the paisa. There is no Excel source for outstanding and has not been since 2026-11-05.",
            "CURRENT position only, as of the last sync — overdue_days does not advance on its own and this cannot answer 'outstanding as of a past date'. Always state the sync date (see v_data_freshness).",
            "THIS IS THE DETAIL, NOT THE HEADLINE (owner decision, 2026-12-07, until the accountant confirms). The headline outstanding figure is Tally's Balance Sheet ledger balance — see v_outstanding_reconciliation. Lead with that, then use these bills and their ageing as the breakdown beneath it.",
        ),
    ),
    AskView(
        name="v_receivables_overdue_by_customer",
        grain="one row per customer who owes us anything",
        purpose=(
            "THE READY ANSWER for 'who owes us money for more than 90 days, and how much'. "
            "One row per customer with the 90+/180+/360+ overdue amounts already added up, so that "
            "question is ONE query with no grouping, no bucket arithmetic and no second round trip."
        ),
        requires=("outstanding",),
        sql="""
        SELECT
          COALESCE(c.customer_name, t.party) AS customer_name,
          SUM(ABS(COALESCE(t.pending, 0)))   AS amount_outstanding,
          SUM(CASE WHEN GREATEST(COALESCE(t.overdue_days, 0), 0) >= 90  THEN ABS(COALESCE(t.pending, 0)) ELSE 0 END) AS amount_overdue_90_plus,
          SUM(CASE WHEN GREATEST(COALESCE(t.overdue_days, 0), 0) >= 180 THEN ABS(COALESCE(t.pending, 0)) ELSE 0 END) AS amount_overdue_180_plus,
          SUM(CASE WHEN GREATEST(COALESCE(t.overdue_days, 0), 0) >= 360 THEN ABS(COALESCE(t.pending, 0)) ELSE 0 END) AS amount_overdue_360_plus,
          COUNT(*)                           AS bills,
          SUM(CASE WHEN GREATEST(COALESCE(t.overdue_days, 0), 0) >= 90 THEN 1 ELSE 0 END) AS bills_overdue_90_plus,
          MAX(GREATEST(COALESCE(t.overdue_days, 0), 0)) AS oldest_overdue_days
        FROM outstanding t
        LEFT JOIN customers c ON c.canonical_customer_id = t.canonical_customer_id
        GROUP BY 1
        """,
        columns={
            "customer_name": "Who owes the money.",
            "amount_outstanding": "Everything this customer owes, overdue or not, in rupees.",
            "amount_overdue_90_plus": "Of that, how much has been overdue for 90 days or more. This is the figure the '90 days' question asks for.",
            "amount_overdue_180_plus": "Of that, how much has been overdue for 180 days or more.",
            "amount_overdue_360_plus": "Of that, how much has been overdue for 360 days or more.",
            "bills": "How many bills are pending for this customer.",
            "bills_overdue_90_plus": "How many of those bills are 90 days or more overdue.",
            "oldest_overdue_days": "Days overdue on this customer's oldest pending bill.",
        },
        notes=(
            "For 'who owes us for more than 90 days': SELECT customer_name, amount_overdue_90_plus FROM v_receivables_overdue_by_customer WHERE amount_overdue_90_plus > 0 ORDER BY amount_overdue_90_plus DESC. That is the whole query - do not rebuild it from v_outstanding_bills bucket by bucket.",
            "IF YOU QUOTE A TOTAL, SELECT IT: add SUM(amount_overdue_90_plus) and COUNT(*) to the same query. Do not add the column up yourself - a hand-summed headline was Rs 17,830 short of its own correct table on 2026-12-15.",
            "The 90+ cut is the SAME ladder as v_outstanding_bills' ageing_bucket: 90 days or more covers the '90-180', '180-360' and '360+' bands exactly, so the two views can never disagree about which bills are 90+ overdue.",
            "Same source and same limits as v_outstanding_bills: Tally's own Bills Receivable report, CURRENT position only as of the last sync. overdue_days does not advance on its own, so this cannot answer 'what was 90+ overdue last month'. State the sync date (see v_data_freshness).",
            "THIS IS THE DETAIL, NOT THE HEADLINE. The headline receivables figure is Tally's Balance Sheet ledger balance - see v_outstanding_reconciliation. This view is the per-customer breakdown beneath it, and bill-wise amounts here need not sum to that headline.",
            "Use v_outstanding_bills when the question needs individual BILLS (which invoice, which due date). Use this view when it needs a per-customer TOTAL.",
        ),
    ),
    AskView(
        name="v_outstanding_ledger",
        grain="one row per customer ledger",
        purpose="Ledger-level receivables — broader coverage than bill-wise, but with no ageing.",
        requires=("ledger_outstanding",),
        sql="""
        SELECT
          t.name                                        AS customer_name,
          t.parent                                      AS tally_group,
          t.state,
          ABS(COALESCE(t.closing_balance_value, 0))     AS amount_outstanding
        FROM ledger_outstanding t
        WHERE t.debtor_creditor_bucket = 'Sundry Debtors'
          AND COALESCE(t.closing_balance_value, 0) <> 0
        """,
        columns={
            "customer_name": "The customer's Tally ledger name.",
            "tally_group": "The ledger's immediate Tally group.",
            "state": "State on the ledger, where known.",
            "amount_outstanding": "Current amount owed to us, in rupees, positive.",
        },
        notes=(
            "Already scoped to Sundry Debtors through the real Tally group hierarchy, so a supplier/creditor can never appear in a 'who owes us' ranking.",
            "CURRENT balance only — no history, NO AGEING. For ageing, and for the receivables figure generally, use v_outstanding_bills.",
            "Secondary. Owner instruction 2026-12-06: outstanding answers come from Tally's Bills Receivable report (v_outstanding_bills). This ledger view remains only for a per-ledger balance question, and its sum (Rs 1,23,98,900.68) is a third figure again — close to, but not identical with, both the bill-wise total and the Balance Sheet line.",
        ),
    ),
    AskView(
        name="v_payable_bills",
        grain="one row per outstanding supplier bill",
        purpose="THE payables source. Tally's own Bills Payable report, bill-wise and party-wise with ageing. Use for every 'what do we owe' / 'payables' question.",
        requires=("payable",),
        sql=f"""
        SELECT
          t.party                        AS supplier_name,
          t.ref_no                       AS bill_reference,
          ABS(COALESCE(t.pending, 0))    AS amount_pending,
          t.due_date,
          GREATEST(COALESCE(t.overdue_days, 0), 0) AS overdue_days,
          {_ageing_bucket('t.overdue_days')} AS ageing_bucket,
          {_ageing_sort('t.overdue_days')}   AS ageing_sort
        FROM payable t
        """,
        columns={
            "supplier_name": "Who we owe.",
            "bill_reference": "The bill reference.",
            "amount_pending": "Amount still pending, in rupees, positive.",
            "due_date": "When the bill was due.",
            "overdue_days": "Days overdue, as Tally itself computed it. Clamped at 0 for a bill not yet due.",
            "ageing_bucket": "Same six bands as v_outstanding_bills.",
            "ageing_sort": "1-6, matching ageing_bucket. ORDER BY this, never by the label.",
        },
        notes=(
            "This is Tally's own Bills Payable report, reduced to the latest sync of the CURRENT company — it ties back to that report to the paisa.",
            "THIS IS THE DETAIL, NOT THE HEADLINE (owner decision, 2026-12-07). The headline payables figure is Tally's Balance Sheet 'Sundry Creditors' line (Rs 17,62,601.65); this bill-register total (Rs 88,58,383.32) is several times larger. BOTH come straight from Tally and they disagree inside Tally, not in this app. Lead with the ledger balance from v_outstanding_reconciliation, show these bills as the detail, and always state the difference.",
            "CURRENT position only, as of the last sync.",
        ),
    ),
    AskView(
        name="v_outstanding_reconciliation",
        grain="one row per side (receivables, payables)",
        purpose="THE headline outstanding figure next to the bill-register figure, with the difference named. Use this for any 'what is our total outstanding / what do we owe' question.",
        requires=("outstanding", "payable", "balance_sheet_totals"),
        sql="""
        WITH bills AS (
          SELECT 'Receivables' AS side, 'Bills Receivable' AS tally_report,
                 'Sundry Debtors' AS balance_sheet_group,
                 COUNT(*) AS bill_count,
                 ROUND(SUM(ABS(COALESCE(pending, 0))), 2) AS bill_wise_total
          FROM outstanding
          UNION ALL
          SELECT 'Payables', 'Bills Payable', 'Sundry Creditors',
                 COUNT(*), ROUND(SUM(ABS(COALESCE(pending, 0))), 2)
          FROM payable
        ),
        ledger AS (
          SELECT group_name, ROUND(amount, 2) AS ledger_balance, synced_at
          FROM balance_sheet_totals
        )
        SELECT
          b.side,
          b.tally_report,
          b.balance_sheet_group,
          b.bill_count,
          b.bill_wise_total,
          l.ledger_balance,
          ROUND(b.bill_wise_total - l.ledger_balance, 2) AS unadjusted_on_account,
          l.ledger_balance                                AS headline_outstanding,
          l.synced_at                                     AS ledger_synced_at
        FROM bills b
        LEFT JOIN ledger l ON l.group_name = b.balance_sheet_group
        ORDER BY b.side DESC
        """,
        columns={
            "side": "'Receivables' (money owed to us) or 'Payables' (money we owe).",
            "tally_report": "Which Tally report the bill-wise figure comes from.",
            "balance_sheet_group": "The Balance Sheet group the ledger balance comes from.",
            "bill_count": "How many open bills Tally's bill register lists.",
            "bill_wise_total": "The bill-register total, in rupees. Exact to Tally's own report. This is the DETAIL figure.",
            "ledger_balance": "Tally's own Balance Sheet group total — each party ledger's net closing balance.",
            "unadjusted_on_account": "bill_wise_total minus ledger_balance: money received or paid on account but not yet allocated against a specific bill (pending the accountant's confirmation).",
            "headline_outstanding": "THE figure to lead with. Equals ledger_balance while the headline source is the ledger balance (owner decision, 2026-12-07).",
            "ledger_synced_at": "When the Balance Sheet figure was last synced from Tally.",
        },
        notes=(
            "HEADLINE RULE, owner decision 2026-12-07, until the accountant confirms: lead with headline_outstanding (the LEDGER BALANCE). Present bill_wise_total and the ageing as the DETAIL beneath it, never as the headline.",
            "Whenever you give a total, show the reconciling line: 'Bill-wise pending <bill_wise_total> - unadjusted on-account/advances <unadjusted_on_account> = Ledger balance <ledger_balance>'.",
            "Receivables reconcile to within about 0.8%. Payables do not — the bill register is several times the ledger balance (measured 2026-12-06). That is a real disagreement inside Tally's own reports, not an error in this app; say so whenever you quote a payables figure.",
        ),
    ),
    AskView(
        name="v_stock",
        grain="one row per stock item",
        purpose="Current stock position per item, with movement in and out derived from real vouchers.",
        requires=("products",),
        sql="""
        SELECT
          p.product_name,
          COALESCE(p.product_group, 'Unclassified') AS product_group,
          p.base_units,
          p.opening_qty,
          COALESCE(pin.qty_in, 0)                   AS qty_purchased,
          COALESCE(sout.qty_out, 0)                 AS qty_sold,
          p.closing_qty,
          p.closing_value                           AS closing_stock_value
        FROM products p
        LEFT JOIN (
          SELECT stock_item_name, SUM(COALESCE(actual_qty, 0)) AS qty_in
          FROM purchase_detail_lines GROUP BY stock_item_name
        ) pin ON pin.stock_item_name = p.product_name
        LEFT JOIN (
          SELECT stock_item_name, SUM(COALESCE(actual_qty, 0)) AS qty_out
          FROM sales_detail_lines GROUP BY stock_item_name
        ) sout ON sout.stock_item_name = p.product_name
        """,
        columns={
            "product_name": "Stock item name.",
            "product_group": "Product family.",
            "base_units": "Unit of measure for every quantity in this row.",
            "opening_qty": "Quantity on hand when the books opened.",
            "qty_purchased": "Total quantity purchased across ALL recorded purchase LINES, for all time.",
            "qty_sold": "Total quantity sold across ALL recorded sales LINES, for all time.",
            "closing_qty": "Current quantity on hand, as Tally reports it.",
            "closing_stock_value": "Current value on hand, in rupees.",
        },
        notes=(
            "closing_qty is Tally's own figure, NOT opening + purchased - sold. Those will not reconcile, for two real and confirmed reasons: purchase LINES cover only a minority of purchase vouchers, and qty_purchased/qty_sold are all-time totals rather than the current book period. Never present a derived balance as the stock position — closing_qty is the stock position.",
            "Quantities are in base_units and must never be summed across different units.",
        ),
    ),
    AskView(
        name="v_gst_monthly",
        grain="one row per calendar month",
        purpose="Output (sales) vs input (purchase) GST per month.",
        requires=("gst_monthly",),
        sql="SELECT * FROM gst_monthly",
        columns={},
        notes=("Column names come straight from agent_core.tally_history.gst_extraction's own monthly summary; run a small SELECT * LIMIT 3 first if you need to see them.",),
    ),
    AskView(
        name="v_quotations",
        grain="one row per quotation",
        purpose="Quotations we issued. Tally holds none of this — it comes from this app's own quotation log.",
        requires=("quotations",),
        sql="SELECT * FROM quotations",
        columns={},
        notes=("Column names come from this app's own quote log; run a small SELECT * LIMIT 3 first if you need to see them.",),
    ),
    AskView(
        name="v_tenders",
        grain="one row per tender / awarded PO",
        purpose="Tenders and awarded purchase orders. Tally holds none of this.",
        requires=("tenders",),
        sql="SELECT * FROM tenders",
        columns={},
        notes=("Column names come from this app's own tender workbook; run a small SELECT * LIMIT 3 first if you need to see them.",),
    ),
    AskView(
        name="v_fiscal_years",
        grain="one row per fiscal year with sales data",
        purpose="Which fiscal years actually have data, and the real date range covered by each. Check this before answering any year-wise question.",
        requires=("sales",),
        sql=f"""
        SELECT
          {_fy('date')}      AS fiscal_year,
          MIN(date)          AS first_sale_date,
          MAX(date)          AS last_sale_date,
          COUNT(*)           AS voucher_count,
          SUM(ABS(COALESCE(amount, 0))) AS sales_value
        FROM sales
        GROUP BY 1
        """,
        columns={
            "fiscal_year": "Indian fiscal year, e.g. '2026-27'.",
            "first_sale_date": "Earliest sales voucher date in this fiscal year.",
            "last_sale_date": "Latest sales voucher date in this fiscal year — for the current year this is how far the data actually goes.",
            "voucher_count": "Number of sales vouchers in this fiscal year.",
            "sales_value": "Total sales value for this fiscal year, in rupees.",
        },
        notes=(
            "A fiscal year whose last_sale_date is before the end of March is INCOMPLETE. Say so when comparing it with a full year.",
        ),
    ),
    AskView(
        name="v_data_freshness",
        grain="one row per underlying table",
        purpose="How current each source is. Use this for the 'Tally data up to <date>' line every answer must carry.",
        requires=("sync_freshness",),
        sql="""
        SELECT
          table_name,
          source,
          updated_at,
          row_count,
          rebuilt_at
        FROM sync_freshness
        """,
        columns={
            "table_name": "Which underlying table this row describes.",
            "source": "Where that table's data came from.",
            "updated_at": "When that source last produced data (ISO timestamp); NULL when it has never synced.",
            "row_count": "How many rows that table currently holds.",
            "rebuilt_at": "When this analytics store was last rebuilt.",
        },
        notes=(
            "updated_at is a SYNC timestamp, not a business date. For 'Tally data up to <date>' use MAX(sale_date) FROM v_sales_vouchers instead — that is the real latest recorded voucher.",
        ),
    ),
    # -----------------------------------------------------------------
    # Contribution engine, 2026-12-14 (the MD's brief)
    # -----------------------------------------------------------------
    AskView(
        name="v_import_shipments",
        grain="one row per import shipment",
        purpose=(
            "Import shipments with their landed cost, customs duty and the exchange rate written on "
            "the voucher. THE source for 'what did this shipment cost us' and for anything about the "
            "rupee/dollar effect on import cost."
        ),
        requires=("import_shipments",),
        sql="""
        SELECT
          order_no,
          voucher_no,
          shipment_date,
          SUBSTR(shipment_date, 1, 7) AS month,
          CASE
            WHEN CAST(SUBSTR(shipment_date, 6, 2) AS INTEGER) >= 4
              THEN SUBSTR(shipment_date, 1, 4) || '-' ||
                   LPAD(CAST((CAST(SUBSTR(shipment_date, 1, 4) AS INTEGER) + 1) % 100 AS VARCHAR), 2, '0')
            ELSE CAST(CAST(SUBSTR(shipment_date, 1, 4) AS INTEGER) - 1 AS VARCHAR) || '-' ||
                 LPAD(CAST(CAST(SUBSTR(shipment_date, 1, 4) AS INTEGER) % 100 AS VARCHAR), 2, '0')
          END AS fiscal_year,
          supplier_name,
          usd_amount,
          exchange_rate,
          implied_rate,
          invoice_inr,
          customs_duty,
          freight,
          clearing_and_carriage,
          COALESCE(invoice_inr, 0) + COALESCE(customs_duty, 0)
            + COALESCE(freight, 0) + COALESCE(clearing_and_carriage, 0) AS landed_cost,
          fx_booked_by_tally,
          clearing_journal_count,
          has_stock_lines
        FROM import_shipments
        """,
        columns={
            "order_no": "The shipment/order number, parsed from the voucher narration. The ONLY link between a shipment and its freight/clearing journals. NULL when the narration states none.",
            "voucher_no": "Tally purchase voucher number for the supplier invoice.",
            "shipment_date": "Voucher date, 'YYYY-MM-DD'.",
            "month": "Calendar month, 'YYYY-MM'.",
            "fiscal_year": "Indian fiscal year, e.g. '2026-27'.",
            "supplier_name": "The foreign supplier's ledger name.",
            "usd_amount": "USD invoice value, read verbatim from the narration. NULL when not stated.",
            "exchange_rate": "The USD/INR rate the business itself wrote on the voucher. NULL when the narration states none - never a market rate and never interpolated.",
            "implied_rate": "invoice_inr / usd_amount. A cross-check on exchange_rate, not a replacement: they differ legitimately when the narration's USD figure is gross of a rebate.",
            "invoice_inr": "Supplier invoice value in rupees, positive.",
            "customs_duty": "Customs duty on this shipment, from the voucher's own duty ledger.",
            "freight": "Freight booked on the purchase voucher itself.",
            "clearing_and_carriage": "Clearing + carriage inward from the journals whose narration names this order number. ZERO means none were matched, not that none were paid.",
            "landed_cost": "invoice_inr + customs_duty + freight + clearing_and_carriage. Recoverable input GST is deliberately EXCLUDED - it is credited back and is not a cost of the goods.",
            "fx_booked_by_tally": "The realised exchange difference Tally itself booked on this voucher.",
            "clearing_journal_count": "How many freight/clearing journals were matched to this shipment.",
            "has_stock_lines": "Whether the purchase voucher carries any stock line. FALSE for every real import - which is why quantity per item is not in Tally.",
        },
        notes=(
            "THE CRITICAL LIMITATION: not one import voucher carries a stock line, so this view has NO quantity and NO per-item breakdown. Landed cost PER UNIT cannot be computed from Tally - it needs the company-filled landed_costs.xlsx. Never divide landed_cost by anything from v_purchase_lines to invent one.",
            "Tally is not configured for multi-currency here: the currency master holds one record named '?'. exchange_rate exists ONLY because the business writes it in the narration, and 2 of 20 shipments state none.",
            "There is no batch number, no bill of entry and one single godown, so a SALE CANNOT BE TRACED to the shipment it came from. Any 'contribution on this shipment' is the period's sales of the items that shipment brought, never lot-wise profit.",
            "Clearing booked in journals that name no order number is NOT spread across shipments - it is left out, because allocating it would move real money onto lots that may not have incurred it. Say so when quoting a landed cost.",
        ),
    ),
    AskView(
        name="v_product_cost",
        grain="one row per stock item we can cost",
        purpose=(
            "What one unit of a product costs us, and WHICH METHOD produced that figure. Join to sales "
            "to get contribution. An item ABSENT from this view has no cost anywhere."
        ),
        requires=("product_cost",),
        sql="""
        SELECT
          product_name,
          cost_per_unit,
          cost_method,
          cost_method_label,
          allocation,
          is_estimate,
          units_basis,
          source_note
        FROM product_cost
        """,
        columns={
            "product_name": "Stock item name, as Tally spells it.",
            "cost_per_unit": "What one unit costs us, in rupees.",
            "cost_method": "Which source produced cost_per_unit. One of: 'tally_stock_valuation_rate' — Tally's OWN stock valuation rate for the item (its average cost, or FIFO on some items; Tally records which per item). This is the source behind every costed product in the store today, and it appears to EXCLUDE customs duty, which is booked to its own ledger rather than into stock value, so contribution on an imported item is somewhat overstated. 'landed_cost_template' — supplier invoice plus duty, freight and clearing from the company-filled sheet, divided by the units received; the only source that includes duty. 'purchase_line_weighted_average' — what we paid per unit on purchase invoices that list the item, also EXCLUDING duty and freight.",
            "cost_method_label": "The method in plain English. Show it next to any figure built from this.",
            "allocation": "'exact', or 'allocated_by_value' when a shipment's charges had to be split across its items.",
            "is_estimate": "TRUE when a shipment's charges had to be split across its items by value. NOTE this flag is NARROWER than the word 'estimate' in an answer: a cost_method of 'tally_stock_valuation_rate' is ALWAYS an estimate too (it is a valuation rate, not this sale's actual cost, and it excludes duty), even though is_estimate is false for it. Every figure built on that method must carry the sentence 'estimate — cost from Tally average cost as of <date>'.",
            "units_basis": "How many units the average was computed over - a one-unit basis is a weak average.",
            "source_note": "Which shipments or purchase lines produced this cost.",
        },
        notes=(
            "ABSENCE IS THE ANSWER for most of the business: roughly half of a quarter's sales value is for items with NO row here, because imports carry no stock lines. A LEFT JOIN is correct; an inner join silently drops them and makes contribution look like it covers everything.",
            "WHICH METHOD IS ACTUALLY IN USE TODAY: every costed product in this store rests on 'tally_stock_valuation_rate'. No landed-cost row is complete yet, so 'landed_cost_template' produces nothing at present. A margin quoted from this view is therefore an ESTIMATE by default, not an exact cost.",
            "Neither 'tally_stock_valuation_rate' nor 'purchase_line_weighted_average' includes customs duty, and duty runs about 30% of invoice value on these imports - so a contribution built on either is OVERSTATED on imported goods. Only 'landed_cost_template' includes duty, freight and clearing. Always say which method a figure used.",
            "This is a CURRENT valuation/average per item, not the cost as at a past date. It cannot answer 'what did this cost us last year', and the date it is current to is the last stock sync, not the end of the period being reported - state that date with any figure built from it.",
        ),
    ),
)

ASK_VIEW_NAMES: tuple[str, ...] = tuple(v.name for v in ASK_VIEWS)
ASK_VIEWS_BY_NAME: dict[str, AskView] = {v.name: v for v in ASK_VIEWS}


def create_ask_views(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Creates every view whose underlying table(s) actually exist on
    this connection, as TEMP views (so a read-only connection works —
    see this module's docstring). Returns the names created.

    A view whose source table is missing is SKIPPED, not created as an
    error-raising stub: build.py deliberately does not create a table
    whose loader returned zero rows, so a genuinely empty source must
    degrade to "that view does not exist" (which the SQL tool reports
    plainly) rather than a confusing runtime failure mid-query."""
    existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    created: list[str] = []
    for view in ASK_VIEWS:
        if not all(table in existing for table in view.requires):
            continue
        try:
            con.execute(f'CREATE OR REPLACE TEMP VIEW "{view.name}" AS {view.sql}')
        except Exception:  # noqa: BLE001 — one unbuildable view must not take the rest down
            continue
        created.append(view.name)
        existing.add(view.name)
    return created


def available_view_names(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Which ask-views this connection actually has, after
    create_ask_views()."""
    rows = con.execute("SHOW TABLES").fetchall()
    present = {row[0] for row in rows}
    return [name for name in ASK_VIEW_NAMES if name in present]


def data_dictionary_text(available: list[str] | None = None) -> str:
    """The ONE copy of the data dictionary, rendered as the text the
    model is given (see agent_core/llm/system_prompt.py) and as the
    human-readable reference document
    (reference/PERMABOT_DATA_DICTIONARY.md, generated by
    scripts/generate_permabot_data_dictionary.py).

    `available` restricts the output to views that genuinely exist right
    now — telling the model about a view it cannot query would invite
    exactly the "query failed, I can't find it" dead end the owner
    called out. None means "document everything"."""
    lines: list[str] = []
    for view in ASK_VIEWS:
        if available is not None and view.name not in available:
            continue
        lines.append(f"TABLE {view.name} — {view.grain}. {view.purpose}")
        for column, description in view.columns.items():
            lines.append(f"  - {column}: {description}")
        for note in view.notes:
            lines.append(f"  NOTE: {note}")
        lines.append("")
    return "\n".join(lines).rstrip()


def view_summary() -> list[dict[str, Any]]:
    """Machine-readable form of the same dictionary — used by the eval
    runner and by tests that assert every documented column really
    exists."""
    return [
        {
            "name": v.name,
            "grain": v.grain,
            "purpose": v.purpose,
            "requires": list(v.requires),
            "columns": dict(v.columns),
            "notes": list(v.notes),
        }
        for v in ASK_VIEWS
    ]
