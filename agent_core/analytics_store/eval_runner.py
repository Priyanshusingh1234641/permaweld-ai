"""Runs the PermaBot golden evaluation set.

Owner requirement 7, 2026-12-06: "Golden eval (for TESTING accuracy, not a
limit on questions): reference/eval/questions.yaml with 60+ varied
questions (English/Hindi/Hinglish, all 3 FYs), expected answers computed
by code from the analytics store. Must pass 100% before you report done.
Run after every change."

WHAT THIS ACTUALLY PROVES, stated plainly, because an eval that is
misunderstood is worse than none:

Each question in the set carries the canonical SQL that answers it. This
runner executes that SQL **through the same guarded tool the model uses**
(agent_core.analytics_store.sql_tool.run_analytics_sql — same validation,
same allowlist, same limits), then computes the same answer a SECOND time
by a completely different route: pandas, over the RAW base tables, with
its own filtering, its own grouping, and its own handling of Tally's sign
conventions. The two must agree.

That makes it a genuine accuracy test, not a tautology. A wrong join in a
view, a flipped sign, a fiscal-year boundary off by a day, a product group
resolved from the wrong column, a customer name falling back when it
should not — each of those makes the two sides disagree, because only one
side went through the views.

Expected values are COMPUTED AT RUN TIME, never written into the YAML.
This is a deliberate departure from the earlier golden set
(tests/test_phase_v3_golden_eval.py), which hardcoded numbers and had to
skip itself whenever a Tally sync moved the data. The owner needs a suite
that passes 100% and can be run after every change — one that goes stale
on every sync cannot be that. The cost of this choice is that the eval
cannot catch "the underlying DATA changed unexpectedly" (nothing short of
a frozen snapshot can), and that is not what it is for: it tests whether
the ask-anything data layer answers correctly from whatever data is
actually there.

HERMETIC: no network, no Claude call, no live service, no Tally
connection, no write of any kind. It reads the local DuckDB analytics
store read-only and computes in-process. Nothing here consumes an API
quota or can send anything.

What it does NOT test: whether the MODEL picks the right query for a
question. That needs a live Claude call per question, is nondeterministic,
and belongs in the live verification pass instead (see
reference/PERMABOT_ACCURACY_REPORT.md). What this set does guarantee is
that when the model writes the right query, the right number comes back —
and the `question` text on every case documents, in all three languages,
exactly which real question that query is the right one for.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

QUESTIONS_PATH = Path(r"C:\Users\rajpu\Desktop\permaweld_ai\reference\eval\questions.yaml")

# Rupee figures are float sums of float columns through two different
# engines (DuckDB and pandas), so an exact == comparison would fail on
# floating-point association alone. One paisa is far tighter than any
# real error this eval exists to catch (a sign flip, a wrong join, a
# missing filter all move a figure by lakhs) and far looser than
# float noise on a crore-scale sum.
ABSOLUTE_TOLERANCE = 0.01
RELATIVE_TOLERANCE = 1e-9

FY_START_MONTH = 4  # April-March, the same convention as query_metric.fiscal_year_bounds()


class EvalSpecError(Exception):
    """Raised when a question's own `check` block is malformed — a broken
    eval case must fail loudly as a spec error, never silently pass or be
    reported as a data problem."""


@dataclass
class CaseResult:
    case_id: str
    language: str
    question: str
    passed: bool
    detail: str = ""
    sql_rows: int = 0


@dataclass
class EvalReport:
    results: list[CaseResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failures(self) -> list[CaseResult]:
        return [r for r in self.results if not r.passed]

    def summary(self) -> str:
        lines = [f"PermaBot golden eval: {self.passed}/{self.total} passed"]
        by_language: dict[str, int] = {}
        for result in self.results:
            by_language[result.language] = by_language.get(result.language, 0) + 1
        lines.append("  by language: " + ", ".join(f"{k}={v}" for k, v in sorted(by_language.items())))
        for failure in self.failures:
            lines.append(f"  FAIL {failure.case_id} [{failure.language}] {failure.question}")
            lines.append(f"       {failure.detail}")
        return "\n".join(lines)


def load_questions(path: Path | str | None = None) -> list[dict[str, Any]]:
    import yaml

    path = Path(path) if path else QUESTIONS_PATH
    with path.open(encoding="utf-8") as handle:
        document = yaml.safe_load(handle) or {}
    questions = document.get("questions") or []
    if not isinstance(questions, list):
        raise EvalSpecError("questions.yaml must have a top-level 'questions' list")
    return questions


# ---------------------------------------------------------------------------
# The independent (pandas) side
# ---------------------------------------------------------------------------
def _base_frames(con: Any, tables: set[str]) -> dict[str, Any]:
    """Loads the RAW base tables a check needs, straight from the store,
    with no view and no SQL transformation applied. Everything the
    independent side computes is derived from these frames in pandas."""
    frames: dict[str, Any] = {}
    existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    for table in tables:
        if table not in existing:
            raise EvalSpecError(f"base table {table!r} does not exist in the analytics store")
        frames[table] = con.execute(f'SELECT * FROM "{table}"').fetchdf()
    return frames


def _fiscal_year_of(date_text: Any) -> str | None:
    """Independent reimplementation of the April-March fiscal year, from
    the date string alone — deliberately NOT the SQL expression the views
    use, so a bug in either one shows up as a disagreement."""
    if not isinstance(date_text, str) or len(date_text) < 7:
        return None
    year = int(date_text[0:4])
    month = int(date_text[5:7])
    start = year if month >= FY_START_MONTH else year - 1
    return f"{start}-{str((start + 1) % 100).zfill(2)}"


def _apply_where(frame: Any, where: dict[str, Any], frames: dict[str, Any]) -> Any:
    """The closed set of filters a check may apply, each implemented
    directly in pandas."""
    result = frame
    # The UNFILTERED base table, kept for the cohort clauses below —
    # `absent_in`/`present_in` have to look at the whole table to decide
    # which keys appear in the other period, not at whatever the clauses
    # before them have already filtered it down to.
    base = frame
    for key, value in (where or {}).items():
        if key == "date_between":
            start, end = value
            result = result[(result["date"] >= start) & (result["date"] <= end)]
        elif key == "fiscal_year":
            fy = result["date"].map(_fiscal_year_of)
            result = result[fy == value]
        elif key == "month":
            result = result[result["date"].str.slice(0, 7) == value]
        elif key == "product_group_in":
            groups = _product_group_series(result, frames)
            result = result[groups.isin(list(value))]
        elif key == "equals":
            for column, expected in value.items():
                result = result[result[column] == expected]
        elif key == "not_equals":
            for column, expected in value.items():
                result = result[result[column] != expected]
        elif key == "nonzero":
            result = result[result[value].fillna(0) != 0]
        elif key == "zero_or_null":
            result = result[result[value].fillna(0) == 0]
        elif key == "isnull":
            # Customer-identity mapping fix, 2026-12-13. The inverse of
            # `notnull`, added so the eval can pin "no sales voucher is
            # left without a customer identity" as a standing regression
            # guard — the condition that was true for 33% of vouchers
            # before that fix.
            result = result[result[value].isna()]
        elif key == "notnull":
            result = result[result[value].notna()]
        elif key == "exclude_cancelled_via":
            # v_sales_lines / v_purchase_lines exclude rows belonging to a
            # CANCELLED voucher (see those views' own comment), and the
            # is_cancelled flag lives only on the voucher's tax/detail
            # record — so the independent side has to resolve it the same
            # way, as its own pandas merge on (voucher_no, date). Without
            # this the two sides would be counting different populations
            # and a real match would read as a failure.
            tax = frames.get(value)
            if tax is None:
                raise EvalSpecError(f"exclude_cancelled_via needs the {value!r} base table")
            cancelled = tax[tax["is_cancelled"] == "Yes"][["voucher_no", "date"]].drop_duplicates()
            cancelled = cancelled.assign(_eval_cancelled=True)
            merged = result.merge(cancelled, on=["voucher_no", "date"], how="left")
            result = merged[merged["_eval_cancelled"].isna()].drop(columns=["_eval_cancelled"])
        elif key == "min":
            for column, threshold in value.items():
                result = result[result[column].fillna(0) >= threshold]
        elif key in ("absent_in", "present_in"):
            # PermaBot analyst mode, 2026-12-13 — CUSTOMER COHORTS.
            #
            # "Which customers did we lose?" is a set difference between
            # two periods of the SAME table, and it is the single most
            # error-prone query in the whole analysis method (see
            # agent_core/analytics_store/ask_views.py's cohort NOTEs and
            # the two traps they name). An eval that cannot check it
            # cannot protect the one answer most likely to be
            # confidently wrong, so the DSL gained this clause rather
            # than the question being left out of the set.
            #
            # Shape: {column: <key name>, where: {<the other period>}}.
            # `column` goes through _key_series(), so "customer"
            # resolves the SAME way the view does (the customers
            # dimension, falling back to the voucher's own party name) —
            # which is exactly what makes this a real check of the
            # name-based cohort rule rather than a restatement of it.
            spec = value or {}
            column = spec.get("column")
            if not column:
                raise EvalSpecError(f"{key} needs a 'column'")
            other = _apply_where(base, spec.get("where") or {}, frames)
            other_keys = set(_key_series(other, column, frames).dropna().astype(str))
            this_keys = _key_series(result, column, frames).astype(str)
            mask = this_keys.isin(other_keys)
            result = result[~mask] if key == "absent_in" else result[mask]
        else:
            raise EvalSpecError(f"unknown where clause {key!r}")
    return result


def _product_group_series(frame: Any, frames: dict[str, Any]) -> Any:
    """A line's product group, resolved the same way the view does
    (products.product_group first, the detail line's own column as
    fallback, 'Unclassified' last) but built here as a pandas merge.

    When the frame IS the products table (a stock question rather than a
    sales-line one), it already carries the group directly and there is
    nothing to join — the caller's own `null_label` then decides how a
    missing group is labelled, matching whichever view it is checking."""
    if "stock_item_name" not in frame.columns:
        if "product_group" in frame.columns:
            return frame["product_group"]
        raise EvalSpecError("frame has neither 'stock_item_name' to join on nor a 'product_group' column")
    products = frames.get("products")
    if products is None:
        raise EvalSpecError("a product_group check needs the 'products' base table")
    lookup = products.drop_duplicates(subset=["product_name"]).set_index("product_name")["product_group"]
    mapped = frame["stock_item_name"].map(lookup)
    if "product_group" in frame.columns:
        mapped = mapped.fillna(frame["product_group"])
    return mapped.fillna("Unclassified")


def _customer_name_series(frame: Any, frames: dict[str, Any]) -> Any:
    """A voucher's customer name, resolved the same way the view does
    (customers.customer_name by canonical id, the raw party name as
    fallback) but built here as a pandas merge."""
    customers = frames.get("customers")
    if customers is None:
        raise EvalSpecError("a customer check needs the 'customers' base table")
    lookup = customers.drop_duplicates(subset=["canonical_customer_id"]).set_index("canonical_customer_id")["customer_name"]
    return frame["canonical_customer_id"].map(lookup).fillna(frame["party"])


def _key_series(frame: Any, key: str, frames: dict[str, Any]) -> Any:
    if key == "ageing_bucket_from_overdue_days":
        # The independent side computes the ageing band from the raw
        # overdue_days column with its OWN ladder, so a change to the SQL
        # view's CASE expression (or to _AGEING_BUCKETS) shows up as a
        # disagreement rather than being mirrored into both sides.
        def band(days: Any) -> str:
            value = max(0, int(float(days or 0)))
            if value < 30:
                return "0-30"
            if value < 60:
                return "30-60"
            if value < 90:
                return "60-90"
            if value < 180:
                return "90-180"
            if value < 360:
                return "180-360"
            return "360+"

        return frame["overdue_days"].map(band)
    if key == "customer":
        return _customer_name_series(frame, frames)
    if key == "product_group":
        return _product_group_series(frame, frames)
    if key == "fiscal_year":
        return frame["date"].map(_fiscal_year_of)
    if key == "month":
        return frame["date"].str.slice(0, 7)
    if key in frame.columns:
        return frame[key]
    raise EvalSpecError(f"unknown group key {key!r}")


def _aggregate(frame: Any, check: dict[str, Any]) -> float:
    agg = check.get("agg", "sum")
    if agg == "count":
        return float(len(frame))
    if agg == "count_distinct":
        return float(frame[check["value"]].nunique())
    column = check["value"]
    series = frame[column].astype("float64")
    if check.get("abs"):
        series = series.abs()
    if agg == "sum":
        return float(series.sum()) if len(series) else 0.0
    if agg == "max":
        return float(series.max()) if len(series) else 0.0
    if agg == "min":
        return float(series.min()) if len(series) else 0.0
    if agg == "mean":
        return float(series.mean()) if len(series) else 0.0
    raise EvalSpecError(f"unknown agg {agg!r}")


def compute_expected(check: dict[str, Any], con: Any) -> Any:
    """The independent answer, computed in pandas over the raw base
    tables. Returns a float for a scalar check, or a list of (key, value)
    pairs for a ranking/grouping check."""
    check_type = check.get("type")
    needed = {check["table"]}
    where_spec = check.get("where") or {}
    if check.get("key") == "customer":
        needed.add("customers")
    # A cohort clause resolves its own key through _key_series() too, so
    # it needs whichever dimension table that key depends on — the same
    # reason the `key == "customer"` line above exists.
    for cohort_clause in ("absent_in", "present_in"):
        cohort_column = (where_spec.get(cohort_clause) or {}).get("column")
        if cohort_column == "customer":
            needed.add("customers")
        elif cohort_column == "product_group":
            needed.add("products")
    if check.get("key") == "product_group" or "product_group_in" in where_spec:
        needed.add("products")
    if "exclude_cancelled_via" in where_spec:
        needed.add(where_spec["exclude_cancelled_via"])
    frames = _base_frames(con, needed)
    frame = _apply_where(frames[check["table"]], check.get("where") or {}, frames)

    if check_type == "scalar":
        return _aggregate(frame, check)

    if check_type in ("ranking", "grouping"):
        keys = _key_series(frame, check["key"], frames)
        # A view that COALESCEs its grouping column to a label (v_stock
        # and v_products both coalesce product_group to 'Unclassified')
        # must be compared against the same label here, or a real group
        # of rows reads as a mismatch instead of a match. Declared
        # per-case rather than inferred, so it is visible in the YAML
        # which views do this.
        null_label = check.get("null_label")
        if null_label is not None:
            keys = keys.fillna(null_label)
        working = frame.assign(_eval_key=keys)
        agg = check.get("agg", "sum")
        if agg == "count":
            grouped = working.groupby("_eval_key", dropna=False).size().astype("float64")
        elif agg == "count_distinct":
            grouped = working.groupby("_eval_key", dropna=False)[check["value"]].nunique().astype("float64")
        else:
            column = check["value"]
            values = working[column].astype("float64")
            if check.get("abs"):
                values = values.abs()
            grouped = working.assign(_eval_value=values).groupby("_eval_key", dropna=False)["_eval_value"].sum()
        if check_type == "ranking":
            # Sort by value DESCENDING, then by key ASCENDING — matching
            # what every ranking query in the set asks SQL for. The
            # tie-break is not cosmetic: found while first running the
            # eval, "which customers ordered most often" has several
            # customers on the same invoice count, and pandas' default
            # quicksort is NOT stable, so the two sides disagreed on
            # which of two tied customers held row 5. Sorting the key
            # first and then using a STABLE sort on the value makes the
            # order fully determined on both sides.
            grouped = grouped.sort_index().sort_values(ascending=False, kind="stable")
            top = int(check.get("top", 5))
            grouped = grouped.head(top)
        else:
            grouped = grouped.sort_index()
        return [(str(k), float(v)) for k, v in grouped.items()]

    raise EvalSpecError(f"unknown check type {check_type!r}")


# ---------------------------------------------------------------------------
# The SQL side, and the comparison
# ---------------------------------------------------------------------------
def _numbers_close(actual: float, expected: float) -> bool:
    if actual is None or expected is None:
        return False
    if isinstance(actual, bool) or isinstance(expected, bool):
        return False
    return math.isclose(float(actual), float(expected), rel_tol=RELATIVE_TOLERANCE, abs_tol=ABSOLUTE_TOLERANCE)


def _single_number(rows: list[dict[str, Any]], row_label: str | None = None) -> tuple[float | None, str]:
    """`row_label` (used by a comparison question whose query genuinely
    returns one row per period) picks the row whose text column equals
    that label, and pins the number on THAT row only — the other
    period's figure is pinned by its own case, so a two-row comparison
    is fully covered without inventing a second expected value here."""
    if row_label is not None:
        matching = [row for row in rows if any(value == row_label for value in row.values())]
        if len(matching) != 1:
            return None, f"expected exactly 1 result row labelled {row_label!r}, found {len(matching)} (rows: {rows})"
        rows = matching
    if len(rows) != 1:
        return None, f"expected exactly 1 result row, got {len(rows)}"
    numeric = [v for v in rows[0].values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if len(numeric) != 1:
        return None, f"expected exactly 1 numeric column in the result row, got {len(numeric)} ({list(rows[0])})"
    return float(numeric[0]), ""


def _key_value_pairs(rows: list[dict[str, Any]]) -> tuple[list[tuple[str, float]] | None, str]:
    pairs: list[tuple[str, float]] = []
    for row in rows:
        text = [v for v in row.values() if isinstance(v, str)]
        numeric = [v for v in row.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(text) != 1 or len(numeric) != 1:
            return None, (
                "a ranking/grouping query must return exactly one text column and one numeric column per row; "
                f"got columns {list(row)}"
            )
        pairs.append((text[0], float(numeric[0])))
    return pairs, ""


def run_case(case: dict[str, Any], con: Any) -> CaseResult:
    from agent_core.analytics_store.sql_tool import run_analytics_sql

    case_id = str(case.get("id") or "<missing id>")
    language = str(case.get("language") or "en")
    question = str(case.get("question") or "")
    sql = case.get("sql")
    check = case.get("check")
    if not sql or not isinstance(check, dict):
        return CaseResult(case_id, language, question, False, "case is missing 'sql' or 'check'")

    result = run_analytics_sql(sql, requested_by="golden_eval", purpose=case_id)
    if result["status"] != "success":
        return CaseResult(case_id, language, question, False, f"query did not run ({result['status']}): {result.get('message')}")
    rows = result["rows"]

    try:
        expected = compute_expected(check, con)
    except EvalSpecError as exc:
        return CaseResult(case_id, language, question, False, f"bad check spec: {exc}", len(rows))
    except Exception as exc:  # noqa: BLE001 — a failure computing the independent side is a real failure
        return CaseResult(case_id, language, question, False, f"independent computation failed: {type(exc).__name__}: {exc}", len(rows))

    if check["type"] == "scalar":
        actual, problem = _single_number(rows, check.get("row_label"))
        if problem:
            return CaseResult(case_id, language, question, False, problem, len(rows))
        if not _numbers_close(actual, expected):
            return CaseResult(case_id, language, question, False, f"SQL gave {actual!r}, independent computation gave {expected!r}", len(rows))
        return CaseResult(case_id, language, question, True, f"{actual:,.2f}", len(rows))

    actual_pairs, problem = _key_value_pairs(rows)
    if problem:
        return CaseResult(case_id, language, question, False, problem, len(rows))
    if len(actual_pairs) != len(expected):
        return CaseResult(
            case_id, language, question, False,
            f"SQL returned {len(actual_pairs)} rows, independent computation returned {len(expected)}", len(rows),
        )

    if check["type"] == "grouping":
        # A grouping question asks for EVERY group, not for a particular
        # order — and the right display order is often not alphabetical
        # (ageing bands run 0-30, 30-60, ..., 360+, which sorts wrongly
        # as text). So the two sides are compared as mappings. `ranking`
        # is the check type that pins order, and it still does.
        actual_map = dict(actual_pairs)
        expected_map = dict(expected)
        if set(actual_map) != set(expected_map):
            only_sql = sorted(set(actual_map) - set(expected_map))
            only_expected = sorted(set(expected_map) - set(actual_map))
            return CaseResult(
                case_id, language, question, False,
                f"group keys differ — only in SQL: {only_sql}; only in independent computation: {only_expected}", len(rows),
            )
        for key, actual_value in actual_map.items():
            if not _numbers_close(actual_value, expected_map[key]):
                return CaseResult(
                    case_id, language, question, False,
                    f"group {key!r}: SQL gave {actual_value!r}, independent computation gave {expected_map[key]!r}", len(rows),
                )
        return CaseResult(case_id, language, question, True, f"{len(actual_map)} groups matched", len(rows))

    for position, ((actual_key, actual_value), (expected_key, expected_value)) in enumerate(zip(actual_pairs, expected), start=1):
        if actual_key != expected_key:
            return CaseResult(
                case_id, language, question, False,
                f"row {position}: SQL key {actual_key!r}, independent computation key {expected_key!r}", len(rows),
            )
        if not _numbers_close(actual_value, expected_value):
            return CaseResult(
                case_id, language, question, False,
                f"row {position} ({actual_key!r}): SQL gave {actual_value!r}, independent computation gave {expected_value!r}", len(rows),
            )
    return CaseResult(case_id, language, question, True, f"{len(actual_pairs)} rows matched", len(rows))


def run_golden_eval(path: Path | str | None = None) -> EvalReport:
    """Runs every case and returns the report. Opens ONE read-only
    connection for the independent side (the SQL side opens its own,
    through the guarded tool, exactly as a real request does)."""
    from agent_core.analytics_store.build import get_connection

    cases = load_questions(path)
    report = EvalReport()
    con = get_connection()
    try:
        for case in cases:
            report.results.append(run_case(case, con))
    finally:
        con.close()
    return report


if __name__ == "__main__":  # pragma: no cover — manual run
    import sys

    report = run_golden_eval()
    print(report.summary())
    sys.exit(0 if not report.failures else 1)
