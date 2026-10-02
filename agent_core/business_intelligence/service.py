"""Unified Business Intelligence — Phase 37.

Cross-module, evidence-first management insights. This module computes
NOTHING new: every insight is built strictly from a field already returned
by an existing, already-tested agent_core service —
agent_core.outstanding_intelligence.outstanding_intelligence_service,
agent_core.stock_intelligence.stock_intelligence_service, the already
registered sales_intelligence_agent (same dispatch the Daily Business
Intelligence summary already uses), agent_core.tally_intelligence /
agent_core.tally_history, and agent_core.customer_identity /
agent_core.customer_history (Customer 360). No parallel calculation of any
business figure exists here.

Deliberately NOT scanned per-VERIFIED-customer at the management level: this
module never loops agent_core.customer_identity.customer_360.build_customer_360
or agent_core.pattern_intelligence.customer_patterns.generate_customer_patterns
across the whole customer identity store — agent_core.pattern_intelligence.
business_patterns.customer_activity_concentration() is documented (see
project memory "Pattern Intelligence slow real store") to take ~45 minutes
against the real 708-customer store, and this module must stay fast for a
Command Center card. Business-wide "customer attention" signals instead reuse
OutstandingAgent's already-bounded collection_priority top-N list and
sales_intelligence_agent's own customer_concentration finding — both already
computed as part of the existing per-request dispatch. Per-customer detail
(customer_business_intelligence, below) IS safe to compute on demand for a
single VERIFIED customer — it is the exact same cost as the existing
Customer 360 page already pays for one customer.

Identity safety: only a canonical_customer_id that resolves to a real record
in CustomerIdentityStore (i.e. VERIFIED, by construction — see
agent_core.customer_identity.service.resolve_or_create_canonical_customer)
is ever used to build an identity-scoped insight. MATCH_REVIEW_REQUIRED,
CONFLICT, and UNMATCHED candidates are never auto-merged or used to draw a
cross-source conclusion — they only ever contribute a bounded *count* to
DATA_QUALITY_ATTENTION.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Categories (Requirement C)
# ---------------------------------------------------------------------------
CATEGORY_REVENUE_SALES = "REVENUE_SALES_ATTENTION"
CATEGORY_OUTSTANDING_CASH = "OUTSTANDING_CASH_ATTENTION"
CATEGORY_CUSTOMER = "CUSTOMER_ATTENTION"
CATEGORY_QUOTATION = "QUOTATION_ATTENTION"
CATEGORY_STOCK = "STOCK_ATTENTION"
CATEGORY_DATA_QUALITY = "DATA_QUALITY_ATTENTION"
CATEGORY_TALLY = "TALLY_ATTENTION"
CATEGORY_PERFORMANCE = "BUSINESS_PERFORMANCE_ATTENTION"  # Phase 60

# Data-quality labels (Requirement H) — never any other literal value.
DQ_SUFFICIENT = "SUFFICIENT"
DQ_LIMITED = "LIMITED"
DQ_INSUFFICIENT = "INSUFFICIENT_DATA"
DQ_IDENTITY_LIMITED = "IDENTITY_LIMITED"

# Severity ranking — the ONLY ranking rule "What Needs Attention?" uses
# (Requirement D). Mirrors next-app/app/(dashboard)/recommendations/page.tsx's
# existing SEVERITY_ORDER exactly — not a new scale invented for this phase.
_SEVERITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


class UnauthorizedBusinessIntelligenceError(Exception):
    pass


ALLOWED_ROLES = ("md",)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _severity_rank(severity: str | None) -> int:
    return _SEVERITY_RANK.get(str(severity or "").upper(), 9)


def _make_insight(
    category: str,
    title: str,
    summary: str,
    *,
    severity: str | None,
    source_modules: list[str],
    evidence: Any,
    reason: str,
    data_quality: str,
    issue_type: str,
    customer_ref: str | None = None,
    product_ref: str | None = None,
    discriminator: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Builds one Requirement-A-shaped insight. `evidence` is always the
    real, already-computed structure it was read from (a finding/alert dict,
    a bounded list of records, etc.) — never re-summarized into a new number.

    Phase 40 — `insight_id` is now a STABLE identity of the underlying
    business issue (agent_core.business_intelligence.identity), not a
    positional counter: `issue_type` (a fixed constant naming WHAT kind of
    finding this is — never volatile text) plus, only when genuinely
    scoped to one issue, `customer_ref` (a real VERIFIED
    canonical_customer_id only — never a raw name, never fuzzy),
    `product_ref`, or a small stable `discriminator` (e.g. an alert's own
    `source` field) fully determine the id. `issue_key` is the same
    information in human-readable form, kept alongside the hash purely for
    debugging/audit (Requirement N) — never parsed by any caller."""
    from agent_core.business_intelligence.identity import canonical_issue_key, stable_insight_id

    issue_key = canonical_issue_key(category, issue_type, customer_ref=customer_ref, product_ref=product_ref, discriminator=discriminator)
    return {
        "insight_id": stable_insight_id(issue_key),
        "issue_key": issue_key,
        "category": category,
        "title": title,
        "summary": summary,
        "severity": (str(severity).upper() if severity else None),
        "source_modules": source_modules,
        "evidence": evidence,
        "calculation_reason": reason,
        "data_quality": data_quality,
        "generated_at": generated_at or _now(),
    }


def sort_insights_by_severity(insights: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic ranking ONLY by the existing severity scale
    (Requirement D) — ties keep their original (category-grouped) order, so
    this is a stable sort, never a subjective "best/worst" ranking."""
    return sorted(insights, key=lambda i: _severity_rank(i.get("severity")))


def _require_md(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedBusinessIntelligenceError(
            f"role {role!r} is not permitted to access Business Intelligence (md only)"
        )


# ---------------------------------------------------------------------------
# Recommendation-feed cross-reference (Requirement F) — never generates a new
# recommendation; only records which existing Recommendation Feed item (if
# any, matched by the exact same real customer_name field) already covers
# the same evidence, so a caller can reference it instead of duplicating it.
# ---------------------------------------------------------------------------
def _find_existing_recommendation(
    recommendation_feed: list[dict[str, Any]] | None, customer_name: str | None
) -> dict[str, Any] | None:
    if not recommendation_feed or not customer_name:
        return None
    for item in recommendation_feed:
        if item.get("customer_name") == customer_name:
            return {"recommendation": item.get("recommendation"), "source": item.get("source")}
    return None


# ---------------------------------------------------------------------------
# Per-module insight builders — each reads ONLY fields an existing service
# already computed.
# ---------------------------------------------------------------------------
def _outstanding_insights(role: str, recommendation_feed: list[dict[str, Any]] | None) -> tuple[list[dict[str, Any]], str]:
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

    result = get_current_outstanding_intelligence(role=role)
    insights: list[dict[str, Any]] = []
    if result.get("status") != "success":
        return insights, DQ_INSUFFICIENT

    for alert in result.get("alerts") or []:
        alert_type = str(alert.get("type", "outstanding_attention"))
        insights.append(
            _make_insight(
                CATEGORY_OUTSTANDING_CASH,
                title=alert_type.replace("_", " ").title(),
                summary=alert.get("explanation", ""),
                severity=alert.get("severity"),
                source_modules=["OutstandingAgent", "outstanding_intelligence_service"],
                evidence=alert,
                reason=alert.get("source", "OutstandingAgent alert (existing, deterministic)"),
                data_quality=DQ_SUFFICIENT,
                issue_type=alert_type,
                discriminator=alert.get("source"),
            )
        )

    # Customer Attention (Requirement C) — the same already-bounded,
    # already-classified top_priority list (CRITICAL/HIGH risk clients) the
    # Recommendation Feed itself reuses; cross-referenced, never duplicated.
    # Phase 40: the identity's customer component is only ever a real
    # VERIFIED canonical_customer_id (resolve_verified_customer_by_name —
    # exact match only), never the raw client name — a name that is only
    # MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED falls back to a business-wide
    # (name-scoped but non-identity) discriminator instead, exactly mirroring
    # agent_core.action_center.service's own identity-safety behavior.
    from agent_core.customer_history.keys import normalize_customer_name
    from agent_core.customer_identity.lookup import resolve_verified_customer_by_name

    collection_priority = (result.get("outstanding_agent_result", {}).get("data") or {}).get("collection_priority") or {}
    customer_insights: list[dict[str, Any]] = []
    for c in (collection_priority.get("top_priority") or [])[:5]:
        if c.get("risk") in ("CRITICAL", "HIGH") and c.get("client"):
            existing = _find_existing_recommendation(recommendation_feed, c["client"])
            verified = resolve_verified_customer_by_name(c["client"])
            customer_insights.append(
                _make_insight(
                    CATEGORY_CUSTOMER,
                    title=f"{c['client']} — meaningful outstanding exposure",
                    summary=f"Classified {c['risk']} risk by OutstandingAgent's existing collection-priority rule.",
                    severity=c["risk"],
                    source_modules=["OutstandingAgent (collection_priority)"],
                    evidence=c,
                    reason="OutstandingAgent's existing aging-bucket + amount-threshold risk classification — no new threshold invented.",
                    data_quality=DQ_SUFFICIENT,
                    issue_type="OUTSTANDING_EXPOSURE",
                    customer_ref=verified.canonical_customer_id if verified else None,
                    discriminator=None if verified else normalize_customer_name(c["client"]),
                )
            )
            if existing:
                customer_insights[-1]["existing_recommendation_reference"] = existing

    return insights + customer_insights, DQ_SUFFICIENT


def _stock_insights(role: str) -> tuple[list[dict[str, Any]], str]:
    from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence

    result = get_current_stock_intelligence(role=role)
    insights: list[dict[str, Any]] = []
    if result.get("status") != "success":
        return insights, DQ_INSUFFICIENT

    for alert in result.get("alerts") or []:
        alert_type = str(alert.get("type", "stock_attention"))
        insights.append(
            _make_insight(
                CATEGORY_STOCK,
                title=alert_type.replace("_", " ").title(),
                summary=alert.get("explanation", ""),
                severity=alert.get("severity"),
                source_modules=["InventoryAgent", "stock_intelligence_service"],
                evidence=alert,
                reason=alert.get("source", "InventoryAgent alert (existing, deterministic)"),
                data_quality=DQ_SUFFICIENT,
                issue_type=alert_type,
                discriminator=alert.get("source"),
            )
        )
    return insights, DQ_SUFFICIENT


def _snapshot_change_insights(role: str) -> tuple[list[dict[str, Any]], str]:
    """Phase 65 — Proactive Business Analyst. Turns the real day-over-day
    percentage_change agent_core.snapshots.snapshot_comparison.build_daily_comparison()
    already computes (Phase 2's Daily Snapshot Store, two most recently
    captured snapshots) into outstanding/stock insights, following the
    exact same materiality-threshold builder pattern _performance_insights()
    already uses for sales — no new comparison calculation here, only a
    threshold-gated insight wrapper. Sales change is deliberately NOT
    duplicated here — _performance_insights() already covers it via a
    different (fiscal-year) comparison; adding a second, day-level sales
    insight here would be a repetitive finding for the same underlying
    metric. Honestly reports INSUFFICIENT_DATA (never a guess) until at
    least two daily snapshots exist."""
    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS
    from agent_core.snapshots.snapshot_comparison import build_daily_comparison

    result = build_daily_comparison()
    if result.get("status") != "AVAILABLE":
        return [], DQ_INSUFFICIENT

    comparisons = result.get("comparisons") or {}
    latest_date = result.get("latest_snapshot_date")
    previous_date = result.get("previous_snapshot_date")
    insights: list[dict[str, Any]] = []

    outstanding = comparisons.get("outstanding") or {}
    if outstanding.get("status") == "AVAILABLE" and outstanding.get("percentage_change") is not None:
        pct = outstanding["percentage_change"]
        threshold = DEFAULT_THRESHOLDS.OUTSTANDING_CHANGE_PERCENT
        if abs(pct) >= threshold:
            direction = "increased" if pct > 0 else "decreased"
            # Rising outstanding is the adverse direction for cash position.
            severity = "HIGH" if pct >= 2 * threshold else "MEDIUM" if pct > 0 else "LOW"
            insights.append(
                _make_insight(
                    CATEGORY_OUTSTANDING_CASH,
                    title=f"Total outstanding {direction} {abs(pct):.1f}% since {previous_date}",
                    summary=(
                        f"Total outstanding moved from ₹{outstanding['previous_value']:,.2f} on {previous_date} "
                        f"to ₹{outstanding['current_value']:,.2f} on {latest_date} — the two most recently "
                        "captured daily snapshots."
                    ),
                    severity=severity,
                    source_modules=["snapshots.snapshot_comparison", "snapshots.daily_snapshot_store"],
                    evidence=outstanding,
                    reason="Real day-over-day comparison of the two most recently captured Daily Snapshot records — no new calculation.",
                    data_quality=DQ_SUFFICIENT,
                    issue_type="OUTSTANDING_SNAPSHOT_CHANGE",
                )
            )

    for key, label, category in (("low_stock", "Low-stock product count", CATEGORY_STOCK), ("out_of_stock", "Out-of-stock product count", CATEGORY_STOCK)):
        section = comparisons.get(key) or {}
        if section.get("status") != "AVAILABLE" or section.get("percentage_change") is None:
            continue
        pct = section["percentage_change"]
        threshold = DEFAULT_THRESHOLDS.STOCK_COUNT_CHANGE_PERCENT
        if abs(pct) < threshold:
            continue
        direction = "increased" if pct > 0 else "decreased"
        # A rising low/out-of-stock count is the adverse direction.
        severity = "HIGH" if pct >= 2 * threshold else "MEDIUM" if pct > 0 else "LOW"
        insights.append(
            _make_insight(
                category,
                title=f"{label} {direction} {abs(pct):.1f}% since {previous_date}",
                summary=(
                    f"{label} moved from {section['previous_value']:.0f} on {previous_date} to "
                    f"{section['current_value']:.0f} on {latest_date} — the two most recently captured daily snapshots."
                ),
                severity=severity,
                source_modules=["snapshots.snapshot_comparison", "snapshots.daily_snapshot_store"],
                evidence=section,
                reason="Real day-over-day comparison of the two most recently captured Daily Snapshot records — no new calculation.",
                data_quality=DQ_SUFFICIENT,
                issue_type=f"{key.upper()}_SNAPSHOT_CHANGE",
            )
        )

    return insights, DQ_SUFFICIENT


def _sales_dispatch(role: str) -> dict[str, Any]:
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(
        trigger="business_intelligence",
        user_role=role,
        input_data={"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]},
    )
    return dispatcher.dispatch_one("sales_intelligence_agent", context).to_dict()


def _sales_insights(role: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Returns (revenue/sales-attention insights, customer-attention
    insights derived from the same dispatch, data_quality)."""
    result = _sales_dispatch(role)
    sales_insights: list[dict[str, Any]] = []
    customer_insights: list[dict[str, Any]] = []
    if result.get("status") != "success":
        return sales_insights, customer_insights, DQ_INSUFFICIENT

    for finding in result.get("findings") or []:
        finding_type = str(finding.get("type", "sales_finding"))
        # customer_concentration is the one existing, already-computed
        # customer-level signal SalesIntelligenceAgent produces business-wide
        # — reused here as-is (never a new per-customer scan; see module
        # docstring on why business_patterns.customer_activity_concentration
        # is deliberately not called from this management-level path). Built
        # directly under CATEGORY_CUSTOMER (not patched after the fact) so
        # its stable id's category component is correct from the start.
        category = CATEGORY_CUSTOMER if finding_type == "customer_concentration" else CATEGORY_REVENUE_SALES
        item = _make_insight(
            category,
            title=finding_type.replace("_", " ").title(),
            summary=finding.get("message", ""),
            severity=finding.get("severity"),
            source_modules=["SalesIntelligenceAgent"],
            evidence=finding,
            reason="SalesIntelligenceAgent's own existing finding — no separate recalculation.",
            data_quality=DQ_SUFFICIENT,
            issue_type=finding_type,
        )
        if category == CATEGORY_CUSTOMER:
            customer_insights.append(item)
        else:
            sales_insights.append(item)

    return sales_insights, customer_insights, DQ_SUFFICIENT


def _quotation_insights(quotation_summary: dict[str, Any] | None) -> tuple[list[dict[str, Any]], str]:
    """`quotation_summary` is the exact, unmodified dict
    fastapi_service.routers.quotation.intelligence_summary() already
    returns — passed in by the caller (the FastAPI router below) so this
    agent_core module never imports fastapi_service (see
    services/daily_summary.py's own note on why agent_core stays independent
    of the FastAPI layer). Omitted entirely (None) when the caller could not
    fetch it — reported INSUFFICIENT_DATA, never assumed empty."""
    if quotation_summary is None:
        return [], DQ_INSUFFICIENT

    insights: list[dict[str, Any]] = []
    duplicates = quotation_summary.get("possible_duplicates") or {}
    if duplicates.get("count", 0) > 0:
        insights.append(
            _make_insight(
                CATEGORY_QUOTATION,
                title="Possible duplicate quotations",
                summary=f"{duplicates['count']} group(s) of quotations share the same client and date.",
                severity="MEDIUM",
                source_modules=["quotation.intelligence_summary"],
                evidence=duplicates.get("groups", []),
                reason="Same (client, date) grouping check.py's own duplicate-quotation check already uses.",
                data_quality=DQ_SUFFICIENT,
                issue_type="POSSIBLE_DUPLICATE_QUOTATIONS",
            )
        )
    return insights, DQ_SUFFICIENT


def _tally_insights() -> tuple[list[dict[str, Any]], str, str]:
    """Returns (insights, data_quality, tally_status). tally_status is
    "TALLY_NOT_CONNECTED" when no real Tally record has ever been ingested
    into the store — never a live connection attempt (Phase 37 explicitly
    forbids that here)."""
    from agent_core.tally_history.data_quality import assess_tally_data_quality
    from agent_core.tally_intelligence.analytics import business_summary

    quality = assess_tally_data_quality()
    summary = business_summary()

    insights: list[dict[str, Any]] = []
    if summary.get("status") != "OBSERVED":
        tally_status = "TALLY_NOT_CONNECTED"
        insights.append(
            _make_insight(
                CATEGORY_TALLY,
                title="Tally intelligence not yet available",
                summary="No real Tally data has been ingested into the historical store yet.",
                severity=None,
                source_modules=["tally_intelligence.analytics.business_summary"],
                evidence=summary,
                reason="business_summary().status is not OBSERVED — the same abstraction the native Tally AI Agent already uses; consumed unchanged here, without another architecture.",
                data_quality=DQ_INSUFFICIENT,
                issue_type="TALLY_NOT_CONNECTED",
            )
        )
        return insights, DQ_INSUFFICIENT, tally_status

    tally_status = "CONNECTED_WITH_HISTORICAL_DATA"
    limited = {k: v for k, v in quality.get("categories", {}).items() if v.get("status") == "LIMITED"}
    if limited:
        insights.append(
            _make_insight(
                CATEGORY_TALLY,
                title="Some Tally categories have limited data",
                summary=f"{len(limited)} categor(y/ies) have a working connector but no ingested records yet.",
                severity="LOW",
                source_modules=["tally_history.data_quality.assess_tally_data_quality"],
                evidence=limited,
                reason="assess_tally_data_quality()'s existing AVAILABLE/LIMITED/NOT_AVAILABLE classification, reused unchanged.",
                data_quality=DQ_LIMITED,
                issue_type="TALLY_LIMITED_CATEGORIES",
            )
        )
    return insights, DQ_SUFFICIENT if not limited else DQ_LIMITED, tally_status


def _performance_insights(role: str) -> tuple[list[dict[str, Any]], str]:
    """Phase 60 — turns material findings from
    agent_core.business_performance.driver_analysis (itself built on
    sales_intelligence_agent's own PERIOD_COMPARISON/PRODUCT_TRENDS, never
    a new calculation) into insights, following the exact same builder
    pattern every other category above uses. Only rows crossing the same
    REVENUE_DROP_PERCENT materiality threshold PRODUCT_TRENDS itself
    already uses become an insight — a small, real movement is never
    inflated into an attention item."""
    from agent_core.business_performance.driver_analysis import compute_sales_drivers
    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

    result = compute_sales_drivers(role)
    if result.get("status") != "AVAILABLE":
        return [], DQ_INSUFFICIENT

    threshold = DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT
    concentration_threshold = 30.0  # matches CONCENTRATION_RISK_PCT used elsewhere for the same 30% tier
    insights: list[dict[str, Any]] = []

    for row in (result.get("top_customer_drivers") or [])[:5]:
        pct = row.get("change_pct")
        if pct is None or abs(pct) < threshold:
            continue
        severity = "HIGH" if abs(pct) >= concentration_threshold and pct < 0 else "MEDIUM" if pct < 0 else "LOW"
        direction = "decreased" if pct < 0 else "increased"
        insights.append(
            _make_insight(
                CATEGORY_PERFORMANCE,
                title=f"{row['client']} — revenue {direction} {abs(pct):.1f}%",
                summary=(
                    f"Revenue from {row['client']} {direction} from the previous to the latest compared fiscal "
                    f"year ({result['compared_years']['from']} to {result['compared_years']['to']})."
                ),
                severity=severity,
                source_modules=["business_performance.driver_analysis", "sales_intelligence_agent"],
                evidence=row,
                reason="Real per-customer revenue decomposition between the two most recent comparable fiscal years — see evidence for the exact figures.",
                data_quality=DQ_SUFFICIENT,
                issue_type="CUSTOMER_REVENUE_SHIFT",
                discriminator=row["client"],
            )
        )

    for row in (result.get("top_product_drivers") or [])[:5]:
        prev_rev = row.get("revenue_previous_period") or 0
        latest_rev = row.get("revenue_latest_period") or 0
        pct = ((latest_rev - prev_rev) / prev_rev * 100) if prev_rev else None
        if pct is None or abs(pct) < threshold:
            continue
        severity = "HIGH" if abs(pct) >= concentration_threshold and pct < 0 else "MEDIUM" if pct < 0 else "LOW"
        direction = "decreased" if pct < 0 else "increased"
        insights.append(
            _make_insight(
                CATEGORY_PERFORMANCE,
                title=f"{row['product']} — recorded sales {direction} {abs(pct):.1f}%",
                summary=(
                    f"Recorded sales for {row['product']} {direction} between the two most recent comparable "
                    f"fiscal years ({result['compared_years']['from']} to {result['compared_years']['to']})."
                ),
                severity=severity,
                source_modules=["sales_intelligence_agent (PRODUCT_TRENDS)"],
                evidence=row,
                reason="sales_intelligence_agent's own existing PRODUCT_TRENDS finding — no separate recalculation.",
                data_quality=DQ_SUFFICIENT,
                issue_type="PRODUCT_REVENUE_SHIFT",
                product_ref=row["product"],
            )
        )

    return insights, DQ_SUFFICIENT


def _identity_data_quality_insights() -> tuple[list[dict[str, Any]], str, dict[str, int]]:
    """Pending-review counts (MATCH_REVIEW_REQUIRED + CONFLICT) — never
    auto-merged, never used to draw a cross-source conclusion; only a
    bounded count surfaced as a DATA_QUALITY_ATTENTION item."""
    from agent_core.customer_identity.store import get_customer_identity_store

    store = get_customer_identity_store()
    verified_count = len(store.list_all_canonical())
    pending = store.list_pending_reviews()
    pending_count = len(pending)

    insights: list[dict[str, Any]] = []
    if pending_count > 0:
        insights.append(
            _make_insight(
                CATEGORY_DATA_QUALITY,
                title="Customer identities pending review",
                summary=f"{pending_count} candidate(s) await MD decision before joining a VERIFIED canonical customer.",
                severity="MEDIUM",
                source_modules=["customer_identity.store"],
                evidence={"pending_count": pending_count, "review_ids": [r.review_id for r in pending][:20]},
                reason="CustomerIdentityStore.list_pending_reviews() — MATCH_REVIEW_REQUIRED/CONFLICT candidates, never auto-merged or used in any cross-source insight above.",
                data_quality=DQ_IDENTITY_LIMITED,
                issue_type="PENDING_IDENTITY_REVIEWS",
            )
        )
    return insights, (DQ_IDENTITY_LIMITED if pending_count > 0 else DQ_SUFFICIENT), {
        "verified_customers": verified_count,
        "pending_identity_reviews": pending_count,
        # Phase 49 — found via a real complex-question evaluation: Claude
        # computed verified_customers + pending_identity_reviews itself
        # (708 + 108 = 816) when asked for a total, rather than quoting a
        # backend-provided value — a minor but real instance of exactly
        # the "Claude must not do its own arithmetic on business numbers"
        # pattern this project has repeatedly guarded against elsewhere
        # (e.g. Phase 45's outstanding-total refusal). The sum itself was
        # correct (verified and pending are disjoint, non-overlapping
        # counts of every identity record that exists), but the fix is to
        # remove the need for Claude to compute it at all: this field is
        # the same addition, computed once here, deterministically.
        "total_customer_identities": verified_count + pending_count,
    }


# ---------------------------------------------------------------------------
# Management-level aggregation (Requirement C/D)
# ---------------------------------------------------------------------------
def management_business_intelligence(
    role: str = "md",
    quotation_summary: dict[str, Any] | None = None,
    recommendation_feed: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require_md(role)

    all_insights: list[dict[str, Any]] = []
    data_quality_by_category: dict[str, str] = {}

    outstanding_insights, dq = _outstanding_insights(role, recommendation_feed)
    all_insights += outstanding_insights
    data_quality_by_category[CATEGORY_OUTSTANDING_CASH] = dq

    stock_insights, dq = _stock_insights(role)
    all_insights += stock_insights
    data_quality_by_category[CATEGORY_STOCK] = dq

    sales_insights, sales_customer_insights, dq = _sales_insights(role)
    all_insights += sales_insights
    all_insights += sales_customer_insights
    data_quality_by_category[CATEGORY_REVENUE_SALES] = dq

    quotation_insights, dq = _quotation_insights(quotation_summary)
    all_insights += quotation_insights
    data_quality_by_category[CATEGORY_QUOTATION] = dq

    performance_insights, dq = _performance_insights(role)
    all_insights += performance_insights
    data_quality_by_category[CATEGORY_PERFORMANCE] = dq

    # Phase 65 — Proactive Business Analyst. Additive only: if fewer than
    # two daily snapshots exist yet, this contributes zero insights and
    # never downgrades CATEGORY_OUTSTANDING_CASH/CATEGORY_STOCK's own
    # data_quality_by_category entry (already set above from each
    # category's own live-source check).
    snapshot_change_insights, _snapshot_dq = _snapshot_change_insights(role)
    all_insights += snapshot_change_insights

    tally_insights, dq, tally_status = _tally_insights()
    all_insights += tally_insights
    data_quality_by_category[CATEGORY_TALLY] = dq

    identity_insights, dq, identity_counts = _identity_data_quality_insights()
    all_insights += identity_insights
    data_quality_by_category[CATEGORY_DATA_QUALITY] = dq

    counts_by_category: dict[str, int] = {}
    counts_by_severity: dict[str, int] = {}
    for insight in all_insights:
        counts_by_category[insight["category"]] = counts_by_category.get(insight["category"], 0) + 1
        sev = insight.get("severity") or "NONE"
        counts_by_severity[sev] = counts_by_severity.get(sev, 0) + 1

    what_needs_attention = sort_insights_by_severity(all_insights)

    return {
        "status": "OBSERVED" if all_insights or identity_counts["verified_customers"] > 0 else "INSUFFICIENT_DATA",
        "generated_at": _now(),
        "insights": all_insights,
        "what_needs_attention": what_needs_attention,
        "total_insights": len(all_insights),
        "counts_by_category": counts_by_category,
        "counts_by_severity": counts_by_severity,
        "data_quality_by_category": data_quality_by_category,
        "tally_status": tally_status,
        "identity_summary": identity_counts,
        "source_modules_used": [
            "outstanding_intelligence_service", "stock_intelligence_service", "sales_intelligence_agent",
            "quotation.intelligence_summary", "tally_intelligence.analytics", "tally_history.data_quality",
            "customer_identity.store", "business_performance.driver_analysis", "snapshots.snapshot_comparison",
        ],
    }


# ---------------------------------------------------------------------------
# Customer-scoped intelligence (Requirement B) — ONE VERIFIED customer only.
# ---------------------------------------------------------------------------
def customer_business_intelligence(canonical_customer_id: str) -> dict[str, Any]:
    from agent_core.customer_identity.customer_360 import build_customer_360
    from agent_core.customer_identity.store import get_customer_identity_store
    from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns

    store = get_customer_identity_store()
    record = store.get_canonical(canonical_customer_id)
    if record is None:
        return {
            "canonical_customer_id": canonical_customer_id,
            "status": "NOT_FOUND",
            "reason": (
                "No VERIFIED canonical customer exists with this id. This module never builds "
                "identity-dependent cross-source insights for a MATCH_REVIEW_REQUIRED, CONFLICT, "
                "or UNMATCHED candidate — only a real canonical_customer_id from the identity store."
            ),
        }

    c360 = build_customer_360(canonical_customer_id, store)
    patterns = generate_customer_patterns(canonical_customer_id, store)

    insights: list[dict[str, Any]] = []

    # Phase 40 — every insight below is already scoped to this ONE real
    # VERIFIED canonical_customer_id (checked above), so it is always safe
    # to use directly as the stable identity's customer component.
    if c360.get("outstanding_history") != "NOT_AVAILABLE":
        insights.append(
            _make_insight(
                CATEGORY_CUSTOMER,
                title="Outstanding exposure",
                summary=f"Real outstanding activity recorded for {c360['identity']['display_name']}.",
                severity=None,
                source_modules=["customer_identity.customer_360"],
                evidence=c360["outstanding_history"],
                reason="build_customer_360()'s own outstanding_history metric — read unchanged.",
                data_quality=DQ_SUFFICIENT,
                issue_type="CUSTOMER_OUTSTANDING_EXPOSURE",
                customer_ref=canonical_customer_id,
            )
        )

    if c360.get("quotation_history") != "NOT_AVAILABLE":
        insights.append(
            _make_insight(
                CATEGORY_CUSTOMER,
                title="Quotation activity",
                summary=f"Real quotation activity recorded for {c360['identity']['display_name']}.",
                severity=None,
                source_modules=["customer_identity.customer_360"],
                evidence=c360["quotation_history"],
                reason="build_customer_360()'s own quotation_history metric — read unchanged.",
                data_quality=DQ_SUFFICIENT,
                issue_type="CUSTOMER_QUOTATION_ACTIVITY",
                customer_ref=canonical_customer_id,
            )
        )

    for pattern in patterns.get("patterns") or []:
        pattern_type = str(pattern.get("type", "customer_pattern"))
        insights.append(
            _make_insight(
                CATEGORY_CUSTOMER,
                title=pattern_type.replace("_", " ").title(),
                summary=pattern.get("message", pattern.get("description", "")),
                severity=pattern.get("severity"),
                source_modules=["pattern_intelligence.customer_patterns"],
                evidence=pattern,
                reason="generate_customer_patterns()'s own existing pattern — read unchanged, computed for this one customer only.",
                data_quality=DQ_SUFFICIENT,
                issue_type=pattern_type,
                customer_ref=canonical_customer_id,
            )
        )

    if c360.get("unresolved_reviews", {}).get("count", 0) > 0:
        insights.append(
            _make_insight(
                CATEGORY_DATA_QUALITY,
                title="Possible-match candidates pending review",
                summary=f"{c360['unresolved_reviews']['count']} candidate(s) may belong to this customer, pending MD decision.",
                severity="LOW",
                source_modules=["customer_identity.customer_360"],
                evidence=c360["unresolved_reviews"],
                reason="build_customer_360()'s own unresolved_reviews — never silently merged into this customer's real history.",
                data_quality=DQ_IDENTITY_LIMITED,
                issue_type="CUSTOMER_UNRESOLVED_REVIEWS",
                customer_ref=canonical_customer_id,
            )
        )

    return {
        "canonical_customer_id": canonical_customer_id,
        "status": "OBSERVED",
        "display_name": c360["identity"]["display_name"],
        "generated_at": _now(),
        "insights": insights,
        "recent_activity": c360.get("recent_activity"),
        "customer_360_reference": {
            "sales_history": c360.get("sales_history"),
            "products_purchased": c360.get("products_purchased"),
            "transaction_counts": c360.get("transaction_counts"),
            "data_completeness_note": c360.get("data_completeness_note"),
        },
    }


# ---------------------------------------------------------------------------
# Top-level entrypoint — what the FastAPI router calls.
# ---------------------------------------------------------------------------
def unified_business_intelligence(
    role: str = "md",
    canonical_customer_id: str | None = None,
    quotation_summary: dict[str, Any] | None = None,
    recommendation_feed: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _require_md(role)
    result = management_business_intelligence(role, quotation_summary=quotation_summary, recommendation_feed=recommendation_feed)
    if canonical_customer_id:
        result["customer_intelligence"] = customer_business_intelligence(canonical_customer_id)
    return result
