# Phase 19 — Data Readiness Report

Full re-classification of every candidate from `PHASE11_FUTURE_FEATURES_AUDIT.md`, re-verified against current source/data this session. Classification key: **READY NOW**, **PARTIALLY READY**, **NEEDS BUSINESS RULE**, **NEEDS NEW DATA**, **ALREADY IMPLEMENTED**, **NOT RECOMMENDED**.

## Confirmed shipped since Phase 11 (re-verified live this session, not assumed)

| Feature | Evidence checked this session | Classification |
|---|---|---|
| A6 Purchase/reorder candidate suggestions | `app/(dashboard)/stock-intelligence/page.tsx:77` renders `<StockReorderRecommendationsCard data={data.reorder_recommendations} />`, sourced from `InventoryAgent._reorder_recommendations()` | **ALREADY IMPLEMENTED** |
| A4 Dispatch consumption trends | `components/stock/dispatch-trends-card.tsx`, live on `/stock-intelligence` | **ALREADY IMPLEMENTED** |
| C4 Product sales trends | `components/sales/product-trends-card.tsx`, live on `/sales-intelligence` | **ALREADY IMPLEMENTED** |
| E1 Top 5 business risks today | `command-center/page.tsx:97`: `sortAlertsBySeverity(attentionAlerts).slice(0, 5)` — already 5, not 3 | **ALREADY IMPLEMENTED** |
| G1 Standalone recommendation feed | `/recommendations` page exists, `INTELLIGENCE_ROLES`-gated, sources the same real `getDailySummary()` composition | **ALREADY IMPLEMENTED** |
| L Recommendation confidence (section/item-level, safe form) | Recommendation Feed already shows real `source` + `severity` per item, no fabricated confidence tier | **ALREADY IMPLEMENTED** |
| F1 MD daily briefing (content reuse, manual send) | `components/dashboard/send-daily-briefing-button.tsx`, "MANUAL TRIGGER ONLY" per its own Phase 12 comment | **ALREADY IMPLEMENTED (manual only, correctly not automated)** |
| B6 Follow-up priority recommendations | Live on `/outstanding` (`OutstandingAgent`'s `_collection_priority`) | **ALREADY IMPLEMENTED** (was already so in Phase 11) |
| B7 Collection ageing intelligence | Live on `/outstanding` (`_aging_analysis`) | **ALREADY IMPLEMENTED** (was already so) |
| E3 Management attention panel / E5 Data quality summary | Live on Command Center | **ALREADY IMPLEMENTED** (was already so) |
| I3 Role-aware "what needs attention" voice queries | `critical_issues`/`alert_history` voice intents, `roles: []` (all roles), each page's own filtering applies | **ALREADY IMPLEMENTED** (was already so) |
| I2 Context-aware voice follow-up (narrow form) | `hooks/use-voice-commands.ts`'s `followUpContextRef`/`FollowUpPriorityContext` — a scoped "why is this customer a priority" follow-up already exists for the one real use case that needed it | **PARTIALLY IMPLEMENTED** — the general "show me more for any query" pattern Phase 11 envisioned does not exist; the one concrete instance that was actually needed does |

## Blocked purely on elapsed operational time (re-verified: still zero, unchanged)

Checked `data/agent_reports/` directly this session — **no `daily_snapshots.json` file exists anywhere on disk.** This is the exact same finding as Phase 11, months later, confirming the snapshot scheduler has not been accumulating history in this environment (it only runs while an Express process is up, which is not continuous here).

| Feature | Classification | Reason |
|---|---|---|
| B1 Daily collection progress (trend part) | NOT RECOMMENDED (this phase) | Zero snapshot history exists; nothing to compute a trend from |
| B8 MD daily collection briefing (trend part) | NOT RECOMMENDED (this phase) | Same |
| E2 Biggest changes since yesterday (beyond the 4 metrics already live) | NOT RECOMMENDED (this phase) | Same |
| E6 Business anomaly detection | NOT RECOMMENDED (this phase) | Needs an accumulated historical baseline that doesn't exist |

## Explicitly restricted by this phase's own rules (Parts 17-18), not by data or business-rule gaps

These would otherwise classify as READY NOW purely on a data/authority basis (real data, existing logic, clear role model) — but this phase's own instructions explicitly forbid adding new automatic notifications (Part 18) or new voice intents merely to extend coverage (Part 17). Documented here for completeness and honesty, not implemented.

| Feature | Data-readiness (if this restriction didn't apply) | This phase's outcome |
|---|---|---|
| F2 Critical outstanding alert (dedicated scheduled send) | READY NOW (data-wise) | **NOT IMPLEMENTED — Part 18 forbids new automatic notifications this phase** |
| F3 Critical stock alert (dedicated scheduled send) | READY NOW (data-wise) | **NOT IMPLEMENTED — same restriction** |
| F6 Data quality alert (dedicated scheduled send) | READY NOW (data-wise) | **NOT IMPLEMENTED — same restriction** |
| I1 More specific stock/outstanding voice queries | READY NOW (stock) / PARTIALLY READY (outstanding, pending identity policy) | **NOT IMPLEMENTED — Part 17 requires "adds genuine value," and no specific unmet query need was evidenced this phase; adding intents merely because the data exists would be exactly the count-inflation Part 17 prohibits** |

Note: the existing legacy `dailyAlertCheck` cron job (`server/src/services/scheduler.ts`) already sends a generic critical/high-priority digest email today (pre-existing, unchanged) — it is not a dedicated F2/F3/F6-style alert, but it already provides some of the same coverage generically. Nothing about it was modified this phase.

## The 12 business-rule-gated items (A-L)

See `PHASE19_BUSINESS_RULE_AUDIT.md` for full detail. Summary: all remain **NEEDS BUSINESS RULE** and/or **NEEDS NEW DATA**, except L which is **ALREADY IMPLEMENTED** in its safe form (see table above).

## Customer Intelligence (D1-D8, Phase 11 lettering)

Unchanged since Phase 13's Option E decision — re-confirmed this session by reading `GET /api/client/:name`'s current implementation was not touched. All D-series items requiring cross-source identity resolution remain **NOT RECOMMENDED** without a canonical ID or an approved exact-match-only policy change (Gap 8, still open, no MD decision received).

## Conclusion

Every genuinely safe, real-data, no-business-rule-required candidate Phase 11 identified as "Priority A" has **already been built** in an intervening phase. What remains unbuilt falls into exactly three buckets, none of which Phase 19 may act on: (1) blocked by one of the 12 business-rule gaps (A-L), (2) blocked by zero accumulated snapshot history (pure elapsed time, not a Phase 19 task), or (3) explicitly restricted by this phase's own Part 17/18 rules (new voice/notifications). See `PHASE19_IMPLEMENTATION_CANDIDATES.md` for the resulting implementation decision.
