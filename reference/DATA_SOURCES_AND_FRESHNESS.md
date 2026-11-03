# Data Sources & Freshness — MASTER TASK v3, Part 1 (discovery, read-only)

All findings below are from direct, read-only inspection of the real files in this repo
(`data/`, `utils/*_loader.py`, `agent_core/`) on 2026-11-03. No code was changed.

## 0. The two different meanings of "freshness" already in this codebase — read this first

This repo has **two separate, non-overlapping freshness concepts**, and they can disagree:

1. **`agent_core/data_ingestion/freshness.py`** (`data/data_ingestion/source_status.json`) —
   file-hash-based. `FRESH` means "this file's content hash hasn't changed since we last
   successfully processed it." It has no idea what calendar date is inside the file. A file
   last touched seven months ago is `FRESH` forever if nobody re-saves it.
2. **The UI's own "data is N days old" badges** (e.g. dashboard's "Sales data is 146 days old")
   — computed from the **latest transaction date found inside the data itself**
   (`agent_core/agents/_shared_sales_data.py::most_recent_recorded_day()`), compared to today.

Right now `sales_data.xlsx` is `FRESH` in sense #1 and ~146 days stale in sense #2, at the same
time. Anyone glancing only at `source_status.json` would wrongly conclude sales data is fine.
Part 2 should either rename sense #1's field (e.g. `ingested`/`processed`, not `FRESH`) or
compute a real business-recency status and surface *that* as the headline status.

## 1. Authoritative sources the app currently reads (desk Excel workbooks)

| Source | Path | Loader | File mtime | `source_status.json` last refresh | Real max data date (inside the data) | Feeds |
|---|---|---|---|---|---|---|
| Sales register | `data/desk1_sales/sales_data.xlsx` | `utils/sales_loader.py` → `agent_core/agents/_shared_sales_data.py` | 2026-07-07 | 2026-09-29 | **2026-06-10** (verified by loading all 5 year-sheets: 2022-23…2026-27, 3309 rows total) | `/sales`, `/sales-intelligence`, dashboard Revenue tile, business-performance, daily snapshot, briefing/email inputs |
| Billing register | `data/desk3_accounts/billing_data.xlsx` (+ `billing_data2024-25.xlsx`) | `utils/billing_loader.py` | 2026-04-29 / 2026-05-12 | 2026-09-29 | not checked (billing feeds P&L/GST, out of this file's scope) | `/pnl`, `/gst` |
| Outstanding register | `data/desk3_accounts/outstanding_data.xlsx` | `utils/outstanding_loader.py` | 2026-06-15 | 2026-09-29, 75 records | — | `/outstanding`, collection intelligence |
| Stock register | `data/stock/stock_data.xlsx` | `utils/stock_loader.py` | 2026-06-29 | 2026-09-29, 140 records | — | `/stock`, `/stock-intelligence`, dashboard Low Stock |
| Tender register | `data/desk2_tender/tender_data.xlsx` + `tender_data2024-25.xlsx` | `utils/tender_loader.py` | 2026-07-07 / 2026-05-12 | 2026-09-29, 194 records | — | `/tender` |
| Quotation log | `data/quotations/quote_log.json` | — | — | 2026-09-29, 28 records | — | `/quotations` |

**Every one of these six sources' `source_status.json` entry was last successfully refreshed on
the exact same day: 2026-09-29.** Nobody has re-uploaded/re-saved any of the core desk workbooks
since then — this points to a single manual "upload all the Excel files" routine that was run
once in late September and never repeated, not six independent problems.

## 2. WHY is sales data ~145–146 days old — direct answer

**Root cause, confirmed by loading the real data (not a guess):** the sales register's newest
year-sheet (`2026-27`, 159 rows) has a real `date` column whose **maximum value is 2026-06-10**.
Today is 2026-11-03. 2026-06-10 → 2026-11-03 = **146 days**, an exact match to the dashboard's
own badge. Nobody has appended a new dated sales row to `sales_data.xlsx` since June 10, even
though the file itself was last saved July 7 (a 27-day-later resave that touched the file but
added no new dated transactions past June 10 — likely an unrelated edit, not a data append).

This is a **manual-process gap, not a code bug and not a wrong threshold**: the sales register
is still a human-maintained Excel export, and that human workflow stopped in mid-June.

### A second, separate, more encouraging finding

There is already a **working, currently-running live Tally sync pipeline**
(`agent_core/tally_history/*`, connecting via `utils/tally_connector.py`) that is NOT yet wired
to the app's sales/dashboard pages at all — see `TALLY_LIVE_PLAN.md` for the connector detail.
Evidence this is real and live, not dormant code:

- `data/tally_history/tally_historical_store.json` (16.6 MB, 19,714 records) was last modified
  **2026-11-03 05:39 IST — a few hours before this audit**.
- Its own `meta.run_log` shows a real automated run at `2026-11-03T00:01–00:09 UTC` that fetched
  fresh records for `purchase` (46 fetched, 37 new), `stock` (5 new), plus `outstanding`,
  `receipt`, `journal`, `contra`, `sales_return`, `purchase_return`.
- Tally company confirmed real (not a demo): `"Permaweld Private Limited (from 1-Apr-24)"`.

**But `sales` and `sales_detail` are not in that recurring run at all.** The code's own
recurring voucher list (`agent_core/tally_history/ingestion.py::_VOUCHER_ENTITY_FETCHERS`) is
hard-coded to exactly six entity types — `receipt, payment, journal, contra, sales_return,
purchase_return` — and does **not** include `sales`, `sales_detail`, or `gst_detail`. Checking
the full `run_log` (500 entries): `sales` has been synced **exactly once, ever**, on
2026-10-15, fetching 63 records whose own max date is 2025-07-15 — itself over a year old, and
clearly a one-off manual/test invocation outside the normal recurring job, not a schedule.

**So there are two independent fixes needed for sales specifically, both scoped to Part 2:**
1. Wire the app's sales pages/dashboard/briefing to read from the live Tally historical store
   instead of (or reconciled against) the stale Excel file.
2. Add `sales`/`sales_detail` to the pipeline's own recurring entity list — right now even the
   "live" pipeline doesn't keep sales current on its own.

> **Correction (Part 2 prep, re-verified against the live store before writing any code)**: fix
> #2 above needs a small but real adjustment. `sales` (header-level) IS already coded into the
> daily recurring job — `run_ingestion()` fetches it explicitly as its own first step, separate
> from (not part of) the `_VOUCHER_ENTITY_FETCHERS` six-item tuple this file originally pointed
> to. So the job fires daily and does attempt sales every time — but a fresh check of the full
> `run_log` still shows only that ONE successful `sales` completion (2026-10-15), meaning the
> daily attempt is silently failing on every other day (most likely inside
> `_attach_canonical_identity()`'s per-party customer-resolution step for a ~60-record batch,
> whose exception is caught by `run_ingestion()`'s own try/except and recorded only as a string
> in `errors[]` — never reaching `run_log`, so there is no visible trace of the failure anywhere
> today). `sales_detail` (line-item level, `run_detail_ingestion()` in
> `voucher_detail_ingestion.py`) is correctly identified above as never wired to any scheduler or
> router at all — its 812 existing records are from manual/one-off invocation, not an ongoing
> process; that finding stands unchanged. Part 2 treats this as: (a) make the daily job genuinely
> reliable for `sales` and loud about any real failure instead of a silent swallowed exception,
> and (b) wire `sales_detail` into the same (or a complementary) recurring job for the first
> time.

## 3. The newer Tally historical layer in detail (already exists — Part 2 starting point)

`agent_core/tally_history/` (ingestion.py, store.py, keys.py, normalize.py, master_sync.py,
business_unit_classification.py, gst_extraction.py, outstanding_rollup.py, purchase_history.py,
voucher_detail_ingestion.py, non_customer_ledgers.py, data_quality.py) is a **Phase 27/28**
addition per its own docstrings: an additive, isolated, append-only store, deliberately NOT yet
read by any existing agent/router/page. It already:
- Fetches live from `utils/tally_connector.py` (real HTTP connector — see `TALLY_LIVE_PLAN.md`).
- Normalizes rows and computes a stable dedup key per record (`keys.py`) so repeated syncs never
  duplicate.
- Tags every party-bearing record with `canonical_customer_id` via the existing customer-identity
  resolver (`agent_core/customer_identity`) — same identity layer the rest of the app uses.
- Keeps a full `run_log` (what Part 2's "sync log + last-sync time per dataset" requirement
  needs almost verbatim — this already exists, just isn't surfaced anywhere in the UI).
- Stores exports mirroring real Tally report types under `data/tally_history/exports/` (sales,
  sales_detail, purchase, purchase_detail, receipt, receipt_detail, payment, payment_detail,
  journal, journal_detail, contra, contra_detail, ledger_master, ledger_outstanding, stock,
  stock_item_master, stock_item_current, cost_centre, group, voucher_type, company, etc.) plus
  timestamped backups under `data/tally_history/backups/`.

This is a substantial head start for Part 2's "analytics store" — the raw ingestion/dedup/
identity-resolution plumbing already exists; what's missing is (a) the recurring job covering
every entity type including sales, (b) something reading this store instead of the stale Excel
files, and (c) the clean analytical (DuckDB) layer on top that Part 2 asks for.

## 4. Daily snapshots (point-in-time capture, separate from both of the above)

`agent_core/snapshots/snapshot_capture.py` + `daily_snapshot_store.py` — captures one
`DailySnapshot` per calendar date by re-dispatching the *existing* `OutstandingAgent`/
`InventoryAgent` and `_shared_sales_data.most_recent_recorded_day()` (the same function whose
146-day-stale result is documented above), storing only a small verified subset to
`data/agent_reports/daily_snapshots.json`. This is itself downstream of the same stale sales
source — a daily snapshot captured today still reports June 10 as the latest sales day, because
that's genuinely the latest real row. Snapshots are real captures (not fabricated), they just
inherit the upstream staleness.

## 5. Everything else under `data/` (quick inventory, not deeply audited here)

`data/agent_reports/` — operational JSON stores (activity log, approvals, alert lifecycle, daily
snapshots, kill switch, feedback) — see `AGENTS_INVENTORY.md`/`ALERTS_GUIDE.md` for these.
`data/customer_identity/` — the canonical customer resolver's own store (reused by Tally history,
see above). `data/dispatch_log.json` / `data/dispatch_quarantine.json` — dispatch records.
`data/permaweld.db` — a SQLite file (purpose not traced in this pass — flag for Part 2 if still
in use; `data/check_db.py` in `utils/` suggests it's a legacy or secondary store). `data/historical/`,
`data/finance/`, `data/learning*/` — not traced in this pass (out of scope for this specific
freshness audit; see `AGENTS_INVENTORY.md` for the learning/feedback loop). `data/_pre_phase73a_reconciliation/`
— looks like a historical backup from an earlier reconciliation effort, not a live source.

## 6. Recommendation for Part 2 (not a decision — flagging for that part)

Given the live Tally pipeline already pulls `purchase`/`stock`/`outstanding`/`receipt` daily and
successfully, the fastest real fix for the sales-freshness problem is almost certainly: add
`sales`/`sales_detail` to the existing recurring sync, then point the app's sales reads at the
Tally historical store (reconciled against the Excel register per Part 2's own Data Accuracy
Agent) — rather than asking anyone to resume manually maintaining the Excel file.
