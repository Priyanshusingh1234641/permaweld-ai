"""AI Interaction Quality Pipeline — Phase 48, extended Phase 49 Section 15.

Deterministic, read-only aggregation over the real, persisted
agent_core.llm.feedback.AiFeedbackStore — mirrors the exact
read-only-view-over-a-real-store pattern agent_core/learning/accumulation.py
and agent_core/learning/dataset_readiness.py already use for recommendation
evidence. Nothing here recomputes a business figure, trains anything, or
invents a threshold; every count is a direct tally of real, persisted
FeedbackRecord fields.

Pipeline (Section 5): AI interaction -> feedback -> classification ->
evidence -> evaluation. The "classification" step is the FeedbackRecord's
own `issue_category` (one of agent_core.llm.feedback's taxonomy, set by
the person giving feedback, never inferred here); this module is the
"evidence -> evaluation" half — turning a list of real feedback records
into an honest summary and, where the evidence actually supports it, a
deterministic improvement candidate.

Phase 49 Section 15 added 5 categories specifically for multi-tool/
cross-domain complex questions (MULTI_TOOL_SUCCESS,
MULTI_TOOL_MISSED_DATA, MULTI_TOOL_WRONG_TOOL,
CROSS_DOMAIN_IDENTITY_ERROR, UNSUPPORTED_INFERENCE) to the existing
9-value Phase 48 taxonomy — this module was extended in place (same
functions, same summary shape, additive categories), never duplicated
into a second quality-pipeline module, per Section 15's own explicit
"Do not duplicate the existing feedback architecture."
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from agent_core.llm.feedback import (
    CORRECT,
    CROSS_DOMAIN_IDENTITY_ERROR,
    INCORRECT_FACT,
    MISSING_DATA,
    MULTI_TOOL_MISSED_DATA,
    MULTI_TOOL_SUCCESS,
    MULTI_TOOL_WRONG_TOOL,
    NEEDS_CLARIFICATION,
    OTHER,
    SYSTEM_ERROR,
    UNHELPFUL_REASONING,
    UNSUPPORTED_INFERENCE,
    WRONG_CUSTOMER,
    WRONG_TOOL,
    FeedbackRecord,
)

# Phase 49 — MULTI_TOOL_SUCCESS joins CORRECT as a positive-outcome
# category: neither should ever generate a "top recurring problem" entry
# or an improvement candidate (there is no defect to review when the
# category IS the success case). Found via this phase's own test suite —
# generate_improvement_candidates() originally excluded only CORRECT.
POSITIVE_CATEGORIES = frozenset({CORRECT, MULTI_TOOL_SUCCESS})

ALL_CATEGORIES = (
    CORRECT,
    NEEDS_CLARIFICATION,
    INCORRECT_FACT,
    WRONG_CUSTOMER,
    MISSING_DATA,
    WRONG_TOOL,
    UNHELPFUL_REASONING,
    SYSTEM_ERROR,
    OTHER,
    MULTI_TOOL_SUCCESS,
    MULTI_TOOL_MISSED_DATA,
    MULTI_TOOL_WRONG_TOOL,
    CROSS_DOMAIN_IDENTITY_ERROR,
    UNSUPPORTED_INFERENCE,
)

# Phase 48 Section 11 (extended Phase 49) — a fixed, documented severity
# mapping per category. WRONG_CUSTOMER/INCORRECT_FACT/
# CROSS_DOMAIN_IDENTITY_ERROR are HIGH (identity mistakes and invented
# causal claims are high risk per Section 7/Phase 49 Section 6);
# MISSING_DATA/WRONG_TOOL/MULTI_TOOL_MISSED_DATA/MULTI_TOOL_WRONG_TOOL are
# MEDIUM (real gaps, but the system correctly declined rather than
# fabricating); the rest are LOW. Fixed lookup table, never a per-instance
# invented score. UNSUPPORTED_INFERENCE is HIGH — an invented cause
# presented as fact is exactly the failure mode Phase 49 Section 6 singles
# out as unacceptable.
_SEVERITY_BY_CATEGORY = {
    WRONG_CUSTOMER: "HIGH",
    INCORRECT_FACT: "HIGH",
    CROSS_DOMAIN_IDENTITY_ERROR: "HIGH",
    UNSUPPORTED_INFERENCE: "HIGH",
    MISSING_DATA: "MEDIUM",
    WRONG_TOOL: "MEDIUM",
    SYSTEM_ERROR: "MEDIUM",
    MULTI_TOOL_MISSED_DATA: "MEDIUM",
    MULTI_TOOL_WRONG_TOOL: "MEDIUM",
    NEEDS_CLARIFICATION: "LOW",
    UNHELPFUL_REASONING: "LOW",
    OTHER: "LOW",
}

# Section 11's "recommended_change" text is a fixed template per category
# — a documented, human-reviewable STARTING POINT for the human who must
# approve any real change (Section 13), never applied automatically.
_RECOMMENDED_CHANGE_BY_CATEGORY = {
    WRONG_CUSTOMER: "Review Customer Identity resolution wording in the affected tool(s) — confirm ambiguous/UNMATCHED cases are being reported, not silently guessed.",
    INCORRECT_FACT: "Review the affected tool's returned data shape and the system prompt's grounding instructions for the affected question type.",
    MISSING_DATA: "Review whether the affected tool genuinely lacks this data, or whether it exists but isn't being requested/returned.",
    WRONG_TOOL: "Review the affected tool's schema description for clearer selection guidance (Section 9 tool-selection analysis).",
    UNHELPFUL_REASONING: "Review the system prompt's answer-structure guidance for the affected question type.",
    SYSTEM_ERROR: "Investigate the affected tool/service for the underlying failure (see agent_core.llm.telemetry for correlated error counts).",
    NEEDS_CLARIFICATION: "Review whether the affected tool/question type needs an explicit disambiguation prompt.",
    OTHER: "Read the explanation text directly (case-by-case; no fixed pattern detected from the category alone).",
    MULTI_TOOL_MISSED_DATA: "Review whether a multi-tool question is correctly calling every tool it needs — see agent_core.llm.quality.analyze_tool_selection().",
    MULTI_TOOL_WRONG_TOOL: "Review tool schema descriptions for clearer multi-tool selection guidance on the affected complex-question category.",
    CROSS_DOMAIN_IDENTITY_ERROR: "Review the system prompt's multi-customer identity guidance (Phase 49 Section 4/12) — confirm each named customer is being independently resolved, never merged by name similarity.",
    UNSUPPORTED_INFERENCE: "Review the system prompt's OBSERVED FACT / REASONABLE INTERPRETATION / UNKNOWN CAUSE guidance (Phase 49 Section 6) for the affected question type.",
}

# Confidence buckets from real evidence volume alone — never an ML
# confidence score, just an honest "how many real reports support this"
# signal, exactly the same spirit as training_readiness.py's refusal to
# invent a training-readiness threshold.
def _confidence_from_count(count: int) -> str:
    if count >= 6:
        return "HIGH"
    if count >= 3:
        return "MEDIUM"
    return "LOW"


def summarize_quality(records: list[FeedbackRecord]) -> dict[str, Any]:
    """Section 10 — the lightweight management summary. Counts by
    category (explicit key per category, 0 when no evidence exists —
    never omitted, so a caller never has to guess whether a 0 means "no
    problem" or "not computed"), top recurring (category, first-tool)
    combinations, and a simple honest recent-vs-earlier trend (chronological
    halves — not a fabricated statistical trend)."""
    total = len(records)
    by_category = {cat: 0 for cat in ALL_CATEGORIES}
    for r in records:
        cat = r.issue_category if r.issue_category in by_category else (CORRECT if r.accepted else None)
        if cat is not None:
            by_category[cat] += 1

    # "Top recurring problems" — (category, primary tool) pairs, for every
    # non-positive-outcome record that named at least one tool.
    problem_pairs = Counter(
        (r.issue_category, r.tools_used[0] if r.tools_used else "no_tool")
        for r in records
        if r.issue_category and r.issue_category not in POSITIVE_CATEGORIES
    )
    top_recurring = [
        {"category": cat, "tool": tool, "count": count}
        for (cat, tool), count in problem_pairs.most_common(5)
    ]

    # Recent trend: chronological order is already the store's append
    # order for distinct request_ids; split in half and compare accept
    # rates. With < 4 records this is too small to be meaningful — report
    # that honestly instead of a misleading percentage.
    trend: dict[str, Any]
    if total < 4:
        trend = {"status": "INSUFFICIENT_DATA", "reason": f"only {total} record(s) — need at least 4 to compare halves"}
    else:
        mid = total // 2
        earlier, recent = records[:mid], records[mid:]
        earlier_rate = sum(1 for r in earlier if r.accepted) / len(earlier)
        recent_rate = sum(1 for r in recent if r.accepted) / len(recent)
        trend = {
            "status": "COMPUTED",
            "earlier_accept_rate": round(earlier_rate, 3),
            "recent_accept_rate": round(recent_rate, 3),
            "earlier_count": len(earlier),
            "recent_count": len(recent),
        }

    return {
        "total_evaluated_interactions": total,
        "by_category": by_category,
        "top_recurring_problems": top_recurring,
        "recent_trend": trend,
    }


_MIN_TREND_PERIOD_EXAMPLES = 5  # structural minimum to compare two periods at all — see module docstring re: never inventing a threshold to force a claim


def quality_trend(examples: list[Any], period_days: int = 7) -> dict[str, Any]:
    """Phase 51 Section 19 — a lightweight CURRENT-period vs PREVIOUS-period
    comparison of real evaluation verdicts (CORRECT/INCORRECT/INCONCLUSIVE,
    from agent_core.llm.evaluation — a richer, evidence-backed signal than
    the plain accepted-boolean halves summarize_quality()'s own
    "recent_trend" already compares). Takes agent_core.llm.dataset's
    LearningExample objects so evaluation is never recomputed here.

    Operates on REAL examples only (Section 12) and reports raw counts for
    both periods unconditionally; only computes a rate or names a
    direction ("IMPROVING"/"WORSENING"/"STABLE") when BOTH periods clear
    _MIN_TREND_PERIOD_EXAMPLES — otherwise it reports the counts and
    explicitly labels the comparison INSUFFICIENT_DATA rather than
    manufacturing a trend claim from a handful of examples (Section 19's
    own explicit instruction)."""
    from datetime import datetime, timedelta, timezone

    real = [e for e in examples if not e.is_synthetic]
    if not real:
        return {"status": "INSUFFICIENT_DATA", "reason": "no real examples", "current_period": None, "previous_period": None}

    now = datetime.now(timezone.utc)
    cutoff_current = now - timedelta(days=period_days)
    cutoff_previous = now - timedelta(days=2 * period_days)

    def _parse(ts: str) -> datetime:
        dt = datetime.fromisoformat(ts)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    current = [e for e in real if _parse(e.created_at) >= cutoff_current]
    previous = [e for e in real if cutoff_previous <= _parse(e.created_at) < cutoff_current]

    def _period_summary(group: list[Any]) -> dict[str, Any]:
        counts = Counter(e.evaluation for e in group)
        evaluable = counts.get("CORRECT", 0) + counts.get("INCORRECT", 0)
        return {
            "example_count": len(group),
            "correct": counts.get("CORRECT", 0),
            "incorrect": counts.get("INCORRECT", 0),
            "inconclusive": counts.get("INCONCLUSIVE", 0),
            "correct_rate_of_evaluable": round(counts.get("CORRECT", 0) / evaluable, 3) if evaluable else None,
        }

    current_summary = _period_summary(current)
    previous_summary = _period_summary(previous)

    if len(current) < _MIN_TREND_PERIOD_EXAMPLES or len(previous) < _MIN_TREND_PERIOD_EXAMPLES:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": (
                f"need at least {_MIN_TREND_PERIOD_EXAMPLES} real examples in EACH of the current and previous "
                f"{period_days}-day periods to compare — have {len(current)} current, {len(previous)} previous"
            ),
            "current_period": current_summary,
            "previous_period": previous_summary,
        }

    direction = "STABLE"
    if current_summary["correct_rate_of_evaluable"] is not None and previous_summary["correct_rate_of_evaluable"] is not None:
        delta = current_summary["correct_rate_of_evaluable"] - previous_summary["correct_rate_of_evaluable"]
        if delta > 0.05:
            direction = "IMPROVING"
        elif delta < -0.05:
            direction = "WORSENING"
    return {
        "status": "COMPUTED",
        "period_days": period_days,
        "direction": direction,
        "current_period": current_summary,
        "previous_period": previous_summary,
    }


def generate_improvement_candidates(records: list[FeedbackRecord]) -> list[dict[str, Any]]:
    """Section 11 — one deterministic candidate per non-positive-outcome
    category (i.e. never CORRECT or MULTI_TOOL_SUCCESS) that has at least
    one real piece of evidence. Never applies anything; returns plain
    dicts the caller (agent_core.llm.improvement_candidates) persists as
    IDENTIFIED candidates for human review."""
    by_category: dict[str, list[FeedbackRecord]] = {}
    for r in records:
        if r.issue_category and r.issue_category not in POSITIVE_CATEGORIES:
            by_category.setdefault(r.issue_category, []).append(r)

    candidates = []
    for category, group in by_category.items():
        tool_counts = Counter(r.tools_used[0] for r in group if r.tools_used)
        affected_tool = tool_counts.most_common(1)[0][0] if tool_counts else None
        candidates.append(
            {
                "issue": f"{len(group)} interaction(s) reported as {category}" + (f" (most often involving {affected_tool})" if affected_tool else ""),
                "evidence_count": len(group),
                "affected_category": category,
                "affected_tool_area": affected_tool,
                "severity": _SEVERITY_BY_CATEGORY.get(category, "LOW"),
                "confidence": _confidence_from_count(len(group)),
                "recommended_change": _RECOMMENDED_CHANGE_BY_CATEGORY.get(category, "Review the underlying feedback explanations."),
            }
        )
    # Highest-severity, highest-evidence first — a deterministic, stable
    # sort a human reviewer can trust to mean the same thing every time.
    severity_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    candidates.sort(key=lambda c: (severity_rank.get(c["severity"], 3), -c["evidence_count"]))
    return candidates


def analyze_tool_selection(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Section 9 — question -> selected tool -> expected tool -> result.
    Takes plain dicts with at minimum {"question", "tools_used",
    "expected_tools"} rather than FeedbackRecord, since this is designed
    to run over real saved pilot evidence (Phase 45/46's own ground-truth
    tables) as well as live feedback records that carry an
    reviewer-supplied expected_tools list — see the Phase 48 report for
    the real evidence this was actually run against."""
    total = len(records)
    correct_tool = 0
    wrong_tool = 0
    no_tool_when_required = 0
    unnecessary_tools = 0
    mismatches: list[dict[str, Any]] = []

    for rec in records:
        used = set(rec.get("tools_used") or [])
        expected = set(rec.get("expected_tools") or [])
        if not expected:
            continue
        if not used:
            no_tool_when_required += 1
            mismatches.append({"question": rec.get("question"), "issue": "no_tool_when_required", "expected": sorted(expected)})
            continue
        if used == expected:
            correct_tool += 1
            continue
        if used.issuperset(expected) and len(used) > len(expected):
            unnecessary_tools += 1
            mismatches.append({"question": rec.get("question"), "issue": "unnecessary_tools", "used": sorted(used), "expected": sorted(expected)})
            continue
        wrong_tool += 1
        mismatches.append({"question": rec.get("question"), "issue": "wrong_tool", "used": sorted(used), "expected": sorted(expected)})

    return {
        "total_with_known_expected_tool": correct_tool + wrong_tool + no_tool_when_required + unnecessary_tools,
        "total_records_considered": total,
        "correct_tool": correct_tool,
        "wrong_tool": wrong_tool,
        "no_tool_when_required": no_tool_when_required,
        "unnecessary_tools": unnecessary_tools,
        "mismatches": mismatches,
    }
