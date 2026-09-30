# Smart Features Phase 2 — Test Report

## Backend (Python)

**New test file:** `tests/test_smart_phase2_daily_snapshot.py` — 23 tests, all passing.

### Snapshots
| Test | What it proves |
|---|---|
| `test_empty_store_returns_no_snapshots` | Clean-slate behavior |
| `test_first_upsert_creates_a_record` | First capture creates exactly one record, `created_at == updated_at` |
| `test_re_upserting_the_same_date_never_creates_a_second_record` | Idempotency — Option A |
| `test_re_upsert_preserves_original_created_at_but_updates_updated_at` | Exact field-preservation semantics |
| `test_persists_across_store_instances` | Real file persistence, not just in-memory |
| `test_list_sorted_is_chronological` | Correct date ordering regardless of insertion order |
| `test_get_latest_two_with_one_snapshot` / `..._with_multiple_snapshots_skips_nothing_fabricated` | Correct retrieval, including across a date gap |
| `test_non_md_role_is_rejected` | `UnauthorizedSnapshotCaptureError` for desk1–desk4 |
| `test_real_capture_matches_authoritative_outstanding_exactly` (real data) | Captured value equals `smart_accounts.calculate_outstanding_analysis()` exactly, source string names `OutstandingAgent`, not `BusinessMonitoringAgent` |
| `test_real_capture_never_stores_a_raw_excel_dump` (real data) | Only the documented small field set is ever present |
| `test_capturing_the_same_date_twice_stays_idempotent` (real data) | End-to-end idempotency against real agents, not just the store in isolation |

### Data Authority
Covered by the two "real data" capture tests above plus `DAILY_SNAPSHOT_DATA_MODEL.md`'s documented exclusions, which are enforced structurally (the capture module has no code path that reads `_shared_financial_data.load_correct_outstanding()`, the SQLite `outstanding` table, or any billing-register function).

### Comparisons
| Test | What it proves |
|---|---|
| `test_no_snapshot_at_all` | Zero snapshots → `DATA_NOT_AVAILABLE` for every metric |
| `test_first_day_only_one_snapshot_never_shows_a_fabricated_zero` | One snapshot → `DATA_NOT_AVAILABLE`, no `current_value` key present |
| `test_outstanding_increase` / `test_outstanding_decrease` | Correct sign and magnitude of `absolute_change`/`percentage_change` |
| `test_zero_change` | A genuine zero is shown as `AVAILABLE` with `0`, not conflated with "unavailable" |
| `test_percentage_change_undefined_when_previous_is_zero` | Division-by-zero avoided — `percentage_change: None`, `absolute_change` still correct |
| `test_low_stock_and_out_of_stock_both_compared_independently` | Two inventory metrics don't cross-contaminate |
| `test_sales_comparison_available_when_recorded_day_advances` | Positive case for the sales-specific guard |
| `test_sales_comparison_unavailable_when_recorded_day_has_not_advanced` | **The core anti-fabrication guard**: identical underlying recorded sales day across two snapshots must never present as "zero change" |
| `test_invalid_comparison_when_one_side_is_not_real` | A non-`real` section on either side → `DATA_NOT_AVAILABLE`, never a partial/garbage comparison |
| `test_uses_the_most_recent_two_snapshots_even_across_a_gap` | Comparison always uses the two snapshots that actually exist, correctly labeled by their real dates |

**Full existing suite regression check:**
```
python -m unittest discover -s tests -p "test_*.py"
Ran 365 tests in 149.270s
OK
```
(342 Phase-1 baseline + 23 new; zero failures. This also re-confirms all 11 Phase 1 daily-summary tests still pass after `compute_most_recent_sales_day()` was refactored into a thin wrapper around the newly-shared `agent_core.agents._shared_sales_data.most_recent_recorded_day()`.)

## Frontend (Vitest + React Testing Library)

**New test file:** `next-app/tests/daily-snapshot.test.tsx` — 8 tests. **Extended:** `next-app/tests/daily-business-intelligence.test.tsx` — 2 new tests (10 total new).

| Test | What it proves |
|---|---|
| `MetricComparisonTile` — Data Not Available + reason | Honest unavailable rendering |
| `MetricComparisonTile` — never shows a fabricated 0 | Missing `absolute_change` renders as unavailable, not `0` |
| `MetricComparisonTile` — increase/decrease formatting | Correct value + percentage rendering |
| `HistoricalIntelligenceContent` — empty state | Exact required copy: "Historical trend will become available after more daily snapshots." |
| `HistoricalIntelligenceContent` — error state with retry | `ErrorState` + working retry |
| `HistoricalIntelligenceContent` — real comparison + date | Comparison tiles render, "01 September 2026" shown, sales guard's reason text surfaced |
| `HistoricalIntelligenceContent` — manual capture | Button triggers the mutation exactly once, success message shows the real returned date |
| Dashboard card — Data Not Available comparison | Card's new section shows the honest reason when only one snapshot exists |
| Dashboard card — real comparison + date | Card's new section renders real tiles and the comparison date |

**Full existing suite regression check:**
```
npx vitest run
Test Files  23 passed (23)
     Tests  152 passed (152)
```
(142 Phase-1 baseline + 10 new; zero failures.)

## Static checks

```
npx tsc --noEmit         → no errors
npx eslint .              → no errors
npm run build             → succeeded, 44 routes (43 Phase-1 baseline + 1 new: /historical-intelligence)
```

## Security tests

| Check | Result |
|---|---|
| 401 unauthenticated — `POST /api/daily-snapshot/capture` (no token) | **401**, live-verified |
| 401 unauthenticated — `GET /api/daily-snapshot/comparison` (no token) | **401**, live-verified |
| 401 invalid token — `GET /api/daily-snapshot/list` (fake bearer) | **401**, live-verified |
| 403 unauthorized role — FastAPI layer (`role: "desk1"` direct to `/daily-snapshot/capture`) | **403**, live-verified |
| 200 authorized — FastAPI layer (`role: "md"` direct, correct internal secret) | **200** with real data, live-verified |
| 200/403 authorized/unauthorized — Express layer with a real `md`/non-`md` JWT | **Not performed** — see Known Limitation below, identical to Phase 1's disclosed gap |

## Live verification performed

All of the following were executed against the actual running FastAPI (restarted to load the new code) and Express (restarted to load the new routes) processes, not mocked or ad-hoc scripts only:

1. **Day-1 comparison before any snapshot exists** → `{"status":"DATA_NOT_AVAILABLE","reason":"No daily snapshot has been captured yet."...}` for all 4 metrics.
2. **Capture snapshot for 2026-09-01** → real response with `outstanding.total_outstanding: 17534732.53` (matching the authoritative figure), real sales/stock figures.
3. **Comparison with only 1 snapshot** → `DATA_NOT_AVAILABLE`, reason: "Only one snapshot exists...".
4. **Capture snapshot for 2026-09-04 (today)** → second real snapshot created.
5. **Comparison with 2 snapshots** → `AVAILABLE` for outstanding/low_stock/out_of_stock (all showing a genuine zero change, since the underlying data had not changed between the two live capture calls made minutes apart), and correctly `DATA_NOT_AVAILABLE` for sales with the exact anti-fabrication reason (the recorded sales day, 2026-06-10, had not advanced between the two captures).
6. **Duplicate capture of 2026-09-01** → `created_at` unchanged, `updated_at` changed, `metadata.triggered_by` updated to the second call's value — idempotency confirmed live, not just in a unit test.
7. **List snapshots after the duplicate capture** → `count: 2`, not 3 — confirms no duplicate record was created.
8. **Role/secret gates** (401/403 cases above).
9. **Express-layer 401s** for all 3 new routes.
10. Test artifacts (the 2026-09-01 and 2026-09-04 snapshots created during this verification) were deleted from `fastapi_service/data/agent_reports/daily_snapshots.json` afterward, so the real persisted store starts genuinely empty rather than containing a backdated test entry mislabeled as historical fact.

**Known limitation, disclosed rather than worked around:** full end-to-end verification through Express with a real, authenticated `md`-role JWT was not performed — identical, previously-accepted limitation from Phase 1 (bcrypt-hashed credentials, no plaintext recoverable, resetting them is out of scope). The Express-layer auth/role gate was instead verified by (a) live 401 checks with no/invalid tokens, and (b) code review confirming `dailySnapshot.routes.ts` uses the byte-for-byte same `requireAuth`/`requireRole("md")`/`req.user!.role` forwarding pattern as every already-verified sibling route in `agentCoreTest.routes.ts` and `agentCoreOperations.routes.ts`.

## Bugs discovered

None requiring a fix. See `SMART_PHASE2_IMPLEMENTATION_REPORT.md`'s Bug Discovery section for one pre-existing, already-accepted architectural characteristic (cwd-relative `data/agent_reports/` paths) that Phase 2 deliberately matched rather than treated as a bug to fix.
