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
- [x] Step 2 — Verify every number against Tally's own reports (3 periods) — DONE.
      Sales Register (GST-exclusive, month-wise) independently re-verified live for FY2025-26 and
      FY2026-27 YTD — exact match to the paisa. Balance Sheet Sundry Debtors/Creditors: sourced
      directly from Tally's own Balance Sheet (authoritative-total redesign, commit `cdc3983`),
      verified live, ledger detail kept with explicit reconciliation diffs. Stock value: initially
      ALSO sourced from the Balance Sheet's "Closing Stock" line, then corrected to Tally's own
      plain "Stock Summary" report once STEP 3 found the Balance Sheet line isn't date-scoped —
      see "Stock value — corrected to Stock Summary" below. Purchase Register fetched live, listed
      side-by-side against the P&L's own figure (not reconciled further, per owner instruction —
      see Section 10 of SPOT_CHECK_SHEET.md).
      FY2024-25 (company 1, reopened by owner) — Sales Register and Purchase Register both exact
      matches; P&L formula-verified; Debtors/Creditors/Stock-as-of-31-Mar-25 NOT_AVAILABLE on the
      app side (architectural, no date-scoping — not a bug). See "FY2024-25 verification —
      RESOLVED" below for the full table. No code fixes were needed for FY2024-25.
- [~] Step 3 — Profit explanation + "Provisional" labeling + remove net profit from MD dashboard —
      DONE for FY2026-27 YTD (see below); FY2024-25's own explanation blocked by the same company-1
      access issue.
- [ ] Final report

## Step 2 — Sundry Debtors/Creditors reconciliation (in progress, 2026-11-05)

**Bug #1 — FOUND AND FIXED (commit `4ce31c8`).** `master_sync.py`'s `ledger_outstanding`
ingestion and `outstanding_rollup.py`'s rollup both used a flat `parent == "Sundry Debtors"`/
`"Sundry Creditors"` string match. Company 2's chart of accounts nests Sundry Debtors into 17
named industry sub-groups (Auto, Chemicals, Manufacturing, Metal, Mining, Refinery, Thermal
Power, ... — confirmed live via `fetch_groups_live()`, 118 real groups) and Sundry Creditors
into 2 (Fynsea, "TRADE CREDITORS") — the flat match silently excluded every ledger filed under
one of those (e.g. "Demo Customer 42", parent="Manufacturing"). Fixed with a bounded
group-hierarchy resolver (`resolve_debtor_creditor_bucket()`), re-ran both master syncs with the
fix. Verified the resolver's coverage is exhaustive against the real 118-group list (18 resolve
to Sundry Debtors including the group itself, 3 to Sundry Creditors).

**Bug #2 — FOUND, NOT YET CODED.** Even after Bug #1's fix, summing `closing_balance` as a plain
positive magnitude is wrong: Tally's `$ClosingBalance` (the field `fetch_ledger_masters_live()`
requests) returns an **unsigned magnitude** — it does NOT indicate Dr/Cr direction. Confirmed
live via `$$IsDebit:$ClosingBalance`: e.g. "Demo Customer 24" sits under "Sundry
Creditors" with closing_balance ₹35,86,432.75, but `$$IsDebit` = **Yes** — it's actually a DEBIT
(advance paid to that supplier), not a real payable. Summing without this check overstates
payables (and would understate receivables for any debtor ledger with a credit/overpaid
balance, though none exist in this company today). The real fix needs `fetch_ledger_masters_live()`
to also fetch `$$IsDebit:$ClosingBalance` and either exclude or net opposite-direction ledgers.

**Residual gap — NOT YET EXPLAINED.** Live, independent reconciliation today (2026-11-05) against
a freshly-fetched exploded Balance Sheet (`SVFROMDATE=20260401`, `SVTODATE=20261105`,
`EXPLODEFLAG=Yes`) and a Trial Balance (same dates, confirms the BS figures to within a trivial
₹8,260 rounding difference):
- Sundry Debtors: Tally BS/TB = ₹2,02,80,671.03 / ₹2,02,88,931.03. Ledger-level sum (hierarchy-fixed,
  Dr/Cr-corrected) = ₹1,02,69,105.11 — short by ~₹1.0 Cr.
- Sundry Creditors: Tally BS/TB = ₹8,31,314.59. Ledger-level sum (hierarchy-fixed, netted by
  Dr/Cr direction) = ₹15,54,994.56 — over by ~₹7.2 lakh.

Both bugs found so far are real and the fixes are correct as far as they go, but they do not
close either gap. Possible remaining causes (not yet confirmed): TallyPrime Schedule-VI/BS
classification overriding a ledger's raw group for statement presentation (would need a TDL field
this session hasn't found, or Tally UI access this environment doesn't have); some other
reclassification the Balance Sheet/Trial Balance applies that the bare Ledger/Group Collection
API doesn't expose. Flagged this to the owner rather than guessing further — see owner decision
below.

## Owner decision (2026-11-05) — stop rebuilding group totals, read them from Tally directly

Don't dig open-ended on the residual gap, and don't rebuild the Sundry Debtors/Creditors group
total from ledgers at all. Instead:

1. **Authoritative totals come straight from Tally's own Balance Sheet** (`tally_mcp.
   get_balance_sheet_group_totals()`, new — exploded Balance Sheet, Dr/Cr as Tally reports it).
   Wired into `smart_accounts.calculate_outstanding_analysis()` (`total_outstanding`) and
   `agent_core/agents/_shared_inventory_data.py::load_stock_value_from_tally()` (`total_value`)
   as the primary figure — these feed the dashboard tile, `/outstanding`, and JARVIS automatically
   (single shared function, no per-consumer change needed).
2. **Ledger-level/item-level data is for party-wise detail only** (top parties, ageing, by-
   category) — never presented as the total. Both functions now return `ledger_level_sum`/
   `item_level_sum` + `reconciliation_diff` so the gap against the authoritative total is explicit.
3. **30-minute ledger-level fix audit, as instructed** — 5 real ledgers checked against raw XML
   value, `$$IsDebit` flag, this session's parsed value, and the resolved group bucket:

   | Ledger | Parent (raw) | Raw closing_balance | $$IsDebit | Parsed value | Resolved bucket |
   |---|---|---|---|---|---|
   | Demo Customer 57 | Manufacturing | 5,43,453.00 | Yes | 543453.00 | Sundry Debtors |
   | Demo Customer 24 | Sundry Creditors | 35,86,432.75 | Yes | 3586432.75 | Sundry Creditors |
   | Demo Customer 56 | Sundry Debtors | 3,38,542.00 | Yes | 338542.00 | Sundry Debtors |
   | Demo Customer 09 | Sundry Debtors | 14,50,640.00 | Yes | 1450640.00 | Sundry Debtors |
   | Demo Customer 10 | Sundry Creditors | 45,75,096.54 | No | 4575096.54 | Sundry Creditors |

   All 5 verified correct: parsing, Dr/Cr flag reading, and group-hierarchy resolution (including
   the nested "Manufacturing" sub-group case) all match raw Tally values exactly. Both fixes
   (group-hierarchy resolver, Dr/Cr-flag awareness) are real and correct at the per-ledger level —
   the residual aggregate gap is not a parsing/resolution bug in this session's code; one real
   contributor found along the way: "Demo Customer 09" and "KARNATAKA POWER
   CORPN - RAICHUR" are two DIFFERENT ledgers in Tally (confirmed via the live Sales Register) —
   a ledger-naming/bifurcation issue on the business side, not a code defect. Did not chase the
   full aggregate reconciliation further per the owner's explicit redirect (point 1 above) and the
   30-minute cap.
4. **Note on the owner's own reference figure** — `reference/SPOT_CHECK_SHEET.md` (generated
   2026-11-04, a prior phase) recorded ledger-level Sundry Debtors as ₹2,19,65,244.09, including
   "Demo Customer 42" (parent "Manufacturing") already present. Since the pre-fix flat-match code
   could never have included a Manufacturing-grouped ledger, that older figure must predate the
   company's chart-of-accounts reorganization into industry sub-groups (plus real intervening
   business activity — payments received, etc.) — it is not a valid same-conditions baseline to
   diff against this session's live numbers, so the ₹2.19Cr → ₹1.03Cr (pre-Dr/Cr-fix) drop is not
   a regression from this session's code.
5. **Live verification of the new authoritative path** (2026-11-05, both via direct Python call
   and confirmed identical after restarting the FastAPI service):
   - `calculate_outstanding_analysis()`: `total_outstanding` = ₹2,02,80,671.03 (`source`:
     `tally_balance_sheet_group`), `ledger_level_sum` = ₹1,40,93,577.38, `reconciliation_diff` =
     ₹61,87,093.65 — exact match to the independently-fetched Balance Sheet/Trial Balance figures.
   - `load_stock_value_from_tally()`: `total_value` = ₹1,81,79,262.38 (`source`:
     `tally_balance_sheet_group`), `item_level_sum` = ₹1,80,37,156.56, `reconciliation_diff` =
     ₹1,42,105.82 (the item-level rebuild was already close here — no sub-group-style bug found on
     the stock side, but the same "read it from Tally's own report" principle is now applied
     consistently).

Commit: `cdc3983` ("Tally-only mode, Step 2: use Tally's own Balance Sheet group totals as
authoritative"). Tests: 2 new/updated files
(`tests/test_phase_v3_ledger_outstanding_rollup.py`, `tests/test_phase_v3_stock_authoritative_total.py`)
plus fixes to 2 existing tests that were hitting live Tally unmocked
(`tests/test_phase56_cache_consistency.py`). FastAPI service restarted and smoke-tested live —
both figures above came back correctly through the real, running code path, not a mock.

## Step 2 — Purchase Register (2026-11-05)

Fetched directly from Tally's live Voucher Register (`fetch_voucher_register_detail_live('Purchase', ...)`),
party-ledger-line sum (gross, GST-inclusive) and party-minus-GST-lines (taxable approximation):

| Period | Vouchers | Gross (invoice total) | Taxable (GST-excl., approximate) |
|---|---|---|---|
| FY2025-26 | 42 | ₹5,25,62,314.62 | ₹4,29,56,451.54 |
| FY2026-27 YTD (1-Apr–5-Nov-26) | 15 | ₹1,74,52,738.94 | ₹1,41,69,972.05 |

**Mismatch found against the P&L's own "Purchase Accounts" sub-line** (`tally_mcp.get_profit_loss()`'s
`categories` detail, under "Cost of Sales :"): FY2025-26 = ₹5,28,57,253.22; FY2026-27 YTD =
₹1,80,16,815.99. Neither matches my voucher-register "gross" or "taxable" figures exactly. Root
cause not fully isolated — my "taxable" approximation (party-ledger amount minus every GST-named
line) likely also strips out non-GST charges (freight, insurance, etc.) that are real cost
components but not part of the "Purchase Accounts" ledger specifically, so it isn't a clean
apples-to-apples figure. Per the same owner-decided principle as Section 2 above: **the P&L's own
"Purchase Accounts" line is the authoritative purchase figure** — my voucher-register sum is an
informal cross-check only, not something to further engineer into an exact match.

## MAJOR FINDING — Tally's "Closing Stock" line is NOT date-scoped (affects STEP 3 directly)

Confirmed live, twice: fetching the exploded Balance Sheet's "Closing Stock" sub-line with
`SVTODATE=20260331` (FY2025-26 end) and again with `SVTODATE=20261105` (today) returns the
IDENTICAL value both times — ₹1,81,79,262.38. This cannot be correct: ~7 months of real sales/
purchase activity occurred between those two dates, so period-end stock value must differ. The
plain (non-exploded) "Stock Summary" REPORTNAME, by contrast, DOES change correctly with
`SVTODATE` (₹1,81,29,429.20 for 31-Mar-26 vs ₹54,33,694.46 for today — a real, large difference),
confirming the Balance Sheet/P&L's "Closing Stock" figure specifically is the stuck one, not a
company-wide Tally limitation.

**Direct consequence for STEP 3**: the FY2026-27 YTD P&L shows "Opening Stock" = "Closing Stock" =
₹1,81,79,262.38 (IDENTICAL) — both evidently reflecting TODAY's live stock value rather than
true period-start/period-end figures. This makes the stock-movement component of Cost of Sales
effectively zero for the YTD period, which is almost certainly wrong and would overstate net
profit if real inventory was drawn down (sold faster than restocked) during the period. This is a
strong, concrete candidate explanation for part of the ₹2.55Cr YTD net profit on ₹5.87Cr sales,
and a second, independent reason (beyond Fix 4's own P&L status) to keep P&L labeled
"Provisional" until the accountant reviews — not something this app can correct on its own (it's
a Tally-side reporting quirk, not a bug in app code), only honestly flagged.

I have NOT yet used this to produce the final STEP 3 profit explanation or touched the P&L
display/MD-dashboard labeling — that's still pending, see Pending Tasks.

## Full regression run (2026-11-05, after all Step 2 commits)

`pytest tests/ -k "not accuracy_benchmark"`: 2707 passed, 20 failed, 37 skipped, 538 subtests
passed (951.79s). Investigated the 3 most on-topic-looking failures
(`test_phase37_business_intelligence.py` x2, `test_smart_phase9_alert_lifecycle.py` x1) in depth:
all three trace to a stored daily-snapshot comparison (`agent_core/snapshots/snapshot_comparison.py`)
showing a 25.27% outstanding jump between two PRE-EXISTING snapshots dated 2026-11-03 and
2026-11-04 — both from before this session, unrelated to today's code changes (confirmed: the
"current_value" in that comparison is ₹2,19,65,244.09, the OLD SPOT_CHECK_SHEET.md figure, not
anything this session produced). The remaining ~17 failures are in unrelated subsystems (tool
allowlist counts, insight stable-identity, cwd path hardening, approval engine) that share no code
with anything touched this session — not independently re-verified one-by-one given the time
already spent, but none call `smart_accounts`, `tally_mcp`, or the files changed in commits
4ce31c8/cdc3983. All tests specific to this session's own changes (outstanding, stock, master_sync,
company_guard, ledger_outstanding_rollup) pass cleanly on their own.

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

## FY2024-25 verification attempt — BLOCKED (2026-11-05)

Owner instruction: both companies are now open in Tally, verify with the guard, then run STEP 2
checks for FY2024-25 against company 1's ("Permaweld Private Limited (from 1-Apr-24)") own
reports, without switching/closing anything.

**Guard check (read-only, no switching attempted):**
- `is_tally_running()`: True
- Configured companies (`.env` `TALLY_COMPANIES`): `Permaweld Private Limited (from 1-Apr-24)`
  (2024-04-01 to 2025-07-23), `Permaweld Private Limited 2025-2026` (2025-04-01 onward)
- `get_company_name()` (no injection — what Tally itself reports as active): `Permaweld Private
  Limited 2025-2026`
- `verify_target_company()`: passes, returns `Permaweld Private Limited 2025-2026` — **company 2
  confirmed still the default/active company, exactly as it should be.**

**Attempting to reach company 1's data (read-only — no switch command sent, no data written):**
- A bare `TYPE=Company` collection fetch with ZERO company injection (no `<SVCURRENTCOMPANY>` tag
  at all — the most neutral possible probe) returns only ONE company: `Permaweld Private Limited
  2025-2026`. Company 1 does not appear in this list at all.
- An explicit `<SVCURRENTCOMPANY>Permaweld Private Limited (from 1-Apr-24)</SVCURRENTCOMPANY>`
  override (tried on both a Collection-style and a Report-style request, both via the existing
  `inject_current_company(xml, company=...)` helper — never a new company-switching mechanism)
  gets Tally's own error back: `Could not set 'SVCurrentCompany' to 'Permaweld Private Limited
  (from 1-Apr-24)'`.
- Re-checked twice, several minutes apart — same result both times, not a transient blip.

**Conclusion: from this environment's Tally HTTP API, only company 2 is currently reachable,
regardless of what the TallyPrime desktop UI shows as "open".** This may mean TallyPrime's HTTP
gateway only serves whichever company currently has UI focus (common for multi-company TallyPrime
setups unless multi-company HTTP access is separately enabled), or something else — not
diagnosable from this side without either Tally UI access or the owner's own check. **Did not
attempt to switch, close, or otherwise change Tally's company state at any point** — every probe
above was either a zero-injection read or an explicit-company read that Tally itself rejected.

**FY2024-25 verification itself has NOT been performed** — no Sales/Purchase Register, P&L, or
Balance Sheet figures for company 1 have been fetched (the company guard correctly prevented any
attempt to ingest/compare against data from an unreachable company). Needs the owner to re-check
on their end (is company 1 genuinely showing as open/active in the TallyPrime application window
right now, or only recently closed/switched away from?) before this can proceed.

## FY2024-25 verification — RESOLVED, company 1 reopened (2026-11-05, continued)

Owner reopened company 1 (closing company 2 in the process) and asked for the FY2024-25 STEP 2
checks specifically. Re-verified the guard first: `verify_target_company()` now returns
`Permaweld Private Limited (from 1-Apr-24)`, confirmed active with zero injection needed.

**A real environment quirk found along the way (not a code bug, not acted on further than
documented here):** the default company-injection helper (`inject_current_company()`, no
override) always stamps the LAST-configured company (company 2) — which is closed right now —
so any of this app's EXISTING fetch functions that go through the normal auto-injecting path
(`tally_mcp._post_xml()`, `utils.tally_connector._post()` with its default `inject_company=True`)
would fail against Tally exactly as the owner warned ("daily sync for company 2 will be
blocked"). All of this section's own fetches instead used `_post(xml, inject_company=False)`
directly (bare — correctly resolves to whatever company is genuinely active, confirmed via the
guard) — never changed any config, never called a company-switch.

**A second, separate quirk found**: for company 1 specifically, REPORTNAME="Voucher Register" and
REPORTNAME="Day Book" (voucher-level detail reports) both return a bare, unrelated ~15-50MB "All
Masters"/Import-Data dump instead of the requested report — abandoned immediately once confirmed
(not retried further; no risk of writing anything, since only the HTTP response was ever read).
REPORTNAME="Sales Register"/"Purchase Register"/"Profit and Loss"/"Balance Sheet"/"Stock Summary"
(all month-wise/group-summary style reports, not voucher-detail) work cleanly for company 1 — this
looks like a per-company TDL/version quirk specific to detail-level reports, not something this
session's code did or can fix.

### STEP 2 — FY2024-25 (1-Apr-24 → 31-Mar-25) comparison table

| Metric | Tally's own report value | App/store value | Match? | Note |
|---|---|---|---|---|
| Sales Register total, month-wise (gross) | ₹10,12,34,249.40 (Apr ₹61,32,924.40 … Mar ₹71,12,699.00 — all 12 months) | ₹10,12,34,249.40 (store `sales_detail`, same 12 months, identical to the rupee) | ✅ EXACT | Tally's own "Sales Register" report, SVFROMDATE/TODATE scoped. |
| Sales — GST-exclusive (taxable) | Not independently re-fetched from Tally this pass (Day Book/Voucher Register broken for company 1 — no clean Tally report exposes a GST-exclusive total without voucher-level detail) | ₹8,60,61,712.40 (store, same figure already in SPOT_CHECK_SHEET.md) | N/A | Store figure not independently cross-checked against a second live Tally source this pass — flagged, not a found bug. |
| Purchase Register total, month-wise | ₹3,85,49,684.94 (Apr ₹40,85,204.29 … Mar ₹48,35,620.33; Sep = ₹0, a real zero) | ₹3,85,49,684.94 (store `purchase_detail`, same months, identical to the rupee) | ✅ EXACT | |
| P&L — Sales Accounts | ₹8,61,19,462.39 | not independently re-derivable right now (app's `calculate_pl()` always live-queries Tally via the default-company path, which is company 2 — closed; did not call it, per the owner's "don't treat the guard block as an error" note) | — | Formula-verified instead: `_real_pl_from_tally()`'s own arithmetic (gross_profit = sales + cost_of_sales; net_profit = gross_profit + indirect_income + indirect_expenses + tax_expenses) reproduced BY HAND against Tally's own category totals below — same result either way. |
| P&L — Cost of Sales (Opening Stock ₹1,00,58,774.69 + Purchases ₹4,14,54,502.85 + Direct Expenses ₹13,26,644.82 − Closing Stock ₹1,12,65,532.69) | −₹4,15,74,389.67 | — | — | |
| P&L — Gross Profit | ₹4,45,45,072.72 | — | — | = Sales + Cost of Sales |
| P&L — Indirect Income | ₹35,47,937.48 | — | — | |
| P&L — Indirect Expenses | −₹4,40,79,337.94 | — | — | |
| P&L — Tax Expenses | −₹12,63,100.00 | — | — | |
| P&L — Net Profit | ₹27,50,572.26 | — | — | = Gross Profit + Indirect Income + Indirect Expenses + Tax Expenses |
| Balance Sheet — Sundry Debtors (as of 31-Mar-25) | ₹1,29,56,351.80 | NOT_AVAILABLE | N/A | `ledger_outstanding`'s `$ClosingBalance` has no date-scoping at all (confirmed earlier this session) — the app has no way to show a historical period-end Debtors/Creditors figure for ANY date, not specific to this period. Architectural limitation, not a bug to fix. |
| Balance Sheet — Sundry Creditors (as of 31-Mar-25) | ₹3,00,819.89 | NOT_AVAILABLE | N/A | Same reason. |
| Stock Summary — closing value (as of 31-Mar-25, plain "Stock Summary" report) | ₹23,83,388.38 (5 stock groups: CTRL blank, Finalloy ₹13,080, MAGNA ₹9,56,152.69, OMEGA ₹18,87,349.84, TLV Traps −₹4,73,194.15 [sign reversed vs the others — noted, not investigated further]) | NOT_AVAILABLE | N/A | Same date-scoping limitation as above (`stock_item_current` has no history). |

**A real finding, flagged for the accountant (not a code bug — nothing in the app computes or
displays this comparison today):** the plain "Stock Summary" report's closing value (₹23,83,388.38)
and the P&L's own "Closing Stock" line for the identical date (₹1,12,65,532.69, matching the
Balance Sheet's own Closing Stock line exactly) disagree by about ₹88,82,144.31. Unlike the
FY2026-27 YTD case, this is NOT the "today substitution" bug (confirmed: this query's SVTODATE,
31-Mar-2025, is nowhere near today's real date, 2026-11-05, and Opening Stock ₹1,00,58,774.69 ≠
Closing Stock ₹1,12,65,532.69 here — genuinely different values, exactly as a real period-end
figure should be). More likely explanation: company 1's P&L "Closing Stock" may be a manually
booked journal-entry valuation (common when Tally's inventory module tracks only a subset of
real stock), while the Stock Summary report only sees whatever IS tracked as formal stock items
under 5 named groups — a bookkeeping-practice question, not something this session's code can
resolve. Documented, not acted on further, per the owner's established "label for accountant
review" pattern.

**No code fixes were needed or made for FY2024-25** — every metric where an app/store value was
actually available (Sales Register, Purchase Register) matched Tally's own report exactly. The
metrics with no app value at all (Debtors/Creditors/Stock-as-of-a-past-date) are an existing,
already-documented architectural limitation (no date-scoping on `ledger_outstanding`/
`stock_item_current`), not something newly found or newly broken.

## Step 3 — profit explanation, provisional labeling, dashboard (2026-11-05)

Per owner decision: fold the Closing-Stock date-scoping finding into STEP 3 as a separate,
clearly-labeled annotation rather than digging further into the Tally-side report quirk itself.

1. **P&L shown as-is, labeled "Provisional"** — already true (`_real_pl_from_tally()` has always
   set `"status": "PROVISIONAL"`); re-verified live, unchanged this step.
2. **New, separate explanation block** — `smart_accounts.py::_stock_movement_note(from_date,
   to_date)` (new) computes stock-in-hand value at the start of the current fiscal year (via
   Tally's own plain "Stock Summary" report — the one confirmed correctly date-scoped, NOT the
   Balance Sheet's "Closing Stock" line) vs the period's own end date, and returns the difference
   with an explicit `"label": "FOR ACCOUNTANT REVIEW — not an official profit figure"`. Wired into
   `_real_pl_from_tally()`'s return dict as `"stock_movement_note"` — never merged into
   `net_profit` or any other P&L total. Live result today: stock fell ₹1,81,29,429.20 (31-Mar-26)
   → ₹54,33,694.46 (today) = ₹1,26,95,734.74, not reflected in Tally's own YTD P&L.
3. **Net profit OFF the MD dashboard** — checked: the MD dashboard page (`next-app/app/
   (dashboard)/dashboard/page.tsx`) and its backend route (`fastapi_service/routers/overview.py`)
   reference no profit/net_profit field at all. `net_profit` is only ever exposed via the
   dedicated `/pl` page and JARVIS's `get_financial_summary` tool — both now correctly carry the
   PROVISIONAL status. **Already compliant — no code change needed here.**
4. **JARVIS says "provisional" + reason**:
   - `agent_core/agents/financial_agent.py::_estimated_capability()` — now branches on
     `pl["status"]`: `"PROVISIONAL"` (real Tally P&L, not yet confirmed) returns `"data_quality":
     "provisional"` with a caveat built from `stock_movement_note`'s own explanation, instead of
     the old, now-wrong "estimated — fixed percentage of revenue" caveat (which only still applies
     to the genuine old heuristic fallback, `"ESTIMATED_FALLBACK"`). `profit_analysis` also now
     passes `stock_movement_note` straight through.
   - `agent_core/llm/system_prompt.py` — added an explicit instruction: on seeing `"status":
     "PROVISIONAL"` or `"data_quality": "provisional"` on any P&L/profit result, JARVIS must say
     plainly that the figure is provisional/not accountant-confirmed, and summarize
     `stock_movement_note`'s own note when present — never state net profit as settled fact.
   - Verified live end-to-end: `FinancialAgent().execute(...)["profit_analysis"]` returns
     `data_quality: "provisional"` with the full caveat text and the `stock_movement_note` object.
5. **SPOT_CHECK_SHEET.md** — added Section 10, "Open questions for the accountant": Q1 is the
   Closing Stock/profit-overstatement question with the 4 key figures; Q2 is the Purchase
   Register vs P&L "Purchase Accounts" gap, both periods, side by side (no further digging, per
   instruction).

Commit: see below. Tests: new `tests/test_phase_v3_stock_movement_note.py` (6 tests, all pass);
updated `tests/test_phase2_agents.py::test_estimated_capabilities_are_labeled` (the real,
expected status is now "provisional" not "estimated" for real Tally data — same invariant, just
no longer mislabeled).

## Company 2 reopened; Stock value — corrected to Stock Summary (2026-11-05, continued)

Owner reopened company 2 ("Permaweld Private Limited 2025-2026"), closing company 1. Guard
re-verified: `verify_target_company()` returns company 2, active with zero injection needed.

**Daily sync verified working**: ran the real `run_scheduled_ingestion()` (the exact function the
scheduler calls) — append-only, safe, same as its normal daily run. Result: `status:
PARTIAL_ERROR`, `records_fetched: 2795`, `records_added: 0`, `duplicates_skipped: 2795` (already
up to date — nothing genuinely new since the last successful sync), one isolated error:
`journal_detail: ReadTimeout (...timeout=120)`. **The company guard itself passed** — this did
NOT return `COMPANY_MISMATCH` (which would mean the guard rejected the run); the one real issue is
a single voucher-type's detail fetch (`journal_detail`) timing out at 120s. Retried once more
directly (`run_detail_ingestion()` alone, ~243s total run time) to check if it was transient — it
is NOT: `journal_detail` timed out again at the same 120s mark both times. A real, persistent
issue with that one voucher type's detail fetch specifically (likely needs a longer timeout for
however many journal vouchers/lines this period has, or Tally is genuinely slow to build that
particular report) — flagged here, not investigated or fixed further: out of scope for this task
(guard + stock-value verification), and not something "Do not start Part 3" should be read to
include. The guard/sync mechanism itself is confirmed working correctly for company 2.

**Stock value fix — the gap flagged by the owner.** Earlier in STEP 2 (commit `cdc3983`), stock
value was made "authoritative" by sourcing it from the Balance Sheet's own "Closing Stock" line —
at the time, this looked like the same, already-proven-correct pattern used for Sundry Debtors/
Creditors. STEP 3's own investigation (a few turns later, same session) then found that SPECIFIC
line is not actually date-scoped — it returns the SAME value regardless of the requested period
end. That finding got folded into the P&L explanation block correctly, but the STOCK VALUE fix
from commit `cdc3983` was never gone back and corrected — it was still quietly using the broken
Balance Sheet line for the dashboard/`/stock`/JARVIS figure (₹1,81,79,262.38) instead of Tally's
own correctly-date-scoped Stock Summary report (₹54,33,694.46 as of today/9-Oct-2026). Owner
caught this gap and asked for it to be fixed now.

**Fixed in 3 places, all now sourcing the identical figure from `tally_mcp.
get_stock_summary_total_value()`** (added in STEP 3 for the `stock_movement_note`, reused here —
no new Tally fetch logic written):
- `agent_core/agents/_shared_inventory_data.py::_tally_closing_stock_group_total()` — swapped
  from `get_balance_sheet_group_totals()["Closing Stock"]` to `get_stock_summary_total_value()`.
  Feeds JARVIS via `InventoryAgent`.
- `utils/stock_loader.py::get_stock_summary()` — new `_tally_authoritative_stock_value()` helper,
  same pattern; `total_value` now tries this first, falls back to the item-level sum only if the
  report call fails. Feeds the dashboard and `/stock` (`fastapi_service/routers/overview.py` and
  `stock.py`, both already read this one shared function's whole return dict — no router change
  needed). Added `value_source`/`item_level_sum`/`reconciliation_diff` fields, same convention as
  the outstanding/stock-value work earlier in STEP 2.
- `smart_accounts.py::_stock_movement_note()` (STEP 3) was already correct — built fresh with the
  right function from the start, not touched again.

**Verified live, end to end, after a FastAPI restart**: `load_stock_value_from_tally()` and
`get_stock_summary()` both now return `total_value = 5433694.46` (₹54,33,694.46) — exact match to
Tally's own Stock Summary report, and to the figure the owner named.

**SPOT_CHECK_SHEET.md Section 6** — added a superseded-note pointing at the corrected figure (the
old ₹93,78,258.66 was an even earlier item-level rebuild, predating even the Balance-Sheet-based
attempt).

Commit: see below. Tests: new `tests/test_phase_v3_stock_summary_authoritative_value.py` (4
tests); updated `tests/test_phase_v3_stock_authoritative_total.py` (source label renamed from
"tally_balance_sheet_group" to "tally_stock_summary" — same test, corrected expectation).
