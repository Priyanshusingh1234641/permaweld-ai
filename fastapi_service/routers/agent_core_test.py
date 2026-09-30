"""Manual test API for the new agent_core agents (Phase 2: FinancialAgent,
BusinessMonitoringAgent; Phase 3: InventoryAgent, OutstandingAgent; Phase 4:
SalesIntelligenceAgent, ForecastingAgent).

READ ONLY. All six agents are confirmed read-only — see each agent's module
docstring — and none write to any business data file.

Role permission note: FastAPI has no user-level auth of its own in this
codebase (see PHASE1_ARCHITECTURE_VERIFICATION.md) — all role authorization
happens in Express, which is why every other router in this service trusts
the shared-secret middleware alone. This router additionally re-checks the
caller's role against the agent registry's own permission table (the same
`role` pattern already used by alerts.py's notification endpoints, which
also receive `role` as an explicit parameter from Express) as defense in
depth, so a bug in Express's route-level requireRole() wouldn't silently
let a lower-privilege role execute a higher-privilege agent through this
path.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


class FinancialTestRequest(BaseModel):
    role: str
    capabilities: Optional[list[str]] = None
    year: Optional[str] = None


class MonitoringTestRequest(BaseModel):
    role: str
    signals: Optional[list[str]] = None


class InventoryTestRequest(BaseModel):
    role: str
    modes: Optional[list[str]] = None


class OutstandingTestRequest(BaseModel):
    role: str
    capabilities: Optional[list[str]] = None


class SalesTestRequest(BaseModel):
    role: str
    capabilities: Optional[list[str]] = None


class ForecastingTestRequest(BaseModel):
    role: str
    capabilities: Optional[list[str]] = None


def _dispatch(agent_id: str, role: str, input_data: dict[str, Any]) -> dict[str, Any]:
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.registry.agent_registry import get_registry
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log

    registry = register_phase2_agents(get_registry())  # idempotent — safe to call every request
    if not registry.is_permitted(agent_id, role):
        raise HTTPException(status_code=403, detail=f"Role '{role}' is not permitted to run '{agent_id}'")

    dispatcher = AgentDispatcher(registry)
    context = AgentContext(trigger="manual", user_role=role, input_data=input_data)
    result = dispatcher.dispatch_one(agent_id, context)

    # Connects Phase 1's AgentActivityLog (Part 7) — logged, not silently dropped.
    log = build_activity_log(
        agent_name=agent_id,
        trigger="manual_test_api",
        context_summary=str({k: v for k, v in input_data.items() if v is not None}),
        result=result,
    )
    try:
        persist_activity_log(log)
    except OSError:
        pass  # logging must never break the actual response

    return result.to_dict()


@router.post("/test/financial")
def test_financial(body: FinancialTestRequest):
    return _dispatch(
        "financial_agent",
        body.role,
        {"capabilities": body.capabilities, "year": body.year},
    )


@router.post("/test/business-monitoring")
def test_business_monitoring(body: MonitoringTestRequest):
    return _dispatch(
        "business_monitoring_agent",
        body.role,
        {"signals": body.signals},
    )


@router.post("/test/inventory")
def test_inventory(body: InventoryTestRequest):
    return _dispatch(
        "inventory_agent",
        body.role,
        {"modes": body.modes},
    )


@router.post("/test/outstanding")
def test_outstanding(body: OutstandingTestRequest):
    return _dispatch(
        "outstanding_agent",
        body.role,
        {"capabilities": body.capabilities},
    )


@router.post("/test/sales")
def test_sales(body: SalesTestRequest):
    return _dispatch(
        "sales_intelligence_agent",
        body.role,
        {"capabilities": body.capabilities},
    )


@router.post("/test/forecasting")
def test_forecasting(body: ForecastingTestRequest):
    return _dispatch(
        "forecasting_agent",
        body.role,
        {"capabilities": body.capabilities},
    )


# ======================================================================
# Smart Features Phase 1 — Daily Business Intelligence summary.
#
# Composes 4 already-registered, already-verified agents
# (SalesIntelligenceAgent, OutstandingAgent, InventoryAgent,
# BusinessMonitoringAgent) into one read-only response using the exact same
# _dispatch() helper every single-agent endpoint above already uses — no new
# agent logic, no parallel calculation of any business figure. See
# SMART_FEATURES_ARCHITECTURE_AUDIT.md and
# DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md for the full design rationale,
# including why BusinessMonitoringAgent's own "outstanding" and "inventory"
# signals are deliberately NOT requested here (they would put a second,
# independently-computed figure for a number OutstandingAgent/InventoryAgent
# already show once, authoritatively).
#
# md-only — matches INTELLIGENCE_ROLES (next-app/lib/domain/roles.ts), the
# same gate every other Daily Intelligence / Forecasting / Predictions /
# Analytics page already uses. Not a new permission — reused as-is.
# ======================================================================


class DailySummaryRequest(BaseModel):
    role: str


@router.post("/daily-summary")
def daily_summary(body: DailySummaryRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="Daily Business Intelligence is available to the 'md' role only")

    from services.daily_summary import build_daily_briefing, build_recommendation_feed, compute_most_recent_sales_day
    from agent_core.agents._shared_inventory_data import stock_sqlite_freshness_warning
    from agent_core.operations.automation_status import get_automation_status

    sales = _dispatch(
        "sales_intelligence_agent",
        body.role,
        {"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]},
    )
    sales["most_recent_day"] = compute_most_recent_sales_day()

    outstanding = _dispatch(
        "outstanding_agent",
        body.role,
        {
            "capabilities": [
                "TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS",
                "RISK_ANALYSIS", "COLLECTION_PRIORITY", "TREND_ANALYSIS",
            ]
        },
    )

    stock = _dispatch("inventory_agent", body.role, {"modes": ["SUMMARY", "LOW_STOCK"]})
    # Only ever the stale SQLite stock-VALUE freshness check — this does NOT
    # cover the live Excel current_stock source, which has no freshness
    # check anywhere in this codebase (see SMART_STOCK_DATA_AUDIT.md §8,
    # corrected during this phase). Labeled explicitly so the frontend never
    # implies this covers the live stock figures shown alongside it.
    try:
        stock["stock_value_sqlite_freshness_warning"] = stock_sqlite_freshness_warning()
    except Exception as exc:  # noqa: BLE001
        stock["stock_value_sqlite_freshness_warning"] = None
        stock.setdefault("errors", []).append(f"stock_value_sqlite_freshness_warning: {exc}")

    risks = _dispatch(
        "business_monitoring_agent",
        body.role,
        {"signals": ["revenue", "inventory_risk", "outstanding_risk", "sales_risk", "forecast_risk"]},
    )

    try:
        automation_status = get_automation_status()
    except Exception as exc:  # noqa: BLE001
        automation_status = {"status": "DATA_NOT_AVAILABLE", "error": str(exc)}

    briefing = build_daily_briefing(sales, outstanding, stock, risks)
    recommendation_feed = build_recommendation_feed(sales, outstanding, stock, risks)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "role": body.role,
        "sales": sales,
        "outstanding": outstanding,
        "stock": stock,
        "risks": risks,
        "automation_status": automation_status,
        "briefing": briefing,
        "recommendation_feed": recommendation_feed,
        "data_authority_note": (
            "Outstanding total is shown exactly once, from the authoritative "
            "smart_accounts.calculate_outstanding_analysis() pipeline via "
            "OutstandingAgent. No other outstanding figure (SQLite outstanding "
            "table, Predictions Cash Flow, Working Capital) is fetched or "
            "merged into this response."
        ),
    }


# ======================================================================
# Phase 5 — event / multi-agent workflow test endpoints (Part 11)
#
# Mounted under the same /agent-core-test prefix as everything above
# (main.py: app.include_router(agent_core_test.router,
# prefix="/agent-core-test")) rather than a second top-level "/agent-core"
# prefix, for consistency with the existing convention — the Phase 5 spec's
# suggested paths ("/agent-core/events/test", "/agent-core/workflow/test")
# were examples, not a literal requirement.
#
# Both endpoints are READ ONLY: /events/test only constructs, validates,
# and dedup-checks an AutomationEvent — it never dispatches any agent.
# /workflow/test runs the real MultiAgentOrchestrator, which itself only
# ever calls the confirmed-read-only agents (see
# agent_core/orchestration/multi_agent_orchestrator.py's own docstring for
# the "MUST NOT modify business data" guarantee). Gated to `md` only —
# these coordinate every agent in the registry, a broader surface than any
# single-agent test endpoint above.
# ======================================================================


class EventTestRequest(BaseModel):
    role: str
    domain_event_type: str
    trigger_type: Optional[str] = "test_trigger"
    source: Optional[str] = "manual_test_api"
    payload: Optional[dict[str, Any]] = None


class WorkflowTestRequest(BaseModel):
    role: str
    domain_event_type: Optional[str] = None
    trigger_type: Optional[str] = "test_trigger"
    source: Optional[str] = "manual_test_api"
    payload: Optional[dict[str, Any]] = None
    agents: Optional[list[str]] = None  # required for generic event types (manual/scheduled/test)


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"Role '{role}' is not permitted to run multi-agent workflows (md only)")


def _build_event(domain_event_type: Optional[str], trigger_type: str, source: str, payload: Optional[dict], agents: Optional[list[str]] = None):
    from agent_core.automation.automation_event import AutomationEvent
    from agent_core.automation.event_types import EventType
    from agent_core.automation.trigger_types import TriggerType

    try:
        trigger = TriggerType(trigger_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown trigger_type: {trigger_type}")

    domain_type = None
    if domain_event_type:
        try:
            domain_type = EventType(domain_event_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Unknown domain_event_type: {domain_event_type}")

    event_payload = dict(payload or {})
    if agents:
        event_payload["agents"] = agents

    return AutomationEvent(
        event_type=trigger,
        domain_event_type=domain_type,
        source=source or "manual_test_api",
        payload=event_payload,
    )


def _check_rate_limit(limiter_name: str, key: str) -> None:
    """Phase 7 Part 8 — automation-action rate limiting. Raises 429 rather
    than silently dropping the request, same "fail with a clear status, not
    a silent no-op" convention every other guard in this router follows."""
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    check = get_rate_limiter_registry().check(limiter_name, key)
    if not check.allowed:
        raise HTTPException(
            status_code=429,
            detail={"error": f"rate limit exceeded for {limiter_name}", **check.to_dict()},
        )


@router.post("/events/test")
def events_test(body: EventTestRequest):
    """Constructs, validates, and dedup-checks an event. Does NOT dispatch
    any agent — pure event-layer testing."""
    _require_md(body.role)
    _check_rate_limit("event_ingestion", body.role)
    from agent_core.automation.event_deduplication import get_deduplicator

    event = _build_event(body.domain_event_type, body.trigger_type, body.source, body.payload)
    errors = event.validate()
    dedup_check = get_deduplicator().check(event)
    return {
        "event": event.to_dict(),
        "valid": not errors,
        "validation_errors": errors,
        "deduplication": dedup_check,
    }


@router.post("/workflow/test")
def workflow_test(body: WorkflowTestRequest):
    """Runs the real MultiAgentOrchestrator end to end. READ ONLY with
    respect to business data — see module-level comment above. Phase 6
    addition: if the run produces an `approval_candidate`, it is registered
    into the Human Approval Engine (`agent_core/approval/`) so it becomes
    reviewable via `/agent-core/approvals/*` — this only touches the new,
    in-memory, non-business approval store (see that package's own
    "MUST NOT execute anything" guarantee), so it does not change this
    endpoint's read-only-with-respect-to-business-data status. Phase 7
    addition: rate-limited (Part 8); dispatches through
    ReliableAgentDispatcher wired to the process-wide circuit-breaker/
    failure-tracker singletons (Part 4/6) so Automation Status
    (/agent-core/operations/automation-status) reflects real live-traffic
    state, not a fresh-per-call one; the orchestrator itself checks the
    kill switch (Part 7) before doing anything else."""
    _require_md(body.role)
    _check_rate_limit("workflow_trigger", body.role)
    from agent_core.automation.event_deduplication import get_deduplicator
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.registry.agent_registry import get_registry
    from agent_core.operations.circuit_breaker import get_circuit_breaker_registry
    from agent_core.operations.failure_tracker import get_failure_tracker
    from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher
    from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
    from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log
    from agent_core.integrations.scheduled_test_mode import _workflow_result_as_agent_result
    from agent_core.approval.approval_engine import get_approval_engine, MaterialChangeRequiresNewCandidateError

    registry = register_phase2_agents(get_registry())
    event = _build_event(body.domain_event_type, body.trigger_type, body.source, body.payload, body.agents)

    dedup = get_deduplicator()
    dedup_check = dedup.check(event)
    dedup.record(event)

    dispatcher = ReliableAgentDispatcher(
        registry,
        breaker_registry=get_circuit_breaker_registry(),
        failure_tracker=get_failure_tracker(),
        workflow_id=event.event_id,
    )
    orchestrator = MultiAgentOrchestrator(registry, dispatcher=dispatcher)
    result = orchestrator.run(event)
    result["deduplication"] = dedup_check

    if result.get("approval_candidate"):
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        candidate_dict = result["approval_candidate"]
        candidate = ApprovalCandidate(
            event_id=candidate_dict["event_id"],
            recommended_action=candidate_dict["recommended_action"],
            risk_level=RiskCategory(candidate_dict["risk_level"]),
            reason=candidate_dict["reason"],
            supporting_agents=candidate_dict["supporting_agents"],
            candidate_id=candidate_dict["candidate_id"],
        )
        try:
            approval_record = get_approval_engine().create(candidate, data_quality=result["insight"].get("data_quality"))
            result["approval_record"] = approval_record.to_dict()
        except MaterialChangeRequiresNewCandidateError as exc:
            result["approval_record_error"] = str(exc)

    log = build_activity_log(
        agent_name="multi_agent_orchestrator",
        trigger="workflow_test_api",
        context_summary=str({"domain_event_type": body.domain_event_type, "agents": result.get("agent_ids")}),
        result=_workflow_result_as_agent_result(result),
    )
    try:
        persist_activity_log(log)
    except OSError:
        pass

    return result
