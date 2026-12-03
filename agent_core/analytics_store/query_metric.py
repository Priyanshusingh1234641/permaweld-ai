"""MASTER TASK v3, Part 3 — the Data Analyst AI's core tool.

`query_metric()` is a safe, parameterized (never string-interpolated
user input) query builder over the analytics store (`agent_core.
analytics_store`, DuckDB) — metric × dimension × period, partial-period-
safe, FY Apr-Mar. Every real finding from the Part 2/STEP-2/STEP-3 work
this builds on is respected here, not re-litigated:

- **Sales figures are reliable at the line-item level** (the Sales
  Register total was independently verified an exact match against
  Tally's own live report) — `sales_amount` reads `sales_detail_lines`
  directly.
- **Purchase figures are NOT reliable at the line-item level** — real bug
  found and fixed 2026-11-10 (Part 3 review): a majority of this
  business's real purchase vouchers have no stock/inventory line in Tally
  at all (confirmed live), so summing `purchase_detail_lines` undercounted
  a full fiscal year by ~77%. `purchase_amount` now uses the voucher-level
  `purchase` table (the real party-ledger amount per voucher — exactly
  what Tally's own Purchase Register total is built from) for every
  dimension except `product_group`, which structurally needs the
  line-item table and is caveated accordingly. See `_METRICS["purchase_
  amount"]`'s own comment for the full story.
- **Outstanding/stock totals are NOT rebuilt from records** — the owner's
  explicit decision (STEP 2/3) was that Tally's own Balance Sheet/Stock
  Summary report totals are authoritative, and a ledger/item-level sum
  does not reliably reconcile with them (confirmed: real gaps found and
  documented in `reference/TALLY_ONLY_MODE_PROGRESS.md`). `outstanding_
  amount`/`stock_value` here are explicitly labeled DETAIL figures (ledger-
  level/item-level), with a `caveat` field pointing at the authoritative
  dashboard source — never presented as if they were that same total.

No raw/arbitrary SQL from a caller ever reaches this module — METRIC/
DIMENSION are both closed enums resolved through `_METRICS`/`_DIMENSIONS`
below; every value that varies per call (period bounds, filter values)
is passed as a DuckDB `?` parameter, never interpolated into the query
string itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date as _date
from typing import Any, Literal

from agent_core.analytics_store.build import get_connection

Metric = Literal[
    "sales_amount", "sales_qty", "purchase_amount", "purchase_qty",
    "outstanding_amount", "stock_value", "stock_qty",
]
Dimension = Literal["none", "product_group", "customer", "state", "month", "fiscal_year"]


@dataclass(frozen=True)
class _MetricDef:
    table: str
    value_column: str
    agg: str  # "SUM" — every metric here is a sum; kept explicit for future non-sum metrics
    caveat: str | None  # shown whenever `table` (the line-item/detail table) is the one actually used
    use_abs: bool = False  # see purchase_amount below for why this exists
    # Real bug found 2026-11-10 (Part 3 review): purchase_amount summed
    # from purchase_detail_lines undercounted FY2024-25 by ~77% (₹87.37L
    # vs Tally's own Purchase Register total ₹3,85,49,684.94, independently
    # verified by the owner) — confirmed live, not a stale-data artifact:
    # 53 of 89 real purchase vouchers across every FY have ZERO inventory
    # lines in Tally itself (re-fetched one live, got the same empty
    # result Tally's own Voucher Register detail report returns), because
    # a majority of this business's real purchase vouchers are booked as
    # plain ledger entries with no stock-item allocation — unlike sales,
    # where this same "no stock line" case is rare (<1% of value, already
    # covered by the existing caveat text). `totals_table`, when set, is a
    # VOUCHER-LEVEL table (one row per voucher, the real party-ledger
    # amount — exactly what Tally's own Register total is built from) used
    # for every dimension except `product_group` (and any `product_group`
    # FILTER), which structurally needs line-item granularity that only
    # `table` has. `totals_caveat` is shown instead of `caveat` whenever
    # `totals_table` is the one actually used.
    totals_table: str | None = None
    totals_caveat: str | None = None
    # Real bug found 2026-11-10 (Part 3 review): outstanding_amount's own
    # ledger_outstanding table deliberately holds BOTH Sundry Debtors AND
    # Sundry Creditors in one place (see loaders.py's own docstring) —
    # this metric's already-written caveat claims it's about receivables
    # ("the AUTHORITATIVE total is Tally's own Balance Sheet 'Sundry
    # Debtors' line"), but the SQL never actually filtered to debtors —
    # confirmed live: "Demo Customer 10" (a real
    # creditor, parent "Sundry Creditors") was appearing in a "top
    # debtors" ranking. A caller-authored (never user-input) SQL
    # fragment applied unconditionally, same safety guarantee as every
    # other clause here — this is OUR OWN fixed string, never built from
    # a caller value.
    fixed_filter_sql: str | None = None


_METRICS: dict[str, _MetricDef] = {
    "sales_amount": _MetricDef(
        "sales_detail_lines", "amount", "SUM",
        caveat=(
            "Line-item value from vouchers that have a stock/inventory line — generally "
            "GST-exclusive. Vouchers with no stock line (service-only invoices) contribute "
            "nothing here, so a product_group breakdown (the only case that needs this "
            "line-item table — see totals_table below) can be noticeably less than the "
            "Sales Register's own total for the same period."
        ),
        # Real bug found live, 2026-12-02 (MD-priority sales reconciliation
        # pass): the SAME class of gap purchase_amount's own totals_table
        # fix already covers — sales_detail_lines undercounted the FY
        # total by ~27% (Rs 60.79L app vs Rs 83.19L on Tally's own Sales
        # Register, pulled live with explicit SVFROMDATE/SVTODATE — see
        # utils.tally_connector's REPORTNAME "Sales Register" usage).
        # Cross-checked month by month: the voucher-level `sales` table
        # matches the Sales Register's own monthly figures exactly
        # (April-August, within float rounding of a few paise) for every
        # month that had actually finished syncing — the remaining gap
        # traced to a SEPARATE real bug (a partial sync run silently
        # advancing its cursor past September-November without finishing
        # that window; fixed by a force_full resync, not by this metric
        # definition). `totals_table` used for every dimension except
        # `product_group`, same precedent as purchase_amount below.
        use_abs=True,
        totals_table="sales",
        totals_caveat=(
            "Voucher-level amount — matches Tally's own Sales Register total exactly for "
            "this period/customer/state (independently verified live, 2026-12-02, against a "
            "Sales Register pull with explicit SVFROMDATE/SVTODATE). This is the figure to use "
            "for 'total sales' questions; it has no product-group breakdown (see the caveat "
            "shown when a product_group dimension/filter is used instead)."
        ),
    ),
    "sales_qty": _MetricDef(
        "sales_detail_lines", "actual_qty", "SUM",
        caveat="Physical quantity sold. Mixing products with different units (KGS/TUBE/No's/...) under one total is not meaningful — always break this down by product_group or a single stock item.",
    ),
    "purchase_amount": _MetricDef(
        "purchase_detail_lines", "amount", "SUM",
        caveat=(
            "Line-item value from vouchers that DO have a stock/inventory line — a product_group "
            "breakdown (or filter) can only use this line-item table, and a majority of this "
            "business's real purchase vouchers have NO stock line at all (booked as plain ledger "
            "entries), so this breakdown's own total will be noticeably LESS than the real "
            "Purchase Register total for the same period/customer. For the exact total purchases "
            "figure (matches Tally's own Purchase Register exactly), query with no product_group "
            "dimension or filter."
        ),
        # Confirmed live: purchase_detail_lines.amount is ALWAYS negative in
        # the real data (Tally's own internal sign convention for a
        # purchase/expense-side inventory line — range found: -47,40,690 to
        # -5,958, never positive), while sales_detail_lines.amount is
        # always positive. Without this, "how much did we purchase" would
        # answer with a confusing negative number. actual_qty for both
        # tables is always positive (no use_abs needed there). `purchase`
        # (the totals_table below) is already positive, so ABS is a
        # harmless no-op there — kept unconditional rather than special-cased.
        use_abs=True,
        totals_table="purchase",
        totals_caveat=(
            "Voucher-level party-ledger amount — matches Tally's own Purchase Register total "
            "exactly for this period/customer/state (independently verified by the owner against "
            "a live Tally Purchase Register pull, 2026-11-10). This is the figure to use for "
            "'total purchases' questions; it has no product-group breakdown (see the caveat shown "
            "when a product_group dimension/filter is used instead)."
        ),
    ),
    "purchase_qty": _MetricDef(
        "purchase_detail_lines", "actual_qty", "SUM",
        caveat="Physical quantity purchased. Same unit-mixing caveat as sales_qty.",
    ),
    "outstanding_amount": _MetricDef(
        "ledger_outstanding", "closing_balance_value", "SUM",
        caveat=(
            "Ledger-level detail, CURRENT balance only (Tally's own ledger $ClosingBalance has "
            "no historical date-scoping — this can never answer 'outstanding as of a past date'). "
            "Already scoped to Sundry Debtors ledgers ONLY (resolved through the real Tally group "
            "hierarchy, so a debtor nested under an industry sub-group is still included, and a "
            "real creditor/payable is always excluded — fixed 2026-11-10, see loaders.py's own "
            "comment). Owner decision: the AUTHORITATIVE total is Tally's own Balance Sheet 'Sundry "
            "Debtors' line (shown on the dashboard/outstanding page) — this detail figure is not "
            "guaranteed to sum to it exactly; a real, confirmed gap has been found and documented "
            "in reference/TALLY_ONLY_MODE_PROGRESS.md."
        ),
        # Real bug fix 2026-11-10 — see _MetricDef.fixed_filter_sql's own
        # comment above for the full story (creditors were polluting a
        # "who owes us" ranking).
        fixed_filter_sql="t.debtor_creditor_bucket = 'Sundry Debtors'",
    ),
    "stock_value": _MetricDef(
        "stock_item_current", "closing_value_amount", "SUM",
        caveat=(
            "Item-level detail, CURRENT stock only (no historical date-scoping). Owner decision: "
            "the AUTHORITATIVE total is Tally's own Stock Summary report total (shown on the "
            "dashboard/stock page) — this detail figure is not guaranteed to sum to it exactly. "
            "Cross-checked live against Tally's own Stock Summary report (2026-11-10): every real "
            "physical product_group (OMEGA/MAGNA/Finalloy/TLV Traps/VELPLEX/ZETA LUBE) matches "
            "exactly. The one confirmed, deliberate gap: Tally's Stock Summary assigns the 'Services' "
            "group a non-zero value (survey/monitoring charges), but this app's item-level data has "
            "zero/null value for every real service item (confirmed: negative-quantity items with no "
            "real physical stock) — consistently excluded from stock value everywhere else in this "
            "app (services are not physical inventory), so this total is correctly SMALLER than "
            "Tally's Stock Summary grand total by roughly that Services-group amount; never silently "
            "reconciled to match it."
        ),
    ),
    "stock_qty": _MetricDef(
        "stock_item_current", "closing_balance_qty", "SUM",
        caveat="Physical quantity in stock, CURRENT only. Same unit-mixing caveat as sales_qty — always break down by product_group or a single stock item.",
    ),
}

# (dimension, select_expr, group_by_expr, display_label) — select_expr/
# group_by_expr reference only this metric's own table's real columns
# (verified per-table below in _dimension_sql); never raw caller input.
#
# product_group's underlying column differs by table: sales_detail_lines/
# purchase_detail_lines get a `product_group` column via build.py's own
# _attach_product_groups() JOIN; stock_item_current already carries
# Tally's real stock-group hierarchy directly as its own `parent` column
# (confirmed live — "OMEGA 85 5KG" -> parent "OMEGA", same hierarchy, no
# join needed) — both map to the exact same real group names, just under
# a different column name per table.
_PRODUCT_GROUP_COLUMN: dict[str, str] = {
    "sales_detail_lines": "product_group",
    "purchase_detail_lines": "product_group",
    "stock_item_current": "parent",
}
_PARTY_COLUMN_TABLES = {"sales_detail_lines", "purchase_detail_lines", "ledger_outstanding", "purchase", "sales"}

# MASTER TASK v3, Item 8a (2026-11-10): tables confirmed (live, via
# DESCRIBE) to carry a real canonical_customer_id column — populated at
# ingestion time by agent_core.customer_identity's own normalization
# mapping, never guessed here. ledger_outstanding is deliberately
# excluded — it genuinely has no such column (confirmed live), so its
# "customer" dimension keeps grouping by raw ledger name, unchanged.
# `sales` (voucher-level) added 2026-12-02 alongside `purchase` — same
# real column, confirmed live via DESCRIBE, now sales_amount's own
# totals_table (see _METRICS above).
_CANONICAL_ID_TABLES = {"sales_detail_lines", "purchase_detail_lines", "purchase", "sales"}
_DATE_COLUMN_TABLES = {"sales_detail_lines", "purchase_detail_lines", "purchase", "sales"}

# Owner decision, 2026-11-10: "Omega Magna" means OMEGA + MAGNA combined
# (not a third real Tally stock group — there is no such group; see
# reference/PRODUCT_NORMALIZATION_MAPPING.md's own "Omega Magna" note).
# A `product_group` FILTER of any of these spellings is resolved to
# BOTH real groups via SQL IN(...) instead of a single `=` match, which
# would otherwise match nothing. Deliberately a filter-only alias, not a
# new dimension bucket: `dimension="product_group"` still reports OMEGA
# and MAGNA as the two real, separate Tally groups they are — combining
# them there would double-count against a plain "by product group"
# breakdown. Add further combined-group aliases here if the owner ever
# names another one; never invented speculatively.
_PRODUCT_GROUP_ALIASES: dict[str, tuple[str, ...]] = {
    "OMEGA MAGNA": ("OMEGA", "MAGNA"),
}


def _resolve_product_group_filter_values(filter_value: str) -> tuple[str, ...]:
    """A real alias (e.g. "Omega Magna") resolves to its real group
    names; anything else passes through unchanged as the single real
    group name it already is (e.g. "OMEGA", "VALVES")."""
    normalized = " ".join(str(filter_value).strip().upper().split())
    return _PRODUCT_GROUP_ALIASES.get(normalized, (filter_value,))


class UnsupportedDimensionError(ValueError):
    """Raised when a (metric, dimension) combination has no real column
    to group by — e.g. stock has no date, so "month" is meaningless for
    stock_value. Never silently ignored or substituted."""


def _needs_line_item_table(dimension: Dimension, filters: dict[str, str] | None) -> bool:
    """True when the call needs `product_group` as either the group-by
    dimension or a filter — the only case that requires the line-item
    table even when a metric also has a reliable voucher-level
    `totals_table` (see purchase_amount's own real-bug comment above),
    since only the line-item table carries a `product_group` column."""
    return dimension == "product_group" or bool(filters and "product_group" in filters)


def _effective_table(metric: Metric, dimension: Dimension, filters: dict[str, str] | None) -> str:
    m = _METRICS[metric]
    if m.totals_table and not _needs_line_item_table(dimension, filters):
        return m.totals_table
    return m.table


_INTERNAL_LEDGER_LABEL = "(Internal ledger — excluded)"


def _customer_dimension_expr(base_expr: str, party_col: str) -> tuple[str, list[str]]:
    """Added 2026-12-04 (TASK BATCH item 1) — wraps a "customer" dimension's
    base expression so a row whose raw party/name is one of OUR OWN
    bank/cash/internal ledgers (agent_core.tally_history.non_customer_
    ledgers — real, confirmed Tally groups, never a keyword guess) is
    relabeled to one shared, unambiguous bucket instead of appearing as
    if it were a real customer in a by-customer breakdown (sales/
    outstanding/top-customer answers/reports). The row's amount still
    counts toward the query's `total` (df["value"].sum() over the
    returned rows) — this only changes the LABEL, never silently drops
    real revenue/outstanding from the total.

    Returns (expr, extra_params) — extra_params must be passed to the
    query BEFORE the WHERE clause's own params, since they bind to `?`
    placeholders that appear earlier in the SQL text (the SELECT
    clause). Never string-interpolated: every ledger name is a bound
    parameter, per this module's own no-raw-SQL-from-variable-input rule."""
    from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store

    names = sorted(load_non_customer_ledger_names_from_store())
    if not names:
        return base_expr, []
    placeholders = ", ".join("?" for _ in names)
    expr = f"CASE WHEN t.{party_col} IN ({placeholders}) THEN '{_INTERNAL_LEDGER_LABEL}' ELSE {base_expr} END"
    return expr, names


def _dimension_sql(table: str, dimension: Dimension) -> tuple[str, str, str, list[str]]:
    """Returns (select_expr, group_by_expr, display_label, extra_select_params)
    for the given (already-resolved — see _effective_table) table. Raises
    UnsupportedDimensionError if this table has no real column for the
    requested dimension. extra_select_params is always [] except for the
    "customer" dimension, which may bind ledger-name parameters into the
    SELECT clause (see _customer_dimension_expr) — the caller must
    prepend these to its own WHERE-clause params in that case."""
    if dimension == "none":
        return "'all'", "'all'", "total", []

    if dimension == "product_group":
        if table not in _PRODUCT_GROUP_COLUMN:
            raise UnsupportedDimensionError(f"{table} has no product-group column")
        expr = f"COALESCE(t.{_PRODUCT_GROUP_COLUMN[table]}, 'Unclassified')"
        return expr, expr, "product_group", []

    if dimension == "customer":
        if table not in _PARTY_COLUMN_TABLES:
            raise UnsupportedDimensionError(f"{table} has no party/customer column")
        party_col = "name" if table == "ledger_outstanding" else "party"
        if table in _CANONICAL_ID_TABLES:
            # Group by the real normalization mapping's canonical ID, not
            # the raw party-name string, so two different spellings of the
            # same real customer merge into one row. A row with no
            # resolved canonical ID (not yet matched) falls back to its
            # OWN raw name, never merged into a shared "unresolved"
            # bucket with a different customer's unresolved rows.
            base_expr = "COALESCE(t.canonical_customer_id, t.party)"
        else:
            base_expr = f"t.{party_col}"
        expr, extra_params = _customer_dimension_expr(base_expr, party_col)
        group_by_expr = "1" if extra_params else expr
        return expr, group_by_expr, "customer", extra_params

    if dimension == "state":
        if table not in _PARTY_COLUMN_TABLES:
            raise UnsupportedDimensionError(f"{table} has no party/customer column to join against ledger_master.state")
        return "lm.state", "lm.state", "state", []

    if dimension == "month":
        if table not in _DATE_COLUMN_TABLES:
            raise UnsupportedDimensionError(f"{table} is a current-only snapshot with no date column — 'month' is not meaningful")
        expr = "SUBSTR(t.date, 1, 7)"
        return expr, expr, "month", []

    if dimension == "fiscal_year":
        if table not in _DATE_COLUMN_TABLES:
            raise UnsupportedDimensionError(f"{table} is a current-only snapshot with no date column — 'fiscal_year' is not meaningful")
        expr = (
            "CASE WHEN SUBSTR(t.date, 6, 2) >= '04' "
            "THEN CAST(SUBSTR(t.date, 1, 4) AS INTEGER) || '-' || LPAD(CAST((CAST(SUBSTR(t.date, 1, 4) AS INTEGER) + 1) % 100 AS VARCHAR), 2, '0') "
            "ELSE CAST(SUBSTR(t.date, 1, 4) AS INTEGER) - 1 || '-' || LPAD(CAST(CAST(SUBSTR(t.date, 1, 4) AS INTEGER) % 100 AS VARCHAR), 2, '0') END"
        )
        return expr, expr, "fiscal_year", []

    raise UnsupportedDimensionError(f"unknown dimension {dimension!r}")


def fiscal_year_bounds(fiscal_year: str) -> tuple[str, str]:
    """"2025-26" -> ("2025-04-01", "2026-03-31") — same April-March
    convention as smart_accounts.py::_fiscal_year_bounds() and utils/
    sales_loader.py's _fiscal_year_string(), not re-invented."""
    start_yr = int(str(fiscal_year).split("-")[0])
    return f"{start_yr}-04-01", f"{start_yr + 1}-03-31"


_CANONICAL_ID_PREFIX = "cust_"  # agent_core.customer_identity.service._new_canonical_id()'s own format


def _resolve_customer_display_names(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each row's "customer" key is either a real canonical_customer_id
    (groupable, but not human-readable on its own) or a raw party name
    (the COALESCE fallback for a not-yet-resolved customer, already
    human-readable). Replaces only the former with that canonical
    customer's own display_name (customer_identity's own "first raw name
    ever seen" field) — never invents a name, and a row whose ID has
    somehow gone missing from the store keeps the raw ID rather than
    silently dropping or erroring."""
    if not rows:
        return rows
    from agent_core.customer_identity.store import get_customer_identity_store

    store = get_customer_identity_store()
    for row in rows:
        value = row.get("customer")
        if isinstance(value, str) and value.startswith(_CANONICAL_ID_PREFIX):
            record = store.get_canonical(value)
            if record is not None:
                row["customer"] = record.display_name
    return rows


def query_metric(
    metric: Metric,
    dimension: Dimension = "none",
    from_date: str | None = None,
    to_date: str | None = None,
    fiscal_year: str | None = None,
    filters: dict[str, str] | None = None,
) -> dict[str, Any]:
    """The one entry point. `metric`/`dimension` are closed enums (see
    Metric/Dimension above) — an unrecognized value raises, it is never
    silently coerced. Exactly one of (`from_date`+`to_date`) or
    `fiscal_year` should be given; if both are omitted, the full dataset
    is used (explicitly flagged in the response, never silently assumed
    to mean "this year"). `filters`: {"product_group": "OMEGA", "state":
    "Maharashtra", ...} — same closed dimension names, AND-ed together,
    always bound as query parameters.

    Returns {"status": "success", "metric", "dimension", "rows": [...],
    "total", "period": {...}, "is_partial_period": bool, "caveat",
    "data_as_of"} or {"status": "error", "message"} for a bad combination
    (e.g. a metric/dimension pair with no real column) — never raises
    out of this function for a caller-reachable input error.
    """
    if metric not in _METRICS:
        return {"status": "error", "message": f"Unknown metric {metric!r}. Valid: {sorted(_METRICS)}"}

    m = _METRICS[metric]
    table = _effective_table(metric, dimension, filters)
    try:
        select_expr, group_by_expr, label, extra_select_params = _dimension_sql(table, dimension)
    except UnsupportedDimensionError as e:
        return {"status": "error", "message": str(e)}

    if fiscal_year is not None:
        from_date, to_date = fiscal_year_bounds(fiscal_year)

    needs_date = table in _DATE_COLUMN_TABLES
    if (from_date or to_date) and not needs_date:
        return {
            "status": "error",
            "message": f"{metric} is a current-only snapshot (no date column) — a period filter is not meaningful here. Omit from_date/to_date/fiscal_year.",
        }

    needs_state_join = dimension == "state"
    party_col_for_join = "name" if table == "ledger_outstanding" else "party"

    where_clauses: list[str] = []
    params: list[Any] = []
    if m.fixed_filter_sql:
        where_clauses.append(m.fixed_filter_sql)
    if needs_date:
        if from_date:
            where_clauses.append("t.date >= ?")
            params.append(from_date)
        if to_date:
            where_clauses.append("t.date <= ?")
            params.append(to_date)

    for filter_dim, filter_value in (filters or {}).items():
        if filter_dim == "product_group":
            if table not in _PRODUCT_GROUP_COLUMN:
                return {"status": "error", "message": f"{metric} has no product-group column to filter on"}
            resolved_groups = _resolve_product_group_filter_values(filter_value)
            placeholders = ", ".join("?" for _ in resolved_groups)
            where_clauses.append(f"COALESCE(t.{_PRODUCT_GROUP_COLUMN[table]}, 'Unclassified') IN ({placeholders})")
            params.extend(resolved_groups)
        elif filter_dim == "customer":
            if table not in _PARTY_COLUMN_TABLES:
                return {"status": "error", "message": f"{metric} has no party/customer column to filter on"}
            where_clauses.append(f"t.{party_col_for_join} = ?")
            params.append(filter_value)
        elif filter_dim == "state":
            needs_state_join = True
            where_clauses.append("lm.state = ?")
            params.append(filter_value)
        else:
            return {"status": "error", "message": f"Unknown filter dimension {filter_dim!r}"}

    from_sql = f'"{table}" t'
    if needs_state_join:
        if table not in _PARTY_COLUMN_TABLES:
            return {"status": "error", "message": f"{metric} has no party/customer column to join against ledger_master.state"}
        from_sql = f'"{table}" t LEFT JOIN ledger_master lm ON lm.name = t.{party_col_for_join}'

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    value_ref = f"ABS(t.{m.value_column})" if m.use_abs else f"t.{m.value_column}"
    agg_expr = f"{m.agg}({value_ref})"

    if dimension == "none":
        sql = f'SELECT {agg_expr} FROM {from_sql} {where_sql}'
        con = get_connection()
        result = con.execute(sql, params).fetchone()
        total = result[0] if result and result[0] is not None else 0.0
        rows = [{"total": total}]
    else:
        sql = f'SELECT {select_expr} AS {label}, {agg_expr} AS value FROM {from_sql} {where_sql} GROUP BY {group_by_expr} ORDER BY value DESC'
        con = get_connection()
        df = con.execute(sql, extra_select_params + params).fetchdf()
        rows = df.to_dict("records")
        total = float(df["value"].sum()) if not df.empty else 0.0
        if dimension == "customer" and table in _CANONICAL_ID_TABLES:
            rows = _resolve_customer_display_names(rows)

    data_as_of = _data_as_of_for(table)
    is_partial = bool(needs_date and to_date and data_as_of and to_date > data_as_of)
    # Real bug fix 2026-11-10: the caveat must track WHICH table actually
    # answered this call, not the metric's own default — a product_group
    # dimension/filter uses the line-item table (m.caveat) even for a
    # metric whose totals_table makes every OTHER call fully reliable
    # (m.totals_caveat, possibly None).
    caveat = m.totals_caveat if table == m.totals_table else m.caveat

    return {
        "status": "success",
        "metric": metric,
        "dimension": dimension,
        "rows": rows,
        "total": total,
        "period": {"from_date": from_date, "to_date": to_date, "fiscal_year": fiscal_year},
        "is_partial_period": is_partial,
        "data_as_of": data_as_of,
        "data_as_of_basis": _data_as_of_basis(table) if data_as_of else None,
        "caveat": caveat,
    }


def _data_as_of_for(table: str) -> str | None:
    """The real latest date this metric's own table actually has data
    for — NOT today, NOT a hardcoded constant. A current-only snapshot
    table (no date column) has no meaningful "as of a date" concept here
    (its own freshness is a sync timestamp, reported elsewhere by
    sync_freshness, not this function's job)."""
    if table not in _DATE_COLUMN_TABLES:
        return None
    con = get_connection()
    result = con.execute(f'SELECT MAX(date) FROM "{table}"').fetchone()
    return result[0] if result else None


# Real inconsistency found 2026-11-10 (Part 3 review): `data_as_of` above
# is deliberately narrow — the latest date in THIS metric's own table
# (e.g. the latest real SALES voucher for sales_amount). This is NOT the
# same thing as `agent_core.tally_history.data_as_of.get_tally_data_as_
# of_date()` (used for the sales/outstanding freshness badges shown
# elsewhere in the app, e.g. the dashboard) — THAT function takes the
# latest date across EVERY voucher-shaped entity type (sales, receipt,
# payment, journal, ...), so it can be, and in real data confirmed IS,
# a LATER date than the latest sales voucher specifically (2026-10-09
# "any voucher" vs. 2026-10-05 "latest sales voucher", confirmed live).
# Neither number is wrong — they answer different questions — but
# showing query_metric's narrower date with no explanation, next to the
# broader badge elsewhere, reads as a contradiction. This text makes the
# distinction explicit so a caller (the MD, or Claude on their behalf)
# never conflates the two.
_DATA_AS_OF_BASIS: dict[str, str] = {
    "sales_detail_lines": (
        "Latest recorded SALES voucher date. Tally's own overall last-synced-voucher date "
        "(shown elsewhere in the app, e.g. the dashboard) can be LATER than this if a "
        "non-sales voucher (a receipt, payment, journal entry, etc.) was recorded more recently "
        "— that is not a sign this sales figure is stale, the two dates answer different questions."
    ),
    "purchase_detail_lines": (
        "Latest recorded PURCHASE voucher date among vouchers that have a stock/inventory line "
        "only — see this metric's own caveat for why that is a real subset, not every purchase voucher."
    ),
    "purchase": (
        "Latest recorded PURCHASE voucher date (voucher-level, every purchase voucher). Tally's own "
        "overall last-synced-voucher date (shown elsewhere in the app) can be LATER than this if a "
        "non-purchase voucher was recorded more recently — not a sign this figure is stale."
    ),
    "sales": (
        "Latest recorded SALES voucher date (voucher-level, every sales voucher — matches Tally's "
        "own Sales Register, see this metric's own totals_caveat). Tally's own overall "
        "last-synced-voucher date (shown elsewhere in the app) can be LATER than this if a "
        "non-sales voucher was recorded more recently — not a sign this figure is stale."
    ),
}


def _data_as_of_basis(table: str) -> str | None:
    return _DATA_AS_OF_BASIS.get(table)
