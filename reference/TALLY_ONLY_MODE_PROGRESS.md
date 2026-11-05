# Tally-only mode — progress tracker

Owner decision (2026-11-05): the app must use ONLY Tally for all accounting data. Tally stays
READ-ONLY. Supersedes the earlier "DATA_SOURCE rollback" design (`reference/FIXES_4_9_PROGRESS.md`)
for the categories named below — silent Excel fallback is explicitly removed for these, not kept
as a resilience measure.

**On resume: "Read reference/TALLY_ONLY_MODE_PROGRESS.md and continue from the next step."**

Standing rules: Tally READ-ONLY, never switch companies without asking first. Explicit
`git add <file>` only. Commit per step. Do NOT push. Do NOT start Part 3. Tests + restart
services after each step.

## Checklist
- [x] Step 1a — Sales: force Tally-only, remove fallback — commit `1e67c55`
- [x] Step 1b — Purchase: confirm already Tally-only (no Excel equivalent in main app)
- [x] Step 1c — Outstanding: force Tally-only, remove fallback — commit `1e67c55`
- [x] Step 1d — Stock: force Tally-only, remove fallback (biggest lift — 24 callers) — commit `1e67c55`
- [x] Step 1e — P&L: replace fabricated `calculate_pl()` estimate with real Tally P&L — commit `1e67c55`
- [x] Step 1f — Ledgers: confirmed `get_ledger_balance()` has no live caller (not blocking)
- [x] Step 1g — Archive superseded Excel/JSON files (move, not delete), list every file
- [x] Step 1h — List app-only data with no Tally equivalent (keep)
- [ ] Step 2 — Verify every number against Tally's own reports (3 periods)
- [ ] Step 3 — Profit explanation + "Provisional" labeling + remove net profit from MD dashboard
- [ ] Final report

## Pre-flight (2026-11-05)
`is_tally_running()` True. Configured companies: `Permaweld Private Limited (from 1-Apr-24)`
(closed), `Permaweld Private Limited 2025-2026` (open, default). Guard matched company 2.
Services (FastAPI/Express/Next.js) all healthy before starting. Git clean.

## Key findings from initial survey (before any code change)
- **Sales**: `utils/sales_loader.py` already Tally-first with Excel fallback (Fix 5, prior task).
  Need: remove the fallback for the default/forced mode.
- **Purchase**: `agent_core/tally_history/purchase_history.py` (per-party) is ALREADY pure
  Tally, no Excel at all. `utils/tally_purchase_loader.py` (Excel-based) is used ONLY by the
  separate, already-known-stale `/tally` router (`fastapi_service/routers/tally.py`) — not the
  main app's purchase path. No aggregate "Purchase Register" page exists in the app today.
- **Outstanding**: `smart_accounts.calculate_outstanding_analysis()` already Tally-first
  (ledger-level + bill-wise) with Excel fallback via `load_outstanding()`. Need: remove fallback.
- **Stock**: `utils/stock_loader.py` is STILL the primary source everywhere (24 real callers);
  `agent_core/tally_history/stock_summary.py` (built earlier) is only an ADDITIVE field on
  `/data-accuracy`, never the actual source for the real stock pages/tools. This is the biggest
  lift in Step 1.
- **P&L — real bug found**: `smart_accounts.calculate_pl()` (feeds `/pl`, `get_complete_dashboard()`
  → `tool_get_financial_summary`, `financial_agent.py`) is **not Excel-based — it's a fabricated
  heuristic estimate** (`cogs = total_rev * 0.55`, `salaries_est = total_rev * 0.08`,
  `rent_est = 180000` hardcoded, `tax_est = ebitda * 0.25`). None of this is real accounting data.
  Must be replaced with the now-fixed `tally_mcp.get_profit_loss()` (Fix 4) wherever P&L is shown.
- **Ledgers**: `tally_mcp.get_ledger_balance()` is broken (confirmed Fix 4) but has **zero live
  callers** outside its own module — not blocking. Real ledger-level data (Sundry Debtors/
  Creditors) is already Tally-sourced via `ledger_outstanding` (feeds the outstanding switch).

---

## Step 1 — full detail

**Status: DONE.** Commit `1e67c55` (code). `data/` is gitignored — file moves below are on-disk
only, nothing to commit for them.

### 1a-1e — the switch (see commit message for full detail)
Sales, outstanding, stock, P&L all now Tally-first with `DATA_SOURCE=tally` (set in `.env`,
gitignored) enforcing **no silent fallback** — Tally having no data returns an honest
empty/NOT_AVAILABLE result instead of reading Excel. `DATA_SOURCE=excel` remains an explicit,
visible opt-in (never automatic) for a future rollback decision. Purchase was already pure-Tally
via `agent_core/tally_history/purchase_history.py` (no Excel equivalent exists in the main app).

**Real bug found and fixed**: `smart_accounts.calculate_pl()` was never Excel-based — it was a
fabricated heuristic (`cogs = revenue*0.55`, `salaries_est = revenue*0.08`, `rent_est` hardcoded
₹1,80,000, `tax_est = ebitda*0.25`), feeding `/pl`, `get_complete_dashboard()`, and the
`get_financial_summary` JARVIS tool. Replaced with real Tally figures (`tally_mcp.
get_profit_loss()`, Fix 4) for the headline numbers; sub-fields Tally reports as one lump sum
(salary/rent/admin/travel breakdown) are `None`, never a guessed split on a now-real total.

### 1f — Ledgers
`tally_mcp.get_ledger_balance()` confirmed broken (Fix 4: wrong report, returns ledger
config/master data, not a balance) but has **zero live callers** outside its own module's tool
registration — not blocking Tally-only mode. Real ledger-level data (Sundry Debtors/Creditors) is
already Tally-sourced via `ledger_outstanding`, which the outstanding switch already uses.

### 1g — Files archived (moved, not deleted)
Moved to `data/_archive_excel/2026-11-05/`:
1. `data/stock/stock_data.xlsx` → `data/_archive_excel/2026-11-05/stock/stock_data.xlsx`
2. `data/stock/~$stock_data.xlsx` (stale Excel lock file, same move) → same directory
3. `data/desk3_accounts/outstanding_data.xlsx` → `data/_archive_excel/2026-11-05/desk3_accounts/outstanding_data.xlsx`

**Verified safe before moving**: grepped every remaining reference to both paths across the
whole codebase. The main app's own fallback readers (`utils.stock_loader._load_stock_data_from_
excel()`, `smart_accounts.load_outstanding()`) and the Data Accuracy Agent's own Excel-vs-Tally
comparison checks (`check_stock()`, `check_outstanding()`) all degrade honestly to
`DATA_NOT_AVAILABLE`/`None` — confirmed live, no crash. `alerts/alert_agent.py` declares matching
constants but never actually uses them (dead code, unaffected). `debug_stock.py`,
`intelligent_stock.py`, `rag_manager.py` reference the same paths but are standalone scripts, not
imported anywhere in the live `fastapi_service`/`agent_core`/`server`/`next-app` tree — confirmed
via grep, left untouched.

**NOT archived, with reasons**:
- `data/desk1_sales/sales_data.xlsx` — its "New Entries" sheet is a STILL-LIVE write target
  (manual `/data-entry/sales` submissions and the Excel import feature append here, then
  `utils.sales_loader._merge_with_new_entries()` merges them with Tally for same-day visibility —
  this is new, intentional functionality from the prior task, not something to break). The
  historical year sheets inside the SAME file are superseded in effect (no longer read for
  primary reporting) but physically can't be separated from the still-needed sheet without a
  larger, riskier refactor (moving the write target to its own file) — not attempted this pass.
- `data/desk3_accounts/billing_data.xlsx` (+ `billing_data2024-25.xlsx`) — still feeds GST/
  Salary/Working-Capital calculations, none of which have a Tally equivalent and none of which
  were named in the owner's 6 categories (sales/purchase/outstanding/stock/P&L/ledgers).
- `data/tally_exports/tally_sales.xlsx` (+ `tally_master.py`, the separate `/tally` legacy
  router) — an ALREADY-DOCUMENTED, pre-existing stale pathway (confirmed ~167 days stale in an
  earlier phase) completely independent of today's switch; a real, separate fix (point it at live
  Tally instead of this manual export) that was not in today's explicit scope.
- `data/permaweld.db` (SQLite) — not Excel/JSON, so outside the letter of this instruction; its
  stock-value table is now superseded in practice (Tally is tried first — see 1d) but kept as the
  last-resort fallback in `agent_core/agents/_shared_inventory_data.py::load_stock_value_from_
  sqlite()`.

### 1h — App-only data with no Tally equivalent (kept, unchanged)
- **Tenders**: `data/desk2_tender/tender_data*.xlsx` — Tally has no tender/quotation concept.
- **Quotations**: `data/quotations/quote_log.json`.
- **Dispatch log**: `data/dispatch_log.json` — Tally's `stock_item_current` is a point-in-time
  snapshot, not a qty-in/qty-out ledger (confirmed in an earlier phase); this is the only reliable
  movement source and stays entirely app-only.
- **Billing register**: `data/desk3_accounts/billing_data.xlsx` — see above, feeds GST/Salary/
  Working-Capital, not named in the 6 switched categories.
- **OD/bank settings**: `data/od_settings.json` — bank limit/rate config, not accounting data.
- **Sales "New Entries"**: the live write target described above.
- Customer identity store, conversation memory/learning data, automation status, data-entry form
  option lists (salesperson/employee/category dropdowns) — all app-specific metadata with no
  Tally concept at all; not individually enumerated further.
