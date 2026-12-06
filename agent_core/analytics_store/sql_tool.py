"""The guarded SELECT-only query runner PermaBot's text-to-SQL tool uses.

Owner requirement, 2026-12-06: "a guarded text-to-SQL tool (SELECT only,
whitelisted tables/columns, row + time limits, every query logged) ... The
model writes the query, code runs it, the answer is built from the result
rows only."

So: the model composes SQL, this module decides whether it is allowed to
run, runs it, and returns rows. Nothing here is an LLM decision — every
gate below is deterministic code.

SIX INDEPENDENT LAYERS, in the order they apply. Each one alone would be
a meaningful control; together, a write or a file read is not merely
discouraged, it has no path through:

1. **The connection is physically read-only.** Reuses the existing
   agent_core.analytics_store.build.get_connection(), which opens DuckDB
   with read_only=True — the engine itself refuses any write to the
   database file.

2. **External access is disabled** (`SET enable_external_access=false`),
   so no file, HTTP, or S3 read is possible from inside a query, and a
   query cannot write a file out either.

3. **DuckDB's own parser rejects every non-SELECT statement.** Validation
   runs the statement through `json_serialize_sql()`, which (verified on
   DuckDB 2.0.0) fails outright with "Only SELECT statements can be
   serialized to json!" for DROP / UPDATE / DELETE / INSERT / CREATE /
   ATTACH / COPY / PRAGMA / INSTALL / LOAD. This is the real SQL parser's
   own classification, not a keyword blocklist that a comment or unusual
   spacing could slip past.

4. **Allowlisted tables, read off the parse tree.** Every BASE_TABLE node
   in the parsed statement must name an allowed view (or a CTE the query
   itself defines). Reading the parse tree — rather than regexing for
   FROM/JOIN — means a table referenced from a subquery, a set operation,
   a lateral join, or a CTE body is caught identically, and a table name
   that merely appears inside a string literal is correctly ignored.

5. **No table functions, and no schema/catalog qualification.** Both are
   rejected at the same parse-tree walk: a TABLE_FUNCTION node (e.g.
   `read_csv_auto(...)`) is refused by node type, and a qualified name
   (`other_db.main.t`) is refused because the allowlist is unqualified by
   construction.

6. **Row and wall-clock limits.** A LIMIT is appended when the query has
   none, the result set is truncated to MAX_ROWS regardless, and the
   query runs on a worker thread that is interrupted at TIMEOUT_SECONDS
   so a pathological join cannot hold the request open.

Every attempt — allowed or refused, successful or failed — is appended to
the query log (data/analytics_store/sql_query_log.jsonl) with the SQL
text, the verdict, the row count, and the duration. The log is the audit
trail for "what did the assistant actually ask the database", and a
logging failure never fails the query it is describing.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.analytics_store.ask_views import ASK_VIEW_NAMES, available_view_names, create_ask_views
from agent_core.analytics_store.build import get_connection

# Row cap on what is returned to the caller. Generous enough for a real
# "list every customer" answer, small enough that no single query can
# flood the model's context (which is the real risk here — a 100k-row
# result would be useless to a reader and expensive to send).
MAX_ROWS = 500

# Default LIMIT appended when the model's query has none at all. Lower
# than MAX_ROWS on purpose: a question that genuinely needs more rows
# should say so with its own explicit LIMIT, which is then honoured up to
# MAX_ROWS.
DEFAULT_LIMIT = 200

# Wall-clock budget for one query. The analytics store is small (the
# largest table is a few thousand rows), so anything slower than this is
# a mistake in the query rather than real work.
TIMEOUT_SECONDS = 20.0

QUERY_LOG_PATH = Path(r"C:\Users\rajpu\Desktop\permaweld_ai\data\analytics_store\sql_query_log.jsonl")

# Belt-and-braces on top of layer 2 and layer 5. A table function is
# already refused by node type, so this list exists for scalar functions
# that could reach outside the database; `getenv` is the real one.
_BLOCKED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto",
    "read_ndjson", "read_ndjson_auto", "read_text", "read_blob", "glob",
    "parquet_scan", "parquet_metadata", "parquet_schema", "csv_sniffer",
    "sniff_csv", "getenv", "duckdb_settings", "duckdb_extensions",
    "pragma_database_list", "pragma_table_info", "load_aws_credentials",
}


class SqlNotAllowedError(Exception):
    """Raised by validate_sql() when a query may not run. The message is
    written to be read by the MODEL as well as a human — it names what
    was wrong and, where there is one, the right alternative — because
    the model's next move is expected to be a corrected query, not a
    "sorry, I can't" to the user (owner requirement 3)."""


@dataclass(frozen=True)
class SqlResult:
    status: str  # "success" | "not_allowed" | "query_error" | "timeout"
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    duration_ms: int
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": self.status,
            "sql": self.sql,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "truncated": self.truncated,
            "duration_ms": self.duration_ms,
        }
        if self.message:
            payload["message"] = self.message
        return payload


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def _walk(node: Any, base_tables: list[dict[str, Any]], functions: list[str], table_functions: list[str], cte_names: set[str]) -> None:
    """One recursive pass collecting everything the gates below need:
    BASE_TABLE references, function names, TABLE_FUNCTION nodes, and the
    CTE names the query defines for itself. Walks dicts and lists
    generically rather than knowing DuckDB's full node taxonomy — a node
    shape this code has never seen still has its children visited, so a
    new syntax form cannot smuggle a table reference past the allowlist."""
    if isinstance(node, dict):
        node_type = node.get("type")
        if node_type == "BASE_TABLE":
            base_tables.append(node)
        elif node_type == "TABLE_FUNCTION":
            function = node.get("function") or {}
            table_functions.append(str(function.get("function_name") or "unknown"))
        if node.get("function_name"):
            functions.append(str(node["function_name"]).lower())
        cte_map = node.get("cte_map")
        if isinstance(cte_map, dict):
            for entry in cte_map.get("map") or []:
                if isinstance(entry, dict) and entry.get("key"):
                    cte_names.add(str(entry["key"]).lower())
        for value in node.values():
            _walk(value, base_tables, functions, table_functions, cte_names)
    elif isinstance(node, list):
        for item in node:
            _walk(item, base_tables, functions, table_functions, cte_names)


def validate_sql(sql: str, allowed_tables: set[str], con: Any) -> dict[str, Any]:
    """Raises SqlNotAllowedError if `sql` may not run; otherwise returns
    {"base_tables": [...], "has_limit": bool}.

    `con` is used only to reach DuckDB's own parser
    (`json_serialize_sql`) — this function executes nothing."""
    if not sql or not sql.strip():
        raise SqlNotAllowedError("The query was empty. Write a SELECT query over the documented tables.")
    text = sql.strip()

    try:
        serialized = con.execute("SELECT json_serialize_sql(?)", [text]).fetchone()[0]
        parsed = json.loads(serialized)
    except Exception as exc:  # noqa: BLE001 — a parser crash must read as "not allowed", never as "ran fine"
        raise SqlNotAllowedError(
            f"The query could not be parsed ({type(exc).__name__}). Rewrite it as a single plain SELECT statement."
        ) from exc

    if parsed.get("error"):
        detail = str(parsed.get("error_message") or "").strip()
        if "Only SELECT statements" in detail:
            raise SqlNotAllowedError(
                "Only SELECT queries are allowed — this database is read-only. "
                "Rewrite the request as a SELECT over the documented tables."
            )
        raise SqlNotAllowedError(f"The query has a SQL syntax error: {detail or 'could not be parsed'}. Fix the syntax and try again.")

    statements = parsed.get("statements") or []
    if len(statements) != 1:
        raise SqlNotAllowedError(
            f"Exactly one SELECT statement is allowed, but {len(statements)} were given. "
            "Send one query at a time (no semicolon-separated statements)."
        )

    base_tables: list[dict[str, Any]] = []
    functions: list[str] = []
    table_functions: list[str] = []
    cte_names: set[str] = set()
    _walk(statements[0], base_tables, functions, table_functions, cte_names)

    if table_functions:
        raise SqlNotAllowedError(
            f"Table functions are not allowed (found {sorted(set(table_functions))!r}). "
            "Query only the documented tables."
        )

    blocked = sorted({f for f in functions if f in _BLOCKED_FUNCTIONS})
    if blocked:
        raise SqlNotAllowedError(
            f"These functions are not allowed: {blocked!r}. Use ordinary SQL aggregation over the documented tables."
        )

    referenced: list[str] = []
    for node in base_tables:
        name = str(node.get("table_name") or "")
        schema = str(node.get("schema_name") or "")
        catalog = str(node.get("catalog_name") or "")
        if catalog or (schema and schema.lower() not in ("", "main", "temp")):
            raise SqlNotAllowedError(
                f"Qualified table names are not allowed (found {catalog or schema}.{name}). "
                "Reference a documented table by its plain name."
            )
        lowered = name.lower()
        if lowered in cte_names:
            continue
        if lowered not in allowed_tables:
            raise SqlNotAllowedError(
                f"Table {name!r} is not available. The tables you may query are: "
                f"{', '.join(sorted(allowed_tables))}. Rewrite the query using one of these."
            )
        referenced.append(name)

    if not referenced:
        raise SqlNotAllowedError(
            "The query reads no business table. Query one of the documented tables: "
            f"{', '.join(sorted(allowed_tables))}."
        )

    # Only a TOP-LEVEL limit counts: a LIMIT inside a CTE or subquery does
    # not bound the final result set, so a query with one of those still
    # gets an outer LIMIT appended.
    modifiers = (statements[0].get("node") or {}).get("modifiers") or []
    has_limit = any(isinstance(m, dict) and m.get("type") == "LIMIT_MODIFIER" for m in modifiers)

    return {"base_tables": referenced, "has_limit": has_limit}


_TRAILING_SEMICOLONS = re.compile(r";\s*$")


def _with_enforced_limit(sql: str, has_limit: bool) -> str:
    """Appends a default LIMIT when the query has none. The result set is
    ALSO hard-truncated to MAX_ROWS after fetching, so this is a
    convenience for the model (a well-bounded result it can reason about)
    rather than the actual enforcement."""
    stripped = _TRAILING_SEMICOLONS.sub("", sql.strip())
    if has_limit:
        return stripped
    return f"SELECT * FROM (\n{stripped}\n) LIMIT {DEFAULT_LIMIT}"


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------
def _open_guarded_connection():
    con = get_connection()  # read_only=True — layer 1
    try:
        con.execute("SET enable_external_access=false")  # layer 2
    except Exception:  # noqa: BLE001 — an older build without the setting still has layers 1 and 3-6
        pass
    create_ask_views(con)
    return con


def run_analytics_sql(sql: str, requested_by: str = "", purpose: str = "") -> dict[str, Any]:
    """Validate, run, and log one model-authored SELECT. Never raises —
    every failure mode comes back as a result dict with a `status` and a
    `message` the model can act on.

    `requested_by` / `purpose` are recorded in the query log only; they
    never affect what is allowed (that is governed entirely by the
    allowlist and the gates above, identically for every caller)."""
    started = datetime.now(timezone.utc)
    con = None
    try:
        con = _open_guarded_connection()
        allowed = {name.lower() for name in available_view_names(con)}
        if not allowed:
            return _finish(
                SqlResult(
                    status="query_error", sql=sql, columns=[], rows=[], row_count=0, truncated=False,
                    duration_ms=0,
                    message=(
                        "The analytics store has no queryable tables right now — it has not been built yet, "
                        "or its last rebuild produced nothing. This is a data availability problem, not a query problem."
                    ),
                ),
                started, requested_by, purpose,
            )

        try:
            validation = validate_sql(sql, allowed, con)
        except SqlNotAllowedError as exc:
            return _finish(
                SqlResult(status="not_allowed", sql=sql, columns=[], rows=[], row_count=0, truncated=False, duration_ms=0, message=str(exc)),
                started, requested_by, purpose,
            )

        effective_sql = _with_enforced_limit(sql, validation["has_limit"])
        outcome: dict[str, Any] = {}

        def _execute() -> None:
            try:
                cursor = con.execute(effective_sql)
                columns = [d[0] for d in cursor.description or []]
                fetched = cursor.fetchmany(MAX_ROWS + 1)
                outcome["columns"] = columns
                outcome["fetched"] = fetched
            except Exception as exc:  # noqa: BLE001 — surfaced to the model as a fixable query error
                outcome["error"] = f"{type(exc).__name__}: {exc}"

        worker = threading.Thread(target=_execute, daemon=True)
        worker.start()
        worker.join(TIMEOUT_SECONDS)
        if worker.is_alive():
            try:
                con.interrupt()
            except Exception:  # noqa: BLE001
                pass
            worker.join(5.0)
            return _finish(
                SqlResult(
                    status="timeout", sql=effective_sql, columns=[], rows=[], row_count=0, truncated=False,
                    duration_ms=int(TIMEOUT_SECONDS * 1000),
                    message=(
                        f"The query took longer than {int(TIMEOUT_SECONDS)} seconds and was stopped. "
                        "Simplify it — aggregate before joining, or add a tighter date filter."
                    ),
                ),
                started, requested_by, purpose,
            )

        if "error" in outcome:
            return _finish(
                SqlResult(
                    status="query_error", sql=effective_sql, columns=[], rows=[], row_count=0, truncated=False,
                    duration_ms=_elapsed_ms(started),
                    message=f"The query failed: {outcome['error']}. Fix it and try again.",
                ),
                started, requested_by, purpose,
            )

        columns: list[str] = outcome.get("columns") or []
        fetched: list[tuple] = outcome.get("fetched") or []
        truncated = len(fetched) > MAX_ROWS
        fetched = fetched[:MAX_ROWS]
        rows = [{column: _jsonable(value) for column, value in zip(columns, row)} for row in fetched]

        return _finish(
            SqlResult(
                status="success", sql=effective_sql, columns=columns, rows=rows, row_count=len(rows),
                truncated=truncated, duration_ms=_elapsed_ms(started),
                message=(
                    f"Result truncated to the first {MAX_ROWS} rows. Aggregate or add a LIMIT if you need a specific slice."
                    if truncated else None
                ),
            ),
            started, requested_by, purpose,
        )
    except FileNotFoundError as exc:
        return _finish(
            SqlResult(
                status="query_error", sql=sql, columns=[], rows=[], row_count=0, truncated=False,
                duration_ms=_elapsed_ms(started),
                message=f"The analytics store is not available: {exc}. This is a data availability problem, not a query problem.",
            ),
            started, requested_by, purpose,
        )
    except Exception as exc:  # noqa: BLE001 — this function must never raise into the tool loop
        return _finish(
            SqlResult(
                status="query_error", sql=sql, columns=[], rows=[], row_count=0, truncated=False,
                duration_ms=_elapsed_ms(started),
                message=f"The query could not be run ({type(exc).__name__}).",
            ),
            started, requested_by, purpose,
        )
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:  # noqa: BLE001
                pass


def _elapsed_ms(started: datetime) -> int:
    return int((datetime.now(timezone.utc) - started).total_seconds() * 1000)


def _jsonable(value: Any) -> Any:
    """DuckDB returns Decimal/date/datetime objects for some columns;
    every row this module returns must survive json.dumps() (it is sent
    to the Claude API as a tool result)."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime,)):
        return value.isoformat()
    try:
        from decimal import Decimal

        if isinstance(value, Decimal):
            return float(value)
    except Exception:  # noqa: BLE001
        pass
    return str(value)


def _finish(result: SqlResult, started: datetime, requested_by: str, purpose: str) -> dict[str, Any]:
    _log_query(result, started, requested_by, purpose)
    return result.to_dict()


def _log_query(result: SqlResult, started: datetime, requested_by: str, purpose: str) -> None:
    """Owner requirement: "every query logged". One JSON object per line,
    appended — the same durable-JSONL convention the activity/audit logs
    in this app already use. Never raises: a logging problem must not
    fail or alter the real query result it describes."""
    try:
        QUERY_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "at": started.isoformat(),
            "requested_by": requested_by or None,
            "purpose": (purpose or None) and purpose[:300],
            "status": result.status,
            "sql": result.sql[:4000],
            "row_count": result.row_count,
            "truncated": result.truncated,
            "duration_ms": result.duration_ms,
            "message": (result.message or None) and result.message[:500],
        }
        with QUERY_LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def list_queryable_tables() -> list[str]:
    """Which documented tables genuinely exist right now. Used to build
    the model's own data dictionary, so it is never told about a table it
    cannot query."""
    con = None
    try:
        con = _open_guarded_connection()
        return available_view_names(con)
    except Exception:  # noqa: BLE001
        return []
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:  # noqa: BLE001
                pass


__all__ = [
    "ASK_VIEW_NAMES",
    "DEFAULT_LIMIT",
    "MAX_ROWS",
    "TIMEOUT_SECONDS",
    "SqlNotAllowedError",
    "SqlResult",
    "list_queryable_tables",
    "run_analytics_sql",
    "validate_sql",
]
