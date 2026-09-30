# Phase 56 — Legacy Analytics Cache Invalidation & Data Refresh Consistency

## 1. Executive Summary

Phase 55 disclosed one real, un-fixed defect: `smart_accounts.py` — the
loader behind the legacy P&L, Cashflow, GST, Salary, Outstanding, and
Working-Capital endpoints (`fastapi_service/routers/accounts.py`) — keeps
three of its own, independent, module-level in-memory caches
(`_billing_cache`, `_outstanding_cache`, `_sales_cache`) with **no
invalidation path at all**. This phase verified that defect directly,
implemented the smallest correct fix (three scoped reset functions plus a
success-only hook into Phase 55's existing refresh orchestration — no new
scheduler, no new cache framework, no change to any calculation), and
found one second, related gap while tracing dependencies: `sales_data.xlsx`
refreshes were not invalidating the `accounts:` TTL cache even though
`calculate_pl()` reads sales data. Both are fixed. All existing
calculations, response schemas, RBAC, and the existing scheduler are
unchanged.

## 2. Existing Cache Architecture

Three layers were confirmed to exist for the legacy accounts pages, only
one of which Phase 55 had already made resettable:

1. **`fastapi_service/services/cache.py`'s `get_or_set`/`invalidate`** —
   the outer, TTL-based (600s) cache wrapping each `/api/accounts/*`
   endpoint (`accounts:pl:*`, `accounts:wc`, `accounts:gst:*`,
   `accounts:salary`, `accounts:outstanding`, `accounts:cashflow`).
   Already invalidatable via `invalidate("accounts:")`, and Phase 55
   already called it for `billing_data.xlsx`/`outstanding_data.xlsx`
   refreshes.
2. **`smart_accounts.py`'s own three module-level caches** — `_billing_cache`
   (`load_all_billing()`), `_outstanding_cache` (`load_outstanding()`),
   `_sales_cache` (`load_sales_data()`). This is the layer that actually
   reads `billing_data.xlsx`/`outstanding_data.xlsx`/`sales_data.xlsx`
   from disk. **Had no reset function at all before this phase** — even
   when layer 1's TTL entry expired or was invalidated, the closure
   `get_or_set` re-invokes (`lambda: calculate_pl(year)`) would call back
   into `load_all_billing()`, which would short-circuit on the still-populated,
   never-expiring `_billing_cache` and return the same stale DataFrame
   forever, until the whole FastAPI process restarted.
3. **`STOCK_FILE`** (used only by `calculate_working_capital()`) has **no
   cache in `smart_accounts.py` at all** — read fresh via `pd.ExcelFile()`
   on every call. No action needed for this one.

Dependency trace (verified by reading every `calculate_*` function, not
assumed):

| Function | Reads |
|---|---|
| `calculate_pl()` | `load_all_billing()` **and** `load_sales_data()` |
| `calculate_working_capital()` | `load_all_billing()`, `load_outstanding()`, `STOCK_FILE` (uncached) |
| `calculate_gst_analysis()` | `load_all_billing()` only |
| `calculate_salary_analysis()` | `load_all_billing()` only |
| `calculate_outstanding_analysis()` | `load_outstanding()` (falls back to `load_all_billing()` only if outstanding is empty) |
| `/cashflow` (router-level `compute()`) | `calculate_pl()`, `calculate_outstanding_analysis()`, `load_all_billing()` |

## 3. smart_accounts.py Findings

**Defect verified directly** (not assumed from the Phase 55 report alone):
read `smart_accounts.py` in full, confirmed `_billing_cache`/
`_outstanding_cache`/`_sales_cache` are set once inside their respective
`load_*` functions and never cleared anywhere in the file, and confirmed
by `grep` that no other module anywhere in the codebase calls a
reset/clear function for them (none existed to call). A live, in-process
check before any fix was applied reproduced it directly: priming
`load_all_billing()` against the real production file, confirming the
cache object stayed populated indefinitely with no way to clear it short
of a process restart.

**Second, related finding**: `sales_data.xlsx`'s entry in Phase 55's
`SOURCE_REGISTRY` (`fastapi_service/services/data_ingestion.py`) only
invalidated `("sales:", "overview:", "ai-tool:sales-intelligence:",
"ai-tool:business-intelligence:", "command-center:")` — **missing
`"accounts:"`**, even though `calculate_pl()` (and therefore
`accounts:pl:*` and `accounts:cashflow`) reads sales data via
`load_sales_data()`. A sales-only change would previously invalidate the
sales/overview/business-intelligence caches correctly but leave the
stale `accounts:pl`/`accounts:cashflow` entries in place until their own
600s TTL expired.

No other genuine cache-consistency defect was found in `smart_accounts.py`
— its calculation logic, column mapping, and defensive per-sheet
try/except parsing are all unchanged and untouched by this phase.

## 4. Cache Dependencies

Not all three caches need the same policy (Phase 55's own instruction,
reconfirmed here) — each is scoped to exactly the one source file that
actually feeds it, never a blanket "clear everything":

| Source file | smart_accounts cache | Also depends on it |
|---|---|---|
| `billing_data.xlsx` | `_billing_cache` | P&L, Working Capital, GST, Salary, Outstanding (fallback), Cashflow |
| `outstanding_data.xlsx` | `_outstanding_cache` | Working Capital, Outstanding |
| `sales_data.xlsx` | `_sales_cache` | P&L only |
| `stock_data.xlsx` | *(none — read fresh every call)* | Working Capital |

## 5. Invalidation Design

**Smallest appropriate mechanism** (Section 2's own phrase): three new,
one-line reset functions in `smart_accounts.py`:

```python
def reset_billing_cache() -> None: ...
def reset_outstanding_cache() -> None: ...
def reset_sales_cache() -> None: ...
```

Each sets exactly one global to `None` — no computation, no file access,
no business logic (verified by a dedicated structural test, §13). A new,
optional `SourceDefinition.secondary_reset_fns: tuple[Callable[[], None], ...] = ()`
field was added to `fastapi_service/services/data_ingestion.py` (additive
— every existing source that doesn't set it is completely unaffected).
`sales_data.xlsx`, `billing_data.xlsx`, and `outstanding_data.xlsx` each
now wire their own, single, matching `smart_accounts.reset_*_cache`
function; `quote_log.json`, `tender`, and `stock_data.xlsx` wire none
(correctly — none of them feed a `smart_accounts.py` cache).

**Section 5 — Cache Freshness**: the Data Freshness UI/API now carries an
honest `accounts_cache_linked` boolean per source (mirroring the existing
`population_linked` field's pattern) — `true` only for
sales/billing/outstanding, `false` for quote_log/tender/stock — so the
existing FRESH/STALE/NOT_AVAILABLE/FAILED/NEVER_SYNCED status can no
longer be misread as "every dependent cache is current" for a source that
has no legacy-cache dependency, and correctly signals when it does. No
new status category was added (Section 5's own instruction) — this reuses
the exact boolean-flag pattern Phase 55 already established.

## 6. Refresh Integration

No new scheduler, no new background job, no new endpoint. The reset call
was added at the **exact same commit point** `refresh_source()` already
uses to invalidate `services.cache` prefixes — immediately after a
source's primary reload has been validated as real, non-malformed, and
successful, and never reached on any failure path (the function returns
early inside its `except` block, before this line is ever executed):

```python
for prefix in definition.cache_prefixes:
    invalidate(prefix)
for reset_fn in definition.secondary_reset_fns:
    reset_fn()
```

This is structurally, not just behaviorally, guaranteed to satisfy
Section 3's "for failed, malformed or rolled-back refreshes, retain the
previous known-good cache state" — there is no code path that reaches
`secondary_reset_fns` except the one that already required a real,
successful, validated change.

## 7. Legacy Page Validation

Verified against `fastapi_service/routers/accounts.py` (unchanged) and
the real Next.js P&L/GST/Salary/Outstanding pages (`lib/api/accounts.ts`,
`hooks/use-accounts.ts` — both unchanged, standard 5-minute React Query
`staleTime` matching the backend's own 600s TTL, no frontend-side gap
found):

- **First request loads expected data**: confirmed live — a real
  `GET /api/accounts/pl` call through the full Express→FastAPI→
  smart_accounts stack returned real figures (`total_revenue: 644387877.8`,
  etc.) — same shape, same fields as before this phase (§13/§14).
- **Repeated requests reuse the cache where intended**: unchanged — the
  outer 600s TTL still governs normal repeat requests; this phase never
  shortens or removes that caching, only adds a way to bust it on a real
  change.
- **Source data changes trigger appropriate invalidation**: proven with
  real xlsx fixtures in isolated tests (§13, `TestPLGstSalaryFreshness`)
  — a real billing/outstanding change is reflected in `calculate_pl()`/
  `calculate_gst_analysis()`/`calculate_salary_analysis()`/
  `calculate_outstanding_analysis()` immediately after the corresponding
  reset, with no process restart.
- **Existing numbers remain unchanged when the source is unchanged**:
  proven directly — invalidating and reloading identical content produces
  byte-identical calculation dicts (§13, `TestRegressionProtection`).
- **No page layout was changed** — only one new field
  (`accounts_cache_linked`) was added to the already-existing Phase 55
  Data Freshness card; the P&L/GST/Salary/Outstanding pages themselves
  are completely untouched.

## 8. Failure Recovery

A failed or malformed source refresh (Phase 55's own `MalformedSourceError`
rule, unchanged) never reaches the `secondary_reset_fns` loop — verified
directly with a fake source whose reload starts succeeding, is then made
to fail, then made to report 0 records after previously reporting real
records: in both cases the legacy cache reset function was called exactly
once (from the earlier, real success), never again on either failure mode
(§13, `TestOrchestrationLifecycle`).

## 9. Concurrency

Reused Python's own guarantee that a bare-name global reassignment
(`_billing_cache = None`) is atomic with respect to other threads reading
the same name, plus Phase 55's existing `refresh_source()`-level
`threading.Lock` (unchanged, still serializes real refresh work). A
dedicated test ran 8 concurrent readers of `load_all_billing()` against 2
concurrent `reset_billing_cache()` calls — zero exceptions, every read
returned the complete, real 2-row dataset, never a partial or corrupt
result (§13, `TestConcurrency`).

## 10. Restart Recovery

A process restart is exactly "every module-level cache starts at `None`"
— reproduced directly by calling all three reset functions together (the
same state a fresh Python process begins in) and confirming
`load_all_billing()`/`load_outstanding()`/`load_sales_data()` each reload
correctly from disk afterward (§13, `TestRestartRecovery`). No special
"recovery" code was needed — the existing lazy-load-on-`None` design
already handles this correctly; the previously-missing piece was only the
ability to *reach* that `None` state without restarting.

## 11. Data Integrity

Authoritative source files, captured before Phase 56 began and
re-confirmed after every test run and every live HTTP call this phase
(including two full FastAPI/Express restarts to load the new code):

| File | Hash | Match |
|---|---|---|
| `sales_data.xlsx` | `2ec2231172aee0ee` | Unchanged |
| `billing_data.xlsx` | `ca06c5d88aed58cd` | Unchanged |
| `outstanding_data.xlsx` | `35b2933385090bcf` | Unchanged |

Customer identity store: **708 canonical customers, 108 pending
reviews** — identical to Phase 55's final, disclosed state; the live
Data Ingestion scheduler ran automatically in the background during this
phase's work (its standing 30-minute interval, unchanged) and its
repeated, idempotent checks against already-populated sources correctly
created zero new customers and zero new reviews, live evidence that
idempotency held over real elapsed background activity, not just in
isolated tests. No quotation or outstanding record was modified by any
test in this phase — every `TestPLGstSalaryFreshness`/`TestConcurrency`/
etc. test operates on `tmp_path` fixtures via `monkeypatch.setattr()` on
`smart_accounts.BILLING_FILE`/`OUTSTANDING_FILE`/`SALES_FILE`, restored
automatically by pytest at the end of each test — the real production
constants are never modified. No test or fix in this phase touches
`agent_core.customer_identity` at all.

## 12. Security

No change to JWT authentication, RBAC (`/api/accounts/*` remains
`requireRole("md","desk3")`, unchanged; `/api/data-ingestion/*` remains
`requireRole("md")`, unchanged), or internal API security
(`x-internal-secret` header, unchanged). The new `accounts_cache_linked`
field is a boolean only — no raw business data, row, or figure is exposed
through the Data Freshness diagnostics; `reset_billing_cache()` etc. take
no arguments and return nothing, so there is no new parameter surface to
secure. No secret or credential appears in any new code or log line added
this phase.

## 13. Tests

**New Python suite**: `tests/test_phase56_cache_consistency.py` — **20
tests**, all isolated. Real xlsx fixtures (matching `smart_accounts.py`'s
actual parsing expectations, verified by hand before the suite was
written) are monkeypatched onto `smart_accounts.BILLING_FILE`/
`OUTSTANDING_FILE`/`SALES_FILE` for the duration of each test; an
autouse fixture resets all three smart_accounts caches before and after
every test so no test can leak state into another. Covers exactly
Section 10's A-L list:

- **A** `TestCacheInitialization` (3) — cache starts `None`, populates on
  first real read, a second call re-uses the object without re-touching
  the file (call-count assertion on `pd.ExcelFile`), unrelated caches stay
  untouched.
- **B** `TestSuccessfulInvalidation` (2) — `reset_billing_cache()` clears
  only billing; a real content change is reflected after reset.
- **C/D/E** `TestOrchestrationLifecycle` (5) — unchanged-source repeat
  never re-triggers the reset; a failed refresh never triggers it; a
  malformed (0-records-after-real-data) refresh never triggers it; a real
  successful change triggers it exactly once; a source's reset never
  touches a different source's reset.
- **F/G/H** `TestPLGstSalaryFreshness` (5) — P&L, GST, Salary, and
  Outstanding Analysis each reflect a real fixture change after reset,
  with response shape (key set) unchanged; P&L is provably unchanged when
  the source itself is unchanged.
- **I** `TestIdempotency` (1) — repeated reset+reload of an unchanged file
  is numerically stable across 3 cycles.
- **J** `TestConcurrency` (1) — 8 concurrent readers + 2 concurrent
  resetters, zero exceptions, zero partial results.
- **K** `TestRestartRecovery` (1) — a simulated restart (all three caches
  set to `None` together) reloads all three correctly from disk.
- **L** `TestRegressionProtection` (2) — invalidating and reloading
  identical content produces byte-identical `calculate_pl`/`calculate_gst_analysis`/
  `calculate_salary_analysis`/`calculate_outstanding_analysis`/
  `calculate_working_capital` results; the three reset functions are
  structurally confirmed to contain no calculation logic, file write, or
  Excel write call.

**20/20 passing.**

**Updated frontend tests**: `next-app/tests/data-freshness-panel.test.tsx`
— 2 new tests (the legacy-cache note shows only for a linked source,
never for an unlinked one) plus the existing 8 updated to include the new
required field. **10/10 passing.**

## 14. Regression Results

| Suite | Tests | Result |
|---|---|---|
| `test_phase56_cache_consistency` (new) | 20 | OK |
| `test_phase55_continuous_data_ingestion` (re-run, unchanged) | 29 | OK |
| `test_aging_fix`, `test_outstanding_fix`, `test_outstanding_loader_fix`, `test_phase16_overview_outstanding_fix`, `test_phase2_agents`, `test_phase3_agents`, `test_phase4_agents`, `test_phase6_approval_engine`, `test_smart_phase1_daily_summary`, `test_smart_phase2_daily_snapshot`, `test_smart_phase3_outstanding_intelligence` (every existing test that touches `smart_accounts.py`, directly or via the outstanding pipeline) | 247 | OK |

**Combined Python (this phase's targeted, well-justified set): 296/296
passing**, run with the project's real `.venv` interpreter.

Frontend: **595/595 passing** (593 pre-existing + 2 new). One transient
timeout occurred on two unrelated, untouched Phase 54/55 tests under
full-suite parallel load (`learning-intelligence-page.test.tsx`,
`ai-outcome-capture.test.tsx`) — both confirmed a pre-existing
CPU-contention flake, not a regression, by an isolated re-run (35/35
passed cleanly) and then a clean full-suite re-run (595/595). `tsc --noEmit`
clean, `eslint .` clean, `next build` succeeded (all routes, including
`/pnl`, `/gst`, `/salary`, `/outstanding`, `/command-center`). Express:
**192/192 passing**, unchanged (no server file was touched this phase —
the fix is entirely Python-side, reusing the existing Express→FastAPI
proxy unmodified).

## 15. Bugs Found

1. **`smart_accounts.py`'s `_billing_cache`/`_outstanding_cache`/
   `_sales_cache` had no invalidation path at all.**
   - *Symptom*: a real, successful `billing_data.xlsx`/`outstanding_data.xlsx`/
     `sales_data.xlsx` refresh (Phase 55) would correctly bust the outer
     `services.cache` TTL entry, but the very next request would still
     receive the OLD data, because `smart_accounts`'s own loader
     short-circuited on its never-cleared cache.
   - *Root cause*: `load_all_billing()`/`load_outstanding()`/
     `load_sales_data()` each check `if _cache is not None: return _cache`
     with no TTL and no reset function anywhere in the file.
   - *File*: `smart_accounts.py`.
   - *Minimal change*: three new one-line reset functions (§5); zero
     changes to any `load_*`/`calculate_*` function.
   - *Regression test*: `TestSuccessfulInvalidation`,
     `TestPLGstSalaryFreshness`, `TestRegressionProtection` (§13).
   - *Impact*: P&L, Cashflow, GST, Salary, Outstanding, and
     Working-Capital pages now reflect a real underlying data change
     without requiring a FastAPI process restart.
2. **`sales_data.xlsx`'s `SOURCE_REGISTRY` entry did not invalidate
   `"accounts:"`, though `calculate_pl()` reads sales data.**
   - *Symptom*: a sales-only change correctly refreshed Sales/Business
     Intelligence but left `accounts:pl`/`accounts:cashflow` stale for up
     to 600 seconds.
   - *Root cause*: the `cache_prefixes` tuple for `sales_data.xlsx` was
     built before `smart_accounts.py`'s own cross-dependency on sales data
     was traced.
   - *File*: `fastapi_service/services/data_ingestion.py`.
   - *Minimal change*: added `"accounts:"` to that one tuple (§3, §5).
   - *Regression test*: covered structurally by inspecting the registry
     directly; `TestPLGstSalaryFreshness` covers the underlying
     `calculate_pl()` behavior this prefix protects.
   - *Impact*: a sales-only refresh now correctly busts the P&L/Cashflow
     outer cache too, matching its real data dependency.

No defect was found in the outer `services.cache` layer, in any
`calculate_*` function's logic, in RBAC, or in the existing Data Ingestion
scheduler — all were reused exactly as they already worked.

## 16. Fixes Applied

- `smart_accounts.py`: added `reset_billing_cache()`,
  `reset_outstanding_cache()`, `reset_sales_cache()` (§15.1).
- `fastapi_service/services/data_ingestion.py`: added
  `SourceDefinition.secondary_reset_fns` (new, optional, defaults to
  empty — every other source unaffected); wired the three new reset
  functions to `sales_data.xlsx`/`billing_data.xlsx`/`outstanding_data.xlsx`;
  added `"accounts:"` to `sales_data.xlsx`'s `cache_prefixes` (§15.2);
  added `accounts_cache_linked` to the per-source status payload (§5);
  called `secondary_reset_fns` at the existing, success-only commit point
  in `refresh_source()`.
- `next-app/types/data-ingestion.ts`,
  `next-app/components/command-center/data-freshness-panel.tsx`: added
  the `accounts_cache_linked` field and its one-line UI note.
- No other existing file's logic was changed — no calculation, no
  response schema (beyond the one additive boolean field), no scheduler,
  no RBAC rule, no page layout.

## 17. Remaining Limitations

- **`smart_accounts.py`'s own per-sheet parsing remains independent from
  `utils.*_loader`'s parsing** — the two systems can, in principle, reach
  different conclusions about the same file's validity (this pre-dates
  and is unrelated to Phase 56; the malformed-data protection this phase
  relies on is Phase 55's own primary-loader validation, not a second,
  smart_accounts-specific validation pass — see Phase 55's own report
  §18 for why unifying these loaders is out of scope).
- **`STOCK_FILE` is read fresh on every `calculate_working_capital()` call
  with no cache at all** — not a defect (nothing to invalidate), but
  means that endpoint is the slowest of the group; unrelated to this
  phase's cache-consistency scope and not touched.
- **The `accounts_cache_linked` field is informational only** — it does
  not (and per Section 5, should not) change the FRESH/STALE/etc. status
  computation itself; a source can be `FRESH` and `accounts_cache_linked`
  simultaneously, meaning both its primary loader's cache and
  `smart_accounts`'s cache are known to be in sync as of the same
  successful refresh.

## 18. Final Verdict

All nine success criteria are met with direct evidence: the reported
`smart_accounts.py` cache defect was verified live (not assumed) and
resolved with the smallest possible fix (§3, §5); a real billing/
outstanding/sales change is now reflected through the full P&L/GST/
Salary/Outstanding calculation chain after a successful refresh, proven
with real isolated fixtures (§7, §13); a failed or malformed refresh
structurally cannot reach the new reset call, proven directly (§8, §13);
every existing financial calculation's output is unchanged in both shape
and value for an unchanged source (§13 `TestRegressionProtection`), and
the legacy P&L/GST/Salary/Outstanding/Working-Capital/Cashflow endpoints
were exercised live end-to-end with no schema change; no cross-customer
leakage is possible (the fix touches only scalar cache-clear calls, no
customer-scoped logic); no business-data corruption occurred (all
authoritative source hashes and the customer identity store's real counts
were confirmed unchanged throughout, §11); regression is green (296
Python + 595 frontend + 192 Express, §14); and the production build
remains clean. Two real, narrowly-scoped, disclosed defects were found
and fixed; no unrelated refactoring was performed.

PHASE 56 PASS
