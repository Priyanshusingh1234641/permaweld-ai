# Excel data sources — inventory and removal

**2026-12-06.** Owner instruction: *"Remove the old Excel data system
COMPLETELY and make Outstanding exact from live Tally. Allowed data
sources from now on, nothing else: (1) live Tally sync, (2) Manju's daily
stock/dispatch Excel email report."*

## Archive location

Everything removed was **moved, not deleted**:

```
C:\Users\rajpu\Desktop\permaweld_excel_archive\2026-12-06\
```

Outside the repository entirely, so no code path and no `data/` glob can
reach it by accident. The previous in-tree archive (`data/_archive_excel/`,
created 2026-11-05) was moved there too, under
`previously_archived_2026-11-05/`.

## 1. Inventory — every Excel/CSV read, what used it, what replaces it

### Archived (duplicated or undercut Tally)

| File | Read at | Feature | Replaced by |
|---|---|---|---|
| `data/desk1_sales/sales_data.xlsx` | `smart_accounts.py:18` → `load_sales_data()`; `utils/sales_loader.py::_load_all_years_from_excel`; `agents/sales_agent.py:18`; `agents/prediction_agent.py:29`; `agents/financial_agent.py:14`; `rag_manager.py:18`; `alerts/alert_agent.py:25`; `debug_sales.py:3` | Sales register, sales agent, forecasting, RAG | Tally sales sync → `sales` / `sales_detail_lines`, `v_sales_vouchers` / `v_sales_lines` |
| `data/desk3_accounts/billing_data.xlsx` (+ `billing_data2024-25.xlsx`) | `smart_accounts.py:16` → `load_all_billing()`; `agents/accounts_agent.py:17`; `document_reader.py`; `rag_manager.py`; `fastapi_service/services/data_helpers.py:40`; `agent_core/customer_history/timeline.py:101`; `agent_core/customer_identity/population.py:71` | Billing register, cash-flow chart, customer timeline, identity population | Tally sales + receipts. Invoice-level billing breakdown on `/cashflow` now returns `billing_available: false` with a note |
| `data/desk3_accounts/accounts_data.xlsx` | `agents/accounts_agent.py` glob | Accounts agent | Tally ledgers |
| `data/desk3_accounts/outstanding_data.xlsx` | `smart_accounts._load_outstanding_from_excel()` (**deleted**); `alerts/alert_agent.py:28`; freshness records in `agent_core/llm/tools.py`, `fastapi_service/routers/ai_chat.py:262`, `fastapi_service/services/collection_intelligence_service.py:59` | Outstanding everywhere | **Tally Bills Receivable** → `agent_core/tally_history/bills_current.py` |
| `data/stock/stock_data.xlsx` | `smart_accounts.py:19`; `alerts/alert_agent.py:29`; `intelligent_stock.py:17`; freshness in `agent_core/llm/tools.py` (2 call sites); `debug_stock.py:4` | Stock figures, stock freshness | Tally stock sync + Manju's daily report |
| `data/tally_exports/tally_sales.xlsx` | `agent_core/analytics_store/business_overview.py` (documented as superseded) | Manual Tally export | Live Tally sync |
| `stock_debug.csv` | ad-hoc debug output | — | — |

### Kept (owner decision, 2026-12-06) — data in neither Tally nor Manju's report

| File | Feature | Why kept |
|---|---|---|
| `data/desk2_tender/tender_data.xlsx` (+ `2024-25`) | Tender page, `tenders` table (194 rows), PermaBot `v_tenders` | Tally holds no tenders |
| `data/desk2_tender/tender_submissions.xlsx` | Tender submission tracking | Tally holds none |
| `data/stock/stock_entries.xlsx` | Data Entry / challan intake | A desk input surface |
| `data/desk3_accounts/outstanding_entries.xlsx` | desk3 payment updates (`collection_intelligence/receipts_source.py`) | A desk input surface |

### Allowed source (2) — Manju's report, untouched

`data/incoming/stock_manager/*.xlsx` (email landing zone) and
`data/stock_manager_reports/raw/*.xlsx` (audit copies), read by
`agent_core/stock_manager_reports/parser.py` and `validation.py`.

### Dead scripts that referenced archived files

`debug_sales.py`, `debug_stock.py`, `intelligent_stock.py`, `tally_master.py`
(imported only by `fastapi_service/routers/tally.py`), `rag_manager.py`.
Left in place; they now find no file. The guard test below is what stops
any of them being wired back into a live path.

## 2. Outstanding — now exact from Tally

### The bug that was making it wrong

The historical store is append-only and deduplicating. For a SNAPSHOT
report like Bills Receivable that means three failure modes, and every
consumer hit all three because they all summed `store.list_all(...)`:

* each sync run stacks on the last (a bill's stable key includes its
  `pending`, so a part-payment appends a second record);
* each Tally **company file** stacks on the others (this business keeps
  one company per financial year, and the sync has visited three);
* a **settled** bill never leaves, because nothing marks it closed.

Measured live before the fix:

```
outstanding   376 raw records   summed to   Rs 3,84,97,946.31
  2025-2026 company, run 2026-11-04:  84 bills   Rs 2,00,01,368.28
  2025-2026 company, run 2026-12-05: 148 bills   Rs 2,97,17,534.75
  2026-27   company, run 2026-12-02:  60 bills   Rs   88,20,229.48
  2026-27   company, run 2026-12-04:  84 bills   Rs 1,23,89,053.08  <- the truth
```

`ledger_outstanding` had the same defect (Rs 1,28,32,914.36 unscoped vs
Rs 1,23,98,900.68 for the current company).

### The fix

`agent_core/tally_history/bills_current.py` is now the single reader.
Each snapshot sync records a **manifest** of the stable keys its fetch
returned (`agent_core/tally_history/snapshot_manifest.py`), so the current
position is exactly the records that manifest names — settled bills drop
out, part-paid bills resolve to their new state, unchanged bills stay.

> A first attempt reduced to "the latest `ingested_at` run". That gave
> the right answer on the day and would have silently returned a handful
> of bills the first time one was part-paid, because `append_records()`
> skips an unchanged record without refreshing its timestamp. The
> manifest exists because of that.

### Everything rewired

`agent_core/analytics_store/loaders.py` (`load_outstanding`,
`load_payable`, `load_ledger_outstanding`) · `v_outstanding_bills`,
`v_payable_bills`, new `v_outstanding_reconciliation` ·
`smart_accounts.load_outstanding()` and `calculate_outstanding_analysis()`
· `OutstandingAgent` · `outstanding_intelligence` · collections and cash
visibility · the daily report · `_outstanding_freshness()` (PermaBot,
`/ai/chat`, collection intelligence) · `data_accuracy.check_outstanding()`.

Ageing is now REAL — the six canonical buckets, every rupee in exactly
one, summing to the total. It used to be `{}` with
`ageing_available: False`. SQL and Python emit the same six labels
(`0-30`, `30-60`, `60-90`, `90-180`, `180-360`, `360+`), verified
identical.

### Included in the scheduled sync and the restore catch-up

`outstanding` and `payable` were already in `run_ingestion()`'s snapshot
loop, which `/ingest-historical` → `run_scheduled_ingestion()` runs daily,
and which the post-restore catch-up calls. What was missing was the
manifest; `_ingest_batch()` now writes one for every snapshot entity, so
each scheduled run refreshes the exact current position.

## 3. The reconciliation gap — investigated, not papered over

The owner asked for this to be investigated before wiring. Findings, all
measured live on 2026-12-06:

| | Bill-wise (Tally's bill register) | Tally's Balance Sheet | Difference |
|---|---|---|---|
| **Receivables** | Rs 1,23,89,053.08 (84 bills) | Rs 1,22,96,036.68 | Rs 93,016.40 — **0.76%** |
| **Payables** | Rs 88,58,383.32 (228 bills) | Rs 17,62,601.65 | Rs 70,95,781.67 — **402%** |

**This is not an app bug.** Our figures equal Tally's own reports to the
paisa. Ruled out by direct measurement:

* *a sign convention problem* — no negative bills in either report;
* *the Balance Sheet being period-scoped* — identical totals for
  from-dates of 2020, 2024, 2025 and 2026, so these are true closing
  balances;
* *the parser reading the wrong field* — it reads `BILLCL`, the
  closing/pending balance, not the original bill amount;
* *bills belonging to the wrong ledger group* — all 84 receivable bills
  are Sundry Debtors; on payables, 42 of 60 parties (Rs 85,85,954.92) are
  Sundry Creditors, so group membership explains only Rs 2,72,428.40 of a
  Rs 70.96 lakh gap.

Most likely cause: payments posted **on-account** in Tally without being
allocated against their bills, which clears the ledger balance while
leaving the bill open in the bill register. **That is for the accountant
to settle inside Tally.**

Handling: bill-wise is the figure reported (it is what was asked for, and
the only source with party/bill/ageing detail). Tally's Balance Sheet
figure is shown **beside** it, with the difference stated, whenever the
two disagree beyond 2%. Never silently reconciled, never one quietly
chosen.

## 4. Guard test

`tests/test_no_excel_data_sources.py` — 20 tests, hermetic.

It patches `pandas.read_excel` / `pandas.ExcelFile` / `pandas.read_csv` /
`openpyxl.load_workbook` to raise on any path outside the allowlist, then
**runs the real business code paths**. A grep finds a string; this finds
an actual read, including one built at runtime by a module nobody
remembered.

It also proves itself: a disallowed read IS caught, an allowed one is
not, and a new spreadsheet appearing beside a kept file is NOT inherited
into the allowlist.

It found a real crash on its first run: `OutstandingAgent._build_summary()`
formatted `total_outstanding` unconditionally and raised `TypeError` on
`None` — which is precisely the honest "not available" state requirement 3
asks for. Fixed.
