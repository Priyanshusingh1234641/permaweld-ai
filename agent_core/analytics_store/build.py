"""Rebuilds the analytics store from scratch.

rebuild_analytics_store() is the only way this module's DuckDB file should
ever be written. Every call: opens the file, drops every table this module
owns, reloads each one fresh from its loader, and writes a sync_freshness
row per table. There is no incremental path here by design — see this
package's own __init__.py docstring for why (a cheap, fully-rebuildable
projection off durable sources, not a second thing that can itself drift
out of sync).

A table whose loader returns zero rows is not created (an empty 0-column
DuckDB table is a confusing, pointless artifact) — callers must check
sync_freshness (or the table's existence) before querying it, exactly as
they already must check freshness before trusting any other number in
this app.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from agent_core.analytics_store import loaders

DEFAULT_DB_PATH = Path(r"C:\Users\rajpu\Desktop\permaweld_ai\data\analytics_store\analytics.duckdb")

# (table_name, loader_function_name) — the NAME, not the function object,
# resolved via getattr(loaders, name) at call time (see the loop below).
# Confirmed the hard way (same class of bug as agent_core/tally_history/
# voucher_detail_ingestion.py's own documented _log_ingestion_run
# double-binding issue): binding the function object directly into this
# list at import time would capture a reference that a test's
# patch("agent_core.analytics_store.loaders.load_x", ...) can no longer
# reach, since the module-level attribute lookup already happened.
# Resolving by name at call time keeps every loader patchable.
_TABLE_LOADERS: list[tuple[str, str]] = [
    ("sales", "load_sales"),
    ("purchase", "load_purchase"),
    ("receipt", "load_receipt"),
    ("payment", "load_payment"),
    ("sales_return", "load_sales_return"),
    ("purchase_return", "load_purchase_return"),
    ("journal", "load_journal"),
    ("gst_monthly", "load_gst_monthly"),
    ("sales_detail_lines", "load_sales_detail_lines"),
    ("purchase_detail_lines", "load_purchase_detail_lines"),
    ("ledger_master", "load_ledger_master"),
    ("ledger_outstanding", "load_ledger_outstanding"),
    ("outstanding", "load_outstanding"),
    ("payable", "load_payable"),
    ("stock_item_current", "load_stock_item_current"),
    ("stock_item_master", "load_stock_item_master"),
    ("tenders", "load_tenders"),
    ("quotations", "load_quotations"),
    ("dispatch", "load_dispatch"),
    # PermaBot "answer any business question" tables, 2026-12-06 — the
    # dimension tables a general SQL question needs to JOIN against
    # (customer/supplier/product) plus per-voucher GST. See each loader's
    # own docstring for what was genuinely missing before it.
    ("customers", "load_customers"),
    ("suppliers", "load_suppliers"),
    ("products", "load_products"),
    ("sales_tax", "load_sales_tax"),
    ("purchase_tax", "load_purchase_tax"),
    # Added 2026-12-07 with the headline-source change: Tally's own
    # Balance Sheet group totals, so the ledger balance and the bill
    # register are queryable side by side in one place.
    ("balance_sheet_totals", "load_balance_sheet_totals"),
    # Contribution engine, 2026-12-14 (the MD's brief). import_shipments
    # is parsed from voucher narrations (the only place an exchange rate
    # exists in this data); product_cost resolves one unit cost per item
    # with the method that produced it.
    ("import_shipments", "load_import_shipments"),
    ("product_cost", "load_product_cost"),
]


def rebuild_analytics_store(db_path: Path | str | None = None) -> dict[str, Any]:
    """Returns {"status": "OK"|"PARTIAL_ERROR", "tables": {name: {row_count,
    source, updated_at}}, "errors": [str, ...]}. A single table's loader
    raising never aborts the rest — that table is recorded with an error
    and the remaining tables still rebuild, since an unrelated broken
    source (e.g. a malformed tender Excel sheet) must not take sales/stock/
    outstanding offline too.

    db_path defaults to None, resolved to DEFAULT_DB_PATH inside the body
    (see get_connection's own docstring for why — a parameter default is
    bound at import time, so it can't be patched after the fact)."""
    if db_path is None:
        db_path = DEFAULT_DB_PATH
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(db_path))
    tables: dict[str, Any] = {}
    errors: list[str] = []
    freshness_rows: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()

    try:
        for table_name, loader_name in _TABLE_LOADERS:
            con.execute(f'DROP TABLE IF EXISTS "{table_name}"')
            try:
                rows, freshness = getattr(loaders, loader_name)()
            except Exception as e:  # noqa: BLE001 — one bad source must not take the rest down
                errors.append(f"{table_name}: {type(e).__name__}: {e}")
                tables[table_name] = {"row_count": 0, "source": None, "updated_at": None, "error": str(e)}
                freshness_rows.append({
                    "table_name": table_name, "source": None, "updated_at": None,
                    "row_count": 0, "rebuilt_at": now,
                })
                continue

            row_count = len(rows)
            if row_count > 0:
                df = pd.DataFrame(rows)
                con.register("_incoming_df", df)
                con.execute(f'CREATE TABLE "{table_name}" AS SELECT * FROM _incoming_df')
                con.unregister("_incoming_df")

            tables[table_name] = {
                "row_count": row_count,
                "source": freshness.get("source"),
                "updated_at": freshness.get("updated_at"),
            }
            freshness_rows.append({
                "table_name": table_name,
                "source": freshness.get("source"),
                "updated_at": freshness.get("updated_at"),
                "row_count": row_count,
                "rebuilt_at": now,
            })

        con.execute('DROP TABLE IF EXISTS "sync_freshness"')
        freshness_df = pd.DataFrame(freshness_rows)
        con.register("_freshness_df", freshness_df)
        con.execute('CREATE TABLE "sync_freshness" AS SELECT * FROM _freshness_df')
        con.unregister("_freshness_df")

        _attach_product_groups(con)
    finally:
        con.close()

    result = {
        "status": "OK" if not errors else "PARTIAL_ERROR",
        "rebuilt_at": now,
        "db_path": str(db_path),
        "tables": tables,
        "errors": errors,
    }
    _log_rebuild_run(result)
    return result


def _log_rebuild_run(result: dict[str, Any]) -> None:
    """Global rule 15 — "every scheduled job... logs each run (duration,
    status, counts) to the activity log." Same convention as agent_core/
    tally_history/ingestion.py's own _log_ingestion_run() — called from
    inside rebuild_analytics_store() itself (not just its HTTP route) so
    every caller, scheduled or manual, is logged consistently. Logging
    failure must never fail the real rebuild result it's describing."""
    try:
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
        from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log

        agent_status = AgentStatus.SUCCESS if result["status"] == "OK" else AgentStatus.PARTIAL
        total_rows = sum(t.get("row_count", 0) for t in result["tables"].values())
        log = build_activity_log(
            agent_name="AnalyticsStoreRebuild",
            trigger="scheduled",
            context_summary=f"rebuilt_at={result['rebuilt_at']}",
            result=AgentResult(
                status=agent_status,
                summary=f"AnalyticsStoreRebuild: {total_rows} total rows across {len(result['tables'])} table(s)",
                data={"tables": result["tables"]},
                risk_level=RiskLevel.LOW,
                errors=result["errors"],
            ),
        )
        persist_activity_log(log)
    except Exception:
        pass


def _attach_product_groups(con: duckdb.DuckDBPyConnection) -> None:
    """Adds a `product_group` column to sales_detail_lines/purchase_
    detail_lines by joining each line's stock_item_name against Tally's
    OWN stock-group hierarchy (the `parent` field already present on
    stock_item_current/stock_item_master — e.g. "OMEGA 85 5KG" ->
    "OMEGA", "MAGNA 405 8G" -> "MAGNA") — confirmed live this phase that
    Tally already carries this correctly, so no separate heuristic
    product-name-mapping table is built here (unlike utils/stock_loader.
    py's Excel-based _OMEGA_SUBCATS/_CTRL_SUBCATS guesswork, which exists
    only because the Excel sheet itself has no such column). Prefers
    stock_item_current's parent (the live snapshot) over stock_item_
    master's for a name that exists in both; a stock_item_name with no
    match in either (e.g. a since-renamed or deleted item) gets a NULL
    product_group, never a guessed one.

    A no-op when the detail-line or stock tables don't exist (e.g. an
    isolated test rebuild with a narrow fixture) — this is an enrichment
    of tables already built above, not a required table of its own."""
    existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    stock_tables = [t for t in ("stock_item_current", "stock_item_master") if t in existing]
    if not stock_tables:
        return

    priority_cases = []
    for t in stock_tables:
        pr = 0 if t == "stock_item_current" else 1
        priority_cases.append(f'SELECT name, parent, {pr} AS priority FROM "{t}"')
    lookup_sql = " UNION ALL ".join(priority_cases)

    for table in ("sales_detail_lines", "purchase_detail_lines"):
        if table not in existing:
            continue
        con.execute(f'''
            CREATE OR REPLACE TABLE "{table}" AS
            SELECT t.*, g.parent AS product_group
            FROM "{table}" t
            LEFT JOIN (
                SELECT name, parent
                FROM (
                    SELECT name, parent, priority,
                           ROW_NUMBER() OVER (PARTITION BY name ORDER BY priority ASC) AS rn
                    FROM ({lookup_sql})
                )
                WHERE rn = 1
            ) g ON g.name = t.stock_item_name
        ''')


def get_connection(db_path: Path | str | None = None, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Read access for callers (Data Accuracy Agent, dashboard queries,
    etc.) — read_only=True by default so nothing outside
    rebuild_analytics_store() can ever write to this file.

    db_path defaults to None (resolved to module-level DEFAULT_DB_PATH
    INSIDE the function body, not as the parameter's default value) so a
    test's patch("agent_core.analytics_store.build.DEFAULT_DB_PATH", ...)
    actually takes effect for every caller that relies on the default —
    same class of double-binding issue as _TABLE_LOADERS above; a
    parameter default is bound once at import time, same as a list
    literal would be."""
    if db_path is None:
        db_path = DEFAULT_DB_PATH
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(
            f"Analytics store not built yet at {db_path} — call rebuild_analytics_store() first."
        )
    return duckdb.connect(str(db_path), read_only=read_only)
