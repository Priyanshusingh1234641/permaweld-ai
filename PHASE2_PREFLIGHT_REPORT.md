# PHASE2_PREFLIGHT_REPORT.md

Investigation of the 5 known issues from Phase 1, re-confirmed against current source
(not assumed from the prior docs), plus one new issue surfaced while auditing the
financial data path for the Financial Agent. No fixes were applied unless explicitly
marked FIXED below — per instructions, only fix if the problem is confirmed, the fix is
small and safe, and existing functionality can be tested; otherwise document only.

---

## Issue 1 — `tally_master.py` vs `utils/tally_loader.py` column mismatch

CONFIRMED: yes — re-verified via grep in this session.
`tally_master.py` (lines 78–91, 137–143) produces `party`/`amount` columns.
`utils/tally_loader.py` (lines 47, 65–87, 198) produces `client_name`/`gross_total`.
Both are called from different endpoints of the same live router,
`fastapi_service/routers/tally.py` (`sales` uses `tally_loader`, `overview`/`purchases`/
`analytics` use `tally_master`).

LIVE APPLICATION IMPACT: **YES** — both schemas are actively read by different live
`/api/tally/*` endpoints today.

DECISION: **Documented, not fixed.** Reconciling two independently-maintained Tally
parsers is not a small, low-risk change — it touches the Tally integration directly,
which Phase 2's strict rules explicitly forbid rewriting ("DO NOT rewrite Tally
integration"), and a column-rename in either file risks silently breaking whichever
downstream calculation depends on the current name. No fix applied.

---

## Issue 2 — `api/main.py` import failure

CONFIRMED: yes — re-verified. `api/main.py` imports `from agents.orchestrator import
OrchestratorAgent`; `agents/orchestrator.py` defines only `MasterOrchestrator`, not
`OrchestratorAgent`. Import fails immediately.

LIVE APPLICATION IMPACT: **NO** — `api/main.py` is a standalone CLI, never imported by
`fastapi_service/` or `server/`.

DECISION: **Documented, not fixed.** Per instructions to "only fix issues proven to
impact the live application," this has no live impact and was left alone.

---

## Issue 3 — `agents/data_analysis_agent.py` import failure

CONFIRMED: yes — re-verified. Line 8: `from rag.rag_manager import get_rag_manager`;
`rag/rag_manager.py` defines only a `RAGManager` class, no `get_rag_manager` function.
Import fails immediately.

LIVE APPLICATION IMPACT: **NO** — not imported by `fastapi_service/` or `server/`
(confirmed again this session: only reachable from dead root `orchestrator.py`/broken
`api/main.py`).

DECISION: **Documented, not fixed.** No live impact.

---

## Issue 4 — `agents/sales_agent.py` schema mismatch

CONFIRMED: yes — re-verified. Expects columns `status`, `order_value`,
`transit_status`, `stock_status`, `order_complete` (lines 31–48); the real, live
`sales_data.xlsx` schema (via `utils/sales_loader.py`) produces `date`, `client_name`,
`voucher_no`, `gross_total`, `quantity`, `rate`, `value`, `salesperson` instead. None of
this agent's expected columns exist in the live data.

LIVE APPLICATION IMPACT: **NO** — this agent is not reachable from the live app (only
from dead root `orchestrator.py`/`api/main.py`).

DECISION: **Documented, not fixed.**

---

## Issue 5 — `agents/tender_agent.py` schema mismatch

CONFIRMED: yes — re-verified. Expects `actual_cost`, `estimated_cost`,
`actual_manpower`, `allocated_manpower`, `po_received` (bool), `submitted_on_time`
(bool) (lines 29–61); the real, live `tender_data.xlsx` schema (via
`utils/tender_loader.py`) produces `tender_value`, `po_status`, `client_name`,
`quantity`, `invoice_amount`, `no_of_days` instead.

LIVE APPLICATION IMPACT: **NO** — same reachability status as Issue 4.

DECISION: **Documented, not fixed.**

---

## Issue 6 (NEW — discovered during Phase 2's financial data audit) — a fourth, previously
undocumented billing loader, live and diverging from the one Phase 1 already flagged

Phase 1's `DUPLICATION_ANALYSIS.md` documented that `fastapi_service/services/
data_helpers.py::load_billing_df()` delegates to `agents/accounts_agent.py::_load_billing()`,
which produces a billing DataFrame with column **`invoice_amount`** (confirmed again
this session at `agents/accounts_agent.py` lines 172–186).

What Phase 1 did **not** trace: `smart_accounts.py` — which powers `/api/accounts/pl`,
`/gst`, `/salary`, `/outstanding`, `/cashflow`, `/working-capital` — has its own,
completely separate `load_all_billing()` function (`smart_accounts.py` lines 65–160),
with its own independent Excel-parsing/header-detection/column-renaming logic, which
produces a billing DataFrame with column **`amount`** instead (line 104:
`elif c == "amount [without tax]": col_map[col] = "amount"`).

Both loaders read the same underlying files (`data/desk3_accounts/billing_data*.xlsx`)
but are two entirely independent code paths with different column names for the same
concept (`invoice_amount` vs `amount`), and — critically — different derived-field logic:
- `agents/accounts_agent.py`: `payment_received = invoice_amount if paid, else
  invoice_amount * 0.5 if partial, else 0` (a payment-status heuristic, not a real
  recorded payment amount).
- `smart_accounts.py`: the identical heuristic, independently re-implemented
  (`amount if paid, amount*0.5 if partial, else 0` — lines 153–156), on its own parsed
  copy of the same files.

LIVE APPLICATION IMPACT: **YES** — both loaders are live simultaneously, feeding
different but overlapping sets of endpoints (`smart_accounts.py`'s copy feeds
`/api/accounts/*`; `agents/accounts_agent.py`'s copy feeds `/api/overview`,
`/api/search`, `/api/predictions`, `/api/alerts`, `/api/client`, `/api/data-entry`). A
month whose billing file has a header-detection edge case handled differently by one
parser but not the other would produce two different revenue totals depending on which
endpoint is queried.

DECISION: **Documented, not fixed.** Same reasoning as Issue 1 — this touches financial
calculation logic directly; Phase 2's Financial Agent is explicitly required to reuse
existing logic, not alter it. This finding directly informs how the Financial Agent
must present its output (see `FINANCIAL_AGENT_CAPABILITY_REPORT.md`): every financial
figure the agent surfaces is tagged with which underlying calculation function it came
from, since the two paths are not guaranteed to agree.

---

## Issue 7 (NEW — discovered while validating fields for the Financial Agent) —
`/api/accounts/cashflow`'s `monthly_billing` field is confirmed always empty

`fastapi_service/routers/accounts.py::cashflow()` (lines 52–76) imports
`smart_accounts.load_all_billing` and then checks
`"date" in billing.columns and "invoice_amount" in billing.columns` (line 64) before
computing `monthly_billing`. Empirically confirmed against the real, live billing data
in this session:

```
>>> from smart_accounts import load_all_billing
>>> df = load_all_billing()
>>> 'invoice_amount' in df.columns   # False
>>> 'date' in df.columns             # False
```

`smart_accounts.load_all_billing()` actually produces `amount` and `invoice_date`
(confirmed columns, see Issue 6) — never `invoice_amount`/`date`. The condition on
line 64 can therefore never be true, so `monthly_billing` in the live
`GET /api/accounts/cashflow` response is **always an empty list**. This looks like a
copy/paste artifact from code written against `agents/accounts_agent.py`'s loader
(which does use `invoice_amount`), left unadjusted for `smart_accounts.py`'s different
column names.

LIVE APPLICATION IMPACT: **YES** — every live call to `/api/accounts/cashflow` returns
an empty `monthly_billing` array, silently, with no error.

DECISION: **Documented, not fixed** — same reasoning as Issues 1 and 6; this is
financial-calculation code and Phase 2's scope is to build agents on top of what exists,
not to patch it. Direct, actionable consequence for this phase: the new Financial Agent
must NOT rely on `/api/accounts/cashflow`'s `monthly_billing` for trend data — it uses
`calculate_pl()`'s own `monthly_revenue` field instead, which is computed from the same
DataFrame's `month`/`amount` columns (both of which do exist) and was verified non-empty
against real data. See `FINANCIAL_AGENT_CAPABILITY_REPORT.md`.

---

## Issue 8 (NEW, HIGH SEVERITY — discovered while validating outstanding data for the
Financial Agent) — the live `/api/accounts/outstanding` endpoint reports ₹0 outstanding;
the real figure, computed from the same source file, is approximately **₹1.75 crore**

This is the most significant finding in this phase and is being surfaced prominently for
your review, not silently patched.

**Root cause**: `smart_accounts.py::load_outstanding()` (line 175) hardcodes
`df = xl.parse(sheet, header=1)` — treating Excel row index 1 (the second row) as the
header. Confirmed by direct inspection of the raw file
(`data/desk3_accounts/outstanding_data.xlsx`, sheet "Bills Receivable"): the real header
("Date", "Ref. No.", "Party's Name", "Pending", "(< 30 days )", "30 to 60 days", ...) is
at row index **0**, not 1. With `header=1`, pandas uses the *first data row's values* as
column names (confirmed: resulting columns were literally
`['2025-07-30 00:00:00', 'PMB/25-26/O-142', 'Demo Customer 31', 'Omega', '13338', ...]`
— actual data, not header text). No column then matches the `"pending"`/`"party"`/etc.
keyword checks in `col_map` (lines 182–197), so `"pending_amount"` is never created, and
`calculate_outstanding_analysis()` — which powers the live `GET /api/accounts/outstanding`
endpoint — falls through to its zero-outstanding default path (confirmed empirically this
session: `calculate_outstanding_analysis()['total_outstanding'] == 0`,
`['aging'] == {}`).

**Confirmed correct total, from a different, working source**: `utils/outstanding_loader.py`
(used by `fastapi_service/routers/overview.py` as a fallback, and by `alerts.py`) also has
sheet1 parsing that shows the same symptom, but it separately returns the workbook's own
pre-built pivot-table sheet ("Sheet1" in the raw file / `sheet2` in the loader's return
dict), which is **not derived by any of this codebase's parsing logic — it's a summary
table already computed inside the Excel file itself** by whoever maintains it. That sheet's
`"Total"` row, `"Grand total"` column, reads **₹17,534,732.53** (~1.75 crore), broken down
by product category (Omega ₹65.6L, Magna ₹44.7L, Valve ₹51.7L, EED-Refinery ₹6.5L,
EED-Non-Refinery ₹6.8L) and aging bucket (₹99.8L under 30 days, ₹62.1L in 30–60 days,
₹7.3L in 60–90 days, ₹5.9L in 90–180 days, ₹13,338 in 180–360 days). This matches the
general shape of the CRITICAL overdue alerts seen in `data/sync_status.json`'s July
snapshot (e.g. RAICHUR POWER CORPORATION ₹1,450,640 overdue, Demo Customer 54 ₹551,532 overdue),
which independently corroborates that real, non-trivial outstanding amounts exist.

LIVE APPLICATION IMPACT: **YES — high severity.** Anyone viewing the live Accounts page's
outstanding figures, or `GET /api/accounts/outstanding`/`/cashflow`/`/pl`'s outstanding
fields, or the overall business-health score in `smart_accounts.get_complete_dashboard()`
(which adds +10 to the health score whenever `critical_amount <= 500000`, currently always
true since it reads 0), is seeing incorrect, artificially healthy numbers.

DECISION: **Documented, not silently fixed — flagged for your explicit review**, because
this is a business-critical financial number, not an internal/dead-code issue. Changing
`smart_accounts.py::load_outstanding()`'s live behavior (even a one-line `header=1` →
`header=0` change) without your sign-off could itself introduce an unreviewed change to a
number real people make decisions from. What this phase DID do instead: the new
Financial Agent (below) deliberately uses the correct source (`utils/outstanding_loader.py`'s
pre-aggregated category-total sheet) for its own outstanding figure, and explicitly labels
`smart_accounts.calculate_outstanding_analysis()`'s output as confirmed unreliable rather
than presenting the ₹0 figure as fact. **Recommend you decide, and if desired, apply the
one-line fix (`header=1` → `header=0` in `smart_accounts.py` line 175) yourself or ask for
it explicitly in a follow-up — it was not applied here.**

---

## Summary table

| # | Issue | Live impact | Action |
|---|---|---|---|
| 1 | Tally column mismatch (`tally_master.py` vs `utils/tally_loader.py`) | YES | Documented only — touches protected Tally integration |
| 2 | `api/main.py` broken import | NO | Documented only — no live impact |
| 3 | `agents/data_analysis_agent.py` broken import | NO | Documented only — no live impact |
| 4 | `agents/sales_agent.py` schema mismatch | NO | Documented only — no live impact |
| 5 | `agents/tender_agent.py` schema mismatch | NO | Documented only — no live impact |
| 6 (new) | Duplicate billing loader (`smart_accounts.py` vs `agents/accounts_agent.py`) — `amount` vs `invoice_amount`, two independent parsers | YES | Documented only — informs Financial Agent's output labeling |
| 7 (new) | `/api/accounts/cashflow`'s `monthly_billing` always empty (column-name bug) | YES | Documented only — Financial Agent uses `calculate_pl()`'s `monthly_revenue` instead |
| 8 (new, HIGH) | `/api/accounts/outstanding` reports ₹0 vs. real ~₹1.75 crore (header-row bug in `smart_accounts.load_outstanding`) | YES — high severity | **Flagged for your explicit review**, not fixed. Financial Agent uses the correct source instead and labels the broken one as unreliable. |

**No code fixes were applied in this preflight step.** Per instructions, none of the
five originally-known issues have proven live impact severe enough, or a fix small and
safe enough, to justify changing protected/live code in Phase 2. Issue 1 and the new
Issue 6 both have live impact but are deliberately left as documentation-only findings
because a safe fix would require deeper, separately-scoped work on the Tally and
accounts subsystems respectively — exactly the kind of risk this preflight step exists
to flag rather than absorb silently into a "quick fix."
