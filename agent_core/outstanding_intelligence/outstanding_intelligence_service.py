"""Current Outstanding Intelligence — Smart Features Phase 3.

Composes OutstandingAgent (unmodified) with the per-client enrichment in
`customer_intelligence.py`, the status extraction in `outstanding_status.py`,
and the alert derivation in `outstanding_alerts.py` — all of which read from
this one dispatched OutstandingAgent result (or the identical
`smart_accounts.load_outstanding()` call OutstandingAgent itself uses). No
parallel outstanding calculation exists anywhere in this module.

md/desk3 only — mirrors OutstandingAgent's own registered permission
(agent_core/integrations/registration.py: `outstanding_agent -> md/desk3`)
and the existing Outstanding page's role gate (ACCOUNTS_ROLES). Historical
comparison (agent_core/outstanding_intelligence/outstanding_comparison.py)
remains md-only, matching Phase 2's existing snapshot endpoints — this
module does not blend the two boundaries.
"""
from __future__ import annotations

import time
from typing import Any

ALLOWED_ROLES = ("md", "desk3")

# MASTER TASK v4, Phase 9e — p95 latency fix. Measured live: this endpoint
# (the main dashboard's own Outstanding Intelligence tile) took ~200-300ms
# on EVERY request, warm or cold, because every call re-runs the full
# OutstandingAgent dispatch + build_customer_table() pipeline from
# scratch, even though smart_accounts.load_outstanding() itself is
# already process-cached (Phase 56). The underlying data (outstanding_
# data.xlsx / Tally ledger) does not change within seconds, so a short
# TTL cache here — same `time.monotonic()` idiom already used by
# agent_core/llm/conversation_context.py's CONTEXT_TTL_SECONDS — cuts
# repeated dashboard loads/polls to near-zero without changing any
# figure's source of truth. NOT a DuckDB-store fix: this module's data
# (per-client risk, aging, collection priority) is sourced from the
# Excel/Tally-ledger pipeline, not the DuckDB analytics store
# query_metric() reads — rerouting it there would change the authoritative
# source for real financial figures, out of scope for a "Fixes" phase.
_CACHE_TTL_SECONDS = 30.0
_cache: dict[str, Any] | None = None
_cache_time: float = 0.0


def reset_outstanding_intelligence_cache() -> None:
    """Test/utility helper — forces the next call to recompute."""
    global _cache, _cache_time
    _cache = None
    _cache_time = 0.0


class UnauthorizedOutstandingIntelligenceError(Exception):
    pass


def get_current_outstanding_intelligence(role: str = "md") -> dict[str, Any]:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedOutstandingIntelligenceError(
            f"role {role!r} is not permitted to access Outstanding Intelligence (md/desk3 only)"
        )

    global _cache, _cache_time
    if _cache is not None and (time.monotonic() - _cache_time) < _CACHE_TTL_SECONDS:
        return _cache

    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.outstanding_intelligence.customer_intelligence import build_customer_table
    from agent_core.outstanding_intelligence.outstanding_alerts import build_intelligence_alerts
    from agent_core.outstanding_intelligence.outstanding_status import get_daily_outstanding_status
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(
        trigger="outstanding_intelligence",
        user_role=role,
        input_data={
            "capabilities": [
                "TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS",
                "RISK_ANALYSIS", "COLLECTION_PRIORITY", "CUSTOMER_ANALYSIS", "TREND_ANALYSIS",
            ]
        },
    )
    outstanding_result = dispatcher.dispatch_one("outstanding_agent", context).to_dict()

    customers = build_customer_table()
    daily_status = get_daily_outstanding_status(outstanding_result)
    alerts = build_intelligence_alerts(outstanding_result)

    aging_analysis = (outstanding_result.get("data") or {}).get("aging_analysis") or {}
    aging_reconciled = aging_analysis.get("reconciles_with_total")
    # MASTER TASK v3 — which underlying source the numbers above actually
    # came from ("tally_ledger_level"/"excel_outstanding"/etc., see
    # OutstandingAgent._total_outstanding()'s own comment) — callers use
    # this to label freshness correctly instead of always checking
    # outstanding_data.xlsx's file mtime, which is misleading once Tally
    # is primary.
    data_source = ((outstanding_result.get("data") or {}).get("total_outstanding") or {}).get("data_source")
    # MASTER TASK v3 — multi-company fix. Dashboard/desk tiles reading
    # this need the real data-as-of date alongside data_source to show
    # it directly, without a separate call — only meaningful (non-None)
    # when the source really is Tally.
    tally_data_as_of = None
    if data_source == "tally_ledger_level":
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        tally_data_as_of = get_tally_data_as_of_date()

    result = {
        "status": outstanding_result.get("status"),
        "outstanding_agent_result": outstanding_result,
        "daily_status": daily_status,
        "customers": customers,
        "number_of_customers_with_outstanding": len(customers),
        "aging_reconciled": aging_reconciled,
        "data_source": data_source,
        "tally_data_as_of": tally_data_as_of,
        "alerts": alerts,
        "data_authority_note": (
            "Total outstanding, aging, overdue, risk, and collection priority are all "
            "sourced exclusively from OutstandingAgent's TOTAL_OUTSTANDING/AGING_ANALYSIS/"
            "OVERDUE_ANALYSIS/RISK_ANALYSIS/COLLECTION_PRIORITY capabilities "
            "(smart_accounts.calculate_outstanding_analysis(), the sole authoritative "
            "pipeline). No SQLite, ForecastingAgent, Predictions, billing-register, or "
            "BusinessMonitoringAgent outstanding figure is fetched or merged here."
        ),
    }
    _cache = result
    _cache_time = time.monotonic()
    return result
