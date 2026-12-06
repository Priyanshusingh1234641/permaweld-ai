"""Daily Business Intelligence — Smart Features Phase 1.

Presentation-layer composition only. Every number here is read directly
from an existing, already-verified agent_core agent result (or, for
`compute_most_recent_sales_day`, a plain filter over the exact dataframe
SalesIntelligenceAgent already loads) — nothing in this file re-derives or
recalculates a business figure. See SMART_FEATURES_ARCHITECTURE_AUDIT.md,
OUTSTANDING_INTELLIGENCE_AUDIT.md, and SMART_STOCK_DATA_AUDIT.md for the full
source audit this composition relies on, and
DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md for why each design choice below
(deterministic briefing text, excluded signals, "most recent day" instead of
a naive "today") was made.
"""
from __future__ import annotations

from typing import Any


def compute_most_recent_sales_day() -> dict[str, Any]:
    """Thin wrapper — the real logic now lives in
    agent_core.agents._shared_sales_data.most_recent_recorded_day() (moved
    there during Smart Features Phase 2 so
    agent_core/snapshots/snapshot_capture.py can reuse it without
    agent_core depending on fastapi_service). Kept here, under this same
    name, purely so this module's existing callers/tests
    (tests/test_smart_phase1_daily_summary.py) do not need to change."""
    from agent_core.agents._shared_sales_data import most_recent_recorded_day

    return most_recent_recorded_day()


def _fmt_inr(value: float | None) -> str:
    """Real bug fix, 2026-11-20 — now reuses the SAME shared Indian-
    grouping helper every other Indian-currency consumer in this app
    uses, instead of plain Western 3-digit comma grouping.

    Second fix, 2026-12-06: this raised TypeError on None. None is the
    honest DATA_NOT_AVAILABLE figure — outstanding returns it when Tally
    has no bill-wise data for the current company (owner requirement 3:
    "show 'Not available' ... NEVER fall back to any Excel file") — and
    the daily briefing crashed outright instead of saying so. Found by
    the no-Excel guard work; the same class of bug as
    OutstandingAgent._build_summary() and the daily snapshot's own
    float() call."""
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    if value is None:
        return "Not available"
    return apply_indian_number_grouping(f"Rs {value:,.0f}")


def build_daily_briefing(
    sales: dict[str, Any], outstanding: dict[str, Any], stock: dict[str, Any], risks: dict[str, Any]
) -> dict[str, Any]:
    """Deterministic, template-composed briefing — NOT an LLM call.

    Every line below reads a field already present in one of the four
    dispatched AgentResult dicts passed in. This is a deliberate Phase 1
    design choice (see DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md): a
    template can never invent a number that isn't already in the structured
    data next to it, which is the strongest possible guarantee against the
    "must never invent numbers or facts" requirement. The existing
    LLM-generated Daily Briefing (agents/orchestrator.py, shown at
    /daily-intelligence) is untouched and remains available separately.
    """
    sections: dict[str, list[str]] = {"sales": [], "outstanding": [], "stock": [], "risks": [], "actions": []}

    # --- Sales ---
    recent_day = sales.get("most_recent_day") or {}
    if recent_day.get("data_quality") == "real":
        label = "Today's sales" if recent_day.get("is_today") else f"Most recent recorded sales ({recent_day.get('date')})"
        sections["sales"].append(
            f"{label}: {_fmt_inr(recent_day.get('revenue', 0))} across {recent_day.get('transaction_count', 0)} transaction(s)."
        )
        if recent_day.get("note"):
            sections["sales"].append(recent_day["note"])
    else:
        sections["sales"].append("Today's sales: DATA NOT AVAILABLE.")

    sales_summary = (sales.get("data") or {}).get("sales_summary")
    if sales_summary and sales_summary.get("data_quality") == "real":
        date_range = sales_summary.get("date_range") or {}
        sections["sales"].append(
            f"Sales register total: {_fmt_inr(sales_summary.get('total_revenue', 0))} across "
            f"{sales_summary.get('total_transactions', 0)} transactions ({date_range.get('from')} to {date_range.get('to')})."
        )
        if sales_summary.get("freshness_warning"):
            sections["sales"].append(f"Freshness: {sales_summary['freshness_warning']}")

    # --- Outstanding ---
    total_outstanding = (outstanding.get("data") or {}).get("total_outstanding")
    if total_outstanding and total_outstanding.get("data_quality") == "real":
        sections["outstanding"].append(
            f"Total outstanding (authoritative): {_fmt_inr(total_outstanding.get('total_outstanding', 0))} "
            f"across {total_outstanding.get('overdue_count', 0)} overdue account(s)."
        )
    else:
        sections["outstanding"].append("Total outstanding: DATA NOT AVAILABLE.")

    risk_analysis = (outstanding.get("data") or {}).get("risk_analysis")
    if risk_analysis and risk_analysis.get("counts_by_risk"):
        counts = risk_analysis["counts_by_risk"]
        if counts.get("CRITICAL", 0) > 0:
            sections["outstanding"].append(f"Critical attention required: {counts['CRITICAL']} client(s) at CRITICAL outstanding risk.")

    # Smart Features Phase 3 — priority customers for collection, reusing
    # OutstandingAgent's own COLLECTION_PRIORITY capability (already
    # dispatched above with this same capability list) — not a new ranking.
    collection_priority = (outstanding.get("data") or {}).get("collection_priority")
    if collection_priority and collection_priority.get("top_priority"):
        top_names = [c.get("client", "") for c in collection_priority["top_priority"][:3] if c.get("client")]
        if top_names:
            sections["outstanding"].append(f"Priority customers for collection: {', '.join(top_names)}.")

    trend = (outstanding.get("data") or {}).get("trend_analysis")
    if trend and trend.get("status") == "DATA_NOT_AVAILABLE":
        # OutstandingAgent's own TREND_ANALYSIS capability has no historical
        # data to work with (it never has — see outstanding_agent.py) and
        # always reports this honestly. The real day-over-day comparison
        # DOES exist as of Smart Features Phase 2/3, but as a separate
        # snapshot-based feature (agent_core/snapshots/,
        # agent_core/outstanding_intelligence/outstanding_comparison.py) —
        # this line must not imply that feature doesn't exist just because
        # this one capability field is unavailable.
        sections["outstanding"].append(
            "Change since yesterday (via OutstandingAgent.TREND_ANALYSIS): DATA NOT AVAILABLE — "
            "see the 'Compared With Previous Snapshot' section below for the real day-over-day comparison."
        )

    # --- Stock ---
    stock_summary = (stock.get("data") or {}).get("summary")
    if stock_summary and stock_summary.get("data_quality") == "real":
        sections["stock"].append(
            f"{stock_summary.get('total_products', 0)} products tracked; "
            f"{stock_summary.get('low_stock', 0)} low stock, {stock_summary.get('out_of_stock', 0)} out of stock."
        )
    else:
        sections["stock"].append("Stock summary: DATA NOT AVAILABLE.")
    sections["stock"].append(
        "Low-stock threshold is a flat <5-unit cutoff applied identically to every product (HEURISTIC, not tuned per product)."
    )

    # --- Risks — combined findings from all four dispatched agents ---
    all_findings: list[dict[str, Any]] = []
    for agent_result in (sales, outstanding, stock, risks):
        all_findings.extend(agent_result.get("findings") or [])
    high = [f for f in all_findings if f.get("severity") == "high"]
    if high:
        for f in high[:5]:
            sections["risks"].append(f.get("message", ""))
    else:
        sections["risks"].append("No high-severity findings today.")

    # --- Actions — combined recommendations from all four dispatched agents ---
    all_recs: list[str] = []
    for agent_result in (sales, outstanding, stock, risks):
        all_recs.extend(agent_result.get("recommendations") or [])
    sections["actions"] = all_recs[:5] if all_recs else ["No specific actions recommended today."]

    return {
        "generated_by": "deterministic template composition (not an LLM call) — every line traces to a field already present in the sales/outstanding/stock/risks sections of this same response",
        "sections": sections,
    }


def format_daily_briefing_email(briefing: dict[str, Any], generated_at: str) -> tuple[str, str]:
    """Phase 12, Part 8 — plain-text email rendering of the exact same
    deterministic briefing object already shown on Command Center. Returns
    (subject, body_text). No new content is generated here — every line is
    copied verbatim from `briefing["sections"]`."""
    sections = briefing.get("sections", {})
    lines = [f"Permaweld Daily Business Briefing — {generated_at}", ""]
    section_titles = {
        "sales": "SALES",
        "outstanding": "OUTSTANDING",
        "stock": "STOCK",
        "risks": "TOP RISKS",
        "actions": "RECOMMENDED ACTIONS",
    }
    for key, title in section_titles.items():
        section_lines = sections.get(key) or []
        if not section_lines:
            continue
        lines.append(title)
        lines.extend(f"- {line}" for line in section_lines)
        lines.append("")
    lines.append(f"({briefing.get('generated_by', 'deterministic template composition')})")
    return f"Permaweld Daily Briefing — {generated_at[:10]}", "\n".join(lines)


_FEED_SOURCE_META = {
    "sales": ("SalesIntelligenceAgent", "/sales"),
    "outstanding": ("OutstandingAgent", "/outstanding"),
    "stock": ("InventoryAgent", "/stock-intelligence"),
    "risks": ("Automation/Risk status", "/command-center"),
}


def build_recommendation_feed(
    sales: dict[str, Any], outstanding: dict[str, Any], stock: dict[str, Any], risks: dict[str, Any]
) -> list[dict[str, Any]]:
    """Smart Business Recommendation Engine (Phase 12, Part 3) — a
    deterministic, non-LLM feed. Every item below is built from data these
    same four agents already computed for build_daily_briefing() above; no
    new business calculation is introduced here, and nothing is invented.

    Every item carries all 6 required fields: recommendation, why, source,
    data_quality, severity, related_page.
    """
    items: list[dict[str, Any]] = []

    # --- Per-customer: OutstandingAgent's real collection_priority list
    # (already client name + total_pending + risk classification — the
    # exact "Review Customer X" shape) ---
    collection_priority = (outstanding.get("data") or {}).get("collection_priority") or {}
    for c in (collection_priority.get("top_priority") or [])[:5]:
        if c.get("risk") in ("CRITICAL", "HIGH") and c.get("client"):
            items.append(
                {
                    "recommendation": f"Review {c['client']}",
                    "why": (
                        f"Classified {c['risk']} risk — total pending {_fmt_inr(c.get('total_pending', 0))} "
                        "(OutstandingAgent's existing aging-bucket + amount-threshold rule)."
                    ),
                    "source": "OutstandingAgent (collection_priority)",
                    "data_quality": collection_priority.get("data_quality", "derived"),
                    "severity": c["risk"].lower(),
                    "related_page": "/outstanding",
                    # Phase 29 — the same real client name already used to
                    # build the "recommendation"/"why" strings above,
                    # additionally surfaced as its own structured field so
                    # the learning layer can resolve canonical customer
                    # identity from a real field rather than parsing text.
                    # No new computation: this is the exact same c["client"]
                    # value, never a fabricated or reformatted name.
                    "customer_name": c["client"],
                    # Phase 30 — the exact real values already computed
                    # above (risk, total_pending), surfaced as a small,
                    # bounded structured snapshot so a point-in-time
                    # observation can be captured without re-deriving or
                    # duplicating OutstandingAgent's own calculation.
                    "feature_snapshot": {"risk": c["risk"], "total_pending": c.get("total_pending")},
                }
            )

    # --- Per-product: InventoryAgent's real reorder_recommendations
    # (STRONG only — WEAK is explicitly "less certain" per the agent's own
    # definition, and is not surfaced as an actionable item here) ---
    reorder = (stock.get("data") or {}).get("reorder_recommendations") or {}
    for product in (reorder.get("strong_candidates") or [])[:5]:
        items.append(
            {
                "recommendation": f"Review stock for {product}",
                "why": "Out of stock AND has real recent dispatch activity in the movement log (STRONG reorder candidate).",
                "source": "InventoryAgent (reorder_recommendations)",
                "data_quality": reorder.get("data_quality", "derived"),
                "severity": "high",
                "related_page": "/stock-intelligence",
            }
        )

    # --- Agent-level: each agent's own already-generated recommendation
    # strings, paired with that same agent's real findings as the "why"
    # evidence (not a fabricated one-to-one link — a recommendation is
    # already computed from that agent's whole findings set, not one
    # single finding, so all of that agent's findings are shown as the
    # supporting evidence, honestly). ---
    for key, agent_result in (("sales", sales), ("outstanding", outstanding), ("stock", stock), ("risks", risks)):
        name, page = _FEED_SOURCE_META[key]
        recs = agent_result.get("recommendations") or []
        if not recs:
            continue
        findings = agent_result.get("findings") or []
        high_messages = [f.get("message", "") for f in findings if f.get("severity") == "high"]
        severity = "high" if high_messages else ("medium" if findings else "low")
        why = "; ".join(m for m in high_messages if m) or (
            "Derived from this agent's current real findings." if findings else "No specific finding triggered this — a general, standing recommendation."
        )
        data_quality = "real" if agent_result.get("status") == "success" else "DATA NOT AVAILABLE"
        for rec in recs:
            items.append(
                {
                    "recommendation": rec,
                    "why": why,
                    "source": name,
                    "data_quality": data_quality,
                    "severity": severity,
                    "related_page": page,
                }
            )

    return items
