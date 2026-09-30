# Phase 23 — Test Report

Testing order followed per this phase's own instructions: new unit tests first, then directly affected tests, then relevant regression tests (run in full since shared infrastructure — Express `app.ts`, the snapshot scheduler — changed).

## 1. New unit tests for learning logic (Python)

`tests/test_phase23_learning_foundation.py` — 19 tests, all using a real temporary store directory (never the real `data/agent_reports/`):
- Evidence store: new evidence recorded; same evidence observed twice deduplicates (no duplicate record); different content creates a new record; persists across a fresh store instance (restart simulation); invalid feedback status rejected; unknown evidence_id raises.
- Recommendation tracker: records real feed items; skips malformed items; NEW→VIEWED→ACCEPTED lifecycle; a later view never regresses a real prior decision; unknown evidence_id raises; invalid decision rejected.
- Outcome tracker: Outstanding category always reports INSUFFICIENT_DATA with a real reason; new/no-feedback records report INSUFFICIENT_DATA; an accepted recommendation in an unmapped category reports OUTCOME_PENDING, never fabricated.
- Evaluation: never returns CORRECT/INCORRECT/PARTIALLY_CORRECT without real outcome data.
- Training readiness: empty store reports NOT_READY everywhere; 100 records never produce a READY_FOR_TRAINING status; category-level COLLECTING_DATA vs. NOT_READY behaves correctly.

**Result: 19/19 passed.**

## 2. Persistence/deduplication tests

Covered above (Python) and confirmed live (see Live Verification below — real dedup across 2 separate real capture calls, real persistence across a real FastAPI process restart).

## 3. Directly affected tests (Express)

`server/tests/routes.learning.test.ts` — 9 tests: 401 with no token; 403 for desk1 (md-only); md can fetch readiness/capture evidence/list evidence/mark viewed/record feedback; invalid decision rejected with 400 before reaching FastAPI; a real FastAPI error status (404) is forwarded, not collapsed to 500.

`server/tests/services.snapshotScheduler.test.ts` — 3 tests: recommendation-evidence capture is called after a successful snapshot capture; a recommendation-evidence failure never marks the snapshot job itself as failed; recommendation-evidence capture is still attempted even when the snapshot capture itself fails.

**Result: 12/12 passed.**

## 4. Directly affected tests (Frontend)

`next-app/tests/learning-intelligence-page.test.tsx` — 5 tests: md-only gate (desk1 sees nothing); honest empty state when no evidence exists; DATA NOT AVAILABLE shown for predictions when zero exist; THRESHOLD_NOT_DEFINED always shown, never a fabricated READY_FOR_TRAINING; real evidence renders with its actual feedback status.

`next-app/tests/nav-config.test.ts` — +1 assertion: Learning Intelligence nav item is md-only.

**Result: 6/6 passed.**

## 5. Full regression suites (run because shared infrastructure changed — Express `app.ts` route registration, the snapshot scheduler)

**Python (`unittest`, repo root):**
```
Ran 544 tests
OK
```
Up from 525 (+19, all Phase 23). No pre-existing test changed or removed.

**Frontend (Vitest):**
```
Test Files  51 passed (51)
     Tests  466 passed (466)
```
Up from 460 (+6: 5 new page tests + 1 nav-config assertion).

**Express (Vitest):**
```
Test Files  13 passed (13)
     Tests  80 passed (80)
```
Up from 68 (+12: 9 route tests + 3 scheduler tests).

**TypeScript**: `npx tsc --noEmit` — clean.
**ESLint**: `npx eslint .` — clean (one `react/no-unescaped-entities` error caught and fixed during development, before this final run).
**Production build**: `npm run build` — succeeds; 51 routes (up from 50), including the new `/learning-intelligence`.

## Live verification

Performed in full — the API, persistence, and scheduler behavior all changed, meeting this phase's own bar for when live verification is required. Started fresh Express + FastAPI processes, minted real JWTs for `md` and `desk1`:

| Check | Expected | Actual |
|---|---|---|
| No token → `/api/learning/readiness` | 401 | 401 |
| `desk1` → `/api/learning/readiness` (md-only) | 403 | 403 |
| `md` → `/api/learning/readiness` | 200, honest counts | 200 — correctly showed `COLLECTING_DATA` for recommendations (11 real records), `NOT_READY` for predictions/alerts/snapshots (0 records each), `training_readiness: THRESHOLD_NOT_DEFINED` |
| `md` → capture-recommendations (real current data) | 200, real count | 200 — captured 11 real recommendations from the live daily-summary composition |
| Same capture called a second time | Same 11 total (dedup) | Confirmed — total stayed at 11, not 22 |
| `md` → mark a real evidence item VIEWED, then ACCEPTED | Real feedback lifecycle recorded | Confirmed — `feedback_status` progressed NEW→VIEWED→ACCEPTED with real `feedback_events` timestamps |
| Invalid feedback decision (`"MAYBE"`) | 400, rejected before FastAPI | 400 |
| Unknown evidence_id | 404 | 404 |
| **FastAPI process killed and restarted** | Evidence + feedback survive | Confirmed — after restart, all 11 records and the ACCEPTED feedback were still present, read from the real persisted `fastapi_service/data/agent_reports/learning_evidence.json` |

No real email was sent. No business record was modified. No Tally write occurred. No model was trained. Both servers were cleanly stopped afterward; ports confirmed free; all temporary scripts/logs deleted. The `learning_evidence.json` file itself was **not** deleted — it now holds genuine, real evidence (11 real recommendations observed from live current data) and is the correct, intended first real output of this phase's work, not a test artifact.

## `web/` confirmation

Checked before and after all work this phase:
```
$ git status --porcelain -- web
?? web/
```
Untracked directory only, unchanged.
