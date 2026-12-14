"""Customer 360 — PermaBot upgrade, Phase 1 (2026-12-14).

Owner requirement: 'Customer 360: "tell me everything about <customer>"
→ sales trend (chart), outstanding + ageing, quotations, last order, top
products.'

WHY A NEW TOOL RATHER THAN EXTENDING `get_customer_360`. That tool
already exists (Phase 28) and stays exactly as it is, because it answers
a different question. It is built on `agent_core.customer_history`'s
OBSERVATION TIMELINE — the learning system's own record of what this app
noticed about a customer over time — and its `outstanding_amount` is, by
its own documented caveat, "the MOST RECENTLY RECORDED observation only,
not guaranteed to be today's aggregate total". That is the right shape
for "what do we know about this relationship" and the wrong shape for
every one of the five things asked for here, none of which it can
produce: there is no monthly trend, no ageing breakdown, no last-order
date, and no per-product ranking in it.

This tool answers from the analytics store instead — the same DuckDB
views PermaBot's own SQL tool queries, which tie back to Tally's Sales
Register to the paisa. That only became safe to key on
`canonical_customer_id` on 2026-12-13: before the identity fix, 33% of
sales vouchers carried a NULL id and a customer like HINDALCO was
invisible to exactly this kind of per-customer rollup. Both tools are
kept and the system prompt says which to use when.

EVERY FIGURE HERE COMES FROM A QUERY RESULT. No arithmetic is performed
on a value after it leaves SQL — the aggregation happens in the database,
and this module shapes rows into sections. The one exception is stated
where it happens (`sales_change_pct`), and it divides two figures that
are both also reported, so the reader can check it.

SAFETY, all of it reused rather than reinvented:

  * The query path is `run_analytics_sql()`, the same six-layer guarded
    SELECT-only runner the model's own SQL tool uses — read-only
    connection, external access disabled, parser-level statement check,
    allowlisted views, row and time limits, every query logged. This
    module composes parameter-free SQL from the resolved canonical id;
    the user's text never reaches a query.
  * Identity resolution is `_resolve_customer_identity()` in tools.py —
    the SAME resolver every other customer-scoped tool uses. An
    ambiguous or unknown name returns its own status and NO data, never
    a best guess at which customer was meant.
  * PII masking happens at `client.py`'s one existing choke point, which
    every tool result passes through. Nothing here bypasses it.
  * The chart is a `_chart_spec` validated by `agent_core/llm/charts.py`
    and re-validated in `client.py` and again in the browser — three
    independent gates, and the spec only ever restates figures this same
    payload already carries.
"""
from __future__ import annotations

from typing import Any

# How many of each list the payload carries. Bounded deliberately: this
# result is sent to a model as context, and an unbounded per-customer
# dump would crowd out the rest of the turn.
MAX_TREND_MONTHS = 24
MAX_PRODUCTS = 10
MAX_QUOTATIONS = 5
MAX_AGEING_BUCKETS = 6

_PURPOSE = "customer_360"


def _rows(sql: str, requested_by: str) -> tuple[list[dict[str, Any]], str | None]:
    """Run one guarded SELECT and return (rows, error_message).

    A failed section never fails the whole answer: its own error is
    carried so the payload can say "this section is unavailable, and
    why", which is honest, rather than silently showing an empty list
    that reads like "this customer has none".
    """
    from agent_core.analytics_store.sql_tool import run_analytics_sql

    result = run_analytics_sql(sql, requested_by=requested_by, purpose=_PURPOSE)
    # run_analytics_sql's own success status is "success" (not "ok"), and
    # it already returns each row as a dict keyed by column name — both
    # confirmed against the real runner rather than assumed. Getting
    # either wrong fails silently: every section comes back empty and
    # reads as "this customer has none".
    if result.get("status") != "success":
        return [], result.get("message") or "This section could not be read from the analytics store."
    return [dict(row) for row in (result.get("rows") or [])], None


def _sql_literal(canonical_id: str) -> str:
    """The resolved canonical id as a SQL literal.

    The id is produced by the identity resolver and is always of the form
    `cust_<16 hex>` (see customer_identity/service.py's _new_canonical_id),
    but this does not take that on trust: any quote is doubled, so even a
    malformed id cannot terminate the literal. The user's own text never
    reaches SQL by any path — only this resolved id does.
    """
    return "'" + str(canonical_id).replace("'", "''") + "'"


def build_customer_overview(canonical_customer_id: str, display_name: str, requested_by: str = "") -> dict[str, Any]:
    """The five sections, each from its own guarded query."""
    cid = _sql_literal(canonical_customer_id)
    sections: dict[str, Any] = {}
    errors: dict[str, str] = {}

    # --- 1. Monthly sales trend -------------------------------------
    trend, err = _rows(
        f"""
        SELECT month, SUM(sales_value) AS sales_value, COUNT(*) AS invoice_count
        FROM v_sales_vouchers
        WHERE canonical_customer_id = {cid}
        GROUP BY month
        ORDER BY month DESC
        LIMIT {MAX_TREND_MONTHS}
        """,
        requested_by,
    )
    if err:
        errors["sales_trend"] = err
    # Oldest-first for display; the query takes the LATEST N months, then
    # this reverses them, so a long-standing customer shows its recent
    # history rather than its first ever months.
    trend = list(reversed(trend))
    sections["sales_trend_monthly"] = trend

    # --- 2. Headline sales, by fiscal year --------------------------
    by_fy, err = _rows(
        f"""
        SELECT fiscal_year,
               SUM(sales_value) AS sales_value,
               COUNT(*)         AS invoice_count,
               MIN(sale_date)   AS first_invoice,
               MAX(sale_date)   AS last_invoice
        FROM v_sales_vouchers
        WHERE canonical_customer_id = {cid}
        GROUP BY fiscal_year
        ORDER BY fiscal_year
        """,
        requested_by,
    )
    if err:
        errors["sales_by_fiscal_year"] = err
    sections["sales_by_fiscal_year"] = by_fy

    totals, err = _rows(
        f"""
        SELECT SUM(sales_value) AS lifetime_sales,
               COUNT(*)         AS lifetime_invoices,
               MAX(sale_date)   AS last_order_date,
               MIN(sale_date)   AS first_order_date
        FROM v_sales_vouchers
        WHERE canonical_customer_id = {cid}
        """,
        requested_by,
    )
    if err:
        errors["totals"] = err
    summary = totals[0] if totals else {}

    # --- 3. Last order, in full -------------------------------------
    last_order, err = _rows(
        f"""
        SELECT sale_date, voucher_no, sales_value
        FROM v_sales_vouchers
        WHERE canonical_customer_id = {cid}
        ORDER BY sale_date DESC, voucher_no DESC
        LIMIT 1
        """,
        requested_by,
    )
    if err:
        errors["last_order"] = err
    sections["last_order"] = last_order[0] if last_order else None

    # --- 4. Outstanding + ageing ------------------------------------
    # v_outstanding_bills carries Tally's OWN ageing_bucket and the
    # ageing_sort that goes with it (a plain ORDER BY on the label puts
    # '0-30' after '180-360'). Both come straight from the view.
    ageing, err = _rows(
        f"""
        SELECT ageing_bucket,
               MIN(ageing_sort)    AS ageing_sort,
               SUM(amount_pending) AS amount_pending,
               COUNT(*)            AS bill_count
        FROM v_outstanding_bills
        WHERE canonical_customer_id = {cid}
        GROUP BY ageing_bucket
        ORDER BY ageing_sort
        LIMIT {MAX_AGEING_BUCKETS}
        """,
        requested_by,
    )
    if err:
        errors["outstanding_ageing"] = err
    sections["outstanding_ageing"] = ageing

    outstanding_total, err = _rows(
        f"""
        SELECT SUM(amount_pending) AS amount_pending,
               COUNT(*)            AS bill_count,
               MAX(overdue_days)   AS worst_overdue_days
        FROM v_outstanding_bills
        WHERE canonical_customer_id = {cid}
        """,
        requested_by,
    )
    if err:
        errors["outstanding_total"] = err
    sections["outstanding_total"] = outstanding_total[0] if outstanding_total else None

    # --- 5. Top products --------------------------------------------
    products, err = _rows(
        f"""
        SELECT product_name,
               product_group,
               SUM(line_value) AS line_value,
               SUM(qty)        AS qty,
               base_units
        FROM v_sales_lines
        WHERE canonical_customer_id = {cid}
        GROUP BY product_name, product_group, base_units
        ORDER BY line_value DESC
        LIMIT {MAX_PRODUCTS}
        """,
        requested_by,
    )
    if err:
        errors["top_products"] = err
    sections["top_products"] = products

    # --- 6. Quotations ----------------------------------------------
    quotations, err = _rows(
        f"""
        SELECT quote_no, date, grand_total, status
        FROM v_quotations
        WHERE canonical_customer_id = {cid}
        ORDER BY date DESC
        LIMIT {MAX_QUOTATIONS}
        """,
        requested_by,
    )
    if err:
        errors["quotations"] = err
    sections["recent_quotations"] = quotations

    quotation_total, err = _rows(
        f"""
        SELECT COUNT(*) AS quotation_count, SUM(grand_total) AS quoted_value
        FROM v_quotations
        WHERE canonical_customer_id = {cid}
        """,
        requested_by,
    )
    if err:
        errors["quotation_total"] = err
    sections["quotation_summary"] = quotation_total[0] if quotation_total else None

    payload: dict[str, Any] = {
        "status": "OK",
        "customer_name": display_name,
        "canonical_customer_id": canonical_customer_id,
        "lifetime_sales": summary.get("lifetime_sales"),
        "lifetime_invoices": summary.get("lifetime_invoices"),
        "first_order_date": summary.get("first_order_date"),
        "last_order_date": summary.get("last_order_date"),
        **sections,
    }

    payload["sales_change"] = _latest_vs_previous_fy(by_fy)

    if errors:
        # Named, not swallowed. A reader (and the model) can see exactly
        # which section is missing and why, instead of inferring "none"
        # from an empty list.
        payload["unavailable_sections"] = errors

    chart = _trend_chart(trend, display_name)
    if chart is not None:
        payload["_chart_spec"] = chart

    payload["how_calculated"] = (
        "Each section is one guarded SELECT against the analytics store, filtered to this "
        "customer's canonical id: sales and the monthly trend from v_sales_vouchers (ties to "
        "Tally's Sales Register), outstanding and its ageing from v_outstanding_bills (Tally's "
        "own Bills Receivable report and its own ageing buckets), products from v_sales_lines, "
        "quotations from this app's own quotation log. Branch sites are separate customers by "
        "design, so this covers this site only."
    )
    payload["caveats"] = [
        "Outstanding is the CURRENT position as of the last Tally sync — overdue days do not advance on their own, and this cannot answer 'outstanding as of a past date'.",
        "Sales returns (credit notes) are not deducted from these sales figures.",
        "A branch or location site is a separate customer: this is this site only, not a group total.",
    ]
    return payload


def _latest_vs_previous_fy(by_fy: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Latest fiscal year against the one before it.

    The only arithmetic in this module. Both inputs are reported in
    `sales_by_fiscal_year` so the reader can check the subtraction, and
    the percentage is omitted (not shown as 0 or infinity) when the
    earlier year is zero or missing. `basis` says plainly that the
    current fiscal year is incomplete, because comparing a part year to a
    whole one makes any business look like it fell — the same trap
    PermaBot's analysis method already calls out.
    """
    if len(by_fy) < 2:
        return None
    latest, previous = by_fy[-1], by_fy[-2]
    try:
        latest_value = float(latest.get("sales_value") or 0)
        previous_value = float(previous.get("sales_value") or 0)
    except (TypeError, ValueError):
        return None
    change = latest_value - previous_value
    pct = round(change / previous_value * 100, 1) if previous_value else None
    return {
        "latest_fiscal_year": latest.get("fiscal_year"),
        "previous_fiscal_year": previous.get("fiscal_year"),
        "latest_sales": latest_value,
        "previous_sales": previous_value,
        "change": change,
        "change_pct": pct,
        "basis": (
            "The latest fiscal year is still in progress, so this compares a part year against a "
            "full one. Say so before drawing any conclusion from the direction of the change."
        ),
    }


def _trend_chart(trend: list[dict[str, Any]], display_name: str) -> dict[str, Any] | None:
    """A line chart of the monthly trend, or None when there is too
    little to plot.

    Values pass through unchanged — a chart here is a RESTATEMENT of the
    figures `sales_trend_monthly` already carries, never the source of
    one. Validated by charts.validate_chart_spec() here and re-validated
    twice downstream.
    """
    points = [r for r in trend if r.get("month") and r.get("sales_value") is not None]
    if len(points) < 2:
        return None
    from agent_core.llm.charts import is_valid_chart_spec, validate_chart_spec

    # Imported rather than repeated, so this cannot drift from the limit
    # the validator actually enforces. The newest months are the ones kept.
    from agent_core.llm.charts import MAX_POINTS

    points = points[-MAX_POINTS:]
    spec = {
        # charts.py reads "chart_type", not "type" — verified against
        # validate_chart_spec() rather than assumed. A wrong key here is
        # silent: the spec simply fails validation and no chart appears.
        "chart_type": "line",
        "title": f"Monthly sales — {display_name}",
        "labels": [str(r["month"]) for r in points],
        "values": [float(r["sales_value"]) for r in points],
        # charts.py's CHART_UNITS vocabulary — "rupees", not "inr".
        "unit": "rupees",
        "source": "v_sales_vouchers",
    }
    if not is_valid_chart_spec(spec):
        return None
    try:
        return validate_chart_spec(spec)
    except Exception:  # noqa: BLE001 — a chart must never fail the answer
        return None
