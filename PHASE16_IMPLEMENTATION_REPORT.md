# Phase 16 — Implementation Report

Data authority consolidation, product UX, and responsive verification, across 6 parts. Companion documents: `PHASE16_OUTSTANDING_DATA_AUTHORITY_AUDIT.md`, `PHASE16_OUTSTANDING_USAGE_MATRIX.md`, `PHASE16_DAILY_BRIEFING_NAMING_AUDIT.md`, `PHASE16_RESPONSIVE_VISUAL_TEST_REPORT.md`, `PHASE16_VOICE_ROLE_SUGGESTIONS_AUDIT.md`, `PHASE16_TEST_REPORT.md`, `PHASE16_KNOWN_LIMITATIONS.md`.

## Part 1/2 — Total Outstanding: audited, then fixed (the phase's primary objective)

Traced both paths completely (imports, functions, data transformations) rather than at the high level Phase 15 left off at. Found, via direct code inspection **and live Python execution**, that Main Dashboard's `/api/overview` was not "on a different but legitimate path" — it had a real bug: a column-name check (`"total_outstanding" in out_df.columns`) that could never be true against `smart_accounts.load_outstanding()`'s actual schema (`pending_amount`, not `total_outstanding`), causing a silent fallthrough to a billing-register payment-status *estimate*. Measured live: Rs 74.5L (buggy) vs. Rs 175.3L (authoritative) — a 2.35× divergence, on real data, today, not a theoretical risk.

All 5 of this phase's own unification criteria were independently verified before any code was changed (full detail in `PHASE16_OUTSTANDING_DATA_AUTHORITY_AUDIT.md`). **Fixed**: `fastapi_service/routers/overview.py` now calls `smart_accounts.calculate_outstanding_analysis()` directly — the exact same function `OutstandingAgent`, `GET /api/accounts/outstanding`, `GET /api/accounts/cashflow`, and the `/outstanding` page's own headline already treat as sole authoritative — and uses its `total_outstanding` field as the primary value. The old `out_df`/`total_out_bill` fallback logic is kept, unchanged, only for the case where the authoritative call itself raises. Live-verified end-to-end through the real HTTP API: `/api/overview` and `/api/accounts/outstanding` now return the identical figure (Rs 1,75,34,732.53).

A full Outstanding Data Usage Matrix (`PHASE16_OUTSTANDING_USAGE_MATRIX.md`) audited all 16 real display locations across the app: 9 were already authoritative, 5 are legitimately non-authoritative by design (Tally reconciliation views, P&L's already-fully-estimated methodology, Predictions' forward cash-flow projection — each already carrying its own in-code data-authority comment before this phase), and 1 (the Main Dashboard headline) was the bug, now fixed. **No independently-calculated alternative (Forecasting SQLite, Predictions Cash Flow, Working Capital) was unified onto or modified** — the data authority rule was reaffirmed, not changed.

## Part 3 — Daily Briefing naming collision: audited, documented, not renamed

Re-traced from source (not from Phase 15's higher-level description): 2 of the 3 "Daily Briefing" surfaces (Main Dashboard, Command Center) call the **identical** deterministic endpoint — same data, same trust model, not actually in conflict with each other. Only the 3rd (`/daily-intelligence`'s tab) is genuinely different (LLM-generated). Two renaming options are documented with full purpose/data-source/user-action/role-access detail per occurrence. **Not auto-renamed** — picking which surface keeps the "Daily Briefing" name is a product/brand decision with no objectively single-correct answer, failing this phase's own "no product decision required" bar for an automatic rename. See `PHASE16_DAILY_BRIEFING_NAMING_AUDIT.md` for the full trace and recommendation.

## Part 4/5 — Responsive and visual verification: attempted, unavailable, no fixes implemented

Checked for a real browser this phase (`mcp__claude-in-chrome__tabs_context_mcp`) — result: **"Browser extension is not connected."** No visual/viewport testing was possible. Per instruction, this is stated plainly rather than fabricated: `PHASE16_RESPONSIVE_VISUAL_TEST_REPORT.md` is explicitly labeled **VISUAL VERIFICATION NOT AVAILABLE** and contains only code-level (static) findings for the 5 required pages (Sidebar, Command Center, Stock Intelligence table, Alert Center, Recommendation Feed). No responsive fix was implemented — nothing found at the code level met Part 5's "objectively broken" bar (e.g., all 3 audited tables already wrap in a scrollable container; Alert Center's card grid is already breakpoint-responsive), and confirming or fixing a real UX problem the Sidebar's lack of responsive classes might cause requires visual testing this environment cannot provide.

## Part 6 — Voice role-aware suggestions: audited, then implemented

The failure-state suggestion list (`SUGGESTED_COMMANDS`, shown when a voice command isn't recognized) was static and identical for every role — a desk4 (Stock-only) user could be told to try "Show Outstanding," which they cannot access. **Fixed**: `components/voice/voice-transcript.tsx` now derives its suggestions from `getAvailableVoiceIntents(role)` (Phase 15's existing role-filtering helper, itself built on the unmodified `checkVoicePermission`/`VOICE_INTENTS` system) instead of the static list; `components/voice/voice-assistant.tsx` passes the real signed-in role down. No new voice command, no new permission, no bypassed role check. Blocked commands (`kind: "blocked"`) are guaranteed to never appear, by construction (the same filter Phase 15 already relied on) — re-verified with a dedicated test this phase. The old `SUGGESTED_COMMANDS` constant is left in place (its own historical test, from an earlier phase's spec, still passes) but is now unused in production — flagged transparently in `PHASE16_VOICE_ROLE_SUGGESTIONS_AUDIT.md` rather than silently orphaned.

## Data authority verification (Part 8)

- **Outstanding**: `calculate_outstanding_analysis()` remains the sole authoritative function; the fix makes one more caller (`overview.py`) correctly use it — no new calculation was written, no alternative source was newly unified onto.
- **Stock**: not touched this phase; REAL quantity / STALE value separation unaffected.
- **Customer**: not touched this phase; no cross-source matching introduced.
- **Quotation**: not touched this phase; existing authoritative quote logic unchanged.

## Role/security verification (Part 7)

No role constant was created or modified. The `overview.py` fix does not touch any `requireRole`/`RequireRole` gate — `/api/overview` remains reachable by exactly the same callers as before (Main Dashboard, md-only). `getAvailableVoiceIntents()` (reused, not modified) continues to filter using the same `lib/domain/roles.ts` arrays `checkVoicePermission` and every page's own `RequireRole` already use. Live-verified this phase: `/api/admin/users` (md-only) still 403s a desk1 token; `/api/outstanding-intelligence/current` (md/desk3) still 200s a desk3 token; `/api/overview` still 401s an unauthenticated request — all identical to before this phase's changes.

## Bugs found and fixed

1. Main Dashboard's Total Outstanding (CRITICAL, Part 1) — column-name mismatch caused a silent fallback to a billing-estimate figure, 2.35× off from the real number. Fixed.
2. Role-blind voice suggestion list (Part 6) — fixed.

## Files created

```
next-app/tests/voice-transcript-suggestions.test.tsx
tests/test_phase16_overview_outstanding_fix.py

PHASE16_OUTSTANDING_DATA_AUTHORITY_AUDIT.md
PHASE16_OUTSTANDING_USAGE_MATRIX.md
PHASE16_DAILY_BRIEFING_NAMING_AUDIT.md
PHASE16_RESPONSIVE_VISUAL_TEST_REPORT.md
PHASE16_VOICE_ROLE_SUGGESTIONS_AUDIT.md
PHASE16_IMPLEMENTATION_REPORT.md
PHASE16_TEST_REPORT.md
PHASE16_KNOWN_LIMITATIONS.md
```

## Files modified

```
fastapi_service/routers/overview.py             (Total Outstanding now sourced from calculate_outstanding_analysis())
next-app/components/voice/voice-transcript.tsx  (role-aware suggestions, replacing the static SUGGESTED_COMMANDS)
next-app/components/voice/voice-assistant.tsx   (passes signed-in role to VoiceTranscript)
```

No file under `agent_core/`, `server/`, or `web/` was modified this phase. No file was deleted.

## `web/` confirmation

```
$ git status --porcelain -- web
?? web/
```
Untracked directory only — unchanged.

## Git status (report only — no mutation)

No `git init`, `add`, `commit`, or history-modifying command was run this phase. The repository still has zero commits, unchanged from before this phase.
