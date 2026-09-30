# Outstanding Intelligence Architecture (Smart Features Phase 3)

## Authoritative source — reconfirmed, unchanged

`smart_accounts.calculate_outstanding_analysis()`, reached only through `OutstandingAgent`, remains the sole authoritative outstanding pipeline. Live-verified this phase, directly against the running system:

```
outstanding-intelligence/current → total_outstanding: 17534732.53
smart_accounts.calculate_outstanding_analysis()  → total_outstanding: 17534732.53
```

Every Phase 3 module reaches this figure through exactly one path: `agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence()` dispatches `OutstandingAgent` (via the standard `AgentDispatcher`, unmodified) with its existing `TOTAL_OUTSTANDING`/`AGING_ANALYSIS`/`OVERDUE_ANALYSIS`/`RISK_ANALYSIS`/`COLLECTION_PRIORITY`/`CUSTOMER_ANALYSIS`/`TREND_ANALYSIS` capabilities — no new capability was added to `OutstandingAgent`, and no parallel calculation exists anywhere in the new code.

## Excluded sources — never fetched by Phase 3 code

- SQLite `outstanding` table (`data/permaweld.db`) — confirmed non-authoritative since `OUTSTANDING_INTELLIGENCE_AUDIT.md`.
- `ForecastingAgent`'s outstanding-derived risk items / `forecasting.py::analyze_business_risks()`'s "Collection Risk" entries — a different, SQLite-backed source.
- Predictions' Cash Flow billing-register figure and Working Capital's receivables figure — both real but differently-scoped (per `OUTSTANDING_INTELLIGENCE_AUDIT.md`'s 4-figure table).
- `BusinessMonitoringAgent`'s own `"outstanding"` signal (`_shared_financial_data.load_correct_outstanding()`) — a fifth, independently-computed code path first documented in `DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md` §2. It currently agrees with the authoritative figure exactly, but Phase 3's new code never calls it, for the same reason Phase 1's dashboard never did: two independently-computed totals must never sit side by side regardless of whether they agree today.

No Phase 3 module imports `forecasting.py`, the SQLite `outstanding` table, `_shared_financial_data.load_correct_outstanding()`, or any billing-register function. This is a structural guarantee, not a convention — confirmed by direct inspection of every new file's imports and enforced by `tests/test_smart_phase3_outstanding_intelligence.py::TestDataAuthority::test_source_string_names_outstanding_agent_not_alternatives`.

## Module map

| Module | Responsibility | Reuses |
|---|---|---|
| `agent_core/outstanding_intelligence/outstanding_intelligence_service.py` | Orchestrates the current-state bundle | `AgentDispatcher`, `OutstandingAgent` |
| `agent_core/outstanding_intelligence/customer_intelligence.py` | Per-client enriched table | `smart_accounts.load_outstanding()`, `_shared_outstanding_risk.classify_client_risk()` |
| `agent_core/outstanding_intelligence/outstanding_status.py` | Daily CRITICAL/HIGH/MEDIUM/LOW status | `OutstandingAgent.risk_level` (existing field) |
| `agent_core/outstanding_intelligence/outstanding_alerts.py` | Read-only alert derivation | `OutstandingAgent.findings`, `aging_analysis.reconciles_with_total`, `OUTSTANDING_AGING_CRITICAL_AMOUNT` |
| `agent_core/outstanding_intelligence/outstanding_comparison.py` | Historical direction + increase alert | Phase 2's `build_daily_comparison()`, unmodified |

## Customer-wise intelligence — how each field is sourced

`customer_intelligence.build_customer_table()`:
1. Calls `_shared_outstanding_risk.classify_client_risk(smart_accounts.load_outstanding())` — the exact function `OutstandingAgent`'s own `RISK_ANALYSIS`/`COLLECTION_PRIORITY` capabilities already use. Its return list is **already sorted** by risk severity (descending) then amount (descending) — this sort order is, verbatim, `OutstandingAgent._collection_priority()`'s own ordering rule (`client_risk[:15]`). Reusing that order as `collection_priority_rank` is direct reuse, not a new scoring algorithm.
2. Aggregates the *same* raw dataframe (`load_outstanding()`), grouped by `client_name`, summing the identical bucket columns `calculate_outstanding_analysis()` already sums in aggregate — this produces a per-client aging breakdown. This is a groupby/sum over already-loaded real rows, not a new financial calculation; it never recomputes a bucket definition, a GST figure, or the outstanding total.
3. Aggregates `overdue_days` (a column `smart_accounts.load_outstanding()` already computes from `due_date`) per client via `max()`. Live-verified this phase: several real customers had `overdue_days: None` because their bill rows carry no populated `due_date` — this is reported honestly as `null`/"Data Not Available" in the UI, never coerced to `0` or "not overdue."

Sorting (Highest Outstanding / Highest Risk / Collection Priority / Most Overdue) is performed **client-side** in `CustomerIntelligenceTable`, re-ordering the same already-computed array — no new backend endpoint or algorithm per sort mode.

## Aging reconciliation

`OutstandingAgent._aging_analysis()` already computes `reconciles_with_total: bool(abs(sum(aging.values()) - total_outstanding) < 0.01)` — this existed before Phase 3 and was not modified. Phase 3 surfaces this exact field:
- `True` → shown with a `REAL` `SourceBadge` and no alert.
- `False` → shown as a **DATA RECONCILIATION ERROR** banner and a `HIGH`-severity `aging_reconciliation_issue` alert. Live-verified this phase: the real current data reconciles (`aging_reconciled: True`); the failure path is covered by a synthetic unit test (`test_reconciliation_failure_surfaces_as_an_alert_not_hidden`) rather than live data, since the real data does not currently exhibit a mismatch. **No code path anywhere modifies aging values to force agreement.**

## Daily Outstanding Status — no new threshold invented

Per the explicit Phase 3 instruction to audit existing thresholds before defining any CRITICAL/HIGH/MEDIUM/LOW status: `OutstandingAgent.risk_level` (the `AgentResult`'s own top-level field) already **is** exactly this — the worst individual client risk classification from `classify_client_risk()`, escalated to CRITICAL at `OUTSTANDING_AGING_CRITICAL_AMOUNT` (₹500,000, unchanged since Phase 2/3 of the original agent_core build-out). `outstanding_status.get_daily_outstanding_status()` only extracts and labels this existing field. **No new aggregate formula, percentage, or threshold was created for Phase 3.** Live-verified: current real status is `CRITICAL` (8 clients at CRITICAL risk).

## Historical comparison — Outstanding-specific wrapper over Phase 2, unmodified

`outstanding_comparison.get_outstanding_comparison_with_direction()` calls Phase 2's `agent_core.snapshots.snapshot_comparison.build_daily_comparison()` completely unmodified (same function, same file, same storage) and only:
1. Extracts the `outstanding` entry.
2. Derives `direction` (`INCREASE`/`DECREASE`/`NO_CHANGE`/`DATA_NOT_AVAILABLE`) from the sign of the already-computed `absolute_change` — no new calculation.
3. Emits an `outstanding_increased` alert only when direction is `INCREASE`.

No Phase 2 file (`daily_snapshot_store.py`, `snapshot_capture.py`, `snapshot_comparison.py`) was edited for Phase 3. Live-verified this phase with real captured snapshots: `NO_CHANGE` (two real captures minutes apart, data genuinely unchanged), and with synthetic values via unit tests: `INCREASE` (+alert), `DECREASE` (no alert), exact percentage-change arithmetic, and the "no previous snapshot" `DATA_NOT_AVAILABLE` case (never a fabricated ₹0 change).

## Data freshness

Outstanding figures carry `data_quality: "real"` only when `OutstandingAgent`'s own capability returns it as such — never upgraded. There is no separate "outstanding freshness" check (no historical mtime concept applies to a live Excel read the way it does for the SQLite stock-value figure) — Outstanding is either real-and-current or `DATA_NOT_AVAILABLE`, consistent with how `OutstandingAgent` has always represented it. Snapshot-based history carries its own `snapshot_date`/`captured_at` metadata unchanged from Phase 2.

## Role security

`/outstanding-intelligence/current` — `md`/`desk3` (`ACCOUNTS_ROLES`), matching both `OutstandingAgent`'s own registered permission (`agent_core/integrations/registration.py`) and the existing `/outstanding` page's role gate. `/outstanding-intelligence/comparison` — `md` only, matching Phase 2's existing snapshot endpoints exactly. No new permission combination was invented; the two existing boundaries are kept separate rather than blended.
