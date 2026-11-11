"""Shared per-client outstanding risk classification, used by both
OutstandingAgent (Phase 3) and BusinessMonitoringAgent's "outstanding_risk"
signal (Phase 3 Part 7 extension) — kept in one place so the risk rule
documented in OUTSTANDING_AGENT_CAPABILITY_REPORT.md exists exactly once,
per "do not duplicate business logic unnecessarily."
"""
from __future__ import annotations

from typing import Any

from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

BUCKET_SEVERITY = {
    "days_180_360": "CRITICAL",
    "days_360_plus": "CRITICAL",
    "days_90_180": "HIGH",
    "days_60_90": "MEDIUM",
    "days_30_60": "MEDIUM",
    "days_0_30": "LOW",
}
SEVERITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def classify_client_risk(df) -> list[dict[str, Any]]:
    """df is the DataFrame returned by smart_accounts.load_outstanding()
    (post Phase 2.5 + Phase 3 fixes) — one row per bill, client_name +
    pending_amount + exactly one populated aging-bucket column."""
    if df is None or df.empty:
        return []
    bucket_cols = [c for c in BUCKET_SEVERITY if c in df.columns]
    rows = []
    for client, grp in df.groupby("client_name"):
        total = float(grp["pending_amount"].sum()) if "pending_amount" in grp.columns else 0.0
        worst = "LOW"
        for col in bucket_cols:
            if grp[col].sum() > 0:
                sev = BUCKET_SEVERITY[col]
                if SEVERITY_ORDER.index(sev) > SEVERITY_ORDER.index(worst):
                    worst = sev
        if total >= DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT and worst != "CRITICAL":
            worst = "CRITICAL"
        rows.append({"client": str(client), "total_pending": total, "risk": worst})
    return sorted(rows, key=lambda r: (SEVERITY_ORDER.index(r["risk"]), r["total_pending"]), reverse=True)


def risk_counts(client_risk: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for c in client_risk:
        counts[c["risk"]] += 1
    return counts


# MASTER TASK v4, Phase 9b — OutstandingAgent and BusinessMonitoringAgent's
# "outstanding_risk" signal both emit a "clients_at_critical_risk" finding
# off the exact same risk_counts() above, but previously hand-wrote two
# slightly different message strings for it. One shared message, not two
# copies that can silently drift — same reasoning classify_client_risk()
# and risk_counts() above already follow.
def critical_risk_message(critical_count: int) -> str:
    return f"{critical_count} client(s) classified CRITICAL risk (180+ days overdue and/or over threshold amount)."
