# OUTSTANDING_BUG_ROOT_CAUSE.md

## Independent calculation — comparison table

Four methods, computed independently this session (Method C reads the raw file directly
with plain pandas, entirely bypassing `smart_accounts.py` and `utils/outstanding_loader.py`):

| METHOD | VALUE | STATUS |
|---|---|---|
| A. Existing live endpoint (`GET /api/accounts/outstanding`, captured this session) | ₹0 | **WRONG** |
| B. Existing `smart_accounts.calculate_outstanding_analysis()` (called directly, this session) | ₹0 | **WRONG** (same code path as A, confirms A isn't a caching artifact) |
| C. Independent calculation — raw `pd.ExcelFile(...).parse("Bills Receivable", header=0)`, sum of `Pending` column across all 75 rows, written fresh for this investigation, no existing loader code used | ₹17,534,732.53 | **Correct** |
| D. Raw source data calculation — the Excel workbook's own embedded PivotTable ("Sheet1" tab, "Total" row, "Grand total" column — a calculation Excel itself performed, not this codebase) | ₹17,534,732.53 | **Correct** |

C and D agree **exactly, to the paisa** — two fully independent computations (one fresh
Python code written for this investigation, one Excel's own built-in pivot arithmetic)
converging on the identical figure is strong confirmation this is the true value. A and B
agree with each other (both wrong, both ₹0) because B **is** the function A's endpoint
calls — not a second independent source of evidence, just confirmation the bug is in
`calculate_outstanding_analysis()` itself, not somewhere else in the request chain
(FastAPI caching, Express caching, or serialization all checked and ruled out — the
underlying Python function itself returns 0 when called directly).

Category breakdown from Methods C and D also matches exactly: EED-Non Refinary
₹677,890.14, EED-Refinary ₹646,273.82, Magna ₹4,474,920.83, Omega ₹6,562,117.74, Valve
₹5,173,530.00 — sum ₹17,534,732.53.

## Outstanding business definition (Step 6)

OUTSTANDING BUSINESS DEFINITION: **Accounts receivable pending collection** — the sum of
`Pending` amounts across all invoiced bills not yet fully collected from customers, aged
into day-overdue buckets (< 30, 30–60, 60–90, 90–180, 180–360 days). This is a **gross
receivable** figure — no netting against advances or payables is applied anywhere in the
source data or in any of the code paths inspected.

SOURCE OF TRUTH: the "Bills Receivable" sheet of `data/desk3_accounts/outstanding_data.xlsx`,
one row per invoice/bill with its own `Pending` amount.

CALCULATION RULE: `total_outstanding = SUM(Pending)` across all bill rows. Confirmed
consistent with how the term is used everywhere else in this codebase — not assumed:
- The source file's own sheet is literally named **"Bills Receivable"**.
- `utils/tally_loader.py` line 6 and `tally_master.py` line 9 both describe Tally's
  parallel outstanding file as `"tally_outstanding.xlsx — Bills Receivable"`.
- `smart_accounts.py`'s own `calculate_working_capital()` (line 372) treats
  `receivables` and `outstanding_amount` as the same concept.
No alternative definition (e.g. "net receivable minus advances," "debit balance only")
appears anywhere in the inspected code or data — the straightforward gross-receivable
reading is the one actually implemented and used throughout.

## Root cause

**CONFIRMED** (not speculative — verified by direct inspection and empirical reproduction):

```
smart_accounts.py line 175: xl.parse(sheet, header=1)
        ↓
Row index 1 (a real transaction) is misidentified as the header row;
the true header is at row index 0
        ↓
Resulting DataFrame's "columns" are literal data VALUES
(a date, a ref number, a party name, ...) instead of header text
        ↓
col_map's keyword search (lines 182–197) matches nothing —
no column name contains "pending", "party", etc.
        ↓
"pending_amount" (and every aging-bucket column) is never created
        ↓
calculate_outstanding_analysis() line 529's guard
`if "pending_amount" in df.columns` is False
        ↓
total_outstanding = 0 is returned — silently, no error, no exception
```

AFFECTED FILES: `smart_accounts.py` (the one function, `load_outstanding()`, line 175).

AFFECTED ENDPOINTS: `GET /api/accounts/outstanding` (Express) /
`GET /accounts/outstanding` (FastAPI) directly.

Also checked precisely (corrected after an initial overstatement caught during
regression testing — see `OUTSTANDING_FIX_REPORT.md` for how this was found):
- `calculate_working_capital()` (line 368) calls `out_df = load_outstanding()` but
  **never uses `out_df` anywhere else in the function** (confirmed by
  `grep -n "out_df" smart_accounts.py` — the only match is the assignment itself). Its
  `receivables` figure is computed entirely from `load_all_billing()`'s
  `outstanding_amount` column instead — a different, unrelated calculation. **This
  function is NOT affected by this bug or this fix**, despite calling the buggy
  function; the call is dead code with respect to this issue.
- `get_complete_dashboard()` (line 563) does call `calculate_outstanding_analysis()`
  and does use its `od_pct` and `critical_amount` in the health-score formula (lines
  569–572) — this part of the original claim holds. However, empirically confirmed
  this session: with the current live `od_settings.json` config (`od_limit: 0`),
  `od_pct` evaluates to `0` regardless of `total_outstanding` (line 530's guard:
  `od_pct = ... if od_limit else 0`), and `critical_amount` was already `0` both before
  and after this fix (there is no `>360 days` aging bucket in the source data at all —
  see `OUTSTANDING_DATA_FLOW.md`). **The health score is therefore currently
  numerically unaffected by this specific fix** (confirmed: `health_score: 85` both
  before and after, by inspection of the unaffected inputs), though it WOULD become
  affected the moment `od_limit` is set to a non-zero value in `data/od_settings.json`,
  since `od_pct` would then correctly reflect the real ~₹1.75 crore instead of ₹0.

`calculate_pl()`, `calculate_gst_analysis()`, and `calculate_salary_analysis()` do
**not** call `load_outstanding()` at all and are unaffected by this bug.

LIVE IMPACT: **High.** Confirmed via direct live call this session: `GET
/api/accounts/outstanding` returns `total_outstanding: 0`, `aging: {}` on the running
server, matching Method A/B above exactly. Anyone using the live Accounts page's
outstanding view, or `get_complete_dashboard()`'s health score, sees an artificially
healthy ₹0 instead of the real ~₹1.75 crore.

WHY TESTS DID NOT CATCH IT: **No test suite exercised `smart_accounts.py` before this
investigation.** Phase 1 and Phase 2's test suites (`tests/test_agent_core.py`,
`tests/test_phase2_agents.py`) test the new `agent_core/` foundation and the two new
Phase 2 agents — `FinancialAgent` deliberately calls `utils/outstanding_loader.py`'s
correct pivot-sheet path instead of `smart_accounts.calculate_outstanding_analysis()`
(a design decision made specifically because this bug was already known from Phase 2's
preflight investigation), so the Phase 2 test suite's real-data assertions on outstanding
values were checking the *working* path, not this broken one. Nothing in this codebase's
`tests/` directory (empty before Phase 1) ever exercised `smart_accounts.py` directly.
The bug also fails silently — no exception is raised, no error logged, a plausible-looking
(if wrong) zero is returned — exactly the shape of bug that a manual "does it look like
it responds" smoke test would not catch, since `GET /api/accounts/outstanding` returns a
well-formed `200 OK` with valid JSON at every step.
