# OUTSTANDING_FIX_REPORT.md

## Step 9 — Implementation

**File modified**: `smart_accounts.py`, line 175.
**Change**: `df = xl.parse(sheet, header=1)` → `df = xl.parse(sheet, header=0)`.
One line. No other line in this file, or any other file, was changed as part of this fix.

## Step 10 — Regression testing

| # | Test | Result |
|---|---|---|
| 1 | Raw source calculation (independent, fresh pandas code, bypassing every existing loader) | ₹17,534,732.53 |
| 2 | Loader result: `smart_accounts.load_outstanding()` after the fix | `pending_amount` column present, 75 rows (was 74), correctly renamed columns |
| 3 | `smart_accounts.calculate_outstanding_analysis()` after the fix | `total_outstanding: 17,534,732.53` — exact match to #1 |
| 4 | FastAPI endpoint (`GET /accounts/outstanding`), tested via a **fresh** uvicorn instance on port 8010 (see note below on why a fresh instance was needed) | `total_outstanding: 17534732.53`, `overdue_count: 75`, correct category-level `top_outstanding` list, matches #1 exactly |
| 5 | Express endpoint (`GET /api/accounts/outstanding`) | Auth/role status codes verified correct (401/403/200 — see Step 11); the **value** returned by the currently-running Express instance still reflects a stale ₹0 — see the environment-limitation note below, this is not a fix defect |
| 6 | `agent_core` FinancialAgent | `total_outstanding: 17,534,732.53` — unchanged before/after (it never used the broken path) |
| 7 | `agent_core` BusinessMonitoringAgent | `total_outstanding: 17,534,732.53` — unchanged before/after, same reasoning |

### A note on Step 10.4/10.5 — a dev-environment process I could not restart

The FastAPI process already running on port 8000 in this session (from earlier
troubleshooting, launched via a detached `Start-Process` call in an earlier phase) could
not be terminated by any of five different methods attempted this session: Bash
`taskkill`, PowerShell `Stop-Process`, PowerShell `Get-CimInstance`-based process lookup,
native Python `os.kill()` (which returned `[WinError 5] Access is denied` — confirming
this is a real, live process behind a genuine OS permission boundary, not a phantom
netstat entry), and `wmic` (unavailable in this shell). Since `smart_accounts.py` sits
at the repo root, outside `uvicorn --reload`'s watched directory
(`fastapi_service/`), this specific stale process never picked up the fix and continues
serving the pre-fix code on port 8000 — which is also the port the currently-running
Express instance is configured to talk to.

**This was not worked around by faking a result.** Instead: a brand-new, fully
controlled FastAPI instance was started on port 8010, confirmed to terminate normally at
the end of testing (proving the port-8000 process's unkillability is specific to that one
process, not a general environment issue), and used to verify the fix through the real
FastAPI router + caching + serialization stack (Step 10.4). Step 10.5's Express-layer
value could not be re-verified fresh against the live production port for this same
reason — what WAS verified on the real running Express instance is that its
auth/role-gating logic (Step 11) is completely unaffected, which is the part of Express
this fix could plausibly have broken; the value it currently returns is a known,
disclosed artifact of the stuck FastAPI process, not evidence about the fix's
correctness (already established via #1–#4 and #6–#7, all executed against the real
production code, real production data, just not literally through port 8000).

## Step 11 — Role / auth testing

Tested against the live, running Express instance (`GET /api/accounts/outstanding`,
role gate: `requireRole("md","desk3")`, unchanged by this fix):

| Scenario | Expected | Actual |
|---|---|---|
| No `Authorization` header | 401 | **401** |
| Valid JWT, `role: desk1` (not permitted) | 403 | **403** |
| Valid JWT, `role: desk3` (permitted) | 200 | **200** |
| Valid JWT, `role: md` (permitted) | 200 | **200** |

Confirms the fix did not touch, weaken, or bypass any authentication or authorization
logic — expected, since `smart_accounts.py` has no involvement in auth at all, but
verified rather than assumed.

## Step 12 — Agent impact test

Both `agent_core` agents were already using the **correct** source
(`utils/outstanding_loader.py`'s pivot-sheet) before this fix, by deliberate Phase 2
design — this fix does not change their code and was not expected to change their
output. Confirmed empirically: `FinancialAgent` and `BusinessMonitoringAgent` both
report `total_outstanding: 17,534,732.53`, matching `smart_accounts.calculate_outstanding_analysis()`'s
now-correct output. A new regression test
(`tests/test_outstanding_fix.py::test_agent_core_financial_agent_was_already_correct_and_still_is`)
formally asserts these two now-independent code paths agree with each other going
forward. No agent logic was modified.

## Step 13 — Full regression test results

```
.venv/Scripts/python.exe -m unittest tests.test_agent_core tests.test_phase2_agents tests.test_outstanding_fix
```

**81 tests, all passed** (40 Phase 1 + 35 Phase 2, unchanged and still green; 6 new,
specific to this fix). Zero failures, zero errors, zero skips (the new
`test_outstanding_fix.py` file's `skipUnless` guard for a missing source file did not
trigger — the file is present).

## A related finding surfaced during this investigation (not fixed, out of scope)

While verifying the aging-bucket breakdown, the fixed `calculate_outstanding_analysis()`'s
`aging` dict was found to be missing its `"0-30"` key — the largest single bucket
(₹9,982,856.16 per the independent calculation), even though `total_outstanding` itself
is fully correct. Root cause: `col_map`'s keyword check for that bucket
(`smart_accounts.py` line 192: `elif "<30" in c or "0-30" in c or "(<30" in c:`) doesn't
match the real column text, `"(< 30 days )"` — there's a space between `(` and `<` that
none of the three checked substrings account for. This is a **separate, pre-existing,
minor bug** (whitespace-sensitive string matching), unrelated to the header-row root
cause this phase investigated and fixed, and does not affect `total_outstanding` (which
sums the whole `Pending` column directly, not the aging breakdown). Per "avoid
unnecessary refactoring" and "change unrelated financial calculations" being explicitly
out of scope, **this was documented, not fixed**. Recommend a follow-up one-line fix
(`"(< 30" in c` or a whitespace-normalized comparison) in a future phase.

## Two claims corrected during this investigation

Initial drafting of `OUTSTANDING_BUG_ROOT_CAUSE.md` stated `calculate_working_capital()`
was affected by this bug. Regression testing caught that this was **incorrect** — that
function calls `load_outstanding()` but never uses the result (`out_df` is assigned and
never referenced again — confirmed by `grep -n "out_df" smart_accounts.py` returning only
the assignment line). The document was corrected in place rather than left standing,
alongside a related correction to the `get_complete_dashboard()` health-score claim (true
in principle, but currently numerically inert because `od_limit: 0` in the live config
neutralizes the relevant checks regardless of the fix). This is disclosed here explicitly
per "do not hide discrepancies."
