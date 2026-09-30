"""Customer-wise Outstanding Intelligence — Smart Features Phase 3.

Builds one enriched row per client by combining:
- `agent_core.agents._shared_outstanding_risk.classify_client_risk()` — the
  existing, deterministic per-client risk rule OutstandingAgent already
  uses (unchanged, not duplicated).
- A per-client aging-bucket and overdue-days breakdown, aggregated directly
  from `smart_accounts.load_outstanding()`'s own raw rows using the exact
  same bucket-column mapping `calculate_outstanding_analysis()` already
  uses for the aggregate totals. This is a groupby/sum over already-loaded
  real rows, not a new financial calculation — it never recomputes GST,
  aging-bucket definitions, or the outstanding total itself.

`classify_client_risk()`'s own sort order (risk severity descending, then
amount descending) already IS OutstandingAgent's collection-priority
ordering — `OutstandingAgent._collection_priority()` simply returns
`client_risk[:15]`, the same sorted list. Reusing that order directly here
(as `collection_priority_rank`) is faithful reuse, not a new scoring
algorithm.
"""
from __future__ import annotations

from typing import Any

BUCKET_LABELS = {
    "days_0_30": "0-30",
    "days_30_60": "30-60",
    "days_60_90": "60-90",
    "days_90_180": "90-180",
    "days_180_360": "180-360",
    "days_360_plus": "360+",
}


def build_customer_table() -> list[dict[str, Any]]:
    from smart_accounts import load_outstanding
    from agent_core.agents._shared_outstanding_risk import classify_client_risk

    df = load_outstanding()
    client_risk = classify_client_risk(df)
    if not client_risk:
        return []

    per_client_aging: dict[str, dict[str, float]] = {}
    per_client_overdue_days: dict[str, float | None] = {}

    if df is not None and not df.empty and "client_name" in df.columns:
        present_cols = [c for c in BUCKET_LABELS if c in df.columns]
        for client, grp in df.groupby("client_name"):
            key = str(client)
            per_client_aging[key] = {BUCKET_LABELS[c]: float(grp[c].sum()) for c in present_cols}
            per_client_overdue_days[key] = float(grp["overdue_days"].max()) if "overdue_days" in grp.columns else None

    table: list[dict[str, Any]] = []
    for rank, row in enumerate(client_risk, start=1):
        client = row["client"]
        overdue_days = per_client_overdue_days.get(client)
        table.append({
            "collection_priority_rank": rank,
            "client": client,
            "total_outstanding": row["total_pending"],
            "risk": row["risk"],
            "risk_source": "agent_core.agents._shared_outstanding_risk.classify_client_risk() (deterministic, reused from OutstandingAgent)",
            "aging": per_client_aging.get(client, {}),
            "overdue_days": overdue_days,
            "is_overdue": bool(overdue_days and overdue_days > 0),
        })
    return table
