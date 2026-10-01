"""Controlled, read-only business tools exposed to Claude — Phase 42.

Every tool here is a thin, read-only wrapper around an EXISTING,
already-tested agent_core service (or, for get_sales_intelligence, the same
AgentDispatcher/agent-registry path every other phase already uses). No
tool computes a business figure itself, writes anything, executes a Safe
Action, or touches Customer Identity, Action Center, or the Approval Engine.

Identity safety (Requirement 5): the ONLY place a customer name is ever
resolved to an identity is `_resolve_customer_identity()` below, which
calls agent_core.customer_identity.matcher.match_customer() — a read-only
classification, never a merge, never a creation. VERIFIED resolves;
MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED all return an explanatory status
instead of fabricated cross-source data. No tool ever calls
resolve_or_create_canonical_customer() (which can create records) or does
any string-similarity matching of its own.

Data minimization (Requirement 11): every tool returns a bounded,
summarized slice of what the underlying service computed — never an entire
table/DataFrame/store dump.
"""
from __future__ import annotations

from typing import Any, Callable

# ---------------------------------------------------------------------------
# Allowlist + role gating — the ONLY tools Claude may ever call, and the
# ONLY roles that may call each one. Mirrors each underlying service's own
# existing role restriction (agent_core/integrations/registration.py for
# sales/outstanding/inventory; agent_core.business_intelligence/
# tally_intelligence, which are already md-only internally) — no new
# permission policy is invented here.
# ---------------------------------------------------------------------------
TOOL_ROLE_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "get_customer_360": ("md",),
    "get_sales_intelligence": ("md", "desk1"),
    "get_outstanding_intelligence": ("md", "desk3"),
    "get_inventory_intelligence": ("md", "desk4"),
    "get_business_intelligence": ("md",),
    "get_recommendations": ("md",),
    "get_tally_intelligence": ("md",),
    "get_business_performance": ("md",),  # Phase 60 — matches business_intelligence's own md-only gate
    "get_collection_intelligence": ("md", "desk3"),  # Phase 63 — matches collection_intelligence_service's own ALLOWED_ROLES (same as outstanding)
}

ALLOWED_TOOL_NAMES = frozenset(TOOL_ROLE_REQUIREMENTS.keys())


def is_tool_allowed(tool_name: str, role: str) -> bool:
    required = TOOL_ROLE_REQUIREMENTS.get(tool_name)
    return required is not None and role in required


# ---------------------------------------------------------------------------
# Shared, safe customer-identity resolution
# ---------------------------------------------------------------------------
def _resolve_customer_identity(customer_name: str | None, canonical_customer_id: str | None, store: Any = None) -> dict[str, Any]:
    """Returns {"resolved": True, "canonical_customer_id", "display_name",
    "match_names"} for a real VERIFIED customer, or {"resolved": False,
    "status", "reason"} for anything else — MATCH_REVIEW_REQUIRED, CONFLICT,
    UNMATCHED, or MISSING_INPUT. Never fuzzy-merges, never auto-verifies,
    never creates a new identity."""
    from agent_core.customer_identity.store import get_customer_identity_store

    store = store or get_customer_identity_store()

    if canonical_customer_id:
        record = store.get_canonical(canonical_customer_id)
        if record is None:
            return {"resolved": False, "status": "UNMATCHED", "reason": f"No VERIFIED customer exists with id {canonical_customer_id!r}."}
        return {
            "resolved": True,
            "canonical_customer_id": record.canonical_customer_id,
            "display_name": record.display_name,
            "match_names": {record.normalized_customer_name, *record.aliases},
        }

    if not customer_name:
        return {"resolved": False, "status": "MISSING_INPUT", "reason": "Provide either customer_name or canonical_customer_id."}

    from agent_core.customer_identity.matcher import match_customer

    result = match_customer(customer_name, store)
    if result.status == "VERIFIED":
        record = store.get_canonical(result.canonical_customer_id)
        if record is None:  # defensive — should not happen given VERIFIED
            return {"resolved": False, "status": "UNMATCHED", "reason": f"No VERIFIED customer record found for '{customer_name}'."}
        return {
            "resolved": True,
            "canonical_customer_id": record.canonical_customer_id,
            "display_name": record.display_name,
            "match_names": {record.normalized_customer_name, *record.aliases},
        }
    if result.status == "MATCH_REVIEW_REQUIRED":
        return {
            "resolved": False,
            "status": "MATCH_REVIEW_REQUIRED",
            "reason": f"'{customer_name}' is a possible match pending MD review — identity is not yet verified, so cross-source history cannot be shown.",
        }
    if result.status == "CONFLICT":
        return {
            "resolved": False,
            "status": "CONFLICT",
            "reason": f"'{customer_name}' matches more than one plausible existing customer — ask the user for the exact customer (or a canonical_customer_id) before showing history.",
        }
    return {"resolved": False, "status": "UNMATCHED", "reason": f"No existing VERIFIED customer record matches '{customer_name}'."}


# ---------------------------------------------------------------------------
# Data freshness (Phase 63) — reuses the EXISTING Phase 55 ingestion
# freshness store (agent_core.data_ingestion.freshness) verbatim, never a
# new computation. Several tool outputs already carried freshness ad hoc
# (e.g. collection_intelligence_service.get_dashboard()'s own
# outstanding_freshness field); this gives the remaining business-data
# tools below (outstanding, sales, stock) the same honest "which source,
# how fresh" citation Claude can pass through in its answer — distinct
# from DataQualityBadge's REAL/ESTIMATED/HEURISTIC/STALE vocabulary at the
# UI layer, but reading the identical underlying record.
# ---------------------------------------------------------------------------
def _data_freshness(source_id: str) -> dict[str, Any]:
    from agent_core.data_ingestion.freshness import get_source_status_store

    record = get_source_status_store().get(source_id)
    if record is None:
        return {"source_id": source_id, "status": "NEVER_SYNCED", "last_checked_at": None, "last_successful_refresh_at": None}
    # Data minimization (Requirement 11) — only the business-relevant
    # fields; `path`/hashes are internal ingestion-pipeline detail with no
    # meaning to a business answer and are never sent to Claude.
    return {
        "source_id": record.source_id,
        "status": record.status,
        "last_checked_at": record.last_checked_at,
        "last_successful_refresh_at": record.last_successful_refresh_at,
        "last_error": record.last_error,
    }


def _dispatch_agent(agent_id: str, role: str, input_data: dict[str, Any]) -> dict[str, Any]:
    """Same AgentDispatcher/registry path every prior phase already uses
    (agent_core_test.py, agent_core.business_intelligence.service) — no new
    dispatch mechanism."""
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    if not registry.is_permitted(agent_id, role):
        return {"status": "UNAUTHORIZED", "reason": f"role {role!r} is not permitted to run {agent_id}"}
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(trigger="ai_chat", user_role=role, input_data=input_data)
    return dispatcher.dispatch_one(agent_id, context).to_dict()


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------
def tool_get_customer_360(args: dict[str, Any], role: str) -> dict[str, Any]:
    identity = _resolve_customer_identity(args.get("customer_name"), args.get("canonical_customer_id"))
    if not identity["resolved"]:
        return {"status": identity["status"], "reason": identity["reason"]}

    from agent_core.customer_identity.customer_360 import build_customer_360

    result = build_customer_360(identity["canonical_customer_id"])
    outstanding_history = result.get("outstanding_history")

    # Phase 46 Section 7 — Phase 45 documented (as a MEDIUM finding) that
    # agent_core.customer_history.profile.compute_metrics_from_timeline()
    # sets outstanding_amount from the MOST RECENT observation only
    # (outstanding[-1]), never a sum across observations — so it is not
    # always the same as a customer's current aggregate outstanding total.
    # Per this phase's explicit instruction ("avoid claiming 'current
    # total' if the underlying field is only latest observation"), this
    # attaches an explicit, unmissable caveat directly alongside the data
    # whenever more than one observation exists on file (the only case
    # where "latest" and "current total" can actually differ) — the
    # underlying calculation itself is unchanged.
    outstanding_caveat = None
    if isinstance(outstanding_history, dict):
        obs_count = outstanding_history.get("outstanding_observation_count") or 0
        if obs_count > 1:
            outstanding_caveat = (
                f"outstanding_amount is this customer's MOST RECENTLY RECORDED observation only "
                f"(of {obs_count} observations on file) - it is NOT guaranteed to be today's aggregate "
                "outstanding total. For the current authoritative outstanding position, call "
                "get_outstanding_intelligence with this customer's name."
            )

    # Bounded, summarized slice — never the full historical_activity_timeline.
    return {
        "status": result.get("status", "OBSERVED"),
        "canonical_customer_id": result.get("canonical_customer_id"),
        "identity": result.get("identity"),
        "first_seen": result.get("first_seen"),
        "last_seen": result.get("last_seen"),
        "sales_history": result.get("sales_history"),
        "outstanding_history": outstanding_history,
        "outstanding_history_caveat": outstanding_caveat,
        "quotation_history": result.get("quotation_history"),
        "products_purchased": (result.get("products_purchased") or [])[:10],
        "recent_activity": (result.get("recent_activity") or [])[:10],
        "data_completeness_note": result.get("data_completeness_note"),
        "unresolved_reviews": result.get("unresolved_reviews"),
    }


def tool_get_sales_intelligence(args: dict[str, Any], role: str) -> dict[str, Any]:
    result = _dispatch_agent("sales_intelligence_agent", role, {"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]})
    if result.get("status") == "UNAUTHORIZED":
        return result
    data = result.get("data") or {}
    return {
        "status": result.get("status"),
        "summary": result.get("summary"),
        "findings": (result.get("findings") or [])[:10],
        "recommendations": (result.get("recommendations") or [])[:5],
        "sales_summary": data.get("sales_summary"),
        "growth_analysis": data.get("growth_analysis"),
        # Phase 63 — lets the answer honestly cite how fresh the real
        # sales source is, matching the UI's own REAL/STALE vocabulary at
        # the data layer (agent_core.data_ingestion.freshness, Phase 55).
        "data_freshness": _data_freshness("sales_data.xlsx"),
    }


def tool_get_outstanding_intelligence(args: dict[str, Any], role: str) -> dict[str, Any]:
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
        UnauthorizedOutstandingIntelligenceError,
        get_current_outstanding_intelligence,
    )

    try:
        result = get_current_outstanding_intelligence(role=role)
    except UnauthorizedOutstandingIntelligenceError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}

    customer_name = args.get("customer_name")
    canonical_customer_id = args.get("canonical_customer_id")
    if customer_name or canonical_customer_id:
        identity = _resolve_customer_identity(customer_name, canonical_customer_id)
        if not identity["resolved"]:
            return {"status": identity["status"], "reason": identity["reason"]}

        from agent_core.customer_history.keys import normalize_customer_name

        matches = [c for c in (result.get("customers") or []) if normalize_customer_name(c.get("client", "")) in identity["match_names"]]
        return {
            "status": "OBSERVED" if matches else "NOT_AVAILABLE",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "customer": matches[0] if matches else None,
            "data_freshness": _data_freshness("outstanding_data.xlsx"),
        }

    top_customers = sorted(result.get("customers") or [], key=lambda c: c.get("total_outstanding") or 0, reverse=True)[:10]
    return {
        "status": result.get("status"),
        "number_of_customers_with_outstanding": result.get("number_of_customers_with_outstanding"),
        "daily_status": result.get("daily_status"),
        "top_customers": top_customers,
        "alerts": (result.get("alerts") or [])[:10],
        "data_freshness": _data_freshness("outstanding_data.xlsx"),
    }


def tool_get_inventory_intelligence(args: dict[str, Any], role: str) -> dict[str, Any]:
    from agent_core.stock_intelligence.stock_intelligence_service import (
        UnauthorizedStockIntelligenceError,
        get_current_stock_intelligence,
    )

    try:
        result = get_current_stock_intelligence(role=role)
    except UnauthorizedStockIntelligenceError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}

    product_name = args.get("product_name")
    products = result.get("products") or []
    if product_name:
        needle = product_name.strip().casefold()
        matches = [p for p in products if needle in str(p.get("product", "")).strip().casefold()]
        return {"status": "OBSERVED" if matches else "NOT_AVAILABLE", "products": matches[:10], "data_freshness": _data_freshness("stock_data.xlsx")}

    return {
        "status": result.get("status"),
        "health_summary": result.get("health_summary"),
        "alerts": (result.get("alerts") or [])[:10],
        "reorder_recommendations": result.get("reorder_recommendations"),
        "data_freshness": _data_freshness("stock_data.xlsx"),
    }


def tool_get_business_intelligence(args: dict[str, Any], role: str) -> dict[str, Any]:
    from agent_core.business_intelligence.service import UnauthorizedBusinessIntelligenceError, management_business_intelligence

    try:
        result = management_business_intelligence(role=role)
    except UnauthorizedBusinessIntelligenceError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}

    # Phase 43 Requirement 11 (data minimization) deliberately excludes
    # `evidence`/`calculation_reason` here — the raw internal structure a
    # finding was built from is never hand to the model, only the already
    # human-readable `summary` (which itself states the real, sourced
    # figures — see agent_core/business_intelligence/service.py's own
    # _make_insight() callers). Do not add them back — see
    # tests/test_phase43_llm_evaluation_security.py::
    # test_business_intelligence_excludes_raw_evidence_field.
    kept_fields = ("insight_id", "category", "title", "summary", "severity", "data_quality")
    return {
        "status": result.get("status"),
        "total_insights": result.get("total_insights"),
        "counts_by_category": result.get("counts_by_category"),
        "counts_by_severity": result.get("counts_by_severity"),
        "tally_status": result.get("tally_status"),
        "identity_summary": result.get("identity_summary"),
        "what_needs_attention": [{k: i[k] for k in kept_fields if k in i} for i in (result.get("what_needs_attention") or [])[:10]],
    }


def tool_get_business_performance(args: dict[str, Any], role: str) -> dict[str, Any]:
    """Phase 60 — real sales period-over-period comparison and the
    customer/product decomposition of that change. Answers 'what changed in
    sales compared with the previous period' and 'which products show
    material changes in recorded sales'. Never a forecast, never a reason —
    see correlation_disclaimer in the result."""
    from agent_core.business_performance.driver_analysis import compute_sales_drivers
    from agent_core.business_performance.period_comparison import (
        UnauthorizedPeriodComparisonError,
        compute_sales_period_comparison,
    )

    try:
        comparison = compute_sales_period_comparison(role)
    except UnauthorizedPeriodComparisonError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}
    drivers = compute_sales_drivers(role)

    return {
        "status": comparison.get("status"),
        "revenue_comparison": comparison.get("revenue_comparison"),
        "compared_years": comparison.get("compared_years"),
        "freshness_warning": comparison.get("freshness_warning"),
        "drivers_status": drivers.get("status"),
        "drivers_reason": drivers.get("reason"),
        "top_customer_drivers": (drivers.get("top_customer_drivers") or [])[:5],
        "top_product_drivers": (drivers.get("top_product_drivers") or [])[:5],
        "correlation_disclaimer": drivers.get("correlation_disclaimer"),
    }


def tool_get_tally_intelligence(args: dict[str, Any], role: str) -> dict[str, Any]:
    canonical_customer_id = args.get("canonical_customer_id")
    customer_name = args.get("customer_name")
    if customer_name and not canonical_customer_id:
        identity = _resolve_customer_identity(customer_name, None)
        if not identity["resolved"]:
            return {"status": identity["status"], "reason": identity["reason"]}
        canonical_customer_id = identity["canonical_customer_id"]

    question = (args.get("question") or "Give me a business summary.").strip()

    from agent_core.tally_intelligence.agent import answer_tally_question

    return answer_tally_question(question, role=role, canonical_customer_id=canonical_customer_id)


# ---------------------------------------------------------------------------
# The dispatch table run_chat() uses. get_recommendations and (Phase 63)
# get_collection_intelligence are deliberately ABSENT here — their
# implementations live at the FastAPI layer (fastapi_service/routers/
# ai_chat.py), the one place in this codebase allowed to import
# fastapi_service.services.* (daily_summary.build_recommendation_feed(),
# collection_intelligence_service.get_dashboard()), mirroring the exact
# same layering fastapi_service/routers/business_intelligence.py already
# established for the same reason. The router merges both into this map
# (via extra_tool_executors) before each request — their SCHEMA and role
# gate (TOOL_SCHEMAS / TOOL_ROLE_REQUIREMENTS above) still live here, same
# as every other tool.
# ---------------------------------------------------------------------------
AGENT_CORE_TOOL_EXECUTORS: dict[str, Callable[[dict[str, Any], str], dict[str, Any]]] = {
    "get_customer_360": tool_get_customer_360,
    "get_sales_intelligence": tool_get_sales_intelligence,
    "get_outstanding_intelligence": tool_get_outstanding_intelligence,
    "get_inventory_intelligence": tool_get_inventory_intelligence,
    "get_business_intelligence": tool_get_business_intelligence,
    "get_tally_intelligence": tool_get_tally_intelligence,
    "get_business_performance": tool_get_business_performance,
}


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_customer_360",
        "description": (
            "Get a VERIFIED customer's real profile: sales history, outstanding, quotations, products purchased, "
            "and recent activity. Provide customer_name (free text as the user said it) or canonical_customer_id "
            "if already known from an earlier tool result. If the customer's identity is not yet VERIFIED "
            "(pending review, in conflict, or genuinely unmatched), this returns an explanation instead of data. "
            "NOTE: outstanding_history's amount is this customer's most recently recorded observation, not "
            "always a live current total — check outstanding_history_caveat in the result, and prefer "
            "get_outstanding_intelligence (with this customer's name) when the user needs today's current "
            "outstanding position specifically."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string", "description": "The customer's name as mentioned by the user."},
                "canonical_customer_id": {"type": "string", "description": "A canonical customer id, if already known."},
            },
        },
    },
    {
        "name": "get_sales_intelligence",
        "description": "Get real, business-wide sales findings: summary, growth analysis, anomalies, and risk, from the existing Sales Intelligence Agent.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_outstanding_intelligence",
        "description": (
            "Get real outstanding/receivables intelligence. Omit customer_name for a business-wide summary "
            "(top customers by outstanding amount, alerts). Provide customer_name for one specific VERIFIED "
            "customer's outstanding position."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string", "description": "Optional — a specific customer's name."},
                "canonical_customer_id": {"type": "string"},
            },
        },
    },
    {
        "name": "get_inventory_intelligence",
        "description": "Get real stock/inventory intelligence: health summary, alerts, and reorder recommendations. Provide product_name to look up a specific product.",
        "input_schema": {
            "type": "object",
            "properties": {"product_name": {"type": "string", "description": "Optional — a specific product name to look up."}},
        },
    },
    {
        "name": "get_business_intelligence",
        "description": (
            "Get the unified, cross-module 'what needs attention' management summary: counts by category and "
            "severity, and the top real attention items across sales, outstanding, stock, quotations, and data quality."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_recommendations",
        "description": "Get the existing, deterministic Recommendation Feed — real, already-computed management recommendations with their source and reasoning. Never invents a new recommendation.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_business_performance",
        "description": (
            "Get real sales period-over-period comparison (latest vs. previous fiscal year revenue) and which "
            "customers/products drove that change, from the existing Sales Intelligence Agent. Use this for "
            "'what changed in sales' or 'which products/customers show material changes' questions. Never a "
            "forecast, never a reason for the change — only the real, sourced numeric decomposition."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_collection_intelligence",
        "description": (
            "Get real payment collection and cash-flow intelligence: near-term cash visibility (bills bucketed by "
            "due date, only when the outstanding source actually has a due_date column — otherwise honestly "
            "reports DATA_NOT_AVAILABLE for this part, never a guess), and recorded receipts/payments (from both a "
            "manual desk3-entered log and real Tally RECEIPT/PAYMENT vouchers — customer-level only, never linked "
            "to a specific bill). Use this for 'which invoices are overdue and by how much', 'what payments were "
            "received', or 'cash flow' questions. Omit customer_name for a business-wide summary; provide it for "
            "one specific VERIFIED customer's collection priority and recorded receipts."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string", "description": "Optional — a specific customer's name."},
                "canonical_customer_id": {"type": "string"},
            },
        },
    },
    {
        "name": "get_tally_intelligence",
        "description": (
            "Ask the native Tally AI Agent a specific business question (sales trends, outstanding, a customer's "
            "Tally history, etc.). If no real Tally data has been ingested yet, this safely reports "
            "TALLY_NOT_CONNECTED / NOT_AVAILABLE rather than fabricating a result — never attempts a live connection."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "The specific Tally-related business question."},
                "customer_name": {"type": "string", "description": "Optional — a specific customer's name, for a customer-scoped question."},
                "canonical_customer_id": {"type": "string"},
            },
        },
    },
]
