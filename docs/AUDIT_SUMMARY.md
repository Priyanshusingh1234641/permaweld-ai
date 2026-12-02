# Tally Reconciliation Audit — Summary (2026-12-02)

Owner-directed priority order: (1) retire the old Tally Excel pipeline
from Live Tally/Sync, (2) sales + outstanding (receivables), then
purchases + payables, (3) stock — quick report-based approach, (4)
global period/FY selector, (5) click-testing, (6) Import Tally backup
flow. This document tracks what's done, what's partial, and what
remains, updated as the audit progresses.

## 1. Live Tally / Sync pages — DONE

Both pages were reading `data/tally_exports/*.xlsx` (a manual export
that stopped being kept current) or an Excel→SQLite mirror
(`live_sync.py`). Both now read only the real, Tally-synced store:

- New `agent_core/analytics_store/business_overview.py` — real working
  capital + business health. Health can never report "Healthy"/100
  while data is missing or stale (capped below 80 in that case).
- `fastapi_service/routers/tally.py` — every tab's endpoint swapped to
  a real loader (sales/stock/outstanding already had one; purchases
  got a new `get_live_purchase_summary()`, matching Tally's own
  Purchase Register exactly).
- `fastapi_service/routers/live_sync.py` — "Run Sync Now" triggers the
  real `tallyIngestion`/`stockMasterSync` jobs plus a real
  analytics-store rebuild; alerts/status/today-summary all read the
  real synced store.
- Both pages now show "Tally data as of `<date>`"; missing figures
  render as "Not available," never a fabricated 0.

**Real bug found during this work**: the running FastAPI/Express
processes had the `TALLY_COMPANIES` fix (made earlier in this audit)
only on disk, not in their own memory — they'd been failing every sync
with `COMPANY_MISMATCH` since the company switch. Fixed by restarting
both per CLAUDE.md.

## 2. Sales + outstanding (receivables), then purchases + payables

- **Sales — real bug found and fixed.** `sales_amount` undercounted
  the current FY by ~27% against Tally's own Sales Register (pulled
  live with explicit SVFROMDATE/SVTODATE). Two causes: (a) the metric
  summed only line-item detail instead of the voucher-level `sales`
  table — fixed with the same `totals_table` pattern already used for
  `purchase_amount`; (b) a real sync-cursor bug left September-November
  incompletely synced — fixed with a `force_full` resync (see the
  session's own gotcha: a resync triggered from a disposable script
  dies silently when the script exits; the correct way is to hit the
  running FastAPI service's own `/tally-connect/ingest-historical`
  endpoint).
- **Outstanding (receivables)**: already a real, mature system
  (`agent_core.outstanding_intelligence`) — not Excel-based. No new
  bug found here this pass.
- **Payables — real gap found and filled.** There was no payables
  (Sundry Creditors) figure anywhere in the app — only receivables.
  Added `GET /outstanding-intelligence/payables`, reusing the same
  real ledger-level builder the receivables figure already uses, and
  a card on the Outstanding page (md-only). Ageing is honestly
  reported unavailable for payables — no "Bills Payable" entity is
  ingested from Tally (only "Bills Receivable" is), so there is no
  per-bill ageing data to show, unlike receivables.
- **Purchases**: already matches Tally's own Purchase Register exactly
  (fixed 2026-11-10, prior session) — exposed on the Live Tally page's
  Purchases tab as part of item 1 above.
- **Second real bug found during the force_full resync itself**: the
  company-split resync left the SAME real voucher/bill/ledger recorded
  TWICE — once under the old company, once under the new one — because
  a party ledger's own display name changed slightly across the split
  (e.g. "VALV TECHNOLOGIES PRIVATE LIMITED" -> "...  Dr"; never a fixed
  suffix, so it can't be normalized away). This silently double-counted
  sales/purchases/receipts and resurrected already-settled ledger
  balances. Fixed with a new, shared
  `agent_core/tally_history/cross_company_dedup.py` (three variants —
  voucher-shaped, bill-shaped, ledger/master-shaped — since each entity
  type's own stable-key shape differs), wired into every real consumer:
  `agent_core/analytics_store/loaders.py` (sales/purchase/receipt/
  outstanding/ledger_outstanding/stock_item_current/stock_item_master),
  `utils/sales_loader.py`, `agent_core/tally_history/outstanding_rollup.py`,
  `agent_core/tally_history/stock_summary.py`.

  **Verified after all three fixes (totals_table + force_full resync +
  cross-company dedup)**: every single month, April through November,
  now matches Tally's own Sales Register report exactly (confirmed via
  a live SVFROMDATE/SVTODATE report pull) — grand total Rs
  8,31,91,121.63, an EXACT match to the paisa. Zero mismatches for the
  current FY-to-date.

## 3. Stock — quick report-based approach

Status: IN PROGRESS at time of writing. Testing whether Tally's Stock
Summary report genuinely exposes Opening/Inward/Outward columns for a
single-month range (the owner's explicit claim) — the session's own
prior investigation (this same day) found only a closing-balance
column in that report's current XML shape; this needs a direct,
one-off live check before concluding either way, not an assumption
carried over from an earlier, narrower probe.

## 4. Global period/FY selector — NOT STARTED

Not reached by the time of writing, per the owner's own "as time
allows" ordering (ranked after items 1-3). No page currently lets the
user pick a period other than "current FY to date" for any of the new
real-data figures above (`from_date`/`to_date` plumbing exists
server-side in `query_metric()`/`build_item_reconciliation()`, but no
UI control is wired to it anywhere yet).

## 5. Click-testing — DONE for the pages touched this pass

Live Tally (all 7 tabs), Sync, and Outstanding (including the new
Payables card) were click-tested end-to-end in a browser as `test_qa`
(md role), per CLAUDE.md's dedicated-account procedure — activated,
tested, deactivated and confirmed inactive again afterward.

**Critical deployment gap found and fixed**: every backend/frontend
file edited earlier in this pass had only been changed ON DISK — the
actually-running FastAPI process (uvicorn, no `--reload`) and the
Next.js process (`next start`, serving a pre-built `.next/`) were both
still serving the OLD code from before this session's edits. All of
today's fixes were silently inert in the running app. Confirmed via:
`curl .../tally/overview` returning the OLD response shape
(`files`/`loaded_at`/`oos_count`) after the code was already rewritten,
and a real browser crash on `/tally`
(`TypeError: Cannot convert undefined or null to object` — the OLD
compiled frontend calling `Object.entries(data.files)` on a backend
response that no longer has a `files` field). Fixed by rebuilding and
restarting BOTH: `cd server && npm run build` + the documented
FastAPI/Express restart, and `cd next-app && npm run build` then
restarting the `next start` process (not covered by CLAUDE.md's
existing restart procedure — worth adding there). Re-verified after
restart: all 7 Live Tally tabs, the Sync page's real alerts/"Not
available" USD-INR, and the Outstanding page's new Payables card all
render correctly with real data, no console errors.

One pre-existing, unrelated-to-this-audit cosmetic issue found: alert
message text is low-contrast in dark mode on the Sync page's "Live
Alerts" list (`bg-warning-soft` + `text-foreground/80`, unchanged by
this pass) — reads fine in light mode. Likely affects every page using
that same token pair in dark mode, not specific to this audit's
changes; not fixed here (out of scope — a broader dark-theme token
issue, not a Tally-data correctness issue).

Remaining pages (global nav has ~70+ routes) were not click-tested —
out of time for this pass.

## 6. Import Tally backup flow — NOT STARTED

Not reached.

## Pre-existing, unrelated issues found (not caused by this audit)

- `tests/test_phase_v3_golden_eval.py` has 11 failing tests that pin
  exact live-data numbers (stock_value/outstanding_amount/stock_qty)
  from an earlier point in time; confirmed via `git stash` that these
  already failed before any change in this audit — the real underlying
  data has simply moved on since those goldens were captured (most
  recently, this audit's own `stockMasterSync` catch-up). Needs a
  deliberate recalibration pass, not a quick fix.
- Two pre-existing, unrelated test failures in `test_tally_ai_agent.py`
  (confirmed via `git stash` in an earlier phase of this same session).
