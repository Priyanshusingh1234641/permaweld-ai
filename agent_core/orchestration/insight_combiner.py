"""Cross-Agent Insight Engine — Phase 5 Part 5.

Combines multiple agents' AgentResults into correlated findings, subject to
two hard rules verified this session and enforced in code, not just prose:

DATA AUTHORITY RULE — the corrected outstanding pipeline
(smart_accounts.py, via OutstandingAgent) is authoritative for outstanding
totals. The separate SQLite forecasting pipeline (data/permaweld.db's
`outstanding` table, surfaced by ForecastingAgent's TREND_PROJECTION /
BusinessMonitoringAgent's forecast_risk) reports a different figure
(confirmed this session: ~₹2.45 crore vs. the authoritative ~₹1.75 crore —
see PHASE4_COMPLETION_REPORT.md §11). This module NEVER averages, merges,
or silently prefers the SQLite figure — it always uses OutstandingAgent's
number for any outstanding-related correlation, and attaches an explicit
OUTSTANDING_DATA_SOURCE_DISCREPANCY warning whenever both figures are
present in the same run.

DATA FRESHNESS RULE — every agent already labels its own output
real/estimated/heuristic/stale (established across Phase 2-4). This module
never claims a combined insight is more reliable than its least-reliable
real input. It computes an explicit DataQuality (HIGH/MEDIUM/LOW) with a
stated reason, rather than defaulting to an unearned "LIVE"/"real" label.

Only two correlations are implemented, matching the Phase 5 spec's explicit
examples — no speculative correlations were added:
  1. Sales down + Inventory excess -> Possible Excess Inventory Risk
  2. Outstanding risk + declining revenue -> Liquidity Risk (see the
     "cash flow" substitution note in INSIGHT_ENGINE_RULES.md — no agent in
     this codebase computes a literal "cash flow" trend, so this uses the
     closest real, verified proxy: OutstandingAgent's risk classification
     combined with a declining revenue trend from ForecastingAgent/
     SalesIntelligenceAgent, named honestly as a proxy, not fabricated as
     a real cash-flow metric).
"""
from __future__ import annotations

from enum import Enum
from typing import Any

from agent_core.base.agent_result import AgentResult

# ----------------------------------------------------------------------
# Data quality
# ----------------------------------------------------------------------


class DataQuality(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


def _classify_component(quality_str: str | None, freshness_warning: Any = None) -> str:
    """Classifies one data_quality string (the free-text labels every
    agent already attaches — 'real', 'estimated', 'heuristic',
    'derived — ...', 'real but stale (~107 days)', etc.) into one of
    'real' / 'estimated' / 'stale' / 'unknown'."""
    text = (quality_str or "").lower()
    if freshness_warning:
        return "stale"
    if "stale" in text:
        return "stale"
    if "heuristic" in text or "estimated" in text:
        return "estimated"
    if "real" in text or "derived" in text:
        return "real"
    return "unknown"


def assess_data_quality(components: list[tuple[str, str | None, Any]]) -> tuple[DataQuality, str]:
    """components: list of (label, data_quality_string, freshness_warning).
    Returns (DataQuality, human-readable reason)."""
    if not components:
        return DataQuality.LOW, "No components available to assess."

    classifications = [(label, _classify_component(q, fw)) for label, q, fw in components]
    stale = [label for label, c in classifications if c == "stale"]
    estimated = [label for label, c in classifications if c == "estimated"]
    real = [label for label, c in classifications if c == "real"]
    unknown = [label for label, c in classifications if c == "unknown"]

    if real and not stale and not estimated and not unknown:
        return DataQuality.HIGH, f"All {len(real)} component(s) are real and current: {', '.join(real)}."

    if stale and real:
        return (
            DataQuality.MEDIUM,
            f"Mixes real/current data ({', '.join(real)}) with stale data ({', '.join(stale)}) — "
            "combined result is only as reliable as its stalest real input.",
        )

    if estimated and not stale:
        return (
            DataQuality.MEDIUM,
            f"Includes heuristic/estimated component(s) ({', '.join(estimated)}) — not fabricated "
            "values, but not derived from real historical data either.",
        )

    if stale and not real:
        return DataQuality.LOW, f"All contributing data is stale: {', '.join(stale)}."

    return DataQuality.LOW, f"Data quality could not be confirmed for: {', '.join(unknown or estimated or stale)}."


# ----------------------------------------------------------------------
# Outstanding data authority rule
# ----------------------------------------------------------------------

OUTSTANDING_DATA_SOURCE_DISCREPANCY = "OUTSTANDING_DATA_SOURCE_DISCREPANCY"


def check_outstanding_discrepancy(agent_results: dict[str, AgentResult]) -> dict[str, Any] | None:
    """Returns a warning dict if both the authoritative OutstandingAgent
    figure AND the non-authoritative SQLite-sourced figure (surfaced via
    ForecastingAgent's TREND_PROJECTION Collection Risk item, which already
    carries its own source_caveat — see FORECASTING_AGENT_CAPABILITY_REPORT.md)
    are present in this run. Never averages or merges them."""
    outstanding_result = agent_results.get("outstanding_agent")
    forecasting_result = agent_results.get("forecasting_agent")

    authoritative_total = None
    if outstanding_result:
        total_section = outstanding_result.data.get("total_outstanding")
        if isinstance(total_section, dict):
            authoritative_total = total_section.get("total_outstanding")

    discrepant_figure = None
    if forecasting_result:
        trend = forecasting_result.data.get("trend_projection", {})
        for risk in trend.get("risks", []) if isinstance(trend, dict) else []:
            if "collection" in str(risk.get("category", "")).lower():
                discrepant_figure = risk.get("risk")
                break

    if authoritative_total is not None and discrepant_figure is not None:
        return {
            "warning": OUTSTANDING_DATA_SOURCE_DISCREPANCY,
            "authoritative_source": "outstanding_agent (smart_accounts.py, Phase 2.5-corrected)",
            "authoritative_value": authoritative_total,
            "non_authoritative_source": "forecasting_agent.trend_projection (data/permaweld.db SQLite 'outstanding' table)",
            "non_authoritative_value_description": discrepant_figure,
            "resolution": (
                "The authoritative_value is used for all correlation and insight generation "
                "in this run. The non-authoritative figure is reported for transparency only "
                "and was NOT averaged, merged, or otherwise combined with the authoritative one."
            ),
        }
    return None


# ----------------------------------------------------------------------
# Correlations
# ----------------------------------------------------------------------


def _sales_declining(agent_results: dict[str, AgentResult]) -> bool:
    sales = agent_results.get("sales_intelligence_agent")
    if sales and any(f.get("type") == "monthly_revenue_drop" for f in sales.findings):
        return True
    forecasting = agent_results.get("forecasting_agent")
    if forecasting:
        trend = str(forecasting.data.get("sales_forecast", {}).get("trend", "")).lower()
        if "declin" in trend:
            return True
    return False


def _inventory_excess(agent_results: dict[str, AgentResult]) -> dict[str, Any] | None:
    inventory = agent_results.get("inventory_agent")
    if inventory:
        excess = inventory.data.get("excess_stock", {})
        if isinstance(excess, dict) and excess.get("count", 0) > 0:
            return excess
    return None


def _outstanding_risk_present(agent_results: dict[str, AgentResult], authoritative_total: float | None) -> bool:
    outstanding = agent_results.get("outstanding_agent")
    if not outstanding:
        return False
    risk = outstanding.data.get("risk_analysis", {})
    if isinstance(risk, dict):
        counts = risk.get("counts_by_risk", {})
        if counts.get("CRITICAL", 0) > 0 or counts.get("HIGH", 0) > 0:
            return True
    return False


def combine_insights(agent_results: dict[str, AgentResult]) -> dict[str, Any]:
    """The main entry point. Returns a plain dict — the orchestrator wraps
    this into the final AgentResult-shaped combined output."""
    correlated_findings: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    discrepancy = check_outstanding_discrepancy(agent_results)
    if discrepancy:
        warnings.append(discrepancy)
    authoritative_outstanding_total = discrepancy["authoritative_value"] if discrepancy else (
        (agent_results.get("outstanding_agent").data.get("total_outstanding", {}) or {}).get("total_outstanding")
        if agent_results.get("outstanding_agent") else None
    )

    excess = _inventory_excess(agent_results)
    if _sales_declining(agent_results) and excess:
        correlated_findings.append({
            "type": "possible_excess_inventory_risk",
            "severity": "medium",
            "message": (
                f"Sales trend is declining while {excess.get('count', 0)} product(s) show excess/"
                "unmoving stock — inventory levels may no longer match current demand."
            ),
            "supporting_signals": ["sales decline (sales_intelligence_agent/forecasting_agent)", "excess stock (inventory_agent)"],
        })

    if _outstanding_risk_present(agent_results, authoritative_outstanding_total) and _sales_declining(agent_results):
        correlated_findings.append({
            "type": "liquidity_risk",
            "severity": "high",
            "message": (
                "Outstanding receivables risk is elevated (CRITICAL/HIGH-risk clients present, "
                "authoritative source) while the sales revenue trend is declining — a proxy for "
                "liquidity pressure. Note: no agent in this codebase computes a literal 'cash flow' "
                "trend; this uses the closest real, verified signals instead of fabricating one."
            ),
            "supporting_signals": ["outstanding risk (outstanding_agent, authoritative)", "revenue decline (sales_intelligence_agent/forecasting_agent)"],
        })

    quality_components: list[tuple[str, str | None, Any]] = []
    for agent_id, result in agent_results.items():
        for section_name, section in (result.data.items() if isinstance(result.data, dict) else []):
            if isinstance(section, dict) and "data_quality" in section:
                quality_components.append((f"{agent_id}.{section_name}", section.get("data_quality"), section.get("freshness_warning")))

    data_quality, quality_reason = assess_data_quality(quality_components)

    return {
        "correlated_findings": correlated_findings,
        "warnings": warnings,
        "data_quality": data_quality.value,
        "data_quality_reason": quality_reason,
        "authoritative_outstanding_total": authoritative_outstanding_total,
    }
