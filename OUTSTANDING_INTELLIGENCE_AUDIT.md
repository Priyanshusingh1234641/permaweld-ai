# Real Outstanding Intelligence — Architecture Audit

Read-only audit. Sources: `smart_accounts.py`, `agent_core/agents/outstanding_agent.py`, `agent_core/agents/_shared_outstanding_risk.py`, direct SQLite queries against `data/permaweld.db` performed this session.

## 1. Authoritative outstanding source — reconfirmed

`smart_accounts.calculate_outstanding_analysis()` remains the sole authoritative source, currently **₹17,534,732.53**. `OutstandingAgent` calls this function directly for its `TOTAL_OUTSTANDING` capability — it does **not** run a parallel calculation, so there is no risk of the agent silently drifting from the number already approved across Batches 3–6.

## 2. Customer-wise outstanding

`smart_accounts.load_outstanding()` supplies real per-client rows and backs `OutstandingAgent`'s `CUSTOMER_ANALYSIS` capability. Separately, the SQLite `customers` table (65 rows) also carries a per-client `outstanding` column. Direct query this session confirmed several rows match the authoritative figures exactly (e.g. "Demo Customer 13": ₹4,008,618.83 in both) — proving the SQLite table was synced FROM the authoritative source at some point in the past. It is now a **stale mirror**, not a second authoritative source, and must not be queried directly for a current per-client figure.

## 3. Aging buckets and overdue amounts

`_shared_outstanding_risk.py::classify_client_risk()`:

- `0-30 days` → LOW
- `30-60` / `60-90` days → MEDIUM
- `90-180` days → HIGH
- `180-360` / `360+` days → CRITICAL
- Escalated to CRITICAL regardless of bucket if the client's total outstanding ≥ `OUTSTANDING_AGING_CRITICAL_AMOUNT` (₹500,000, from `agent_core/config/monitoring_thresholds.py`).

Both aging buckets and overdue amounts are REAL — computed directly from the authoritative outstanding rows, not a separate estimate.

## 4. Daily outstanding change tracking — confirmed does not exist

`OutstandingAgent`'s `TREND_ANALYSIS` capability **always** returns:

```
{"status": "DATA_NOT_AVAILABLE", "reason": "No persisted historical snapshot of past outstanding totals exists anywhere in this codebase — only a single current snapshot."}
```

This was independently verified, not just trusted from the code comment: a direct query against `data/permaweld.db` this session confirmed the complete table list is `products, sqlite_sequence, customers, sales, stock, outstanding, fx_rates, sync_log` — none of these is a point-in-time/daily-snapshot table. `sync_log` is an event log of sync *runs* (when a sync happened, not what the values were before/after), not a value-history table.

## 5. What is required for a real daily MD outstanding summary

Today, "daily" outstanding reporting can only ever show the **current** snapshot — never a real change from yesterday. To make "changes since yesterday" genuinely real (not fabricated), new infrastructure is required:

- A new persisted daily snapshot — one row per day storing `calculate_outstanding_analysis()`'s total plus per-bucket breakdown — written once per day.
- The natural place to write it is inside one of the Express scheduler's existing once-daily cron jobs (`dailyAlertCheck` or `eveningSummary` in `server/src/services/scheduler.ts`), since those already run on a daily cadence; this is new code, not a reuse of existing logic — no such write happens today anywhere in either job.
- Until this snapshot table exists and has accumulated at least two days of real data, any "change since yesterday" figure must be labeled `DATA NOT AVAILABLE` — it must never be backfilled or estimated from a single current reading.

## 6. Known non-authoritative / differently-scoped outstanding-shaped figures — do not merge

Four distinct "outstanding" figures exist in this codebase as of this audit. All are real numbers coming from real code paths; none should ever be presented as interchangeable with another:

| Figure | Value (at time of discovery) | Source | Status |
|---|---|---|---|
| Authoritative outstanding | ₹17,534,732.53 | `smart_accounts.calculate_outstanding_analysis()` | **AUTHORITATIVE** |
| SQLite `outstanding` table | ₹24,496,514.57 | `data/permaweld.db`, `outstanding` table | **NON-AUTHORITATIVE** — confirmed conflicting, never merge |
| Predictions → Cash Flow tab | ₹74,47,938.63 | Billing register `outstanding_amount` column | Real but differently-scoped — a subset/different definition, not comparable to the authoritative total |
| Working Capital receivables / OD used | ₹50,46,088.94 | Same billing-register family, different query, confirmed to differ from the Cash Flow figure at the same moment | Real but differently-scoped |

Any Smart Features work that touches outstanding must keep these four visually and textually distinct (e.g. via `SourceBadge` + explicit source captions), exactly as Batches 5–6 already do on the Predictions and Working Capital pages.

## 7. Collection priority / overdue analysis

`OutstandingAgent`'s `COLLECTION_PRIORITY` and `OVERDUE_ANALYSIS` capabilities are REAL — both build directly on the authoritative source and the aging classifier in §3, not a separate estimate. These are already safe to surface in a "Smart" MD summary today with no new backend work.
