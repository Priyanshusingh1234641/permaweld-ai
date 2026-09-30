# OUTSTANDING_AGENT_CAPABILITY_REPORT.md

Built entirely on `smart_accounts.py`'s now-corrected `load_outstanding()` /
`calculate_outstanding_analysis()` (Phase 2.5's header-row fix + Phase 3's aging-bucket
fix) — no parallel calculation system was created, per instructions.

## Verified data available

Confirmed this session, post-fix: 75 real bill/invoice rows, each with `client_name`,
`pending_amount`, and exactly one populated aging-bucket column
(`days_0_30`/`days_30_60`/`days_60_90`/`days_90_180`/`days_180_360`) — see
`AGING_ANALYSIS_REPORT.md`. Total: ₹17,534,732.53, reconciling exactly across all 5
buckets.

## Capabilities — verified against real data

| Capability | Available? | Basis |
|---|---|---|
| TOTAL_OUTSTANDING | **YES** | `calculate_outstanding_analysis()['total_outstanding']` — real, corrected, independently verified (Phase 2.5) |
| AGING_ANALYSIS | **YES** | `calculate_outstanding_analysis()['aging']` — real, now corrected and independently verified (Phase 3, `AGING_ANALYSIS_REPORT.md`) |
| OVERDUE_ANALYSIS | **YES** | Derived directly from the per-row aging-bucket columns — which specific bills/clients fall in the 90+ day buckets, real |
| RISK_ANALYSIS | **YES** | Deterministic rule: per-client aggregated amount + which aging bucket(s) it falls in (see Part 5 below) — no ML, no invented variables, no historical-repeat-offender data (doesn't exist in this codebase, so not used) |
| COLLECTION_PRIORITY | **YES** | Ranks clients by `(risk level, amount)` — derived from the same real per-row data, no new data source needed |
| CUSTOMER_ANALYSIS | **YES** | Per-client grouping of `pending_amount` and aging — `calculate_outstanding_analysis()`'s own `top_outstanding` field already does this grouping (real, confirmed: e.g. "Demo Customer 13": ₹4,008,618.83), reused directly |
| TREND_ANALYSIS | **NOT AVAILABLE — returns `DATA_NOT_AVAILABLE`** | Confirmed (again, consistent with Phase 2's `BUSINESS_MONITORING_CAPABILITY_REPORT.md` finding): the outstanding source is a single current snapshot with no persisted historical total anywhere in this codebase. No prior-period figure exists to compare against. Not fabricated. |

## Risk classification rule (Part 5)

Deterministic, explainable, built only from variables confirmed real:

```
severity(bucket):
  180-360 days (or 360+, if ever present)  -> CRITICAL
  90-180 days                              -> HIGH
  30-90 days (30-60 or 60-90)              -> MEDIUM
  0-30 days                                -> LOW

client risk = the highest severity() among that client's own bills,
              escalated to CRITICAL if their total pending_amount also
              exceeds OUTSTANDING_AGING_CRITICAL_AMOUNT
              (agent_core/config/monitoring_thresholds.py, already
              defined in Phase 2, reused here rather than inventing a
              second threshold)
```

No ML model, no invented weighting formula — a direct, auditable amount + overdue-period
rule, exactly as instructed. "Historical Risk Data" (e.g. a client's past payment
behavior across periods) was considered and excluded — no such data is persisted
anywhere in this codebase (same reasoning as TREND_ANALYSIS above).

## Safety

The agent never writes to `outstanding_data.xlsx`, never calls any messaging/notification
function (`utils/whatsapp_sender.py`, `report_sender.py` are never imported), and never
sets `requires_approval` since it takes no action — only returns findings,
recommendations (plain suggestion strings), and a prioritized client list for a human to
act on.
