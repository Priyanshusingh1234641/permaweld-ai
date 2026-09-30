# OUTSTANDING_FIX_PLAN.md

## The fix

**File**: `smart_accounts.py`
**Line**: 175
**Change**: `df = xl.parse(sheet, header=1)` → `df = xl.parse(sheet, header=0)`

That is the entire code change. One line, one parameter value.

## Why this specific fix, and why nothing else

- **Smallest possible fix**: a single parameter value, in the one function confirmed to
  be the root cause (`OUTSTANDING_BUG_ROOT_CAUSE.md`). No other line in `smart_accounts.py`
  needs to change — `col_map`'s keyword-matching logic (lines 182–197), the numeric
  coercion (lines 202–212), and the aging-bucket handling (lines 209–212) are all already
  correct and will work exactly as designed once they receive a DataFrame with real
  column names instead of malformed ones.
- **No source data modification**: `data/desk3_accounts/outstanding_data.xlsx` is not
  touched. This is purely a parsing-parameter fix in application code.
- **No API breaking change**: `calculate_outstanding_analysis()`'s return shape
  (`total_outstanding`, `od_limit`, `od_pct`, `od_free`, `critical_amount`,
  `critical_count`, `overdue_count`, `top_outstanding`, `aging`) is entirely unchanged —
  every key still exists with the same type. Only the *values* become correct instead of
  zeroed. `fastapi_service/routers/accounts.py::outstanding()` and the Express route
  proxy this dict through unchanged — no code there needs to change either.
- **Preserves existing response format**: confirmed by reading `calculate_outstanding_analysis()`
  end to end — the fix only changes which branch executes (the "populated" branch instead
  of the "empty DataFrame" fallback branch, lines 505–527 vs. 529–555), both of which
  already produce the same dict shape today.
- **Avoids unnecessary refactoring**: a more defensive alternative was considered —
  dynamic header-row auto-detection (scanning rows for a recognizable header keyword like
  `"pending"` or `"party"`, the same pattern `smart_accounts.py`'s own
  `load_all_billing()` already uses for its billing files, lines 85–89) — which would be
  more robust against a hypothetical future file where the header row shifts again.
  **Not implemented here**, because: (a) there is exactly one `outstanding_data.xlsx` file
  in this repository, its header is confirmed at a fixed, known position, and there is no
  evidence (no historical file variants, no code comment explaining the original
  `header=1` choice) that the header row position varies; (b) introducing new
  header-detection logic is strictly more code/surface than the confirmed fix requires,
  which the instructions explicitly ask to avoid ("Avoid unnecessary refactoring"). This
  is noted as a reasonable future hardening item, not implemented now.

## What is explicitly OUT of scope for this fix

- **`utils/outstanding_loader.py` line 26** has the identical `header=1` bug on its own
  "Bills Receivable" parse (`df1`, the "sheet1"/client-wise result). This is a **separate
  function in a separate file**, not in the call chain of the endpoint being fixed
  (`/api/accounts/outstanding` never calls `utils/outstanding_loader.py`) — fixing it is
  a different, unrelated change and is explicitly excluded per "change unrelated
  financial calculations." It's noted as a remaining risk in the final report instead.
  (Its *other* function, the "sheet2" pivot-summary read, is unaffected — that's the
  source `agent_core`'s `FinancialAgent`/`BusinessMonitoringAgent` already use correctly.)
- **The Tally column-mismatch issue** (Preflight Issue 1) and **the duplicate billing
  loader issue** (Preflight Issue 6) are unrelated bugs in different code paths — not
  touched.
- **No change to `agent_core/agents/financial_agent.py` or
  `agent_core/agents/business_monitoring_agent.py`** is required by this fix — both
  already deliberately route around the broken `smart_accounts.calculate_outstanding_analysis()`
  and use the correct `utils/outstanding_loader.py` pivot-sheet source instead (a
  Phase 2 design decision, unaffected either way by this fix). Step 12's agent-impact
  test (see `OUTSTANDING_FIX_REPORT.md`) confirms this explicitly.

## Testing plan for after the fix

1. Direct unit check: call `smart_accounts.load_outstanding()` and
   `smart_accounts.calculate_outstanding_analysis()` directly, confirm `pending_amount`
   exists and `total_outstanding` matches the independently-verified ₹17,534,732.53
   (within legitimate floating-point rounding).
2. `GET /accounts/outstanding` directly against FastAPI (bypassing Express) with the
   correct shared-secret header.
3. `GET /api/accounts/outstanding` through Express with a valid JWT, confirming the value
   matches, and that both cache layers (FastAPI 600s, Express 10min) are exercised
   correctly (no stale zero survives — this requires either a fresh cache key or waiting
   out/clearing the cache, since both are populated with the old broken value already).
4. Unauthenticated / wrong-role / correct-role requests, to confirm the fix didn't touch
   (and doesn't bypass) `requireAuth`/`requireRole("md","desk3")`.
5. `agent_core`'s `FinancialAgent` and `BusinessMonitoringAgent`, to confirm they were
   unaffected (already correct before, still correct after).
6. Full existing test suites (`tests/test_agent_core.py`, `tests/test_phase2_agents.py`)
   plus any new regression test added specifically for this fix.

Full results are in `OUTSTANDING_FIX_REPORT.md`.
