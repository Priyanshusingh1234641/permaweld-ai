# Phase 17, Parts 1, 2, 6 — UX, Naming & Consistency Audit

## Part 1 — Pre-implementation evidence matrix

Re-derived independently this phase by reading each file directly (not carried over from Phase 15/16's prose) before any rename was made.

| Surface | Label (before) | Route/Location | Data source | Same/Different data | Recommended naming |
|---|---|---|---|---|---|
| Main Dashboard widget | "Good Morning — Daily Briefing" | `components/dashboard/daily-business-intelligence.tsx:104` | `useDailySummary()` → `POST /api/agent-core-test/daily-summary` → `services/daily_summary.py::build_daily_briefing()`, deterministic template composition over 4 already-dispatched agent results (explicitly commented in source as "NOT an LLM call") | **Same as Command Center's section** (identical query key `["daily-summary"]`, identical endpoint) | Unchanged — "Daily Briefing" |
| Command Center section | "Daily Briefing" | `app/(dashboard)/command-center/page.tsx:429` | Identical call to the row above | **Same as Main Dashboard's widget** | Unchanged — "Daily Briefing" |
| `/daily-intelligence` tab | "Daily Briefing" | `app/(dashboard)/daily-intelligence/page.tsx:19` | `useDailyBriefing()` → `GET /api/command-center/daily-briefing` → `agents/orchestrator.py`'s `MasterOrchestrator`, a real Claude call producing a free-text `ai_summary` field | **Genuinely different** from the two rows above — same label, different trust model | **Renamed to "AI Briefing"** |

**A/B/C/D/E answers:**
- **A. How many surfaces?** 3.
- **B. Exact data per surface?** Rows above — 2 identical, 1 different, confirmed by reading the query key, the endpoint, and the backend function each actually calls.
- **C. Which use identical data?** Main Dashboard's widget and Command Center's section (byte-identical query, not merely similar).
- **D. Which is genuinely different?** `/daily-intelligence`'s tab — the only one backed by a real LLM call, and the only one whose own type (`DailyBriefing.ai_summary`) already names it as AI output internally.
- **E. Which collision is actually confusing?** Only #3 vs. {#1, #2}. #1 and #2 sharing a label is not confusing — they show the same thing, so the same label is correct. The real confusion is a user seeing "Daily Briefing" on `/daily-intelligence` and reasonably assuming it behaves like the other two (deterministic, cannot phrase anything not already shown elsewhere), when it does not.

## Part 2 — Naming decision: IMPLEMENTED

**Verdict: an objectively better naming architecture was clear from the evidence** — not a brand/marketing choice. This project has an established, consistent internal convention of always disclosing when a value is AI-composed vs. deterministic (the `SourceBadge` REAL/STALE/ESTIMATED/HEURISTIC system used throughout Outstanding/Stock; the "NOT an LLM call" comment already present in `daily_summary.py`; the `ai_summary` field name already baked into the LLM path's own type). Applying that existing convention to the one surface that didn't yet follow it is a consistency fix, not a new business decision — it satisfies this phase's "no product decision required" bar in a way Phase 16's proposal set (Option A vs. B) did not, because the evidence itself picks a side: keep "Daily Briefing" wherever the data is deterministic (majority, 2 of 3 surfaces, and the safer default per this project's own anti-hallucination stance), and label the one LLM-backed exception accordingly.

**Implemented** — surgical, single user-facing string change (confirmed via full-project grep that no other location needed touching):
- `app/(dashboard)/daily-intelligence/page.tsx`: tab label `"Daily Briefing"` → `"AI Briefing"`; page subtitle updated from "Daily briefing and dollar-rate intelligence…" to "AI-generated daily briefing and dollar-rate intelligence…" for consistency with the new tab name.
- `lib/voice/command-intents.ts`: one internal explanatory comment updated to reflect the new name (no trigger phrase, intent, or voice response text changed — the voice intent for this page is a pure navigation intent labeled "Daily Intelligence," the page-level nav label, never the tab-level label).
- Dashboard widget and Command Center section: **unchanged** — they correctly keep "Daily Briefing," since they show the same deterministic data as each other.

**Not touched, and correctly so:** the "Send Daily Briefing" email button (`components/dashboard/send-daily-briefing-button.tsx`) sends the deterministic data, so its name is already correct and was never part of the collision.

**Verified consistently applied — no partial renaming:** grepped for "Daily Briefing" across the entire `next-app` tree after the change; only the 2 correct (unchanged) deterministic-surface occurrences and the "Send Daily Briefing" button remain; the collision instance is gone.

## Part 6 — UX Consistency Audit

Audited all 10 listed areas for objectively provable inconsistencies (not redesigned wholesale):

| Area | Finding | Action |
|---|---|---|
| Page titles | Every page uses `usePageHeader()` uniformly; no inconsistency found. | None needed |
| Breadcrumbs | No breadcrumb component exists anywhere in the app (confirmed via grep — zero files). This is a consistent absence, not an inconsistency, and adding one would be a new feature, not a fix. | None (out of scope — would be a new feature) |
| Navigation labels | Re-confirmed clean per Phase 15's exhaustive per-item audit; unaffected by this phase's changes. | None needed |
| Empty states | Shared `EmptyState` component used consistently. | None needed |
| Loading states | Shared `CardSkeleton`/`SectionSkeleton` used consistently. | None needed |
| Error states | Shared `ErrorState` component (with retry) used consistently. | None needed |
| "DATA NOT AVAILABLE" messaging | **Found a real, objective inconsistency**: the shared `DataNotAvailable` component (`components/shared/state-views.tsx`) defaulted to "Data not available" (lowercase "not"), while every other manually-written instance in the app (`metric-comparison-tile.tsx`, `customer-intelligence-table.tsx`, `quotation-intelligence-tab.tsx`, `product-stock-table.tsx`, `historical-intelligence/page.tsx` — 6+ instances) used "Data Not Available" (title case). | **Fixed** — standardized the shared component on the majority convention; updated its own test and the one other test (`quotation-intelligence-tab.test.tsx`) that rendered through it and asserted the old casing. Text-casing only, no wording or meaning change. |
| REAL/STALE badges | `SourceBadge`'s `kind` prop is typed (`keyof typeof SOURCE_TO_VARIANT`) — TypeScript itself prevents an undefined/inconsistent value from ever being used. 5 consistent values found in use (`REAL`, `STALE`, `ESTIMATED`, `HEURISTIC`, `DATA NOT AVAILABLE`), all deliberate. | None needed |
| Role unavailable states | Single, consistent `/unavailable` page for every role mismatch (Phase 15). | None needed |
| Command Center cross-links | The 2 gaps found in Phase 15 (→ Historical Intelligence, → Recommendations) were already fixed that phase; re-confirmed present and unchanged. | None needed |

**One objective fix implemented** (the casing standardization above); no other area produced a provable inconsistency that didn't already require a product/business decision or fall outside this phase's UI-only scope.
