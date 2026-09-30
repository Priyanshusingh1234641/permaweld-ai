# Smart Features Phase 8 — Test Report

## Summary

| Check | Result |
|---|---|
| Backend test suite | 463 tests, OK (435 pre-existing + 28 new) |
| Frontend test suite | 36 files, 342 tests, all passing (309 pre-existing + 33 new) |
| `npx tsc --noEmit` | Clean |
| `npx eslint .` | Clean |
| `npm run build` | Succeeds — 47 routes (unchanged count) |
| Live 401/403/200 verification | Performed — see §Live Verification |
| Real browser/authenticated session | **NOT performed** — no credentials/browser tool available, consistent with Phase 6/7 |

## New backend tests — `tests/test_smart_phase8_alerts.py` (28 tests)

- **`TestAlertAcknowledgementStore`** (9): defaults to ACTIVE; acknowledge → ACKNOWLEDGED; a changed explanation on the same `alert_id` reactivates to ACTIVE (the "must not hide a new critical alert" rule); audit history captures alert_id/user/role/timestamp; re-acknowledgement appends rather than overwrites history; state persists across a fresh store instance in the same directory (simulates a restart); acknowledging writes only its own JSON file (never business data); `list_all()` returns every record; an unrelated `alert_id` is unaffected.
- **`TestAlertCategories`** (5): outstanding/stock/quotation role mappings match `ACCOUNTS_ROLES`/`STOCK_ROLES`/`QUOTATION_ROLES` exactly; automation/data_quality/sales are md-only; an unknown category is never visible to anyone.
- **`TestLegacyAlertsRoleFiltering`** (7): md sees every group; desk1/desk2/desk3/desk4 each see exactly one authorized group and zero of the others; counts always match the visible groups, never the unfiltered total; an unrecognized role is outside `KNOWN_ROLES` (the exact guard the router applies).
- **`TestAcknowledgementService`** (7): md can acknowledge any category; desk3 can acknowledge outstanding but not stock; desk1 cannot acknowledge automation; an unrecognized role is rejected (for both acknowledge and list); list only returns categories the requesting role can see; acknowledging never creates an `ApprovalCandidate` or touches the Approval Engine.

## New frontend tests

### `tests/alert-center.test.ts` (+10, total 26)
- `salesAlertsToUnified`: reshapes a real finding verbatim; falls back to a disclosed MEDIUM for a missing/unexpected severity (never guessed CRITICAL); surfaces a real freshness warning as its own MEDIUM alert; zero alerts when there's nothing to report.
- `applyAcknowledgements`: marks a matching (id + explanation) alert ACKNOWLEDGED; leaves an unrelated alert ACTIVE; a changed explanation on the same id reports ACTIVE again; `buildUnifiedAlerts` applies acknowledgements automatically when provided; every alert defaults to ACTIVE with none supplied.
- `buildUnifiedAlerts`: includes sales when a sales source is provided.

### `tests/alert-center-page.test.tsx` (+7, total 13)
- md sees Sales Intelligence as a source and fetches daily-summary for it; desk3 never fetches daily-summary (sales is md-only, not part of ACCOUNTS_ROLES).
- md can acknowledge an active outstanding alert — calls the real API with the exact alert id/category/explanation; an ACKNOWLEDGED alert shows the badge and withdraws the "Mark as reviewed" button.
- Severity filter hides alerts of an unchecked severity; status filter can show acknowledged-only alerts.

### `tests/command-center-page.test.tsx` (+7, total 14)
- Top Priority Issues shows a real preview of the same alerts (not a separate calculation); real Acknowledged vs Active counts; honest "New Alerts Since Previous Snapshot — not available" message; real Sales Attention Summary finding; Data Quality Summary with real per-source badges; real System/Agent Health from `AutomationStatus`; can acknowledge an alert directly from the Management Attention Panel.

### `tests/voice-command-matcher.test.ts` (+3, total 15)
- New advanced-query phrases resolve to their intended intents ("how are sales" → `sales_summary`, "how is business today" → `daily_summary`, "show low stock items" → `stock`, "show critical alerts"/"what needs my attention" → `critical_issues`).
- "how are sales" resolves decisively to `sales_summary` via longest-match-wins, never a false ambiguity with the bare "sales" navigation trigger.
- Bare "sales"/"open sales" still resolve to the Sales nav page, unaffected by the new intent.

### `tests/voice-permissions.test.ts` (+1, total 13)
- `sales_summary`: md-only, mirroring `daily-summary`'s own gate.

### `tests/voice-query-responses.test.ts` (+5, total 21)
- `buildSalesResponse`: real most-recent-day revenue; "Today's sales" label when `is_today`; appends a real top finding; appends the real freshness warning; honest "not available" fallback when `data_quality` isn't real.

## Full regression suite

```
Frontend: Test Files  36 passed (36) / Tests  342 passed (342)
Backend:  Ran 463 tests in ~172s / OK
```

All Phase 1–7 test files continue to pass unmodified in content (their assertions were not changed; only new tests were appended to 6 of them).

## Static checks

```
$ npx tsc --noEmit     → clean
$ npx eslint .         → clean
$ npm run build        → 47/47 routes generated
```

One design correction made during development (not a regression, a structural fix caught before it shipped): the initial FastAPI routers for the legacy-alerts fix and the acknowledgement API imported `from core import config` directly, which requires `fastapi_service/` on `sys.path` — inconsistent with this repository's existing test convention of never importing `fastapi_service.routers.*` (confirmed by grep across every existing test file). Refactored so all real logic lives in new `agent_core/alerts/` modules and the FastAPI routers are thin wrappers, matching `outstanding_intelligence.py`'s own documented "thin HTTP layer, real logic in agent_core" convention. See `SMART_PHASE8_IMPLEMENTATION_REPORT.md` §11.

## Data Authority verification

- Authoritative outstanding figure (₹17,534,732.53 / `₹1.75Cr`) used consistently in test fixtures; asserted present in rendered output (`tests/command-center-page.test.tsx`).
- The non-authoritative "2.45 crore" SQLite figure asserted absent from every rendered surface touched this phase (Command Center page render, discrepancy-alert text) — re-verified, unchanged from Phase 7.
- No new code path calls `forecasting_agent` or reads the SQLite `outstanding` table.

## Alert deduplication — re-verified unchanged

`tests/alert-center.test.ts`'s existing dedup tests (Phase 7) continue to pass unmodified; the new `sales` category and `status` field do not alter the `${category}:${type}:${source}` identity scheme or the dedup/grouping logic.

## Historical comparison — re-verified unchanged

`tests/command-center-page.test.tsx`'s existing zero/one/two-snapshot handling (via `getDailyComparison`) continues to pass unmodified; the new "New Alerts Since Previous Snapshot" section is a separate, statically-honest message (§limitation 7 in `PHASE8_KNOWN_LIMITATIONS.md`), not a new comparison computation, so it introduces no new snapshot-count logic to verify.

## Live Verification

Fresh FastAPI (`uvicorn main:app --port 8000`) and Express (`ts-node src/index.ts`, port 4000) servers, this session only.

| Check | Result |
|---|---|
| `GET /api/alerts` (Express, no token) | `401` |
| `GET /api/alert-acknowledgements/list` (Express, no token) | `401` |
| `POST /api/alert-acknowledgements/acknowledge` (Express, no token) | `401` |
| `GET /alerts?role=md` (FastAPI direct, no internal secret) | `401` |
| `POST /alert-acknowledgements/acknowledge` (FastAPI direct, no internal secret) | `401` |
| `GET /alerts?role=md` (FastAPI direct, valid internal secret) | `200` — all 4 groups populated against this environment's real data (`outstanding:0, billing:20, stock:2, tender:1`) |
| `GET /alerts?role=desk1` (same) | `200` — `billing:20` only, all other groups `0` |
| `GET /alerts?role=hacker` (same) | `403` |
| `POST /alert-acknowledgements/acknowledge` role=md, category=outstanding (same) | `200` — real persisted record returned |
| `POST /alert-acknowledgements/acknowledge` role=desk1, category=stock (same) | `403` |
| `POST /alert-acknowledgements/list` role=desk3 (same) | `200` — correctly excludes a stock-category acknowledgement that exists in the store for a different role |

**Method note**: FastAPI is bound to `127.0.0.1` and additionally requires an `x-internal-secret` header only Express holds (confirmed unmodified, pre-existing middleware). The internal-secret calls above exercise the exact same code path Express would reach after verifying a real JWT and forwarding `role`/`username` — they are not a bypass of any user-facing authentication, only a way to test FastAPI's own role logic directly without a real login (no credentials were available; none were guessed).

**Not performed, and not claimed**: a real login, a real browser session, or any in-browser click-through of the acknowledgement UI, the new filters, or the new voice phrases. The 29 new frontend tests above (mocked API responses against real DOM rendering in jsdom) are the closest verification performed for the UI layer.

**Server cleanup**: both processes stopped via `taskkill /F /T` on their listening-socket PIDs; `netstat -ano` confirmed no listener remained on `:4000` or `:8000` afterward, and `tasklist` confirmed no orphaned parent process remained. The one test-artifact JSON file written during live verification (`data/agent_reports/alert_acknowledgements.json`) was removed afterward, as it was not real user data.

## `web/` untouched

`git status --porcelain -- web` / `git diff --stat -- web`: untracked directory only, zero diff, checked before and after this phase's work.
