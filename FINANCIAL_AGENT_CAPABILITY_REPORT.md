# FINANCIAL_AGENT_CAPABILITY_REPORT.md

Audit of the REAL existing financial data sources this phase's Financial Agent is built
on, conducted by reading source and running the actual existing functions read-only
against real (unmodified) data in this session. Every figure below was empirically
verified, not assumed.

---

## Data sources inventoried

### P&L API
DATA SOURCE: `smart_accounts.py::calculate_pl(year=None)`
FILE / API: `smart_accounts.py` (lines 303–363), exposed live at `GET /api/accounts/pl`
(`fastapi_service/routers/accounts.py`)
ACTUAL FIELDS (confirmed by running it against real data):
`total_revenue`, `billing_revenue`, `sales_revenue`, `total_collected`,
`total_outstanding`, `cogs`, `gross_profit`, `gp_margin`, `salaries_est`, `rent_est`,
`admin_est`, `travel_expenses`, `total_opex`, `ebitda`, `ebitda_margin`, `tax_est`,
`net_profit`, `np_margin`, `monthly_revenue` (dict keyed by **month name only, not
month+year** — e.g. `"April"`, `"August"` — summed across ALL years combined, confirmed
by inspecting real output: 12 keys, one per calendar month name), `total_invoices`,
`emp_count`, `rev_per_emp`, `collection_pct`.
DATA TYPE: `dict` of floats/ints, one nested dict (`monthly_revenue`).
DATA FRESHNESS: as fresh as the Excel files in `data/desk3_accounts/billing_data*.xlsx`
and `data/desk1_sales/sales_data.xlsx` on disk — no caching beyond the FastAPI router's
600s TTL and a module-level `_billing_cache` in `smart_accounts.py` that persists for
the life of the process (cleared only on restart).
LIVE: YES

**Verified real values this session**: `total_revenue = ₹644,387,877.80`.
`collection_pct = 3.7%`. This collection percentage looks anomalously low at first
glance — worth flagging as a genuine open question rather than either alarming you or
suppressing it: `total_revenue = max(billing_revenue, sales_revenue)`, and
`total_collected` is summed only from the billing dataframe's `payment_received` column
(itself a paid/partial/pending heuristic, not a verified bank-reconciled figure — see
"What is NOT real data" below). If `sales_revenue` (a much larger, longer-history number)
is what's driving `total_revenue` while `total_collected` only reflects the billing
desk's narrower record set, the ratio between them is not a true "percent of revenue
collected" in the accounting sense. This phase's Financial Agent surfaces the raw
`collection_pct` value with this caveat attached rather than either hiding it or
presenting it as a clean KPI.

### Revenue / Sales API
DATA SOURCE: `utils/sales_loader.py` (via `fastapi_service/routers/sales.py`) and
`smart_accounts.load_sales_data()` (used internally by `calculate_pl`)
FILE / API: `data/desk1_sales/sales_data.xlsx`, live at `GET /api/sales/*`
ACTUAL FIELDS: `date`, `client_name`, `voucher_no`, `gross_total`, `quantity`, `rate`,
`value`, `salesperson`, `narration`, plus per-category value columns
(`omega`/`magna`/etc.)
DATA FRESHNESS: as fresh as `sales_data.xlsx` on disk.
LIVE: YES

### Expense API
DATA SOURCE: **none exists.** `smart_accounts.calculate_pl()`'s `cogs`, `salaries_est`,
`rent_est`, `admin_est`, `travel_expenses`, `tax_est` are **not** derived from real
expense records anywhere in the codebase — they are fixed-percentage assumptions of
`total_revenue` computed inline (confirmed by reading lines 314–327):
`cogs = total_rev * 0.55`, `salaries_est = total_rev * 0.08`, `rent_est = 180000`
(hardcoded constant, not read from any file), `admin_est = total_rev * 0.02`,
`tax_est = max(ebitda * 0.25, 0)`. `calculate_salary_analysis()` (lines 466–502) is the
same pattern: `salary_structure` is an entirely hardcoded dict of role→(headcount,
avg_salary) assumptions, not real payroll data — the only real input is the count of
distinct `assigned_to` names seen in billing records, used only as a floor
(`max(len(employees), 4)`) for the "Field Engineers" headcount guess.
DATA FRESHNESS: N/A — not derived from any dated source.
LIVE: YES (the calculation runs live), but **the underlying numbers are synthetic, not
real expense data.**

### Cash Flow API
DATA SOURCE: `fastapi_service/routers/accounts.py::cashflow()`
FILE / API: live at `GET /api/accounts/cashflow`
ACTUAL FIELDS: `total_revenue` (from `calculate_pl`), `total_outstanding` (from
`calculate_outstanding_analysis` — see the outstanding finding below), `payment_status`
(a value-count breakdown), `monthly_billing` (**confirmed always an empty list** — see
`PHASE2_PREFLIGHT_REPORT.md` Issue 7; the code checks for columns `date`/`invoice_amount`
that `smart_accounts.load_all_billing()` never produces).
DATA FRESHNESS: 600s cache.
LIVE: YES, but `monthly_billing` is dead output.

### Existing Claude financial analysis
DATA SOURCE: `smart_accounts.ask_ca_agent(query, history)`
FILE / API: live at `POST /api/accounts/ask`
Single-shot `ask_claude()` call (via `utils/ai_helper.py`) given a text summary of the
above data. Not re-read in full line-by-line this session (out of scope), but confirmed
reachable and live per Phase 1's endpoint audit.
LIVE: YES

### Existing forecasting
DATA SOURCE: `forecasting.py::forecast_next_month_revenue()` (root, not `smart_accounts.py`)
FILE / API: `data/permaweld.db`'s `sales` table (SQLite, NOT the Excel files), live at
`GET /api/forecasting/revenue`
ACTUAL FIELDS: `forecast`, `current_month`, `avg_3months`, `growth_rate`, `trend`,
`confidence`, `monthly_data` (a proper chronological `SELECT substr(date,1,7) as month...
GROUP BY month ORDER BY month` — this one IS a real time series, unlike
`calculate_pl()`'s `monthly_revenue`).
**DATA FRESHNESS — CONFIRMED STALE**: `data/permaweld.db` is populated only by
`live_sync.py`/`database_builder.py`, triggered on-demand via `POST /api/live-sync/sync`,
never automatically. `data/sync_status.json` (read this session) shows the last
successful sync timestamp as **2026-07-05**, roughly two months before today's date. Its
own `stock`/`outstanding` record counts are `0`. Any forecast drawn from this DB today
reflects business activity as of early July, not current.
LIVE: YES, but on stale data.

### Existing reports
DATA SOURCE: `utils/pdf_generator.py::PermaweldPDFGenerator`, live at `GET /api/reports/*`
Not re-read in full this session; Phase 1 confirmed these are live and generate PDFs from
the same Excel sources.
LIVE: YES

---

## Outstanding — the most significant finding (see `PHASE2_PREFLIGHT_REPORT.md` Issue 8)

DATA SOURCE (live, but confirmed BROKEN): `smart_accounts.calculate_outstanding_analysis()`
→ `GET /api/accounts/outstanding` reports **`total_outstanding: 0`**, empty `aging`,
due to a header-row parsing bug (`header=1` should be `header=0` for the current file
layout) — confirmed empirically this session.

DATA SOURCE (working, correct): `utils/outstanding_loader.py`'s return includes a
pre-built pivot-table sheet already present in the Excel workbook itself (not derived by
any parsing logic in this codebase), whose `"Total"` row reads **`Grand total:
₹17,534,732.53`**, broken down by product category and aging bucket. This is the figure
the Financial Agent uses.

DATA FRESHNESS: as fresh as `data/desk3_accounts/outstanding_data.xlsx` on disk (74 raw
line items, most recent dated 2026-05-29 at the time of this audit).

LIVE: the broken path (`smart_accounts`) is YES-live-and-wrong; the correct path
(`utils/outstanding_loader.py`) is YES-live-and-right, used today only as a fallback by
`overview.py` and by `alerts.py`, not by the Accounts page's own outstanding view.

---

## What IS real, verifiable data vs. what is estimated/synthetic

This distinction is the core design constraint for the Financial Agent — it must never
present an estimate as if it were a ground-truth figure.

| Metric | Real or estimated? | Source |
|---|---|---|
| Total revenue (billing + sales) | **Real** (subject to the two-loader duplication caveat in Preflight Issue 6) | Excel, direct sum |
| Monthly revenue trend (forecasting) | **Real**, proper chronological series | `data/permaweld.db` — but stale (~2 months old) |
| Monthly revenue (P&L) | **Real** but not chronological — summed by month-name across all years | `calculate_pl()['monthly_revenue']` |
| Collections (`payment_received`) | **Estimated** — a paid=100%/partial=50%/pending=0% heuristic, not bank-reconciled | billing loader derived column |
| Outstanding (correct source) | **Real** | `utils/outstanding_loader.py` pivot sheet |
| Outstanding (`smart_accounts` path) | **Broken/unreliable** | confirmed bug |
| COGS, salaries, rent, admin, tax, net profit, gross margin | **Fully synthetic** — fixed percentages of revenue, or hardcoded constants, not real expense/payroll records | `calculate_pl()`, `calculate_salary_analysis()` |
| GST split (Karnataka vs other-state) | **Partially estimated** — real only when a `centre` column is present in the billing data; otherwise a hardcoded 40/60 split | `calculate_gst_analysis()` lines 439–441 |
| Stock value (for working capital) | **Partially estimated** — real if a "balance" column is found in stock data, multiplied by a hardcoded ₹5,000/unit; otherwise falls back to `total_revenue * 0.15` | `calculate_working_capital()` lines 376–388 |

Per the "do not invent metrics" instruction: the Financial Agent implements only
**Financial Summary, Revenue Analysis, Period Comparison (chronological, via
`forecasting.py`'s real time series, not `calculate_pl`'s non-chronological one),
Outstanding Analysis (using the correct source), and Anomaly Detection on those real
figures.** For **Expense Analysis, Profit Analysis, and Gross Margin Analysis**
specifically — since the underlying `cogs`/expense/profit numbers in `smart_accounts.py`
are confirmed synthetic, not real — the agent surfaces them **explicitly labeled as
estimates**, not silently presented as fact, and does not perform anomaly detection on
them (an "anomaly" in a fixed-percentage-of-revenue formula is definitionally impossible
— it would just track revenue itself). This is the closest honest equivalent to
returning `DATA_NOT_AVAILABLE` for a metric that isn't backed by real underlying data —
labeling it as an estimate rather than fabricating false precision.
