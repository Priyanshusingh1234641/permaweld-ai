"""Historical Comparison — Smart Features Phase 2.

Compares the two most recent DailySnapshot records that actually exist —
never "today vs yesterday" by calendar assumption, since a day can be
skipped (see DailySnapshotStore.get_latest_two()'s docstring). Every
comparison is computed only from values already present in two real,
already-captured snapshots — nothing here re-derives a business figure or
estimates a missing one.
"""
from __future__ import annotations

from typing import Any

from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore, get_snapshot_store

UNAVAILABLE = {"status": "DATA_NOT_AVAILABLE"}


def _section(snapshot: dict[str, Any] | None, key: str) -> dict[str, Any]:
    if not snapshot:
        return {}
    section = snapshot.get(key)
    return section if isinstance(section, dict) else {}


def _real_value(section: dict[str, Any], field: str) -> Any:
    if section.get("data_quality") != "real":
        return None
    return section.get(field)


def _compare_numeric(current: Any, previous: Any, previous_date: str | None) -> dict[str, Any]:
    if current is None or previous is None:
        return dict(UNAVAILABLE)
    absolute_change = current - previous
    percentage_change = round((absolute_change / previous) * 100, 2) if previous not in (0, None) else None
    return {
        "status": "AVAILABLE",
        "current_value": current,
        "previous_value": previous,
        "absolute_change": round(absolute_change, 2) if isinstance(absolute_change, float) else absolute_change,
        "percentage_change": percentage_change,
        "previous_snapshot_date": previous_date,
    }


def _compare_sales(latest_sales: dict[str, Any], previous_sales: dict[str, Any], previous_date: str | None) -> dict[str, Any]:
    """Sales needs one extra guard the other metrics don't: it reports the
    *most recent recorded day's* revenue, not "today's" revenue. If that
    recorded day hasn't advanced between the two snapshots (the sales
    register wasn't updated in between), a naive value comparison would
    show a fabricated "zero change" — really it means "no new sales data
    to compare at all," which must be disclosed honestly instead."""
    latest_date = _real_value(latest_sales, "most_recent_recorded_date")
    prev_recorded_date = _real_value(previous_sales, "most_recent_recorded_date")
    if latest_date is None or prev_recorded_date is None:
        return dict(UNAVAILABLE)
    if latest_date == prev_recorded_date:
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": (
                f"The sales register's most recent recorded day ({latest_date}) has not "
                "advanced since the previous snapshot — no new sales data exists to compare."
            ),
        }
    return _compare_numeric(
        _real_value(latest_sales, "most_recent_recorded_revenue"),
        _real_value(previous_sales, "most_recent_recorded_revenue"),
        previous_date,
    )


def build_daily_comparison(store: DailySnapshotStore | None = None) -> dict[str, Any]:
    store = store or get_snapshot_store()
    latest, previous = store.get_latest_two()

    if latest is None:
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "No daily snapshot has been captured yet.",
            "latest_snapshot_date": None,
            "previous_snapshot_date": None,
            "comparisons": {
                "outstanding": dict(UNAVAILABLE),
                "sales": dict(UNAVAILABLE),
                "low_stock": dict(UNAVAILABLE),
                "out_of_stock": dict(UNAVAILABLE),
            },
        }

    if previous is None:
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "Only one snapshot exists — a historical comparison requires at least two.",
            "latest_snapshot_date": latest["snapshot_date"],
            "previous_snapshot_date": None,
            "comparisons": {
                "outstanding": dict(UNAVAILABLE),
                "sales": dict(UNAVAILABLE),
                "low_stock": dict(UNAVAILABLE),
                "out_of_stock": dict(UNAVAILABLE),
            },
        }

    prev_date = previous["snapshot_date"]
    latest_outstanding, previous_outstanding = _section(latest, "outstanding"), _section(previous, "outstanding")
    latest_sales, previous_sales = _section(latest, "sales"), _section(previous, "sales")
    latest_inventory, previous_inventory = _section(latest, "inventory"), _section(previous, "inventory")

    comparisons = {
        "outstanding": _compare_numeric(
            _real_value(latest_outstanding, "total_outstanding"),
            _real_value(previous_outstanding, "total_outstanding"),
            prev_date,
        ),
        "sales": _compare_sales(latest_sales, previous_sales, prev_date),
        "low_stock": _compare_numeric(
            _real_value(latest_inventory, "low_stock"),
            _real_value(previous_inventory, "low_stock"),
            prev_date,
        ),
        "out_of_stock": _compare_numeric(
            _real_value(latest_inventory, "out_of_stock"),
            _real_value(previous_inventory, "out_of_stock"),
            prev_date,
        ),
    }

    return {
        "status": "AVAILABLE",
        "latest_snapshot_date": latest["snapshot_date"],
        "previous_snapshot_date": prev_date,
        "comparisons": comparisons,
    }
