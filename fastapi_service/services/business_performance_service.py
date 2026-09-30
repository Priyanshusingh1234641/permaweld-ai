"""Business Performance Intelligence & Executive Decision Support — Phase 60.

Lives in fastapi_service (not agent_core), mirroring
fastapi_service/services/quotation_followup_service.py and
fastapi_service/services/collection_intelligence_service.py exactly: this
is where cross-cutting composition across multiple fastapi_service-layer
services happens (quotation_followup, collection_intelligence,
stock_intelligence), plus the Kill Switch for task creation.
agent_core.business_performance.* itself stays free of any fastapi_service
import (it only ever talks to sales_intelligence_agent, an agent_core-only
dependency).

md-only throughout — matches agent_core.business_intelligence.service and
agent_core.action_center.service's own existing ALLOWED_ROLES exactly, the
real gate every insight/action this phase touches already uses.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md"})


def _require_md(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def _quotation_pipeline_summary() -> dict[str, Any]:
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store
    from agent_core.quotation_followup.followup_engine import build_followup_dashboard
    from agent_core.quotation_followup.followup_task_store import get_followup_task_store
    from agent_core.quotation_followup.quotation_status_store import CONVERTED, get_quotation_status_store
    from agent_core.quotation_followup.report_date import today_ist

    config = get_followup_config_store().get()
    status_store = get_quotation_status_store()
    dashboard = build_followup_dashboard(config, today_ist(), status_store, get_followup_task_store())
    converted = sum(1 for r in status_store.list_all() if r.status == CONVERTED)

    return {
        "generated_for_date": dashboard["generated_for_date"],
        "total_active": dashboard["total_active_quotations"],
        "pending": len(dashboard["pending"]),
        "nearing_expiry": len(dashboard["nearing_expiry"]),
        "expired_unresolved": len(dashboard["expired_unresolved"]),
        "accepted_awaiting_conversion": len(dashboard["accepted_awaiting_conversion"]),
        "converted": converted,
        "source_modules": ["quotation_followup.followup_engine"],
    }


def _collection_status_summary(role: str) -> dict[str, Any]:
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence
    from agent_core.quotation_followup.followup_task_store import COLLECTION_TASK, get_followup_task_store

    outstanding = get_current_outstanding_intelligence(role)
    task_store = get_followup_task_store()
    open_collection_tasks = sum(
        1 for t in task_store.list_all() if t.task_type == COLLECTION_TASK and t.status in ("PENDING", "POSTPONED")
    )
    return {
        "number_of_customers_with_outstanding": outstanding.get("number_of_customers_with_outstanding"),
        "daily_status": outstanding.get("daily_status"),
        "open_collection_tasks": open_collection_tasks,
        "source_modules": ["outstanding_intelligence_service", "quotation_followup.followup_task_store (collection tasks)"],
    }


def _stock_position_summary(role: str) -> dict[str, Any]:
    from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence

    result = get_current_stock_intelligence(role=role)
    alerts = result.get("alerts") or []
    return {
        "status": result.get("status"),
        "alert_count": len(alerts),
        "health_summary": result.get("health_summary"),
        "source_modules": ["stock_intelligence_service"],
    }


def _gross_margin_summary(role: str) -> dict[str, Any]:
    """Section 2: 'Verified gross margin, only if reliable cost data
    exists.' No reliable cost/expense data exists anywhere in this
    codebase — FinancialAgent's own gross_margin_analysis is tagged
    data_quality='estimated' (a fixed-percentage formula, not real
    records). Surfaced honestly labeled ESTIMATED, never presented as
    verified."""
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(trigger="business_performance", user_role=role, input_data={"capabilities": ["gross_margin_analysis"]})
    result = dispatcher.dispatch_one("financial_agent", context).to_dict()
    margin = (result.get("data") or {}).get("gross_margin_analysis") or {}

    if margin.get("data_quality") != "estimated":
        return {
            "status": "NOT_AVAILABLE",
            "display_value": "NOT AVAILABLE",
            "reason": "No reliable cost data exists in this codebase to compute a real gross margin.",
        }
    return {
        "status": "ESTIMATED",
        "display_value": f"{margin.get('gp_margin'):.1f}% (ESTIMATED)" if isinstance(margin.get("gp_margin"), (int, float)) else "NOT AVAILABLE",
        "gross_profit": margin.get("gross_profit"),
        "gp_margin_pct": margin.get("gp_margin"),
        "caveat": margin.get("caveat"),
        "source_modules": ["financial_agent (gross_margin_analysis, estimated)"],
    }


def _freshness_summary() -> dict[str, str]:
    from agent_core.data_ingestion.freshness import get_source_status_store

    store = get_source_status_store()
    return {r.source_id: r.status for r in store.list_all()}


def get_overview(role: str) -> dict[str, Any]:
    _require_md(role, "view the Business Performance Intelligence overview")
    from agent_core.business_performance.driver_analysis import compute_sales_drivers
    from agent_core.business_performance.period_comparison import compute_sales_period_comparison
    from agent_core.quotation_followup.report_date import today_ist

    sales = compute_sales_period_comparison(role)
    drivers = compute_sales_drivers(role, comparison=sales)
    pipeline = _quotation_pipeline_summary()
    collection = _collection_status_summary(role)
    stock = _stock_position_summary(role)
    margin = _gross_margin_summary(role)
    freshness = _freshness_summary()

    limitations = [
        "Gross margin is an estimated (fixed-percentage) figure, not from real cost/expense records — never a confirmed profitability figure.",
        "Sales period comparison and product/customer driver analysis compare fiscal years, not arbitrary calendar periods — see compared_years.",
        "Driver analysis shows correlation (which customers/products the change is attributable to), never causation (why it changed).",
    ]
    if sales.get("status") != "AVAILABLE":
        limitations.append(f"Sales period comparison unavailable: {sales.get('reason')}")
    if drivers.get("status") != "AVAILABLE":
        limitations.append(f"Driver analysis unavailable: {drivers.get('reason')}")

    return {
        "generated_at": today_ist().isoformat(),
        "sales": sales,
        "drivers": drivers,
        "quotation_pipeline": pipeline,
        "collection_status": collection,
        "stock_position": stock,
        "gross_margin": margin,
        "freshness": freshness,
        "limitations": limitations,
        "data_authority_note": (
            "Every figure above is read unchanged from an existing, already-tested module "
            "(sales_intelligence_agent, outstanding_intelligence_service, stock_intelligence_service, "
            "quotation_followup.followup_engine, financial_agent, data_ingestion.freshness) — this phase "
            "computes no business figure of its own except the customer-level revenue decomposition in "
            "driver_analysis, which itself only aggregates real transaction rows."
        ),
    }


def get_report_pdf(role: str) -> bytes:
    _require_md(role, "generate the executive summary report")
    from agent_core.business_performance.executive_pdf import ExecutiveSummaryPDF
    from agent_core.quotation_followup.report_date import today_ist

    overview = get_overview(role)
    generated_at_display = today_ist().strftime("%d %b %Y")
    return ExecutiveSummaryPDF().generate_executive_summary(overview, generated_at_display)


def list_performance_tasks(role: str) -> dict[str, Any]:
    _require_md(role, "view performance follow-up tasks")
    from agent_core.quotation_followup.followup_task_store import PERFORMANCE_TASK, get_followup_task_store

    tasks = [t for t in get_followup_task_store().list_all() if t.task_type == PERFORMANCE_TASK]
    return {"tasks": [t.to_dict() for t in tasks]}


def create_performance_task(
    *, role: str, username: str, subject: str, related_reference: str | None, related_amount: float | None,
    assigned_to: str, due_date: str, priority: str, reason: str, notes: str,
) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import PERFORMANCE_TASK, get_followup_task_store

    task = get_followup_task_store().create_task(
        quote_no=None, customer_name=subject, customer_key=None, assigned_to=assigned_to,
        due_date=due_date, priority=priority, reason=reason, notes=notes, requires_external_contact=False,
        username=username, role=role, source="manual", task_type=PERFORMANCE_TASK,
        related_reference=related_reference, related_amount=related_amount,
    )
    return task.to_dict()


def update_performance_task(task_id: str, role: str, username: str, **changes: Any) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import PERFORMANCE_TASK, get_followup_task_store

    store = get_followup_task_store()
    existing = store.get(task_id)
    if existing is None or existing.task_type != PERFORMANCE_TASK:
        raise KeyError(f"Unknown performance task: {task_id}")
    task = store.update_task(task_id, username, role, **changes)
    return task.to_dict()
