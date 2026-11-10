"""Smart Stock Calculator — MASTER TASK v3, Part 4.

Per-item days-of-cover / reorder point / confidence calculator, built on the
Tally-only authoritative data this session's earlier work already
established (MASTER_V3_PROGRESS.md / TALLY_ONLY_MODE_PROGRESS.md) — not a
second, parallel stock-calculation path. Physical items only: reuses
`agent_core.tally_history.stock_summary.build_stock_summary()`'s existing
SERVICES exclusion (Tally's own real stock-group evidence, never a keyword
guess) rather than inventing a second physical/service classification.

Pure functions only — no I/O, no DuckDB connection opened here — so this is
fully unit-testable with small in-memory fixtures. `build_smart_stock_plan()`
takes exactly the three raw ingredients a caller already has lying around
(`stock_item_current` records, `stock_item_master` records, and
`sales_detail_lines` rows from the analytics store) plus the real
data-as-of date; `build_smart_stock_plan_from_store()` is the thin,
real-store-backed convenience wrapper.

Three factors this module is honest about NOT having real data for, per the
task's own "code calculates, never invent numbers" rule:

1. **Lead time** — this app has no real per-vendor/per-item lead-time field
   anywhere (confirmed by reading every ingested Tally entity type's own
   columns — none of them carry one). A single `DEFAULT_LEAD_TIME_DAYS`
   assumption is used unless the owner has entered a real value in the
   small reviewable override file this module reads
   (`reference/stock_lead_time_overrides.json`, `{"<stock_item_name>":
   <days>}`, empty by default — kept under `reference/`, not `data/`,
   since this whole repo's `data/` directory is gitignored and never
   committed; this file is meant to be a reviewable, version-controlled
   artifact like `reference/PRODUCT_NORMALIZATION_MAPPING.md`). Every
   reorder_point/reorder_qty result says exactly which lead time (default
   or override) it used — never silently assumed accurate.
2. **Pending orders** — Tally's own "Purchase Order"/"Sales Order" voucher
   types are never ingested anywhere in this pipeline (confirmed by reading
   `agent_core/tally_history/ingestion.py` and `utils/tally_connector.py` —
   only Sales/Purchase/Receipt/Payment/Journal/Contra/Credit Note/Debit
   Note voucher types are fetched). Reported as DATA_NOT_AVAILABLE on every
   item, never a fabricated 0.
3. **Seasonality** — compares this window's average daily quantity against
   the same calendar window one year earlier, only when at least that much
   real sales-detail history exists; DATA_NOT_AVAILABLE otherwise (never
   guessed from under a year of data).

Confidence is a fourth, related honesty check: a "LOW"/DATA_NOT_AVAILABLE
item's days_of_cover/reorder figures are still returned (never hidden), but
callers (the alert notifier, the frontend) must show the confidence label
alongside them — "say when data is too thin" per the task's own wording.
"""
from __future__ import annotations

from datetime import date as _date
from datetime import timedelta
from typing import Any

from agent_core.tally_history.stock_summary import build_stock_summary

# The exact two numeric lines the task's own instruction names.
WATCH_THRESHOLD_DAYS = 7
CRITICAL_THRESHOLD_DAYS = 3

# Trailing window used to estimate daily consumption. 90 days is long enough
# to smooth out a single slow week, short enough to still reflect a real
# recent demand shift (not a multi-year blended average).
CONSUMPTION_WINDOW_DAYS = 90

# Reorder sizing: cover the lead time PLUS this many additional days before
# the next reorder would need to happen again — a conventional "lead time +
# review period" reorder-quantity shape, not a per-item-tuned business rule
# (no such tuning data exists here — see module docstring, factor 1).
REVIEW_PERIOD_DAYS = 30

# No real per-vendor lead time exists anywhere in this app (see module
# docstring). This default is a documented ASSUMPTION, not a confirmed
# business figure — every result using it is labeled `lead_time_is_default`.
DEFAULT_LEAD_TIME_DAYS = 14

# Confidence tiers, keyed off how many of the window's days had ANY real
# sale recorded for this item (not the window's calendar length — a 90-day
# window with 2 real sale days is still thin, even though the window itself
# is long).
MIN_SALE_DAYS_FOR_MEDIUM_CONFIDENCE = 3
MIN_SALE_DAYS_FOR_HIGH_CONFIDENCE = 10

STATUS_OUT_OF_STOCK = "OUT_OF_STOCK"
STATUS_CRITICAL = "CRITICAL"
STATUS_WATCH = "WATCH"
STATUS_OK = "OK"

CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"
CONFIDENCE_NOT_AVAILABLE = "DATA_NOT_AVAILABLE"

NO_RECENT_MOVEMENT = "NO RECENT MOVEMENT"  # same label product_intelligence.py already uses

DATA_NOT_AVAILABLE = "DATA_NOT_AVAILABLE"


def _parse_date(value: str | None) -> _date | None:
    if not value:
        return None
    try:
        return _date.fromisoformat(value[:10])
    except ValueError:
        return None


def _sale_rows_for_item(sales_detail_rows: list[dict[str, Any]], item_name: str) -> list[dict[str, Any]]:
    return [r for r in sales_detail_rows if r.get("stock_item_name") == item_name]


def _window_qty_and_sale_days(rows: list[dict[str, Any]], window_start: _date, window_end: _date) -> tuple[float, int]:
    """Sums actual_qty for rows whose date falls within [window_start,
    window_end] (inclusive), and counts the distinct real dates with a
    nonzero quantity — the thin-data signal, not the window's own length."""
    total = 0.0
    sale_dates: set[_date] = set()
    for row in rows:
        d = _parse_date(row.get("date"))
        if d is None or d < window_start or d > window_end:
            continue
        qty = row.get("actual_qty")
        try:
            qty = float(qty)
        except (TypeError, ValueError):
            continue
        total += qty
        if qty != 0:
            sale_dates.add(d)
    return total, len(sale_dates)


def _confidence_for(distinct_sale_days: int) -> str:
    if distinct_sale_days <= 0:
        return CONFIDENCE_NOT_AVAILABLE
    if distinct_sale_days < MIN_SALE_DAYS_FOR_MEDIUM_CONFIDENCE:
        return CONFIDENCE_LOW
    if distinct_sale_days < MIN_SALE_DAYS_FOR_HIGH_CONFIDENCE:
        return CONFIDENCE_MEDIUM
    return CONFIDENCE_HIGH


def _seasonality_for(rows: list[dict[str, Any]], as_of: _date, window_days: int, current_avg_daily_qty: float | None) -> dict[str, Any]:
    """Compares this window's avg daily qty against the exact same
    calendar window one year earlier. Requires real sales-detail rows
    dated before that earlier window even started — otherwise this would
    silently compare against an empty/partial year and call it a real
    ratio, which the task's "never invent a number" rule forbids."""
    if current_avg_daily_qty is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no current-window consumption to compare against"}

    try:
        prior_end = as_of.replace(year=as_of.year - 1)
    except ValueError:
        # Feb 29 with no prior leap year — fall back one day, not a crash.
        prior_end = as_of.replace(year=as_of.year - 1, day=as_of.day - 1)
    prior_start = prior_end - timedelta(days=window_days - 1)

    earliest_real_date = min((d for d in (_parse_date(r.get("date")) for r in rows) if d is not None), default=None)
    if earliest_real_date is None or earliest_real_date > prior_start:
        return {"status": DATA_NOT_AVAILABLE, "reason": "less than a year of real sales history for this item"}

    prior_total, prior_sale_days = _window_qty_and_sale_days(rows, prior_start, prior_end)
    if prior_sale_days == 0:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no real sales in the same window last year"}

    prior_avg_daily_qty = prior_total / window_days
    ratio = (current_avg_daily_qty / prior_avg_daily_qty) if prior_avg_daily_qty else None
    return {
        "status": "OBSERVED",
        "same_window_last_year_avg_daily_qty": prior_avg_daily_qty,
        "ratio_vs_last_year": ratio,
        "period": {"from": prior_start.isoformat(), "to": prior_end.isoformat()},
    }


def compute_item_stock_plan(
    item_name: str,
    current_stock: float,
    sales_detail_rows_for_item: list[dict[str, Any]],
    as_of_date: _date,
    lead_time_days: int,
    lead_time_is_default: bool,
) -> dict[str, Any]:
    """Pure, single-item calculation — no I/O. `sales_detail_rows_for_item`
    must already be filtered to this one item (callers group once up front
    in `build_smart_stock_plan()` rather than re-scanning the full list per
    item)."""
    window_start = as_of_date - timedelta(days=CONSUMPTION_WINDOW_DAYS - 1)
    total_qty, distinct_sale_days = _window_qty_and_sale_days(sales_detail_rows_for_item, window_start, as_of_date)

    earliest_real_date = min(
        (d for d in (_parse_date(r.get("date")) for r in sales_detail_rows_for_item) if d is not None),
        default=None,
    )
    effective_window_start = max(window_start, earliest_real_date) if earliest_real_date else window_start
    effective_window_days = max((as_of_date - effective_window_start).days + 1, 1)

    avg_daily_qty = (total_qty / effective_window_days) if distinct_sale_days > 0 else None
    confidence = _confidence_for(distinct_sale_days)

    if current_stock <= 0:
        status = STATUS_OUT_OF_STOCK
        days_of_cover = 0.0
    elif avg_daily_qty and avg_daily_qty > 0:
        days_of_cover = current_stock / avg_daily_qty
        if days_of_cover <= CRITICAL_THRESHOLD_DAYS:
            status = STATUS_CRITICAL
        elif days_of_cover <= WATCH_THRESHOLD_DAYS:
            status = STATUS_WATCH
        else:
            status = STATUS_OK
    else:
        days_of_cover = None
        status = STATUS_OK  # nothing moving recently is not, on its own, a runout risk

    movement_classification = NO_RECENT_MOVEMENT if distinct_sale_days == 0 else None

    reorder_point = (avg_daily_qty * lead_time_days) if avg_daily_qty else None
    reorder_qty = None
    if avg_daily_qty:
        target_cover = avg_daily_qty * (lead_time_days + REVIEW_PERIOD_DAYS)
        reorder_qty = max(0.0, target_cover - current_stock)

    seasonality = _seasonality_for(sales_detail_rows_for_item, as_of_date, CONSUMPTION_WINDOW_DAYS, avg_daily_qty)

    return {
        "product_name": item_name,
        "current_stock": current_stock,
        "status": status,
        "days_of_cover": days_of_cover,
        "movement_classification": movement_classification,
        "confidence": confidence,
        "avg_daily_qty": avg_daily_qty,
        "consumption_window_days": effective_window_days,
        "distinct_sale_days_in_window": distinct_sale_days,
        "lead_time_days": lead_time_days,
        "lead_time_is_default": lead_time_is_default,
        "reorder_point": reorder_point,
        "reorder_qty": reorder_qty,
        "pending_orders": {
            "status": DATA_NOT_AVAILABLE,
            "reason": "Purchase/Sales Order vouchers are not ingested from Tally in this app — see module docstring.",
        },
        "seasonality": seasonality,
    }


BUCKET_CRITICAL = "critical"
BUCKET_WATCH = "watch"
BUCKET_OK = "ok"
BUCKET_NO_RECENT_MOVEMENT = "no_recent_movement"
BUCKET_NOT_ENOUGH_DATA = "not_enough_data"

ALL_BUCKETS = (BUCKET_CRITICAL, BUCKET_WATCH, BUCKET_NO_RECENT_MOVEMENT, BUCKET_NOT_ENOUGH_DATA, BUCKET_OK)


def bucket_for_item(item_plan: dict[str, Any]) -> str:
    """One of the task's own five named buckets (critical / watch / ok /
    no recent movement / not enough data), as a single mutually-exclusive
    classification for REPORTING — `item_plan["status"]`/
    `["movement_classification"]`/`["confidence"]` stay the authoritative,
    independent fields on the item itself; this is only a priority
    ordering over them for a human-readable bucket count. OUT_OF_STOCK is
    folded into "critical" (zero stock is never merely a "watch" item).
    Checked in this priority order because a genuinely out-of-stock/
    critical item takes precedence for reporting purposes even if it also
    happens to have had no recent movement or thin sales history."""
    if item_plan["status"] in (STATUS_OUT_OF_STOCK, STATUS_CRITICAL):
        return BUCKET_CRITICAL
    if item_plan["status"] == STATUS_WATCH:
        return BUCKET_WATCH
    if item_plan.get("movement_classification") == NO_RECENT_MOVEMENT:
        return BUCKET_NO_RECENT_MOVEMENT
    if item_plan.get("confidence") == CONFIDENCE_NOT_AVAILABLE:
        return BUCKET_NOT_ENOUGH_DATA
    return BUCKET_OK


def summarize_buckets(plans: list[dict[str, Any]]) -> dict[str, int]:
    counts = {b: 0 for b in ALL_BUCKETS}
    for plan in plans:
        counts[bucket_for_item(plan)] += 1
    return counts


def build_smart_stock_plan(
    stock_item_current_records: list[dict[str, Any]],
    stock_item_master_records: list[dict[str, Any]],
    sales_detail_rows: list[dict[str, Any]],
    as_of_date: str | None,
    lead_time_overrides: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Pure function. `as_of_date` should be the real Tally data-as-of date
    (`agent_core.tally_history.data_as_of.get_tally_data_as_of_date()`) —
    never today's date, since the window computed here must line up with
    when the sales data actually stops, not with wall-clock "today"."""
    if as_of_date is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no Tally data-as-of date available", "items": []}

    as_of = _parse_date(as_of_date)
    if as_of is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": f"unparseable as_of_date {as_of_date!r}", "items": []}

    overrides = lead_time_overrides or {}
    summary = build_stock_summary(stock_item_current_records, stock_item_master_records)
    physical_items = [i for i in summary["items"] if not i["is_service_item"]]

    rows_by_item: dict[str, list[dict[str, Any]]] = {}
    for row in sales_detail_rows:
        rows_by_item.setdefault(row.get("stock_item_name"), []).append(row)

    plans: list[dict[str, Any]] = []
    for item in physical_items:
        name = item["product_name"]
        lead_time_days = overrides.get(name, DEFAULT_LEAD_TIME_DAYS)
        plan = compute_item_stock_plan(
            item_name=name,
            current_stock=item["current_stock"],
            sales_detail_rows_for_item=rows_by_item.get(name, []),
            as_of_date=as_of,
            lead_time_days=lead_time_days,
            lead_time_is_default=name not in overrides,
        )
        plans.append(plan)

    return {
        "status": "OK",
        "data_as_of": as_of_date,
        "service_item_count_excluded": summary["service_item_count"],
        "items": plans,
        "watch_count": sum(1 for p in plans if p["status"] == STATUS_WATCH),
        "critical_count": sum(1 for p in plans if p["status"] == STATUS_CRITICAL),
        "out_of_stock_count": sum(1 for p in plans if p["status"] == STATUS_OUT_OF_STOCK),
        "bucket_counts": summarize_buckets(plans),
    }


def load_lead_time_overrides(path: str | None = None) -> dict[str, int]:
    """Reads the small, reviewable owner-editable override file. Missing/
    empty/corrupt file -> {} (every item falls back to the documented
    default), never an exception reaching a caller."""
    import json
    from pathlib import Path

    p = Path(path) if path else Path(__file__).resolve().parents[2] / "reference" / "stock_lead_time_overrides.json"
    if not p.exists():
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): int(v) for k, v in data.items() if isinstance(v, (int, float))}


def build_smart_stock_plan_from_store(override_path: str | None = None) -> dict[str, Any]:
    """Real-store-backed convenience wrapper. md/desk4 callers only — see
    fastapi_service/routers/smart_stock.py for the role gate (this function
    itself does no authorization; it is not directly reachable from a
    request)."""
    from agent_core.analytics_store.loaders import load_sales_detail_lines
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    sales_rows, _ = load_sales_detail_lines()
    as_of_date = get_tally_data_as_of_date()
    overrides = load_lead_time_overrides(override_path)

    return build_smart_stock_plan(
        store.list_all("stock_item_current"),
        store.list_all("stock_item_master"),
        sales_rows,
        as_of_date,
        overrides,
    )
