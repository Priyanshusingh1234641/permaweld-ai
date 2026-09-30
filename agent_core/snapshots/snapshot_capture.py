"""Daily Snapshot Capture — Smart Features Phase 2.

Builds one DailySnapshot record per real calendar date, storing ONLY a
small, verified subset of business metrics — never a raw Excel dump —
by reusing the exact same agents Phase 1's daily_summary.py already
dispatches (OutstandingAgent, InventoryAgent) and the exact same shared
sales accessor (agent_core.agents._shared_sales_data.most_recent_recorded_day,
moved there from fastapi_service/services/daily_summary.py during this
phase so this module can call it without agent_core depending on
fastapi_service). See DAILY_SNAPSHOT_DATA_MODEL.md for the full
field-by-field source audit and rationale.

READ ONLY with respect to business data: this module never writes to any
Excel file or business record, and never sends a message or triggers a
financial action of any kind. Its only write is an upsert into its own
isolated data/agent_reports/daily_snapshots.json file (see
daily_snapshot_store.py).

Data Authority: outstanding is captured ONLY via OutstandingAgent's
TOTAL_OUTSTANDING capability (smart_accounts.calculate_outstanding_analysis(),
the sole authoritative pipeline). BusinessMonitoringAgent's own
independently-computed "outstanding" signal, the SQLite `outstanding`
table, and any billing-register-derived figure are never read by this
module — see DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md and
DAILY_SNAPSHOT_DATA_MODEL.md for why.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.snapshots.daily_snapshot_store import DailySnapshotStore, get_snapshot_store


class UnauthorizedSnapshotCaptureError(Exception):
    pass


def _dispatch(registry, agent_id: str, role: str, input_data: dict[str, Any]) -> dict[str, Any]:
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.base.agent_context import AgentContext

    dispatcher = AgentDispatcher(registry)
    context = AgentContext(trigger="daily_snapshot", user_role=role, input_data=input_data)
    return dispatcher.dispatch_one(agent_id, context).to_dict()


def _sales_section() -> dict[str, Any]:
    from agent_core.agents._shared_sales_data import most_recent_recorded_day

    day = most_recent_recorded_day()
    source = "utils/sales_loader.py via agent_core._shared_sales_data (authoritative sales register)"
    if day.get("data_quality") != "real":
        return {"status": "DATA_NOT_AVAILABLE", "source": source}
    return {
        "data_quality": "real",
        "source": source,
        "most_recent_recorded_date": day.get("date"),
        "most_recent_recorded_revenue": day.get("revenue"),
        "most_recent_recorded_transaction_count": day.get("transaction_count"),
        "is_today": day.get("is_today"),
        "freshness_warning": day.get("freshness_warning"),
    }


def _outstanding_section(outstanding_result: dict[str, Any]) -> dict[str, Any]:
    data = (outstanding_result.get("data") or {}).get("total_outstanding") or {}
    source = "smart_accounts.calculate_outstanding_analysis() via OutstandingAgent (authoritative)"
    if data.get("data_quality") != "real":
        return {"status": "DATA_NOT_AVAILABLE", "source": source}
    return {
        "data_quality": "real",
        "source": source,
        "total_outstanding": data.get("total_outstanding"),
        "overdue_count": data.get("overdue_count"),
    }


def _inventory_section(inventory_result: dict[str, Any]) -> dict[str, Any]:
    data = (inventory_result.get("data") or {}).get("summary") or {}
    source = "utils/stock_loader.get_stock_summary() via InventoryAgent"
    if data.get("data_quality") != "real":
        return {"status": "DATA_NOT_AVAILABLE", "source": source}

    # Smart Features Phase 4 addition — a compact product_name -> current_stock
    # map, reused by agent_core.stock_intelligence.stock_comparison for
    # genuine per-product historical comparison. Additive only: existing
    # fields (total_products/low_stock/out_of_stock) are unchanged, and a
    # failure here degrades to simply omitting per_product_stock rather than
    # failing the whole snapshot (an older snapshot without this field is
    # handled explicitly as DATA_NOT_AVAILABLE by the Phase 4 comparison
    # code, never assumed to be zero or merged with newer data).
    per_product_stock: dict[str, float] | None = None
    try:
        from agent_core.stock_intelligence.product_intelligence import build_product_table

        per_product_stock = {
            p["product"]: p["current_stock"]
            for p in build_product_table()
            if p.get("current_stock") is not None
        }
    except Exception:  # noqa: BLE001 — snapshot capture must never fail because of this addition
        per_product_stock = None

    section: dict[str, Any] = {
        "data_quality": "real",
        "source": source,
        "total_products": data.get("total_products"),
        "low_stock": data.get("low_stock"),
        "out_of_stock": data.get("out_of_stock"),
    }
    if per_product_stock is not None:
        section["per_product_stock"] = per_product_stock
    return section


def capture_daily_snapshot(
    role: str = "md",
    snapshot_date: str | None = None,
    triggered_by: str = "manual",
    store: DailySnapshotStore | None = None,
) -> dict[str, Any]:
    """Captures (or re-captures) one DailySnapshot for `snapshot_date`
    (defaults to today, server-local date — the same convention
    most_recent_recorded_day() already uses).

    Idempotent by construction: calling this twice for the same date never
    creates two records — see DailySnapshotStore.upsert()'s docstring for
    exactly which fields are preserved vs. replaced on a re-capture.
    """
    if role != "md":
        raise UnauthorizedSnapshotCaptureError(f"role {role!r} is not authorized to capture daily snapshots (md only)")

    store = store or get_snapshot_store()
    date_key = snapshot_date or datetime.now().date().isoformat()
    captured_at = datetime.now(timezone.utc).isoformat()

    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())

    errors: list[str] = []
    outstanding_result = _dispatch(registry, "outstanding_agent", role, {"capabilities": ["TOTAL_OUTSTANDING"]})
    errors.extend(outstanding_result.get("errors") or [])
    inventory_result = _dispatch(registry, "inventory_agent", role, {"modes": ["SUMMARY"]})
    errors.extend(inventory_result.get("errors") or [])

    snapshot = {
        "snapshot_date": date_key,
        "captured_at": captured_at,
        "sales": _sales_section(),
        "outstanding": _outstanding_section(outstanding_result),
        "inventory": _inventory_section(inventory_result),
        "metadata": {
            "triggered_by": triggered_by,
            "captured_by_role": role,
            "agent_errors": errors,
        },
    }
    return store.upsert(snapshot)
