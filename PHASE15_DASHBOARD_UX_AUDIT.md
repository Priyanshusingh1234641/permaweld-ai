# Phase 15, Part 4 — Dashboard UX Audit

Scope: Main Dashboard (`/dashboard`), Command Center (`/command-center`), Alert Center (`/alert-center`).

## CRITICAL — verified this phase by direct code inspection, NOT fixed (out of scope)

**Main Dashboard's "Total Outstanding" and Command Center's "Total Outstanding" are computed by two different code paths and can disagree.**

- Main Dashboard (`app/(dashboard)/dashboard/page.tsx:59`) shows `kpi.total_outstanding` from `useOverview()`, which calls Express `/api/overview` → FastAPI `fastapi_service/routers/overview.py`. That router (line 37-78) calls `smart_accounts.load_outstanding()` (falling back to `utils/outstanding_loader.py`), then computes `total_outstanding = pd.to_numeric(out_df["total_outstanding"], errors="coerce").sum()` — a raw pandas sum over its own independently-loaded dataframe.
- Command Center (`app/(dashboard)/command-center/page.tsx:124`) shows `total_outstanding` from `getOutstandingIntelligence()` → `/api/outstanding-intelligence` → `fastapi_service/routers/outstanding_intelligence.py:33`, which imports from `agent_core.outstanding_intelligence.outstanding_intelligence_service` — the authoritative OutstandingAgent pipeline this project's own data-authority rule designates as the single source of truth for Outstanding.

These are genuinely two different computations over what should be the same real-world number. They may currently agree by coincidence (same underlying ledger, no active dedup discrepancy at the moment), but nothing guarantees they will as data changes — a dedup rule, a filter, or a rounding difference in one path and not the other would silently show two different "Total Outstanding" figures to the same md user within two clicks of each other, with no indication that one is authoritative.

**Not fixed this phase.** Changing which endpoint the Main Dashboard calls, or changing `overview.py`'s calculation, is a business-calculation change explicitly out of scope for Phase 15 ("DO NOT implement new financial calculations... DO NOT implement new business rules"). Flagging as the top-priority Phase 16 candidate: point `/api/overview`'s `total_outstanding` field at the same `outstanding_intelligence_service` Command Center already uses, so there is exactly one Outstanding number in the entire app.

## Information overload / duplicate information

Command Center is intentionally an aggregation page (Snapshot deltas, Daily Briefing, alert teasers, automation/approvals summary) and is the densest screen in the app, but each section serves a distinct purpose (yesterday-vs-today deltas; today's narrative; what needs attention now) — no section duplicates another's content wholesale. The one duplicate found is the Total Outstanding figure above, which is a calculation-path issue, not a layout one.

## Priority ordering

Command Center orders sections: snapshot deltas → daily briefing → alerts/automation/approvals. This matches a reasonable "what changed → what should I know → what needs action" reading order. No reordering was made — no evidence suggested the current order was actively wrong, only that some sections need cross-links out (fixed, see `PHASE15_SMART_FEATURE_CONSOLIDATION.md`).

## Alert visibility

Alert Center and Alert History are `roles: []` (visible to all 5 roles) and correctly the widest-reach nav items in the app. Command Center (md-only) also teases alerts inline. No gap found — every role has a real path to see alerts relevant to them.

## Data freshness (REAL vs STALE)

Command Center's snapshot-comparison table (`page.tsx:107`) explicitly tags each metric's `data_quality` (`"real"` → `"HIGH"` quality badge, else `null`/unlabeled) — this REAL/STALE distinction is present and intact, exactly matching this project's Stock data-authority rule (quantity is always real-time, value can be stale-priced). No regression found; nothing changed here this phase.

## Empty / error / loading states

Main Dashboard: explicit `ErrorState` component with a retry button on overview load failure (`dashboard/page.tsx:39-40`), and a loading branch before that. Command Center: `SectionSkeletonInline` shown per-section while any of its 5 independent queries (`outstanding`, `stock`, `quotation`, `automation`, `approvals`) are loading (`page.tsx:254`) — each section degrades independently rather than blocking the whole page on the slowest query. Both patterns are consistent, honest (no fabricated data ever shown during loading/error), and were not found to need any Category C (user-confusing) fix — see `PHASE15_USER_JOURNEY_ISSUE_MATRIX.md`.

## Conclusion

One CRITICAL data-authority-adjacent finding (documented above, deferred to Phase 16 as a business-calculation decision). No UI/UX redesign was performed — no evidence justified one; the existing layout, ordering, and state handling on all three pages were found sound.
