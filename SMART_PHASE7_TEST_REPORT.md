# Smart Features Phase 7 — Test Report

## Summary

| Check | Result |
|---|---|
| `next-app` test suite | 36 files, 309 tests, all passing (0 failures, 0 regressions) |
| `npx tsc --noEmit` | Clean |
| `npx eslint .` | Clean |
| `npm run build` | Succeeds — 47 routes generate (45 pre-existing + `/command-center` + `/alert-center`) |
| Existing backend Python suite | 435 tests, OK (pure regression check — no backend file was touched) |
| Live server verification | Performed — see §Live Verification |
| Authenticated round-trip / browser click-through | **NOT performed** — no credentials available, matching Phase 6's own documented limitation |

## New test files

### `tests/alert-center.test.ts` (16 tests) — Data Authority + Deduplication Tests
- `outstandingAlertsToUnified` / `stockAlertsToUnified`: preserve real severity/source/timestamp/explanation verbatim; same underlying condition always produces the same deterministic id.
- `quotationDuplicatesToUnified`: fixed `MEDIUM` severity (never a computed score); zero groups → zero alerts.
- `automationAlertsToUnified`: a recoverable failure → `HIGH`, non-recoverable → `CRITICAL` (reusing the real `recoverable` field); an open circuit breaker → `HIGH`, half-open → `MEDIUM`, closed → no alert at all.
- `discrepancyAlertsToUnified`: reuses the existing `hasDataSourceDiscrepancy` detection exactly; uses the approval's own real `risk_level` (not a fixed severity); asserts the rendered alert never contains "2.45 crore" or the word "sqlite" anywhere.
- `dedupeAlerts`: collapses identical ids (first occurrence wins); three identical underlying conditions across repeated calls collapse to exactly one alert — proving unlimited duplicates are structurally impossible.
- `groupAlertsBySeverity`: orders CRITICAL → HIGH → MEDIUM → LOW, omitting empty severities.
- `buildUnifiedAlerts`: omits a category entirely when its source isn't provided (never shows an empty/fabricated section); combines all five when every source is provided.
- `buildAlertCenterSpokenSummary`: honest zero-alert message; real severity counts, never a fabricated figure.

### `tests/command-center-page.test.tsx` (7 tests) — MD Command Center
- Loading skeleton before the daily summary resolves; honest error state with retry on failure.
- Renders the real authoritative outstanding figure (`₹1.75Cr`, matching a realistic fixture) and asserts the known non-authoritative "2.45" figure never appears.
- Shows the backend's own honest "No daily snapshot has been captured yet." comparison message rather than a fabricated change.
- Renders the genuinely new Quotation Summary metric (not present on the existing dashboard card).
- Renders a real stock alert inside the Management Attention Panel.
- Shows an honest empty state when every source reports no alerts.

### `tests/alert-center-page.test.tsx` (6 tests) — Role-Based Access
- md sees every category, including Agent Core monitoring.
- desk3 (`ACCOUNTS_ROLES`) — asserts `getStockIntelligence`, `getQuotationIntelligenceSummary`, `getAutomationStatus`, and `listApprovals` are **never called** (not just never rendered) — proving the fetch itself is role-gated, not merely the UI.
- desk4 (`STOCK_ROLES`) — asserts `getOutstandingIntelligence` is never called.
- desk1 / desk2 (`QUOTATION_ROLES`) — see only Smart Quotation Intelligence, never Agent Core monitoring (md-only).
- Renders real alert content (explanation + recommended action) once loaded.

### Extended existing files (Phase 6 tests, unmodified assertions kept, new ones added)
- `tests/voice-command-matcher.test.ts`: +2 tests — `"show critical issues"` → `critical_issues`; `"open command center"` → `command_center`; `"outstanding summary"` → `outstanding`; `"show today's business status"` → `daily_summary`; and confirms `"open ai command center"` still resolves decisively to `ai_command_center` (not the new `command_center` intent) via longest-match-wins, proving the new intents introduce no ambiguity regression.
- `tests/voice-permissions.test.ts`: +2 tests — `command_center` is md-only; `critical_issues` is allowed for every real role (denied only when unauthenticated) since the Alert Center page itself, not voice, decides which categories each role actually sees.

## Full regression suite

```
Test Files  36 passed (36)
     Tests  309 passed (309)
```

All 33 pre-existing Phase 1–6 test files continue to pass unmodified in content (2 had new test cases appended, none removed or changed).

## Static checks

```
$ npx tsc --noEmit     → (no output — clean)
$ npx eslint .         → (no output — clean, after one fix — see below)
$ npm run build        → ✓ Compiled successfully; ✓ TypeScript passed; 47/47 pages generated
```

One `react-hooks/preserve-manual-memoization` violation surfaced during development and was fixed before this final run: `hooks/use-voice-commands.ts`'s `handleTranscript` callback — a second `user?.role` access (for the new `critical_issues` fetch) caused the React Compiler to infer a less-specific `user` dependency than the manually specified `user?.role`. Fixed by hoisting a single `role = useAuthStore((s) => s.user?.role)` selector and referencing `role` throughout instead of re-deriving `user?.role` at each call site.

## Backend regression suite

```
$ python -m unittest discover -s tests -p "test_*.py"
Ran 435 tests in 333.125s
OK
```

Run from the repo root against the existing `.venv`. No backend file was created or modified this phase — this run exists purely to confirm the environment's pre-existing baseline is healthy, per the Testing Requirements' explicit instruction to run the complete existing backend suite.

## Live Verification

FastAPI (`uvicorn main:app --port 8000`) and Express (`ts-node src/index.ts`, port 4000) were started fresh in the background for this session only.

| Check | Result |
|---|---|
| `GET http://127.0.0.1:8000/` (no internal-secret header) | `401` |
| `GET /outstanding-intelligence/current` (FastAPI direct, any `role=`) | `401` |
| `GET /stock-intelligence/current` (FastAPI direct, any `role=`) | `401` |
| `GET /quotation/intelligence-summary` (FastAPI direct) | `401` |
| `POST /agent-core/operations/automation-status` (FastAPI direct) | `401` |
| `GET /api/outstanding-intelligence/current` (Express, no token) | `401` |
| `GET /api/stock-intelligence/current` (Express, no token) | `401` |
| `GET /api/quotation/intelligence-summary` (Express, no token) | `401` |
| `GET /api/agent-core/operations/automation-status` (Express, no token) | `401` |
| `GET /api/agent-core/approvals` (Express, no token) | `401` |
| `GET /api/daily-snapshot/comparison` (Express, no token) | `401` |

**Finding during live verification (not a bug, a genuine architecture discovery)**: FastAPI (`:8000`) rejects every request — including ones with a `role=md` query parameter — unless it also carries an `x-internal-secret` header only Express attaches (`fastapi_service/main.py`'s `require_shared_secret` middleware, confirmed real in code, pre-existing and unmodified). This is a stronger defense-in-depth boundary than a bare role-gate check would be, and it means a genuine 403 (wrong role, right auth) vs. 200 (right role) round trip can only be demonstrated by going through Express with a real JWT.

**Not performed, and explicitly not claimed:**
- An authenticated (`200`) round trip through Express proving a real `md` or `desk3` session gets the real data (would require either real login credentials against the rate-limited login endpoint, or minting a JWT directly — both judged out of scope for this session, exactly as Phase 6 already decided for the identical situation).
- Any in-browser click-through of `/command-center` or `/alert-center`, the new voice intents, or the role-denial UI flow — no browser automation tool was available/connected in this session. Covered instead by the 29 new unit/component tests above, against real (mocked) API responses and real DOM rendering in jsdom, but not a real browser tab.
- Both dev servers were stopped and their ports confirmed free after this verification — `netstat -ano` showed no process on `:4000` or `:8000` afterward, and no orphaned parent process remained.

## `web/` untouched

`git status --porcelain -- web` and `git diff --stat -- web` were run before and after this phase's work: only ever an untracked directory, zero diff.
