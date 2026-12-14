"""Independent ground truth for the MD's twenty questions.

DELIBERATELY NOT THE SAME PATH PERMABOT TAKES. PermaBot answers most of
these through `get_contribution` (the contribution engine) or through
model-authored SQL. Checking its arithmetic by calling the same function
with the same arguments would prove nothing — it would agree with itself.

So where PermaBot uses the contribution ENGINE, this file recomputes the
figure with raw SQL over the base views; where PermaBot writes its own
SQL, this file uses the engine or a differently-shaped query. The point
is for the two to be able to DISAGREE.

READ-ONLY. Opens the store through get_connection() (read_only=True) and
runs SELECTs. Writes nothing, anywhere — safe to run against the real
store, and it must be the real store or the numbers would not be the
ones the MD sees.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

Q_START, Q_END = "2026-07-01", "2026-09-30"   # last full quarter
FY_THIS, FY_LAST = "2026-27", "2025-26"


def con():
    from agent_core.analytics_store.build import get_connection
    from agent_core.analytics_store.ask_views import create_ask_views

    c = get_connection()  # read_only=True
    create_ask_views(c)
    return c


def q(c, sql, params=None):
    cur = c.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main() -> int:
    c = con()
    out: dict[str, object] = {}

    # --- Q1/Q10: contribution, recomputed from base views -------------
    # PermaBot uses the contribution ENGINE. This rebuilds the same
    # quantity from v_sales_lines x v_product_cost directly, so an engine
    # bug cannot hide behind itself.
    out["q1_contribution_raw_sql"] = q(c, """
        WITH lines AS (
          SELECT l.product_name, l.product_group, l.qty, l.line_value, pc.cost_per_unit
          FROM v_sales_lines l
          LEFT JOIN v_product_cost pc ON pc.product_name = l.product_name
          WHERE l.sale_date BETWEEN ? AND ?
        )
        SELECT
          ROUND(SUM(line_value), 2)                                            AS line_sales_total,
          ROUND(SUM(CASE WHEN cost_per_unit IS NOT NULL AND product_group <> 'Services'
                         THEN line_value END), 2)                              AS sales_costed,
          ROUND(SUM(CASE WHEN cost_per_unit IS NOT NULL AND product_group <> 'Services'
                         THEN qty * cost_per_unit END), 2)                     AS cogs,
          ROUND(SUM(CASE WHEN product_group = 'Services' THEN line_value END), 2) AS services,
          ROUND(SUM(CASE WHEN cost_per_unit IS NULL AND product_group <> 'Services'
                         THEN line_value END), 2)                              AS uncosted_goods
        FROM lines
    """, [Q_START, Q_END])

    # --- Q10: month by month ------------------------------------------
    out["q10_by_month"] = q(c, """
        SELECT l.month,
               ROUND(SUM(l.line_value), 2) AS sales,
               ROUND(SUM(CASE WHEN pc.cost_per_unit IS NOT NULL AND l.product_group <> 'Services'
                              THEN l.line_value END), 2) AS costed_sales,
               ROUND(SUM(CASE WHEN pc.cost_per_unit IS NOT NULL AND l.product_group <> 'Services'
                              THEN l.line_value - l.qty * pc.cost_per_unit END), 2) AS contribution
        FROM v_sales_lines l LEFT JOIN v_product_cost pc ON pc.product_name = l.product_name
        WHERE l.sale_date BETWEEN ? AND ?
        GROUP BY l.month ORDER BY l.month
    """, [Q_START, Q_END])

    # --- Q2/Q3/Q9: per-product contribution ---------------------------
    prod = q(c, """
        SELECT l.product_name, l.product_group,
               ROUND(SUM(l.line_value), 2) AS sales,
               ROUND(SUM(l.qty * pc.cost_per_unit), 2) AS cogs,
               ROUND(SUM(l.line_value - l.qty * pc.cost_per_unit), 2) AS contribution,
               ROUND(100.0 * SUM(l.line_value - l.qty * pc.cost_per_unit) / NULLIF(SUM(l.line_value),0), 2) AS pct
        FROM v_sales_lines l JOIN v_product_cost pc ON pc.product_name = l.product_name
        WHERE l.sale_date BETWEEN ? AND ? AND l.product_group <> 'Services'
        GROUP BY 1,2 HAVING SUM(l.line_value) > 0 ORDER BY contribution DESC
    """, [Q_START, Q_END])
    out["q3_top_by_contribution"] = prod[:6]
    out["q2_lowest_by_pct"] = sorted(prod, key=lambda r: (r["pct"] is None, r["pct"]))[:6]
    out["q9_high_sales_low_margin"] = sorted(
        [r for r in prod if (r["sales"] or 0) > 500_000], key=lambda r: r["pct"]
    )[:6]

    # --- Q8: by product group -----------------------------------------
    out["q8_by_group"] = q(c, """
        SELECT l.product_group,
               ROUND(SUM(l.line_value), 2) AS sales,
               ROUND(SUM(CASE WHEN pc.cost_per_unit IS NOT NULL
                              THEN l.line_value - l.qty * pc.cost_per_unit END), 2) AS contribution,
               ROUND(100.0 * SUM(CASE WHEN pc.cost_per_unit IS NOT NULL
                                      THEN l.line_value - l.qty * pc.cost_per_unit END)
                     / NULLIF(SUM(CASE WHEN pc.cost_per_unit IS NOT NULL THEN l.line_value END),0), 2) AS pct
        FROM v_sales_lines l LEFT JOIN v_product_cost pc ON pc.product_name = l.product_name
        WHERE l.sale_date BETWEEN ? AND ?
        GROUP BY 1 ORDER BY sales DESC
    """, [Q_START, Q_END])

    # --- Q7: contribution by CUSTOMER ---------------------------------
    out["q7_customer_contribution"] = q(c, """
        SELECT l.customer_name,
               ROUND(SUM(l.line_value), 2) AS sales,
               ROUND(SUM(CASE WHEN pc.cost_per_unit IS NOT NULL
                              THEN l.line_value - l.qty * pc.cost_per_unit END), 2) AS contribution
        FROM v_sales_lines l LEFT JOIN v_product_cost pc ON pc.product_name = l.product_name
        WHERE l.sale_date BETWEEN ? AND ?
        GROUP BY 1 ORDER BY contribution DESC NULLS LAST LIMIT 8
    """, [Q_START, Q_END])

    # --- Q4/Q5/Q12/Q13: imports and the rupee -------------------------
    out["q4_rate_movement"] = q(c, """
        SELECT COUNT(*) AS shipments_with_rate,
               MIN(exchange_rate) AS min_rate, MAX(exchange_rate) AS max_rate,
               ROUND(SUM(usd_amount), 2) AS total_usd,
               ROUND(SUM(invoice_inr), 2) AS invoice_inr_booked
        FROM v_import_shipments WHERE exchange_rate IS NOT NULL
    """)
    out["q13_last5_shipments"] = q(c, """
        SELECT shipment_date, supplier_name, usd_amount, exchange_rate, invoice_inr
        FROM v_import_shipments ORDER BY shipment_date DESC LIMIT 5
    """)
    out["q4_first_last_rate"] = q(c, """
        SELECT shipment_date, exchange_rate FROM v_import_shipments
        WHERE exchange_rate IS NOT NULL ORDER BY shipment_date LIMIT 1
    """) + q(c, """
        SELECT shipment_date, exchange_rate FROM v_import_shipments
        WHERE exchange_rate IS NOT NULL ORDER BY shipment_date DESC LIMIT 1
    """)

    # --- Q14: top customers, this FY vs last --------------------------
    out["q14_top_this_fy"] = q(c, """
        SELECT customer_name, ROUND(SUM(sales_value),2) AS sales
        FROM v_sales_vouchers WHERE fiscal_year = ? GROUP BY 1 ORDER BY sales DESC LIMIT 10
    """, [FY_THIS])
    out["q14_top_last_fy"] = q(c, """
        SELECT customer_name, ROUND(SUM(sales_value),2) AS sales
        FROM v_sales_vouchers WHERE fiscal_year = ? GROUP BY 1 ORDER BY sales DESC LIMIT 10
    """, [FY_LAST])

    # --- Q15: lost customers. NAME-based NOT EXISTS is the only correct
    # spelling here (PERMABOT_ANALYST_REPORT.md Part 2) — the other two
    # are recomputed alongside so a regression is visible, not silent.
    out["q15_lost_name_based_CORRECT"] = q(c, """
        SELECT COUNT(*) AS lost FROM (
          SELECT DISTINCT a.customer_name FROM v_sales_vouchers a
          WHERE a.fiscal_year = ?
            AND NOT EXISTS (SELECT 1 FROM v_sales_vouchers b
                            WHERE b.fiscal_year = ? AND b.customer_name = a.customer_name))
    """, [FY_LAST, FY_THIS])
    out["q15_trap_id_based"] = q(c, """
        SELECT COUNT(*) AS lost FROM (
          SELECT DISTINCT a.customer_name FROM v_sales_vouchers a
          WHERE a.fiscal_year = ?
            AND NOT EXISTS (SELECT 1 FROM v_sales_vouchers b
                            WHERE b.fiscal_year = ? AND b.canonical_customer_id = a.canonical_customer_id))
    """, [FY_LAST, FY_THIS])
    out["q15_examples"] = q(c, """
        SELECT a.customer_name, ROUND(SUM(a.sales_value),2) AS last_year_sales
        FROM v_sales_vouchers a WHERE a.fiscal_year = ?
          AND NOT EXISTS (SELECT 1 FROM v_sales_vouchers b
                          WHERE b.fiscal_year = ? AND b.customer_name = a.customer_name)
        GROUP BY 1 ORDER BY last_year_sales DESC LIMIT 6
    """, [FY_LAST, FY_THIS])

    # --- Q16: HINDALCO ------------------------------------------------
    out["q16_hindalco_sales_by_fy"] = q(c, """
        SELECT fiscal_year, COUNT(*) AS vouchers, ROUND(SUM(sales_value),2) AS sales
        FROM v_sales_vouchers WHERE UPPER(customer_name) LIKE '%HINDALCO%'
        GROUP BY 1 ORDER BY 1
    """)
    out["q16_hindalco_outstanding"] = q(c, """
        SELECT ROUND(SUM(amount_pending),2) AS outstanding, COUNT(*) AS bills
        FROM v_outstanding_bills WHERE UPPER(customer_name) LIKE '%HINDALCO%'
    """)

    # --- Q17: 90+ day receivables -------------------------------------
    out["q17_over_90"] = q(c, """
        SELECT ageing_bucket, COUNT(*) AS bills, ROUND(SUM(amount_pending),2) AS amount
        FROM v_outstanding_bills WHERE ageing_sort >= 4
        GROUP BY 1,ageing_sort ORDER BY ageing_sort
    """)
    out["q17_over_90_total"] = q(c, """
        SELECT ROUND(SUM(amount_pending),2) AS total, COUNT(*) AS bills
        FROM v_outstanding_bills WHERE ageing_sort >= 4
    """)
    out["q17_top_customers_over_90"] = q(c, """
        SELECT customer_name, ROUND(SUM(amount_pending),2) AS amount
        FROM v_outstanding_bills WHERE ageing_sort >= 4
        GROUP BY 1 ORDER BY amount DESC LIMIT 6
    """)

    # --- Q18: collections, last 30 days -------------------------------
    # Dates in these views are TEXT 'YYYY-MM-DD', so interval arithmetic
    # needs an explicit cast — and the amount column is `receipt_value`.
    out["q18_latest_receipt_date"] = q(c, "SELECT MAX(receipt_date) AS latest FROM v_receipts")
    out["q18_last_30d"] = q(c, """
        SELECT ROUND(SUM(receipt_value),2) AS collected, COUNT(*) AS receipts
        FROM v_receipts
        WHERE CAST(receipt_date AS DATE)
              > (SELECT MAX(CAST(receipt_date AS DATE)) FROM v_receipts) - INTERVAL 30 DAY
    """)

    # --- Q19: sold well but out of stock ------------------------------
    out["q19_sold_but_no_stock"] = q(c, """
        SELECT s.product_name, s.product_group, s.closing_qty,
               ROUND(SUM(l.line_value),2) AS sales_3m, ROUND(SUM(l.qty),2) AS qty_3m
        FROM v_sales_lines l JOIN v_stock s ON s.product_name = l.product_name
        WHERE CAST(l.sale_date AS DATE)
              > (SELECT MAX(CAST(sale_date AS DATE)) FROM v_sales_lines) - INTERVAL 3 MONTH
          AND COALESCE(s.closing_qty, 0) <= 0
        GROUP BY 1,2,3 ORDER BY sales_3m DESC LIMIT 8
    """)

    # --- Q20: open quotations -----------------------------------------
    out["q20_open_quotations"] = q(c, """
        SELECT quote_no, client, status, grand_total, date,
               DATE_DIFF('day', CAST(date AS DATE), CURRENT_DATE) AS age_days
        FROM v_quotations
        WHERE LOWER(COALESCE(status,'')) NOT IN ('awarded','lost','cancelled','rejected')
        ORDER BY grand_total DESC LIMIT 8
    """)
    out["q20_status_mix"] = q(c, "SELECT COALESCE(status,'(none)') AS status, COUNT(*) n FROM v_quotations GROUP BY 1 ORDER BY n DESC")

    # --- Freshness, for the "data up to" line -------------------------
    out["freshness"] = q(c, """
        SELECT MAX(sale_date) AS latest_sale FROM v_sales_vouchers
    """) + q(c, """
        SELECT table_name, updated_at FROM v_data_freshness
        WHERE table_name IN ('stock_item_current','outstanding','receipt')
    """)

    c.close()
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
