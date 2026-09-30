# Smart Features Phase 4 — Test Report

## Backend (Python)

**New test file:** `tests/test_smart_phase4_stock_intelligence.py` — 30 tests, all passing.

### Current Stock
| Test | What it proves |
|---|---|
| `test_healthy` / `test_low_stock` / `test_critical_stock` / `test_missing_value_is_data_unavailable_not_fabricated` | All 4 `classify_stock_status` outcomes, including honest unavailable |
| `test_every_product_has_a_stock_status_and_movement_classification` (real data) | Structural completeness across all real products |
| `test_stock_status_counts_match_get_stock_summary_exactly` (real data) | Per-product breakdown never diverges from the existing authoritative aggregate |
| `test_opening_stock_and_current_stock_are_independent_fields` (real data) | Never assumes Opening − Dispatched = Current |

### Movement
| Test | What it proves |
|---|---|
| `test_verified_dispatched_absent_from_log_is_a_real_zero_not_unavailable` (real data) | A product with zero recorded dispatches shows a real `0.0`, not `None` |
| `test_fast_moving_is_a_rank_not_a_magnitude_threshold` (real data) | FAST MOVING never exceeds the existing top-20 cap |
| `test_no_velocity_score_anywhere_in_the_product_table` (real data) | Structural guard: `velocity_score` never leaks into Phase 4 output |

### Data Authority
| Test | What it proves |
|---|---|
| `test_non_stock_role_is_rejected` / `test_md_and_desk4_are_both_permitted_roles` | Role boundary matches `InventoryAgent`'s own registered permission exactly |
| `test_stale_sqlite_stock_value_never_labeled_as_live_current_stock` (real data) | Stock value (currency) and current stock (quantity) are never conflated |
| `test_current_stock_matches_authoritative_get_stock_summary` (real data) | Total product count equals the authoritative source exactly |

### Reconciliation
| Test | What it proves |
|---|---|
| `test_matched_when_expected_equals_actual` | Genuine match case |
| `test_discrepancy_detected_and_never_silently_corrected` | A discrepancy is reported with the real actual value intact, never overwritten |
| `test_missing_fields_excluded_from_check_not_fabricated` | Missing data excluded from the check, not defaulted |
| `test_epsilon_boundary` | Floating-point tolerance is correct |

### Security
Covered structurally by the Data Authority role tests above; live 401/403/200 verified separately (see Live Verification below).

### Historical Data
| Test | What it proves |
|---|---|
| `test_no_previous_snapshot` | Zero/one snapshot → `DATA_NOT_AVAILABLE` for both aggregate and per-product |
| `test_old_snapshot_without_per_product_stock_is_honest_not_available` | A pre-Phase-4 snapshot is never treated as zero-change |
| `test_products_increased_and_decreased` | Correct per-product diff and ranking by magnitude |
| `test_aggregate_comparison_reused_from_phase2_unmodified` | Aggregate low/out-of-stock comparison matches Phase 2's own arithmetic exactly |

### Alerts & Health Summary
| Test | What it proves |
|---|---|
| `test_findings_republished_verbatim` | `InventoryAgent` findings reused, not reinvented |
| `test_no_recent_movement_alert_uses_existing_threshold` / `test_no_alert_below_movement_threshold` | Threshold boundary exact, reuses `INVENTORY_RISK_COUNT_THRESHOLD` |
| `test_discrepancy_alert_from_reconciliation` | Alert derived from this package's own check, not a fetched second source |
| `test_no_fabricated_alerts_from_empty_input` | Empty input → empty alert list |
| `test_high_quality_when_everything_real` / `test_medium_quality_when_stock_value_is_stale` | Reused `assess_data_quality()` correctly downgrades to MEDIUM on stale input — the core anti-fabrication guarantee for this feature |
| `test_counts_are_plain_aggregation_not_fabricated` | Health summary counts are a direct tally, not invented |

**Full existing suite regression check (2 runs):**
```
Run 1: Ran 419 tests — FAILED (1 failure: test_real_capture_never_stores_a_raw_excel_dump,
       expected — it needed updating for the new, documented per_product_stock field)
Run 2 (after updating that one Phase 2 test): Ran 419 tests in 141.041s — OK
```
(389 Phase 1–3 baseline + 30 new; the one pre-existing test that needed updating is documented in `SMART_PHASE4_IMPLEMENTATION_REPORT.md`'s Bugs/Changes sections — not a bug, an intentional, disclosed schema extension.)

## Frontend (Vitest + React Testing Library)

**New test file:** `next-app/tests/stock-intelligence.test.tsx` — 15 tests.

| Test | What it proves |
|---|---|
| `StockAlertsList` — empty state / full rendering | Honest empty state; type/severity/source/explanation all shown |
| `ProductStockTable` — empty state | "No products found" |
| `ProductStockTable` — Data Not Available for missing stock | Never a fabricated 0 |
| `ProductStockTable` — default sort + re-sort | Lowest-first default, re-sortable to highest-first, over the same real array |
| `ProductStockTable` — search filter | Filters by product/category text |
| `StockReconciliationTable` — empty state | "No discrepancies" |
| `StockReconciliationTable` — discrepancy row | Real actual value shown unmodified alongside the expected value |
| `StockHealthSummaryCard` | Renders the reused `DataQualityBadge` with its real reason text |
| `StockIntelligenceContent` — loading/error states | No fabricated content before real data resolves; retry works |
| `StockIntelligenceContent` — Overview tab | Health summary + alerts render by default |
| `StockIntelligenceContent` — Products tab | Real product table renders on tab switch |
| `StockIntelligenceContent` — historical comparison unavailable | Honest reason text shown with fewer than 2 snapshots |
| `StockIntelligenceContent` — historical comparison available | Real comparison date + per-product changes render |

**Full existing suite regression check:**
```
npx vitest run
Test Files  25 passed (25)
     Tests  182 passed (182)
```
(167 Phase 1–3 baseline + 15 new; zero failures.)

## Static checks

```
npx tsc --noEmit         → no errors
npx eslint .              → no errors
npm run build             → succeeded, 45 routes (44 baseline + 1 new: /stock-intelligence)
```

## Live verification performed

All against the actual running FastAPI (restarted to load new code) and Express (nodemon auto-reload, confirmed no crash) processes:

1. `GET /stock-intelligence/current?role=md` → real health summary (140 total, 71 healthy, 44 low, 25 critical, 10 fast-moving, 124 no-recent-movement), `data_quality: MEDIUM` (correctly downgraded by the stale stock-value component), 3 real alerts (`out_of_stock_high`, `no_recent_movement_elevated`, `stock_data_discrepancy`), real reconciliation (140 checked, 121 matched, 19 discrepancies, 0 unavailable).
2. Role gate matrix: `desk1` → 403, `desk4` → 200 (on `/current`); no secret header → 401 at FastAPI; no/invalid token → 401 at Express, on both routes.
3. `/comparison` with zero snapshots → `DATA_NOT_AVAILABLE` for both aggregate and per-product.
4. Captured two real snapshots (2026-09-03, 2026-09-04) via Phase 2's existing endpoint; confirmed `per_product_stock` was genuinely written (106 entries — see the deduplication-by-name limitation documented in `STOCK_DATA_AUTHORITY_REPORT.md`); re-checked `/comparison` → real aggregate `NO_CHANGE`-equivalent (`absolute_change: 0`) and real per-product `products_increased_count: 0, products_decreased_count: 0` (genuinely unchanged data between the two live captures).
5. Test snapshot artifacts removed from `fastapi_service/data/agent_reports/daily_snapshots.json` afterward.

**Known limitation, disclosed rather than worked around:** full Express-layer verification with a real authenticated `md`/`desk4` JWT was not performed (bcrypt-hashed credentials, no plaintext recoverable) — identical to the accepted limitation in Phases 1–3. The Express-layer gate was instead verified via live 401 checks with no/invalid tokens plus code review confirming `stockIntelligence.routes.ts` uses the byte-for-byte same `requireAuth`/`requireRole(...)`/`req.user!.role` forwarding pattern as every already-verified sibling route.

## Bugs discovered

None requiring a fix beyond the one disclosed, intentional test update above. See `STOCK_DATA_AUTHORITY_REPORT.md` for a genuine data characteristic (non-unique product names causing `per_product_stock` to hold 106 entries for 140 rows) that was found live and documented as a known limitation, not fixed.
