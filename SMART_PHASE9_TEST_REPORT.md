# Smart Features Phase 9 — Test Report

## Summary

| Check | Result |
|---|---|
| Backend test suite | 489 tests, OK (463 pre-existing + 26 new) |
| Frontend test suite | 38 files, 376 tests, all passing (342 pre-existing + 34 new) |
| `npx tsc --noEmit` | Clean |
| `npx eslint .` | Clean |
| `npm run build` | Succeeds — 48 routes (+1: `/alert-history`) |
| Live verification | Performed — see §Live Verification |
| Real browser/authenticated session | **NOT performed** — no credentials/browser tool, consistent with every prior phase |

## New backend tests — `tests/test_smart_phase9_alert_lifecycle.py` (26 tests)

- **`TestAlertObservation`** (5): `data_quality` is never observed (structurally — no observer function exists for it); every observed alert carries the required fields and a real severity; ids are deterministic across repeated calls; a single category's failure (simulated) never blocks the other four from being observed; the quotation grouping rule never touches a financial field and always uses the fixed, disclosed `MEDIUM` severity.
- **`TestAlertLifecycleStore`** (13): first observation creates a NEW `ACTIVE` record with matching `first_seen_at`/`last_seen_at`; repeated observation updates only `last_seen_at`, never creates a duplicate (also tested across 10 repeated calls); `ACTIVE`→`RESOLVED` when genuinely absent; `RESOLVED`→`REACTIVATED` (transition recorded, status normalizes to `ACTIVE`) when genuinely seen again; severity/explanation update to the latest real observation; state persists across a fresh store instance in the same directory; `activation_date` is set only on the first-ever observation, `None` before any run; a real observation gap (13h vs. 60min expected) is honestly detected, no gap reported for normal cadence; the store never contains a financial field; `reset()` clears the in-memory view.
- **`TestAlertLifecycleService`** (7): an unrecognized role is rejected for both list and (implicitly, via the shared exception) observe; desk3 sees only `outstanding` lifecycle records; desk1 never receives `sales` records (Part H — `SALES_ROLES != sales alert permissions`, explicitly re-verified); md sees all 5 approved categories; acknowledgement status is correctly joined from the separate Phase 8 store; an unacknowledged alert reports `acknowledgement_status: "ACTIVE"`; the response includes real `meta`/`observation_gaps`; `run_observation()` (the exact function the scheduler calls) really invokes the live observers end-to-end without raising.

## Full backend regression suite

```
Ran 489 tests in ~209s
OK
```

All 463 pre-existing tests (Phases 1–8) continue to pass unmodified — Phase 9 added new files and 3 new import lines (`agent_core/alerts/__init__.py`, `fastapi_service/main.py`, `server/src/index.ts`) but changed zero existing test-covered behavior.

## New frontend tests

### `tests/alert-lifecycle.test.ts` (15 tests) — domain logic
`daysActive` (real elapsed time, never negative), `countReactivations` (counts only genuine `reactivated` events), `longestActiveFirst` (plain sort, ACTIVE only), `mostRepeatedFirst` (only records with ≥1 real reactivation, never a fabricated ranking when none exist), `recentlyResolved` (window-bounded by the real `resolved` history event, never inferred from `last_seen_at` alone), `wasRecentlyReactivated`/`recentlyReactivated` (true only when the MOST RECENT history event is `reactivated`), `buildAlertHistorySpokenSummary` (honest "still being collected" pre-activation; real counts; never mentions reappearing alerts when none exist).

### `tests/alert-history-page.test.tsx` (14 tests)
Loading and error states; the honest "History is currently being collected" state on `activation_date: null` (never fabricated prior history); the real activation-date banner once history exists; an honest empty state when no records exist for the role's categories; ACTIVE/RESOLVED/ACKNOWLEDGED/Recently-Reactivated records render under their correct sections; an observation-gap notice appears only when the backend reports one and is absent otherwise; the category filter only exposes categories genuinely present in the data (never a fake "Stock"/"Sales" checkbox when zero such records exist); severity and acknowledgement filters correctly narrow the visible set.

### `tests/command-center-page.test.tsx` (+2, total 16)
The Historical Intelligence card shows the honest "currently being collected" message pre-activation; once real history exists, Persistent Issues / Recently Resolved / Reappearing Issues each render from real lifecycle records (verified a record legitimately appearing in both Persistent Issues and Reappearing Issues simultaneously — same real record, two different real facts about it).

### `tests/voice-command-matcher.test.ts` (+2, total 17)
All 6 of Part G's example phrases resolve to the new `alert_history` intent; "show alert history" never collides with the pre-existing "show alerts" (`critical_issues`) trigger.

### `tests/voice-permissions.test.ts` (+1, total 14)
`alert_history` is allowed for every real role and denied when unauthenticated — the backend, not voice, decides which categories each role's history actually includes (identical reasoning to Phase 7's `critical_issues`).

## Full frontend regression suite

```
Test Files  38 passed (38)
     Tests  376 passed (376)
```

## Static checks

```
$ npx tsc --noEmit     → clean
$ npx eslint .         → clean
$ npm run build        → 48/48 routes generated
```

One `react-hooks/static-components` ESLint error surfaced during development and was fixed before this final run: `/alert-history`'s `Section` component was originally declared INSIDE `AlertHistoryContent` (recreated on every render, resetting any internal state). Moved to module scope as `LifecycleSection`, matching the existing `BriefingSection` pattern the Command Center page already established.

## Data Authority verification

- Every alert observed and stored is read verbatim from an already-authoritative pipeline (`get_current_outstanding_intelligence`, `get_current_stock_intelligence`, `sales_intelligence_agent` dispatch, `get_automation_status`) or a minimal, disclosed, non-financial structural duplicate (quotation grouping) — confirmed by test that no financial field ever enters the lifecycle store.
- The authoritative outstanding figure (₹17,534,732.53) is unaffected — Phase 9 does not read or write anything in the outstanding calculation path, only observes the already-computed `alerts[]` array.
- The non-authoritative SQLite outstanding figure is never read anywhere in Phase 9's new code (confirmed by code review — no import of the forecasting/SQLite modules exists in `agent_core/alerts/`).

## Alert lifecycle behavior verification (backend, isolated stores)

First observation → NEW/ACTIVE; repeated observation → idempotent (no duplicate, `last_seen_at` updated); genuine absence → RESOLVED; genuine reappearance → REACTIVATED event + status back to ACTIVE — all verified by the tests listed above, using isolated `tempfile.TemporaryDirectory()` stores per the instruction to use isolated test data/storage rather than real business records.

## Role security verification

- Category-level filtering re-verified for the new lifecycle endpoints specifically (not just inherited from Phase 8's acknowledgement filtering): desk3→outstanding only, desk1→never sales, md→all 5 approved categories — both by unit test and live HTTP call (below).
- `SALES_ROLES != sales alert permissions` explicitly re-tested: desk1 (in `SALES_ROLES`) receives zero `sales`-category lifecycle records — the exact nuance the Phase 8 audit flagged is preserved, not silently changed.

## Live Verification

Fresh FastAPI (`:8000`) + Express (`:4000`) servers, this session only.

| Check | Result |
|---|---|
| `GET /api/alert-history/list` (Express, no token) | `401` |
| `POST /agent-core/alert-lifecycle/list` (FastAPI direct, no internal secret) | `401` |
| `POST /agent-core/alert-lifecycle/observe` (FastAPI direct, no internal secret) | `401` |
| `observe` role=desk1 (internal secret, wrong role) | `403` |
| `list` role=hacker (internal secret, unrecognized role) | `403` |
| `observe` role=md (internal secret) — first real call | `200` — 8 real alerts newly observed from this environment's actual current data (`new` listed all 8 ids, `resolved: []`, `reactivated: []`) |
| `observe` role=md — second real call, seconds later | `200` — `new: []`, `resolved: []`, `reactivated: []`, `total_active: 8` unchanged — **idempotency confirmed live**, not just in isolated tests |
| `list` role=md | `200` — `meta.activation_date` correctly set to the first call's timestamp, `run_count: 2`, `observation_gaps: []` |
| `list` role=desk1 | `200` — categories: `["quotation"]` only |
| `list` role=desk4 | `200` — categories: `["stock"]` only |
| Acknowledge a real quotation lifecycle alert (exact explanation fetched programmatically, not retyped) | `200` — re-`list` confirmed `acknowledgement_status: "ACKNOWLEDGED"` with the real `acknowledged_by`/`role`/`acknowledged_at` |
| Alert observation scheduler startup | Confirmed via Express log line: "Alert observation scheduler started: hourly alert lifecycle observation — isolated from the main scheduler" |

**Notable finding during this verification**: the first acknowledgement attempt used a manually-retyped explanation string (a plain hyphen instead of the source's real em-dash character) and correctly reported `acknowledgement_status: "ACTIVE"` (not acknowledged) — this is the exact-match reactivation-safety rule working as designed, not a bug; confirmed by re-fetching the exact live explanation text programmatically and re-acknowledging, which then correctly reported `ACKNOWLEDGED`.

**Data handling after verification**: the real observation calls above genuinely wrote to `fastapi_service/data/agent_reports/alert_lifecycle.json` and `alert_acknowledgements.json` (neither file existed before this session). Since this phase was asked to verify the mechanism, not to activate the user's real production history tracking, both files were removed after verification, restoring day-zero state — see `PHASE9_KNOWN_LIMITATIONS.md` §1. No business record was ever read for writing (only for the read-only alert computation) or modified.

**Server cleanup**: both processes stopped via `taskkill /F /T` on their listening-socket PIDs; `netstat -ano` confirmed no listener remained on `:4000` or `:8000` afterward; `tasklist` confirmed no orphaned parent process remained.

## `web/` untouched

`git status --porcelain -- web` / `git diff --stat -- web`, checked before and after this phase's work: untracked directory only, zero diff both times. This is filesystem/git-porcelain evidence only — no claim is made about commit-history depth or repository cleanliness beyond what these two commands directly show.
