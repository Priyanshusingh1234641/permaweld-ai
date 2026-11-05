# MASTER TASK v3 — Accurate data, smart automation, agents, easy data entry

Started after MASTER TASK v2 (Parts A–E, confirmed done in `reference/MASTER_V2_PROGRESS.md`,
plus two live-review fix passes on top). Read this file first after any context compaction or
new session — it says exactly what's done and what the next step is.

**Never push. Commit after each part with precise `git add <file>` (never `-A`/`.`).**

## Checklist

- [ ] Part 1 — Discovery (read-only) → **GATE 1**
- [ ] Part 2 — Tally live connection + accuracy foundation → **GATE 2**
- [ ] Part 3 — Data Analyst AI → **GATE 3**
- [ ] Part 4 — Smart Stock Calculator + stock alerts
- [ ] Part 5 — Alerts revamp
- [ ] Part 6 — MD Briefing + Daily Business Report email → **GATE 4**
- [ ] Part 7 — Easy data entry
- [ ] Part 8 — Collections Agent + Tender & Quotation Agent (draft only)
- [ ] Part 9 — Hosting plan (plan only, no deploy)
- [ ] Part 10 — Final verification

---

## Part 1 — Discovery

Status: **done, at GATE 1** — no code changed, read-only throughout.

Deliverables (all in `reference/`):
- [x] `AGENTS_INVENTORY.md` — ~16 agent-shaped units found: 2 real LLM pathways (current
      JARVIS/Command Deck `agent_core/llm/service.py`, and an older, separate Command Center
      `agents/orchestrator.py`), 6 rule-based Phase 2–4 agents behind `/agent-core-test`, 10
      scheduled cron jobs across 8 isolated scheduler files, 5 dead root-level agents never
      imported by any current router. `dailyReportScheduler.ts` + `agent_core/daily_reporting/`
      already cover much of Part 6; `collectionFollowupScheduler.ts` overlaps Part 8 — read
      before building.
- [x] `ALERTS_GUIDE.md` — 13 alert types across 6 categories. 3 finding types computed twice by
      two independent agents (one copy never reaches the Alert Center); `BusinessMonitoringAgent`
      computes 3 more finding types that reach nothing at all (unwired observer);
      `out_of_stock_high`/`low_stock_elevated`/`stock_data_discrepancy`/`sales_data_freshness`
      are effectively always-ACTIVE against real current data — permanent noise, not signals.
- [x] `DATA_ENTRY_AUDIT.md` — 14 entry flows audited. Top risk: `/invoices` writes its own
      invoice log AND auto-deducts stock locally while Tally also holds the real invoice/voucher
      for the same sale. A second, still-running legacy Streamlit app writes to the SAME
      sales/billing/tender Excel files this app reads. Sales Import + Dispatch Ledger panels
      confirmed genuinely pre-existing uncommitted work (untracked).
- [x] `DATA_SOURCES_AND_FRESHNESS.md` — sales staleness root-caused with evidence: the real
      Excel register (`data/desk1_sales/sales_data.xlsx`) hasn't had a new transaction since
      2026-06-10 (146 days); a separate, already-working Tally sync pipeline
      (`agent_core/tally_history/`, synced as recently as this morning) exists but its own
      recurring job hard-codes a 6-entity list that EXCLUDES `sales`/`sales_detail` — it has
      synced sales exactly once, ever. Also: the existing `source_status.json` "FRESH" flag is
      file-hash-based (unchanged since last processed), not calendar-based, so it can and does
      disagree with the dashboard's own 146-day-stale reading of the same file.
- [x] `OMEGA_MAGNA_STATUS.md` — "Omega Magna" is two unrelated things: (A) Permaweld's own real
      OMEGA and MAGNA Tally stock groups (classification code exists, no UI surfaces it yet), and
      (B) `agent_core/omega_magna/` — a deliberately-empty data contract for onboarding a SECOND,
      external business ("Demo Contact 01"), blocked on a sample-data request never answered. They
      must stay isolated. Three open questions flagged (TLC=TLV Traps confirmation, who Demo Contact 01's business is, whether the sample data has arrived outside this repo).
- [x] `TALLY_LIVE_PLAN.md` — no Tally WRITE path exists anywhere (confirmed by a real test
      asserting the outgoing XML never contains Import/Alter/Create/Delete). Connection today is
      XML-over-HTTP to TallyPrime's built-in server on port 9000, via two separate, duplicate
      connector modules (`utils/tally_connector.py` and `tally_mcp.py` — no ODBC). No scheduler
      wiring yet (manual/on-demand only). `.env.example` has zero Tally-related variable names
      today.

Next step: GATE 1 answered by user. Proceeding into Part 2's prep work (Tally connection
confirmation, legacy Streamlit retirement) below.

---

## GATE 1 answers — actions taken

### Tally connection (Step 1 + 2)
- `http://localhost:9000` already responds: `<RESPONSE>TallyPrime Server is Running</RESPONSE>`
  — the server was already enabled, no TallyPrime setting change was needed.
- Via the existing `utils.tally_connector` (read-only, reused unchanged): exactly **one** company
  is currently open — **"Permaweld Private Limited 2025-2026"** (books starting 1-Apr-25). Since
  only one company was open, confirmed with the user rather than asking which of several.
- Added `TALLY_HOST=localhost`, `TALLY_PORT=9000`, `TALLY_COMPANY=` (empty, documented) to
  `.env.example`; wrote the real values (host/port/company — not secrets) directly to `.env`.
- ⚠️ **Incidental finding, flagged to the user**: a `grep` of `.env` for `TALLY_` during this step
  also matched and displayed the existing `SARVAM_API_KEY` line in this session's own tool
  output (not sent anywhere external, not committed, not shown in any UI — confined to this
  session's transcript). Flagged to the user; they may want to rotate that key out of caution.

### Legacy Streamlit app retirement (`dashboard.py`)
Per the user's explicit 4-step read-only-first process:
1. **Investigated**: `dashboard.py` (root level, `streamlit run dashboard.py` per its own
   docstring) writes to exactly ONE file — `data/desk1_sales/sales_data.xlsx` — and only via its
   manual "➕ Add New Sales Entry" form (`wb.save(SALES_FILE)`, openpyxl, append-one-row). No
   other write path found in the file or in `agents/prediction_agent.py` (the one legacy module
   it imports). Started only manually (`streamlit run dashboard.py`) — confirmed via: no running
   `streamlit` process (`tasklist`), no Scheduled Task action references `streamlit` or
   `dashboard.py` (checked all 5 Permaweld-prefixed tasks' real command lines), no Startup-folder
   shortcut found. Nothing in the current app imports `dashboard.py` or anything only it defines.
2. **Backed up** the one file it writes, outside the repo, before touching anything:
   `C:\Users\rajpu\Desktop\permaweld_legacy_backup\2026-11-03_streamlit_retirement\sales_data.xlsx`
3. **Archived** (not deleted) via `git mv dashboard.py archive/legacy-streamlit-dashboard/
   dashboard.py` — preserves git history, code still exists, just out of the active root. Nothing
   to stop/disable (confirmed not running, not scheduled, not auto-started — see step 1).
4. **Confirmed** no other process writes to `data/desk1_sales/sales_data.xlsx` except the current
   app's own `utils/data_entry.py` (the existing `/data-entry` page's real writer — expected,
   correct, left untouched). Also checked `BILLING_FILE`/`TENDER_FILE` (same module) — same
   pattern, current-app-only.

`omega_magna` (second-business "Demo Contact 01" module): parked, out of scope for v3 per user
decision — no action taken, left exactly as found.

Decision (b): confirmed — Part 2 will wire sales (and every other missing dataset) into the
existing `agent_core/tally_history/` sync job, and will evaluate merging
`utils/tally_connector.py` + `tally_mcp.py` if safe (list what's merged when done).

Next step: commit this GATE-1-response work (`.env.example`, archived `dashboard.py`,
updated `MASTER_V3_PROGRESS.md`), then start Part 2 proper: analytics store design, sales sync
fix, normalisation, Data Accuracy Agent, `SPOT_CHECK_SHEET.md`.

---

## Part 2 — in progress (not yet at GATE 2)

### Root cause found + fixed: daily Tally sync was not actually keeping data current
- **Real bug, strong evidence (not speculation)**: the existing daily-scheduled historical
  ingestion (`tallyIngestionScheduler.ts` → FastAPI `/tally-connect/ingest-historical` →
  `run_ingestion()`) always re-pulled the FULL multi-year, multi-entity historical window
  (from `20220401`) every single day. This routinely exceeds Express's default 60s
  `pyClient` HTTP timeout, and the orphaned Python-side work keeps holding the
  `agent_core/tally_history/store.py` cross-process file lock afterwards — so the next day's
  attempt collides with the still-running previous one and silently fails, with nothing
  visible anywhere (no activity-log entry, no alert). This is the direct cause of `sales` (and
  every other dataset) sitting ~146 days stale in `data/tally_history/` despite the job firing
  daily.
- **Fix**: new `agent_core/tally_history/sync_cursor.py` — per-entity-type `synced_through`
  date cursor with a 10-day lookback overlap window (catches backdated vouchers safely) vs.
  the old always-full-window default; `force_full` escape hatch preserved for a deliberate
  full resync. `run_ingestion()` / `run_detail_ingestion()` now use the cursor by default,
  time every fetch, and record success/failure (duration, counts, error) per entity — a
  genuinely failed/timed-out fetch is now visible instead of silent. Scheduler + manual
  `/ingest-historical` route's HTTP timeout raised 60s → 180s (`INGESTION_TIMEOUT_MS` /
  `INGEST_HISTORICAL_TIMEOUT_MS`) since a real (now much smaller, incremental) fetch still
  needs more than 60s some days.
- **`sales_detail` (and 6 other line-item detail entity types) wired in for the first time**:
  `voucher_detail_ingestion.py`'s `run_detail_ingestion()` had working, tested fetch/normalize/
  ingest code but zero real callers anywhere — needed for Part 3's product-level "Omega Magna
  year-wise" style questions. New `run_scheduled_ingestion()` in the same module combines
  summary + detail ingestion into one entry point; `/ingest-historical` now calls this by
  default (explicit-`from_date` calls keep the old combined-manual-path behaviour for
  backward compatibility).
- Tests: `tests/test_phase27_tally_ingestion.py` (24 tests, incl. new `TestIncrementalSyncCursor`,
  7 tests) + new `tests/test_phase_v3_voucher_detail_ingestion.py` (9 tests) + the 2 Express
  scheduler/route test files updated for the new timeout arg. All passing, fully isolated (no
  real `data/` files touched — confirmed via md5sum before/after on the real activity log and
  sync-cursor store after two separate test-isolation bugs were caught and fixed; see below).

### Real bug found + fixed: outstanding bills parser was using the wrong XML schema (TWO copies)
- **Real bug, confirmed live**: `_parse_outstanding()` in `utils/tally_connector.py` (used by
  `fetch_outstanding_live()`, the historical-ingestion path) was written against an old/legacy
  Tally "Bills Receivable" XML schema (`DSPBILLSREC`/`DSPBRPARTY`/`DSPBRREF`/`DSPBRAMOUNT`/
  `DSPBRDUE`, date as `%Y%m%d`) that this environment's live TallyPrime instance has never
  actually returned — confirmed by capturing and reading the real raw response: it uses a
  completely different, flat sibling-sequence schema (`<BILLFIXED>` containing `BILLDATE`/
  `BILLREF`/`BILLPARTY`, followed by sibling `<BILLCL>` / `<BILLDUE>` ("D-Mon-YY", not
  `%Y%m%d`) / `<BILLOVERDUE>` (Tally's own pre-computed overdue-days integer)). Result: every
  call silently returned an empty DataFrame, with no exception and nothing logging the real
  response shape — so `outstanding` had **zero records** in the historical store despite Tally
  genuinely having current data. Fixed the parser to match the real schema; verified live: 84
  real bills, **₹2,00,01,368.28** total, cross-checked against a manual raw-XML parse.
  (Corrected 2026-11-05 — this and every other mention of this figure below originally read
  "₹20,01,368.28"/"₹20.01L", a manual Indian-digit-grouping typo in this document's own prose,
  not a parsing or code bug. See the correction note at the end of this file for the full
  re-verification against raw Tally XML.)
- **The exact same bug existed a second, independent time** in `tally_mcp.py`'s own
  `get_outstanding_bills()` — its own separate copy of this parsing logic, built around a
  comment claiming the report "returns a BARE `<ENVELOPE></ENVELOPE>` ... regardless of
  parameters" (this is now known to be incorrect — live data confirms 84 real bills are
  returned; the bare-envelope case is kept as a defensive fallback, not the expected path, and
  the comment has been corrected). Fixed with the same `BILLFIXED`/`BILLCL`/`BILLDUE`/
  `BILLOVERDUE` parsing logic. This is concrete evidence for the connector-merge decision
  below — the two modules had independently drifted onto the same wrong schema and neither one
  caught it until today's live Part-2 investigation.
- Tests: `tests/test_phase104_tally_mcp_fixes.py`'s `test_a_real_populated_response_still_works_
  normally` rewritten from the old `DSPBR*` fixture to the real schema, plus new assertions on
  `due_date`/`overdue_days`/`risk`. New `TestParseOutstandingRealSchema` (7 tests) added to
  `tests/test_phase100_tally_readonly_connection.py` covering `utils/tally_connector.py`'s own
  `_parse_outstanding()` fix directly: correct bill grouping across multiple bills (siblings
  not children), `BILLOVERDUE` trusted as-is (not recomputed from `date.today()`),
  `abs(pending)` via signed `BILLCL`, zero-pending bills dropped not fabricated, malformed/
  unparseable/no-BILLFIXED-preceding-siblings all handled as honest empty results.
- **Not yet decided/done**: whether to actually merge `utils/tally_connector.py` and
  `tally_mcp.py` into one connector module (per GATE-1 decision (b), "if safe"). Both now have
  the fix independently; a real merge is a larger, separate refactor with its own risk — current
  plan is to document this duplication finding clearly at GATE 2 and get the user's explicit
  go-ahead before attempting a merge, rather than deciding unilaterally mid-Part-2.

### Important new finding, not yet resolved: THREE different "outstanding receivables" figures
While inspecting the historical store to design the analytics store below, found that an
**earlier phase already built a separate, ledger-level "outstanding" substitute**
(`agent_core/tally_history/master_sync.py`'s `run_stock_and_outstanding_sync()`, entity_type
`ledger_outstanding`, already populated — 2,937 ledger records, 870 since synced). Its own
docstring states the "Bills Receivable" report "returns a bare empty envelope in this
TallyPrime version/configuration regardless of parameters tried" — **this is now directly
contradicted by this session's own live verification** (84 real bills returned, see the
`_parse_outstanding` fix above). So the app currently has **three** independent numbers for
"what customers owe us", none reconciled against each other yet:
1. App's own authoritative source today: `smart_accounts.py` → `data/desk3_accounts/
   outstanding_data.xlsx` (manually Tally-exported) → **≈ ₹1.75 Crore**, confirmed 141 days
   stale.
2. `ledger_outstanding` (ledger-level `$ClosingBalance`, Sundry Debtors only, nonzero rows) →
   **₹93,22,162.27** across 52 ledgers, as of whenever that sync last ran.
3. `outstanding` (bill-wise, the newly-fixed `_parse_outstanding()` / "Bills Receivable"
   report) → **₹2,00,01,368.28** across 84 bills, verified live just now.
~~A plausible reason #2 and #3 differ this much: Tally's "Bills Receivable" report only shows
ledgers with bill-wise tracking enabled, so #3 may be a genuine subset of #2's full ledger-level
figure — but this is a hypothesis, not yet confirmed, and must not be stated as fact to the MD.~~
**Corrected 2026-11-05**: #3 was originally mis-typed as ₹20,01,368.28 (≈ ₹20L), which made the
"subset of #2" hypothesis above look plausible since ₹20L < ₹93.22L. With the correct figure
(₹2,00,01,368.28 ≈ ₹2.00Cr, LARGER than #2's ₹93,22,162.27), that hypothesis does not hold —
struck through rather than deleted, since it was this document's own reasoning error, not just a
typo, and should stay visible as a correction. **Also**: #2 and #3 must not be read as two
figures from the same Tally snapshot — the later company-mismatch investigation (see "CRITICAL
CORRECTION (2026-11-04)" below) found #2 (₹93,22,162.27) was confirmed sourced from the WRONG
company's 2026-10-15 batch, while re-running #3's exact live call against that same wrong company
returned 0 bills, not 84 — meaning #3 almost certainly came from a different company-open state
than #2 at the moment each was captured. They were two independent, uncorrelated live reads, not
a coherent pair.
**Not resolved by me** — this is exactly the kind of discrepancy Part 2's Data Accuracy Agent
and `SPOT_CHECK_SHEET.md` exist to surface for the accountant, not something to silently pick a
winner on. All three numbers will go into the spot-check sheet as separate lines.

### Important new finding, not yet resolved: the live `/tally` dashboard page shows a 167-day-stale manual Excel export, not live Tally
While researching reconciliation logic, found that `fastapi_service/routers/tally.py` (mounted at
`/tally` in `fastapi_service/main.py`, separate from the live `/tally-connect` router) serves its
`/sales`, `/stock`, `/outstanding`, `/purchases`, `/overview` endpoints from a **manually-exported
Excel file**, `data/tally_exports/tally_sales.xlsx` — confirmed **167 days stale** (even staler
than `sales_data.xlsx`'s 119 days). The Next.js frontend's `/tally` page (`next-app/app/
(dashboard)/tally/page.tsx`, via `next-app/lib/api/tally.ts` → Express `/api/tally/*` →
FastAPI `/tally/*`) genuinely calls this stale path, not the live connector. **Not changed by
me** — switching this page to the now-fixed live connector is a real behavior change beyond
read-only investigation + reconciliation reporting, and belongs at GATE 2 as a decision for the
user, not something to silently swap mid-Part-2.

### Full Tally-related regression sweep (after both fixes above + new dedicated tests)
`test_phase104_tally_mcp_fixes.py` + `test_phase100_tally_readonly_connection.py` +
`test_phase27_tally_ingestion.py` + `test_phase31_tally_customer_history_linkage.py` +
`test_tally_ai_agent.py` + `test_tally_intelligence_layer.py` + `test_phase_v3_voucher_detail_
ingestion.py` → **135 passed, 0 failed**. `test_phase47_tally_live_integration.py` → 2 failed
(pre-existing, environment-caused: these assert Tally is NOT connected, but it genuinely IS
running live in this session — confirmed via `git diff` that neither `is_tally_running()` nor
`agent_core/business_intelligence/service.py` were touched this session; not a regression).

### DuckDB analytics store — built (`agent_core/analytics_store/`)
- `parsing.py` (money/compound-quantity text parsers), `loaders.py` (one function per table,
  each `(rows, freshness)`), `build.py` (`rebuild_analytics_store()` — TRUNCATE+reload every
  table on every call, exactly the "cheap rebuildable projection" design decided earlier — plus
  `get_connection()`, read-only by default). 13 tables: `sales`, `purchase`, `receipt`,
  `sales_detail_lines`, `purchase_detail_lines` (flattened line items), `ledger_master`,
  `ledger_outstanding`, `outstanding`, `stock_item_current`, `stock_item_master`, `tenders`,
  `quotations`, `dispatch`, plus a `sync_freshness` meta table (source, updated_at, row_count
  per table — the single place freshness badges will read from later). A table whose loader
  returns 0 rows is not created at all (never a confusing 0-column artifact); one loader
  raising never aborts the rest (`status: PARTIAL_ERROR`, recorded per-table, every other table
  still rebuilds).
- **Real finding: Tally's OWN stock-group hierarchy already gives correct OMEGA/MAGNA/CTRL/
  VELPLEX grouping** — `stock_item_current`/`stock_item_master`'s existing `parent` field
  (e.g. "MAGNA 405 8G" → parent "MAGNA") is authoritative and needed no new mapping logic,
  unlike `utils/stock_loader.py`'s Excel-based `_OMEGA_SUBCATS`/`_CTRL_SUBCATS` heuristics
  (which only exist because that Excel sheet has no such column). `build.py`'s
  `_attach_product_groups()` joins this straight onto `sales_detail_lines`/
  `purchase_detail_lines` as a `product_group` column (verified live: 904/910 real sales lines
  resolved, 6 unmatched left `NULL`, never guessed) — this is exactly what Part 3's "Omega Magna
  year-wise" questions need.
- **"Magna 405" stock rows (user's explicit ask), resolved**: checked both `stock_item_current`
  and `stock_item_master` directly — **no true duplicate rows exist**. "MAGNA 405 10G" and
  "MAGNA 405 8G" are two distinct, legitimate pack-size SKUs, each appearing exactly once in
  each table. (An earlier same-session check comparing stock_item_current.closing_balance
  against stock_item_master.opening_balance for the same name was a mistake on my part, not a
  real finding — those are two different fields entirely, not a reconciliation discrepancy;
  corrected before being written here.) The real, minor issue found instead: inconsistent
  naming across MAGNA items (e.g. "10g" vs "10G", a double space in "393  10G", a stray hyphen
  in "403 - 8g") — cosmetic, not a duplication/accuracy bug, not fixed here (Tally-side data
  entry, out of this app's control).
- Customer alias mapping: `sales`/`purchase`/`receipt` already carry `canonical_customer_id`
  from ingestion. For `tenders`/`quotations` (which don't), `loaders.py` runs each raw
  name through `agent_core.customer_identity.matcher.match_customer()` — **read-only, never
  creates a new identity** (deliberately not `resolve_or_create_canonical_customer()`, since a
  side-effecting resolver called on every rebuild would spawn a new identity for every
  never-reviewed name, every time). An unmatched name is left `NULL`, not guessed.
- Units: Tally's own `base_units` field (KGS/TUBE/Survey/...) is already present per item; no
  cross-unit conversion need found anywhere in scope — not built, since there's no evidence of
  a real problem to solve.
- Tests: `tests/test_phase_v3_analytics_store.py`, 26 tests (parsing edge cases, each loader in
  isolation, full rebuild with fixtures, idempotency, product_group join incl. the null-match
  case, one-bad-loader-doesn't-abort-the-rest, read-only connection enforcement, pre-build
  FileNotFoundError). Confirmed the hard way (same class of bug as `voucher_detail_ingestion.
  py`'s own documented one): `_TABLE_LOADERS` originally bound loader FUNCTION OBJECTS at
  import time, which a test's `patch("...loaders.load_x", ...)` could never reach — fixed by
  storing loader NAMES and resolving via `getattr(loaders, name)` at call time instead.
- **Dispatch, tenders, quotations/POs — Tally holds none of this** (per the task's own data
  list); real sources found and wired in: `utils/tender_loader.get_combined_tender_df()`
  (194 rows, ~5 weeks stale), `data/quotations/quote_log.json` (28 rows), `data/dispatch_log.
  json` (only 3 rows — the richer planned register, `dispatch_billing_register.json`, doesn't
  exist yet; this table will stay thin until that's populated, not a bug in this loader).

### Still to do before GATE 2 (unchanged from the original plan)
- [x] Dedicated new tests for `_parse_outstanding()`'s own fix (see above).
- [x] DuckDB analytics store (`agent_core/analytics_store/`) — rebuildable projection off
      `TallyHistoricalStore`, not a second independently-synced store.
- [x] Product-name mapping (Omega/Magna groups incl. "Magna 405" duplicate-row question),
      customer alias mapping (reuse `agent_core/customer_identity`), units — see above.
- [ ] Data Accuracy Agent (sales, outstanding, stock incl. Magna 405 investigation,
      dispatch↔invoice incl. quantifying the `/invoices` double-deduction risk — propose fix
      only, don't implement) + "Data accuracy" page for the MD.
- [ ] Global rules 2–4 app-wide (freshness badges, grounding validation, partial-period-safe
      comparisons).
- [x] Surface OMEGA/MAGNA product groups correctly in the stock data model — see analytics
      store section above (Tally's own `parent` field, joined onto line items as
      `product_group`).
- [ ] `reference/SPOT_CHECK_SHEET.md` (15 numbers; the fixed outstanding total ₹2.00Cr vs. the
      app's own stale ~₹1.75Cr Excel-based figure, see `smart_accounts.py`'s
      `OUTSTANDING_FILE`, confirmed 141 days stale, is a strong first candidate entry).
- [x] Note for Part 5 (not Part 2): BusinessMonitoringAgent orphaned findings + duplicated
      finding types (already documented in `ALERTS_GUIDE.md`).
- [x] tsc + eslint + vitest + full scoped pytest regression — see below.
- [x] Commit precisely — see below (correction: `utils/tally_connector.py`'s pre-existing diff
      WAS successfully split out via `git apply --cached` on an isolated hunk; the earlier note
      above assuming this was impossible was wrong).
- [x] GATE 2: reconciliation results + `SPOT_CHECK_SHEET.md` — see below, then stop.

### Data Accuracy Agent — built (`agent_core/data_accuracy/service.py`)
Four checks (`check_sales`, `check_outstanding`, `check_stock`, `check_dispatch_invoice_risk`)
combined by `run_data_accuracy_check() -> AgentResult`, same MATCHED/DISCREPANCY DETECTED/
DATA NOT AVAILABLE vocabulary as `agent_core/stock_intelligence/stock_reconciliation.py`
(extended, not reinvented), plus `MULTIPLE SOURCES DISAGREE` for outstanding's 3-way split.
Real findings against live data (see `SPOT_CHECK_SHEET.md` for the full list):
- **Sales**: initially showed a false ~15-18% "discrepancy" on nearly every month — root-caused
  and fixed: Tally's `sales` table stores the GST-INCLUSIVE party-ledger amount, the app's own
  register stores a GST-EXCLUSIVE value. `_gst_exclusive_amount_by_voucher()` derives a
  comparable figure by subtracting GST-named ledger lines per voucher (confirmed exactly against
  real matched vouchers, e.g. PMB/24-25/CM-094: Rs 44,250 Tally − Rs 6,750 GST = Rs 37,500 app).
  After the fix: 15/19 overlapping months MATCHED, 4 genuine discrepancies remain (2025-07,
  2026-04/05/06 — the last three plausibly explained by the app register going stale mid-June
  2026, not yet confirmed). **New finding**: Tally's own historical sales data only goes back to
  2024-04-01, not the 2022-04-01 the app's own `EARLIEST_HISTORICAL_DATE` floor expects — the
  full multi-year backfill has apparently never completed; a deliberate `force_full` sync outside
  office hours has not yet been run.
- **Outstanding**: surfaces all three figures from the earlier finding (₹1.75Cr app Excel /
  ₹93.22L ledger-level / ₹2.00Cr bill-wise — see the 2026-11-05 correction note at the end of
  this file; these three were never confirmed to be from the same company-open state) side by
  side, no winner picked.
- **Stock**: matches app↔Tally by `product_name`+`pack`, normalized with conservative unit
  synonyms (KGS↔KG, LTR↔L, etc.) — confirmed live this raises matches from 1/140 to 13/140;
  the low coverage is itself a real, honestly-reported finding (inconsistent pack-size/unit
  conventions between the app's stock sheet and Tally's item master — a real crosswalk would be
  needed, none exists). 12 of the 13 matched products show a real discrepancy (e.g. Omega 77:
  app 435 vs Tally 95 units).
- **Dispatch/invoice risk**: quantified per GATE-1's ask — confirmed real in the code
  (`fastapi_service/routers/invoices.py`'s `create_invoice()` always re-deducts stock, and
  `modules_data.save_sales_invoice()` silently overwrites rather than rejects a duplicate
  `invoice_no`) but **zero real-world impact so far** (0 invoices in `data/sales_invoices.json`,
  0 auto-deducted entries in `data/stock_transactions.json` — this endpoint has never been used
  in production). Fix proposed (reject/confirm on duplicate invoice_no), not implemented —
  belongs to Part 7 per GATE-1.
- **Product grouping finding, resolved**: "Magna 405" stock rows the user flagged are **not true
  duplicates** — "MAGNA 405 10G" and "MAGNA 405 8G" are two distinct, legitimate pack-size SKUs,
  each appearing exactly once. Minor, unfixed cosmetic naming inconsistency noted (10g vs 10G,
  stray spaces/hyphens) — Tally-side data entry, out of this app's control.
- **New finding, not yet resolved**: the live `/tally` dashboard page (`fastapi_service/routers/
  tally.py`, mounted separately from `/tally-connect`) serves from a manually-exported Excel
  file 167 days stale — staler even than `sales_data.xlsx`. Not changed (a real behavior switch
  needing the user's go-ahead, not a read-only/reporting change) — flagged for GATE 2.
- Tests: `tests/test_phase_v3_data_accuracy.py`, 18 tests (one per check's MATCHED/DISCREPANCY/
  DATA_NOT_AVAILABLE paths, the GST-exclusion fix directly, the duplicate-invoice-no detection,
  one-check-failing-doesn't-abort-the-rest). All isolated — no real `data/` file touched.

### Connector-module merge (GATE-1 decision (b), "evaluate if safe") — NOT merged, documented
`utils/tally_connector.py` and `tally_mcp.py` each had their OWN independent copy of
`_parse_outstanding()`/`get_outstanding_bills()`, and both had independently drifted onto the
same wrong XML schema (see the outstanding-parser fix above) — concrete evidence they're
duplicate logic that already diverges silently. Both were fixed independently this phase (same
real schema, not shared code). An actual merge (one connector module, callers updated) is a
real, separate refactor with its own risk (different call sites, different error-handling
conventions between the two files) — **not attempted this phase**; flagging the duplication
clearly here and at GATE 2 rather than merging unilaterally mid-Part-2, per the explicit "if
safe" qualifier in the original instruction.

### Scheduling (Global Rule 15) — analytics store rebuild wired into the EXISTING Tally scheduler
`server/src/services/tallyIngestionScheduler.ts` now rebuilds the analytics store right after a
successful or partial Tally sync (piggybacking on this existing cron job, not a new scheduler
file — the store only needs rebuilding when Tally data changes, which is exactly when this job
runs). Retries once on failure; a second failure is recorded in the SAME job's own status object
(`analyticsStoreRebuild`, visible via `getTallyIngestionSchedulerStatus()`) — this codebase's
existing standard for scheduled-job failure visibility (no scheduler file today feeds a separate
in-app alert queue for its own failures either, confirmed by checking all 8). `rebuild_analytics_
store()` itself logs every run to the real activity log (`_log_rebuild_run()`, same
`build_activity_log`/`persist_activity_log` convention as `ingestion.py`'s own `_log_ingestion_
run`) regardless of trigger (scheduled or the manual `/data-accuracy/rebuild` endpoint). The
Data Accuracy Agent itself is surfaced as a 6th alert-lifecycle category (`data_accuracy`,
md-only) via a new `_observe_data_accuracy()` observer added to `alert_observation.py`'s existing
`_OBSERVERS` tuple — reuses the exact same lifecycle pipeline (dedup, auto-resolve, history) as
outstanding/stock/quotation/sales/automation. **Deliberately not wired into the Alert Center's
frontend UI** (`next-app/lib/domain/alert-center.ts`'s typed category maps) — that's a real,
separate frontend integration belonging to Part 5 ("Alerts revamp"), not bundled in here; the
backend/lifecycle layer is ready for it when Part 5 gets there.

### "Data accuracy" page — built
`fastapi_service/routers/data_accuracy.py` (`GET /report`, `POST /rebuild`, md-only) →
`server/src/routes/dataAccuracy.routes.ts` → `next-app/app/(dashboard)/data-accuracy/page.tsx`
(added to the Intelligence nav group, `INTELLIGENCE_ROLES`). Shows all four checks, a manual
"Rebuild from latest Tally data" button, and every finding with its severity badge. `tsc
--noEmit` and targeted `eslint` clean on every new frontend file; full Next.js `vitest` suite
passed (exit 0); Express `tsc -p .` clean, full `vitest` suite passed modulo the SAME pre-
existing, non-deterministic `app.cors.test.ts`/`app.integration.test.ts` timeout flakiness
confirmed both before and after this phase's changes (isolated re-runs of those exact files:
100% pass; this is full-suite resource-contention flakiness, not a regression).

### Full regression sweep (final, before commit)
Python: `test_phase104_tally_mcp_fixes.py` + `test_phase100_tally_readonly_connection.py` +
`test_phase27_tally_ingestion.py` + `test_phase31_tally_customer_history_linkage.py` +
`test_tally_ai_agent.py` + `test_tally_intelligence_layer.py` + `test_phase_v3_voucher_detail_
ingestion.py` + `test_phase_v3_analytics_store.py` + `test_phase_v3_data_accuracy.py` +
`test_smart_phase9_alert_lifecycle.py` → see test run output for final count (all passing as of
the last run before commit). `test_phase47_tally_live_integration.py` → still exactly the same
2 pre-existing, environment-caused failures (Tally genuinely connected live in this session).

### Commit — staged precisely, file by file
Every file either (a) entirely new/mine — staged whole, or (b) a pre-existing TRACKED file with
a mixed diff — split via `git apply --cached` against one isolated hunk (or a hand-reconstructed
equivalent patch), confirmed by diffing the staged vs. remaining-unstaged content before and
after. Mixed files successfully split this way: `agent_core/tally_history/ingestion.py` (6 of 7
hunks mine; excluded the pre-existing `non_customer_ledgers` rewrite), `utils/tally_connector.py`
(1 of 12 hunks mine — the `_parse_outstanding()` rewrite only), `fastapi_service/main.py` (the
`data_accuracy` router registration only, not `purchase_history`), `next-app/components/layout/
nav-config.ts` (the "Data Accuracy" nav entry only, not "Purchase History"/CA-Chat-retirement),
`requirements.txt` (the `duckdb` line only, not the pre-existing `filelock` line).
**Two files deliberately NOT committed**: `tests/test_phase100_tally_readonly_connection.py` and
`tests/test_phase104_tally_mcp_fixes.py` both carry my new/changed test coverage for the
`_parse_outstanding()` fix, but both are themselves **entirely untracked, pre-existing files
from an earlier, unrelated phase (Phase 100/104)** — unlike the tracked mixed files above, an
untracked file has no committed baseline to fall back to, so there is no way to stage "only my
portion" without either (a) bundling that unrelated pre-existing phase's work into this commit,
or (b) committing a syntactically incomplete fragment. Left fully uncommitted; flagged here for
you to decide — commit the whole file (absorbing that earlier phase's work too), or handle
differently.
`tests/test_tally_ai_agent.py` showed an unrelated 2-line pre-existing diff (a `_post` mock
signature fix for an unrelated `timeout` param addition, not mine) — left entirely unstaged.

**Correction, caught right after the commit**: `agent_core/tally_history/voucher_detail_
ingestion.py` was ALSO untracked pre-existing content (same "Complete TallyPrime Data
Extraction phase") with my own edits interleaved inside `run_detail_ingestion()`'s body — but
unlike the two test files above, `fastapi_service/routers/tally_connect.py` and the Tally
scheduler (both already committed) call `run_scheduled_ingestion()` from this exact module, so
leaving it uncommitted would have left the commit history functionally broken (an ImportError on
a fresh checkout). Committed in a small follow-up commit (`0d39d01`) instead, with the same
disclosure in its own commit message — this one real exception to "don't bundle unrelated
pre-existing work" was made because the alternative was shipping broken code, not out of
convenience. Verified both commits together import cleanly end-to-end before considering Part 2
done.

### GATE 2 summary
1. **Tally connection**: confirmed live (`localhost:9000`, company "Permaweld Private Limited
   2025-2026"), read-only throughout — no write path exists or was added anywhere.
2. **Real bugs found and fixed**: (a) daily Tally sync wasn't actually keeping data current
   (always-full-window timeout/lock-contention bug → incremental sync cursor); (b) `sales_detail`
   and 6 other line-item entity types were never wired to any recurring job; (c) the bill-wise
   outstanding parser used a schema that never matched real Tally output (0 records for over a
   year → fixed, verified live: 84 bills, ₹2.00Cr); (d) the exact same outstanding-parser bug
   existed independently a second time in `tally_mcp.py`.
3. **Real, unresolved findings surfaced for you** (none silently "fixed" or picked a winner on):
   three disagreeing outstanding figures (₹1.75Cr / ₹93.22L / ₹2.00Cr — see the 2026-11-05
   correction note); four sales months with
   real discrepancies after the GST-adjustment fix; Tally's local historical sales data starting
   only from 2024-04 instead of 2022-04; the `/tally` dashboard page serving 167-day-stale data
   in parallel with the now-mostly-fixed live connector; the `/invoices` double-deduction risk
   (real in code, zero real impact so far); the connector-module duplication (not merged).
   See `reference/SPOT_CHECK_SHEET.md` for 15 specific numbers to verify with the accountant.
4. **Built**: DuckDB analytics store (13 tables, rebuildable projection), Data Accuracy Agent
   (4 checks), a new `data_accuracy` alert-lifecycle category, a scheduled analytics-store
   rebuild (piggybacked on the existing Tally sync job), and a new `/data-accuracy` MD page.
5. **Deliberately not done** (flagging, not hiding): global rules 2-4 (freshness badges,
   grounding validation, partial-period-safe comparisons) are implemented WITHIN the new
   analytics-store/Data-Accuracy-Agent path (grounded, freshness-aware, partial-period-safe by
   construction) but have **not** been retrofitted across every EXISTING page app-wide — that is
   a much larger, separate body of work; the Data Accuracy page and `SPOT_CHECK_SHEET.md` are
   Part 2's concrete deliverable, not a claim that every number everywhere now carries a
   freshness badge. Also not done: merging the two Tally connector modules; switching `/tally`
   over to the live connector; fixing the `/invoices` double-deduction risk (Part 7); a product
   crosswalk to raise stock-matching coverage; backfilling Tally's 2022-2024 historical gap.
6. **Next step, pending your input**: verify `SPOT_CHECK_SHEET.md` with the accountant, tell me
   which (if any) of the outstanding/sales/stock discrepancies you want investigated further,
   and confirm you're OK with Part 2's scope boundaries above before I move to Part 3.

---

## ⚠️ CRITICAL CORRECTION (2026-11-04) — wrong Tally company, Part 2's Tally-sourced numbers unreliable

**Tally on this laptop appears to be an old copy (latest voucher ~Jul 2025 / mid-2026); live
office Tally not yet connected. Live-switch task PAUSED until owner confirms the real Tally PC
+ current company.**

### What happened
The connector has **no company-targeting mechanism at all** — confirmed by reading the code:
`utils/tally_connector.py`'s `_load_config()`/`_get_url()`/`_send_raw()` only ever read
`host`/`port` from `data/tally_config.json`; there is no `SVCURRENTCOMPANY` tag or equivalent
anywhere in any outgoing XML request, in this file or `tally_mcp.py`. The `TALLY_COMPANY` env
var set in `.env` (`Permaweld Private Limited 2025-2026`) is **never read by any code path** —
grepped the entire Python codebase, zero matches outside `.env`/`.env.example` themselves. Every
request is silently answered by whatever company happens to be open in the TallyPrime GUI at
that moment — **confirmed live**: a cheap `get_company_name()` call just now returned
`"Permaweld Private Limited (from 1-Apr-24)"`, not the configured one, with no error of any kind
— Tally has no way to know or care what this app expects.

The company **currently open** (and, per the evidence below, open for at least some of Part 2's
own live reads) is **"Permaweld Private Limited (from 1-Apr-24)"** — last real voucher
**2025-07-23**, zero vouchers of any type in Oct–Nov 2026. This is a different company from the
configured `"Permaweld Private Limited 2025-2026"`.

### Which Part 2 numbers are confirmed sourced from the wrong company
Checked every Tally-sourced entity type's `ingested_at` timestamp against voucher date ranges.
Everything ingested in the single 2026-10-15 master-data batch exactly matches this wrong
company's own date range — including the `company` record itself, captured in that same batch,
which already said `"Permaweld Private Limited (from 1-Apr-24)"` back on 2026-10-15. So this was
already the open company three weeks ago, not something that changed today.

**Confirmed wrong-company (same-batch evidence):**
- `ledger_master` (4,262 ledgers) — entire table, ingested 2026-10-15.
- `ledger_outstanding` → **the ₹93,22,162.27 figure** — entire table, ingested 2026-10-15.
  **This directly explains the "identical figure in both companies" puzzle from the previous
  check: it is not two independent confirmations, it is the SAME stale read of the SAME wrong
  company, done once on 2026-10-15 and never refreshed since.** Re-reading it live just now
  reproduced the identical number because nothing about that company has changed.
- `stock_item_current` (233 items) — entire table, ingested 2026-10-15. This is the table behind
  **every one of the 12 stock-discrepancy rows** (Omega 77/85/71/65/95/73/22/33/64/51/58/35) and
  the 41 negative-stock items — **all of it is wrong-company data**, not necessarily reflecting
  the real/current company's stock at all.
- `stock_item_master` (233 items) — entire table, ingested 2026-10-15.
- `sales_detail` (812 records, 100%) — entire table, dates 2024-04-01..2025-07-15, ingested
  2026-10-15 — exactly this company's own range.
- `sales`: the 806-record sub-batch ingested 2026-10-15 (dates 2024-04-01..2025-07-15) is
  wrong-company. The 316-record sub-batch ingested 2026-11-03 (dates 2026-04-01..2026-10-05)
  is NOT — those dates are impossible for a company whose last voucher is 2025-07-15, so that
  portion came from a different (presumably correct) company.
- `purchase`: of 61 total records, 46 (the 9 ingested 2026-10-15 plus 37 of the 52 ingested
  2026-11-03, all dated 2024-04-16..2025-07-14) are wrong-company; only 15 records (dated
  2026-04-20..2026-09-05) are not. **This means the Nov 3 ingestion run itself hit two different
  companies within the same day's work** — the sync cursor has no way to detect a company
  switch mid-session, since nothing anywhere checks company identity.

**Not reproducible against the wrong company (did NOT come from today's "from 1-Apr-24" state),
but which company was actually open at the moment of capture is not otherwise provable:**
- Bill-wise `outstanding` (84 bills, ₹2,00,01,368.28) — re-ran the exact same live call against
  the currently-open wrong company just now: **0 bills**, not 84. So this figure did not come
  from this company's current state. It was never persisted to the historical store either
  (`outstanding` entity_type still shows 0 records there), so every quote of "84 bills,
  ₹2.00Cr" throughout Part 2 was a fresh, ad-hoc live read — each one's company identity at that
  exact moment is unverifiable after the fact.
- The app's own Excel sources (`sales_data.xlsx`, `outstanding_data.xlsx`, `stock_data.xlsx`)
  are not Tally reads at all and are unaffected by this issue — their staleness is a separate,
  already-documented problem.

### Knock-on effect on specific Part 2 findings
- The **"2025-07 sales discrepancy"** (app higher than Tally) is very plausibly just a
  partial-month artifact: the wrong company's own books stop mid-July 2025 (last voucher
  2025-07-15), so "Tally's July 2025" in that comparison was actually half a month, compared
  against the app's full month. Not necessarily a real business discrepancy.
- The **"2026-04/05/06 sales discrepancies"** (Tally higher than app) likely used the
  GST-INCLUSIVE fallback rather than the GST-exclusion fix, because `sales_detail` (needed to
  look up each voucher's GST lines) is 100% wrong-company data and can never match a real
  2026 voucher number from a different company. These discrepancies are likely inflated by
  roughly the GST rate, not fully real.
- The **12 stock-discrepancy items and the "only 13/140 products matched" coverage finding**
  are both built on wrong-company `stock_item_current` data end to end.
- `reference/SPOT_CHECK_SHEET.md`/`.xlsx` rows 2, 10–22, and 24–25 are wrong-company; rows 1
  (bill-wise outstanding) and the FY2026-27 sales rows are NOT reproducible against the wrong
  company but are otherwise unverified; row 3 (app Excel) and row 27 (invoice risk) are
  unaffected (not Tally reads at all). **None of this has been corrected yet — flagging only,
  per instruction not to fix.**

### Open items recorded here, not fixed
1. **P&L wrong-schema bug** (found 2026-11-04): `tally_mcp.py`'s `get_profit_loss()` assumes
   `REVENUE`/`EXPENSE` XML tags that do not exist in this TallyPrime version's real response —
   confirmed live by capturing the raw "Profit and Loss" response, which is real and non-empty
   but uses `DSPACCNAME`/`PLAMT`/`PLSUBAMT`/`BSMAINAMT` tags instead (same class of bug as the
   `_parse_outstanding()` wrong-schema bug Part 2 already fixed). As written, this function
   would silently return a fabricated-looking `"status": "success", "net_profit": 0` instead of
   erroring or reporting unavailable — a real accuracy risk if anything ever calls it. Not
   fixed yet.
2. **Service items stored as stock items, producing meaningless "negative stock"** (found
   2026-11-04): several of the 41 negative-stock items found are not physical goods at all —
   e.g. "Condition Monitoring Servey" (-116 Each), "Thermography Survey" (-66 Days), "Air Leak
   Survey" (-32 Survey), "PSV Survey" (-22 Each), "Steam Trap Survey" (-11 Survey), "Thermal
   Inspection Survey" (-14 Survey), "Insulation Survey" (-3 Survey). These are services, tracked
   in Tally as stock items — "negative stock" for a service likely means something different
   (qty billed exceeds qty entered) than it does for a real product like Omega/Magna, and may
   not be a meaningful signal at all the way the Data Accuracy Agent currently treats it. Not
   investigated further or fixed yet.
3. **`TALLY_COMPANY` env var is dead configuration** (found 2026-11-04): set in `.env`, never
   read by any code. Either the connector needs real company-targeting (if Tally's HTTP export
   interface supports it — not yet confirmed either way) or this variable should be removed/
   documented as aspirational. Not decided or changed yet.
4. **No way to detect a mid-session company switch** (found 2026-11-04): confirmed the Nov 3
   ingestion run itself mixed data from two different companies within one day's purchase sync
   (see above) with no error, warning, or logged company identity anywhere. The historical
   store's own `company` entity type is only ever populated once per `master_sync.py` run and
   is never compared against what a given voucher/master fetch actually returned. Not fixed yet.

### Status (superseded — see "TASK A — Company targeting fix" below)
~~Paused. No company reconfigured, no code changed, nothing committed this turn. Waiting on
the owner to confirm which Tally PC/company is the real, current one before any further live
Tally work (including re-verifying any Part 2 or `SPOT_CHECK_SHEET` figure) continues.~~ — the
owner has since opened "Permaweld Private Limited 2025-2026" and asked for the guard below to
be built. This section is kept for the incident record; current status is tracked from here on.

## TASK A — Company targeting fix (2026-11-04)

Built the single source of truth for which company this app targets, and the guard that was
completely missing before today (see "Does our connector actually target a specific company"
above — the answer was no, for either connector module).

**`utils/tally_company.py` (new)** — `get_target_company()` reads `TALLY_COMPANY` from the root
`.env` once at import time; `inject_current_company(xml_body)` inserts
`<SVCURRENTCOMPANY>...</SVCURRENTCOMPANY>` as the first child of a request's
`<STATICVARIABLES>` block; `verify_target_company(get_company_name_fn)` calls Tally and raises
`CompanyMismatchError` unless the live company matches (whitespace/case-insensitive) — never
silently proceeds on a mismatch, missing company, or unset `TALLY_COMPANY`.

**Both connector modules now stamp every outgoing request.** `utils/tally_connector.py`'s
`_send_raw()` and `tally_mcp.py`'s `_post_xml()` — the one HTTP-send chokepoint each module
already had — both call `inject_current_company()` via the same shared helper. No duplicate
logic in either module.

**Guard wired into every sync entry point**, abort-before-write:
`agent_core/tally_history/ingestion.py: run_ingestion()`,
`agent_core/tally_history/voucher_detail_ingestion.py: run_detail_ingestion()` (and
`run_scheduled_ingestion()`'s status combination), and the two functions in the new
`agent_core/tally_history/master_sync.py: run_master_sync()` /
`run_stock_and_outstanding_sync()`. On mismatch: zero records fetched/added, the run is logged
with `status: "COMPANY_MISMATCH"` + `configured_company`/`actual_company`, nothing is written
to the historical store. On match: every ingested record is additionally stamped with
`source_company` (additive, non-key metadata — never affects `compute_stable_key()`'s hash; same
pattern as the existing `canonical_customer_id` field).

**Surfaced end-to-end, not just logged:** `fastapi_service/routers/tally_connect.py`'s
`/ingest-historical` now prioritizes `COMPANY_MISMATCH` over `PARTIAL_ERROR` in its combined
status; `server/src/services/tallyIngestionScheduler.ts` records a `"company_mismatch"` result
(never triggers an analytics-store rebuild on that branch); `agent_core/data_accuracy/
service.py` adds `check_tally_connection()` as a new, dedicated LIVE check (every other check in
that agent reads from the historical store) producing a `"critical"` finding on mismatch; the
`/data-accuracy` page renders a dedicated `TallyConnectionBanner` at the top, separate from the
findings list, so "Tally: wrong company open" is never easy to miss.

**Tests:** `tests/test_phase_v3_company_guard.py` (new, 30 tests) covers
`inject_current_company`/`verify_target_company`/`CompanyMismatchError` directly, plus the
abort-before-write contract for both ingestion guard and `source_company` stamping, with
`get_company_name` mocked (no real Tally needed). Full scoped regression — this file plus the 5
pre-existing test files touched below — 129/129 passing. Express: `server/tests/
services.tallyIngestionScheduler.test.ts` 12/12 passing (new `company_mismatch` test added).

**Real, pre-existing bug found while fixing this:** three test files
(`test_phase31_tally_customer_history_linkage.py`, `test_tally_ai_agent.py`,
`test_tally_intelligence_layer.py`) mock the historical/identity stores but never isolated
`get_sync_cursor_store`/`_log_ingestion_run` — despite one of them explicitly documenting that
it does. Every run of those suites was silently writing real entries into
`data/agent_reports/agent_activity_log.json` and `data/tally_history/sync_cursors.json`. Fixed
the isolation gap in all three; removed 51 confirmed-contaminating log entries (checksum-verified
before/after, 2 remaining entries confirmed pre-existing/legitimate); deleted the
fully-contaminated `sync_cursors.json` (safe — `SyncCursorStore` falls back to
`EARLIEST_HISTORICAL_DATE` on a missing file, and TASK B requires a full resync regardless).

**Bundled, with disclosure:** `utils/tally_connector.py`, `agent_core/tally_history/{keys,
normalize,store}.py`, and the new `master_sync.py` also carry substantial **pre-existing,
already-completed, uncommitted work from earlier in this session** — the "Complete TallyPrime
Data Extraction phase" (fixed `get_company_name()`'s wrong REPORTNAME, fixed
`_parse_vouchers()`'s wrong ledger-entry tag name and amount calculation, fixed `_parse_stock()`'s
wrong response shape, added `fetch_companies_live()`/`fetch_ledger_masters_live()`/etc. master-data
fetchers, added a cross-process file lock to `store.py`'s `append_records()` fixing a real
reproduced data-loss bug). This could not be cleanly separated from TASK A: the company-targeting
guard is written *into* these same new functions (e.g. `get_company_name()` is literally what
`verify_target_company()` calls — without this phase's fix it always returned "Unknown Company"),
and `master_sync.py` is a brand-new, never-committed file. Committed together in TASK A's commit,
disclosed here rather than silently folded in.

**Found by live verification, not by any mocked test:** after committing, restarted FastAPI +
Express fresh (real PIDs reconfirmed via `Get-NetTCPConnection`, not the Bash tool's own
`$!` — those don't correspond to the same process on this Windows setup) and drove the guard
through the real HTTP chain end to end: `/data-accuracy/report`, the manual
`/api/tally-connect/ingest-historical`, and the scheduler's own `/api/scheduler/run-job/
tallyIngestion` → `/api/tally-connect/ingestion-status`. The last of these came back with
`configuredCompany`/`actualCompany` as `null` despite a correct `lastResult: "company_mismatch"`
— `run_scheduled_ingestion()` (the no-explicit-from_date path the daily scheduler actually
calls) set the status right but never included those two fields in its return, unlike the
manual-from_date branch in `tally_connect.py`. Fixed in a follow-up commit; re-verified live
through the same real chain that it now resolves correctly.

### Status (superseded — see "Owner decision: the real company" below)
~~TASK A complete, tested, and live-verified end-to-end... TASK B/C blocked... no further live
Tally work attempted until a valid company is confirmed open.~~ — the owner subsequently
identified the real company and the work continued; this section is kept for the incident
record.

## Owner decision: the real company, and the full TASK B/C pass (2026-11-04)

**The confirmed, current company is "Permaweld Private Limited (from 1-Apr-24)"** — a
TallyPrime EDU scheduled backup copy on this laptop, real last voucher **2025-07-23**. There is
**no** separate "2025-2026" company; that name was a misconfiguration from the start. The live
office Tally (with more current data) comes later — only `TALLY_COMPANY` will change then.

### What was found investigating the 2026-11-03 batch
Before landing on the decision above, re-verifying the guard against "Permaweld Private Limited
(from 1-Apr-24)" failed again — `get_company_name()` still said "Unknown Company". The real
cause: my own `SVCURRENTCOMPANY` injection was being applied to `get_company_name()`'s own
request, and when the configured company didn't match what was open, Tally rejected the whole
request with `LINEERROR`, collapsing to "Unknown Company" instead of revealing the truth. Fixed
(`17d7560`) — `get_company_name()` now always sends unscoped (`inject_company=False`, new
parameter threaded through `_post()`/`_send_raw()`), since its entire job is to discover the
truth independent of what's configured. The real open company was "(from 1-Apr-24)" all along.

Separately, found and fixed (`17d7560`) a real Tally-side bug: a Sales fetch scoped to "April
2024 only" returned vouchers through 2025-07-15 — `SVTODATE` silently not honored for that one
window (most other single-month windows tested correctly). Every voucher fetcher now clamps its
own parsed result to the exact requested date range client-side (`_clamp_vouchers_to_date_range()`/
`_clamp_detail_rows_to_date_range()`), since Tally's own filtering can't be trusted.

**The 2026-11-03 batch (382 records: 316 sales + 52 purchase + 12 stock + 2 sales_return)
predates this session's company-targeting guard entirely** — no system record (activity log,
store run_log, extraction manifests, server logs) ever captured which company it came from, and
316 of the sales records carry FY2026-27 dates that don't exist in the confirmed company. Rather
than guess, the owner directed: quarantine the whole batch (not just the out-of-range rows —
provenance for the entire run is unknown), keep it, don't delete. Moved to
`data/tally_quarantine/2026-11-03_unknown_company.json` with a reason note
(`TallyHistoricalStore.remove_records()` + `agent_core/tally_history/quarantine.py`, new,
tested) — `6397ff2`. Confirmed present in the step-1 backup first.

### TASK B — full rebuild (2026-11-04, live)
Cleared all 17,930 Tally-sourced records from the main store (everything except the derived
`business_unit_classification`/`gst_detail` layers, left untouched) and re-ingested everything
fresh against the confirmed company: `run_master_sync()`, `run_stock_and_outstanding_sync()`,
`run_ingestion()`, `run_detail_ingestion()` — all with explicit `from_date=20240401`,
`force_full=True`. Every resulting record carries `source_company` (spot-checked). Two voucher
types (`receipt`, `payment`) hit a transient Windows file-rename race on
`customer_identity_store.json` mid-run and a few needed longer-than-default timeouts for Tally's
own slow response on larger registers (`payment`, `journal`) — all retried individually and
confirmed matching the counts already found via live reads before the rebuild. Final counts:
sales 806, purchase 46, receipt 803, payment 1,769, journal 693, contra 86, sales_return 11,
purchase_return 1, stock 5, outstanding 0 (Bills Receivable still empty), plus full master data
(ledger_master 4,262, stock_item_master 233, stock_item_current 233, ledger_outstanding 2,937,
etc.). Analytics store rebuilt from this (`rebuild_analytics_store()`) — all OK, no errors.

### Step 5 — Excel→Tally switch: scope decision
Asked the owner how far the "switch pages + JARVIS tools to Tally" instruction should go, since
`sales_loader.py`/`stock_loader.py`/`smart_accounts.py` are each called from 20-40+ files
(every agent, alert, forecast, daily report, and the voice assistant — not just a couple of desk
pages). **Owner chose the full switch**, accepting the stated risk.

- **Outstanding — switched** (`d7b8ed9`): `calculate_outstanding_analysis()` now tries
  ledger-level Tally data (`ledger_outstanding`, Sundry Debtors) FIRST — real total
  **₹93,22,162.27** across 52 ledgers, confirmed matching the figure independently found twice
  this session. Bill-wise ageing stays honestly `NOT_AVAILABLE` (new `ageing_available: False` +
  empty `aging` dict) rather than a fabricated 0 that would understate real overdue risk —
  `OutstandingAgent._aging_analysis()`/`_overdue_analysis()` check this explicitly. Found via the
  empirical regression run (not guessed): 15 pre-existing tests across 5 files asserted the old
  Excel-always-primary behavior; all updated to either force the Excel fallback path (preserving
  the original regression value) or assert the new honest NOT_AVAILABLE behavior. 181/181
  passing.
- **Stock — not fully switched** (`6cb2821`): Tally structurally has no `qty_in`/`dispatched`/
  `pack`/`grade` equivalents that `stock_loader.py`'s 38+ callers depend on, and the real Tally
  stock-group taxonomy (`TLV Traps`, `OMEGA`, `MAGNA`, `Services`, `Finalloy`, `VALVES`, ...)
  doesn't match the Excel loader's bespoke OMEGA/CTRL/TLV/MAGNA/VELPLEX scheme. Built
  `agent_core/tally_history/stock_summary.py` instead (reusing `business_unit_classification.py`'s
  real stock-group evidence) and wired it into `/data-accuracy` as an additive
  `tally_stock_summary` field — 217 physical products (value ₹50,74,297.51), 16 service items
  correctly excluded (Survey/Monitoring — the real "Services" stock group), 34 physical products
  with negative stock flagged as a new "high" finding, never hidden. `stock_loader.py` itself was
  left untouched.
- **Sales — not switched**: Tally has no `salesperson` field and no per-invoice OMEGA/MAGNA/...
  revenue columns (an Excel-only manual categorization) that many of `sales_loader.py`'s 20+
  callers read — a transparent swap would either fabricate or silently drop data. TASK C's own
  sales reporting (below) reads Tally directly instead.
- **JARVIS tools**: `tool_get_outstanding_intelligence` already reflects the outstanding switch
  automatically (same underlying function); its `data_freshness` was fixed to stop checking
  `outstanding_data.xlsx`'s file-mtime once Tally is the real source (`98affd2`) — found via the
  same chain, not guessed. `tool_get_tally_intelligence`/`answer_tally_question()` now attach
  `tally_data_as_of` unconditionally.

### Step 4 — data-as-of labelling
`agent_core/tally_history/data_as_of.py`'s `get_tally_data_as_of_date()` — the latest voucher
date across every voucher-shaped entity type, derived from the data every time, never hardcoded
— wired into `/data-accuracy`'s report, a new shared `TallyDataAsOfBadge` component, and the
system prompt (new paragraph: always state this date with Tally-sourced figures, resolve
relative periods against it not today, say "no data after [date]" rather than a fabricated ₹0).
Not wired into the dashboard or other desk pages yet — those still show Excel data for
sales/stock, so a Tally-dated badge there would be wrong until/unless those are switched too.

### Step 6 — TASK C numbers (from the rebuilt, corrected store)
- **Sales, month-wise, GST-exclusive** (`_gst_exclusive_amount_by_voucher()`, all 806 vouchers
  matched to line-level detail): April 2024 (₹52.14L) through July 2025 (₹31.15L) — see
  `reference/SPOT_CHECK_SHEET.md` for the full table.
- **FY2024-25 total (full year): ₹8,60,61,712.40.** FY2025-26 total (Apr–23 Jul 2025,
  **explicitly partial** — this Tally copy has no data past that date): ₹2,54,20,971.45.
- **Outstanding**: ₹93,22,162.27 across 52 ledgers; top 10 in SPOT_CHECK_SHEET; bill-wise ageing
  NOT AVAILABLE.
- **Stock**: 217 physical products (₹50,74,297.51), 16 service items excluded, 34 negative.
- **P&L**: still NOT AVAILABLE — known open wrong-schema bug (`REVENUE`/`EXPENSE` vs the real
  `DSPACCNAME`/`PLAMT`/`PLSUBAMT`/`BSMAINAMT` tags), intentionally not fixed this pass.
- Data Accuracy Agent re-run fresh: status success, risk HIGH, 14 findings (3 high/critical) —
  the July 2025 sales discrepancy (app ₹19.6L higher than Tally, unexplained, same open item as
  before), the Omega 71/65/95/73/22/33/64/51/77/85 stock mismatches (pre-existing, app vs Tally
  item-name-matching coverage still low), the new negative-physical-stock finding, and the
  known dispatch/invoice double-deduction structural risk (zero real-world impact so far).
- `reference/SPOT_CHECK_SHEET.md`/`.xlsx` fully regenerated (`b22d08f`) — every row now carries
  "Tally company" and "data up to" columns, superseding the version generated under the wrong
  company config.

### Verification this pass
290+ scoped tests passing (company guard, date-range clamp, quarantine, data-as-of, stock
summary, ledger outstanding rollup, data-accuracy, outstanding/aging regression suite, JARVIS
tool-freshness). tsc/eslint clean on every touched frontend file. Live-verified through the real
running FastAPI+Express stack (real PIDs reconfirmed via `Get-NetTCPConnection`, not the Bash
tool's own `$!`) — `/api/data-accuracy/report` end to end shows the correct company, the correct
`tally_data_as_of`, and the new stock summary. Browser visual check was not possible this pass
(Claude-in-Chrome extension not connected, same as earlier this session) — verified via the real
HTTP chain instead, which is what the page actually renders from.

Separately confirmed, not caused by this work: `test_tally_intelligence_layer.py`'s
`test_customer_transaction_frequency_grounded` fails only in combination with several other test
files (passes alone and within its own file); reproduced identically with this session's own
`agent.py` edit stashed out, confirming pre-existing cross-test contamination unrelated to this
task. Flagged, not fixed (out of scope).

### Open items, unchanged or newly found
1. P&L wrong-schema bug — still open, not fixed.
2. The July 2025 sales discrepancy (app higher than Tally) — still open, unexplained.
3. Stock app-vs-Tally matching coverage — still low (pack/unit convention mismatch), unchanged.
4. A full `stock_loader.py`/`sales_loader.py` switch to Tally was not completed — see step 5
   above for exactly why, and what was built instead.
5. Dashboard and other desk pages don't yet show the "Tally data up to" badge — only
   `/data-accuracy` does, since it's the only page whose figures are confirmed Tally-sourced now.

### Status
**Steps 1-6 of the owner's plan complete and committed** (`71a992e` through `b22d08f`, 11
commits). **Do not push. Part 3 not started**, per instruction.

---

## MULTI-COMPANY TASK (2026-11-04) — company 2 opened, both companies merged

The owner opened **"Permaweld Private Limited 2025-2026"** (period 1-Apr-25 → 31-Mar-27, Date of
Last Entry 9-Oct-2026, a scheduled backup copy) alongside the now-**closed** older company
**"Permaweld Private Limited (from 1-Apr-24)"** (data Apr 2024 → 23 Jul 2025, already in the
store from TASK B above — not re-fetched). Six-step instruction: multi-company config, ingest
company 2, merge without double-counting, resolve the 2026-11-03 quarantine batch against the
now-known companies, rebuild analytics + reporting, surface the new data-as-of on the
dashboard/JARVIS. **Do not push. Part 3 not started.**

### Step 1 — `TALLY_COMPANIES` multi-company config (`0241e55`)
`utils/tally_company.py` rewritten: `TALLY_COMPANIES` (ordered JSON list of `{name, from, to}`,
oldest-first, last entry = default for daily sync/SVCURRENTCOMPANY injection) replaces the single
`TALLY_COMPANY`, which is kept as an automatic one-entry-list fallback — **0 of 34 pre-existing
tests needed changes**. `verify_target_company()` now accepts Tally answering with ANY configured
company (not just the default) and returns whichever real name matched, used as `source_company` —
needed so a one-off sync against the older, non-default company doesn't trip the guard. Live-
verified against the real `.env`: both companies recognized, default correctly
"Permaweld Private Limited 2025-2026". `tests/test_phase_v3_multi_company.py` new, 15→19 tests.

**Real test-isolation regression found and fixed** (`0100203`, bundled with step 2): setting
`TALLY_COMPANIES` for real in `.env` broke 22 pre-existing tests that patch only `TALLY_COMPANY`,
since `load_dotenv()` loads it into `os.environ` once per process and persists across the whole
suite. Root-caused via bisection (reproduced identically with this session's code changes
`git stash`-ed out — confirmed environmental, not a real regression) before fixing. New
`tests/conftest.py`, one `autouse=True` fixture popping `TALLY_COMPANIES` for every test and
restoring it after — fixed all 22 at once across 4 files ("309/309 passing").

### Step 2 — company 2 ingested fully, master-data override bug found and fixed
Backed up store + analytics DB first (`data/_backup_before_company2_ingest/<timestamp>/`). Ran
full `run_master_sync()`/`run_stock_and_outstanding_sync()`/`run_ingestion()`/
`run_detail_ingestion()` against company 2 (1-Apr-25 → 9-Oct-26, `force_full=True`), guard +
date-clamp both active, every row stamped `source_company`.

**Real bug found live**: master data (`ledger_master`, `group`, `stock_item_master`, etc.) is
keyed by `name` ALONE; `TallyHistoricalStore.append_records()` is append-only, so company 2's
same-named rows were silently discarded at insert time wherever company 1 already held that key —
5,368 of 5,574 company-2 master rows initially "skipped". Fixed (`0100203`) via a new
`override_existing: bool` parameter threaded through `_ingest_master_batch()`/`run_master_sync()`/
`run_stock_and_outstanding_sync()` — pre-removes the conflicting key(s) via `store.remove_records()`
before appending; never touches a name unique to the older company. Live re-run with
`override_existing=True`: `ledger_master` 4,203 added/4,202 overridden/1 dupe; `ledger_outstanding`
replaced with company 2's real current figure.

Payment/Journal fetches for company 2's larger registers intermittently needed a manually-built
request with `timeout=240-280` (the shared fetchers' hardcoded 90s default kept timing out) — a
workaround, not a fix to the shared function. One transient Windows file-rename race on
`customer_identity_store.json` during `receipt_detail` resolved by a plain retry.

### Step 3 — cross-company voucher overlap resolved, not double-counted (`84dccea`)
New module `agent_core/tally_history/company_merge.py`: `find_voucher_overlap()` groups records by
the natural key `(date, voucher_no, vch_type)` (looser than the stable storage key, which includes
amount/party and so does NOT collide across companies for the same real transaction — the actual
double-counting risk for Apr–Jul 2025, present in both companies). `resolve_voucher_overlap()`
removes every non-preferred-company record from each overlapping group (company 2 preferred); a
group lacking the preferred company is left untouched, never guessed. `tests/
test_phase_v3_company_merge.py` new, 9 tests.

Run live across all 18 voucher-shaped entity types. **Real overlaps found and resolved**: sales 3,
purchase 1, receipt 2, payment 13, journal 3 (plus matching counts in their detail variants);
outstanding/contra/sales_return/purchase_return: 0. (`stock` showed a coincidental all-records
"overlap" since stock snapshots have no date/voucher_no/vch_type — correctly happened to produce
the right outcome live, but flagged as a fragile mechanism not to be reused on snapshot-shaped
entity types; this is exactly why `quarantine.py`'s later `_KEYLESS_ENTITY_TYPES` concept exists.)

### Step 4 — 2026-11-03 quarantine batch fully resolved against the now-known companies (`5da4854`)
New `agent_core/tally_history/quarantine.py: resolve_quarantine_against_known_companies()` —
matches each quarantined record's natural voucher key against both companies' real data in the
current store; a match CONFIRMS the record's origin but does not re-insert it (an equivalent,
properly-sourced record already exists via the real ingestion — re-inserting would recreate the
exact double-counting problem step 3 exists to prevent). Keyless types (`stock`,
`stock_item_current`, `ledger_outstanding`) are attributed to their batch's confirmed majority
company and reported separately as `"inferred"`, never conflated with a real match.

Run live against the real 382-record `2026-11-03_unknown_company.json`: **370 confirmed** (38 →
company 1, 332 → company 2), **12 inferred** (→ company 2), **0 still quarantined**. The real
quarantine file now holds `record_count: 0`.

### Step 5 — analytics rebuilt, real bill-wise outstanding recovered (`0e560df`, `2b7a6ed`)
Analytics store rebuilt from the merged store — no errors (`sales: 1558`, `ledger_outstanding:
3019`, `outstanding: 84`). GST-exclusive sales re-confirmed 100% coverage (1558/1558) against the
full merged dataset.

**New finding**: company 2's "Bills Receivable" report genuinely returns real data (unlike company
1's always-empty one) — ₹2,00,01,368.28 across 84 bills, 52 customers. Added as new, deliberately
SEPARATE
`bill_wise_*` fields in `calculate_outstanding_analysis()`'s Tally-primary return (never merged
into `total_outstanding`/`aging` — bill-wise is a real but smaller subset of debtors with bill-wise
tracking enabled, the two totals don't reconcile). `tests/test_phase_v3_ledger_outstanding_rollup.py`
+2 tests.

`reference/SPOT_CHECK_SHEET.md`/`.xlsx` fully regenerated: merge summary (exact overlap/quarantine
counts above), voucher date-range table, sales month-wise GST-exclusive (31 months) + FY totals
incl. FY2026-27 YTD (Apr–Oct 2026, explicitly partial), outstanding ledger-level + bill-wise
(top-10 each), stock summary, fresh Data Accuracy Agent findings. Data-as-of: **2026-10-09**
(derived from real vouchers, not hardcoded).

**New open item found, not fixed**: company 2 groups several real service items (surveys,
mobilisation/demo charges, maintenance, audits) under stock-groups "CTRL"/"Primary" rather than a
dedicated "Services" group. `classify_stock_item()`'s deliberate by-design rule (real Tally
stock-group evidence only, never a keyword guess) doesn't exclude these from the physical-stock
negative-stock count. Flagged in both the Data Accuracy report and `SPOT_CHECK_SHEET.md`, not
changed without the owner's sign-off.

### Step 6 — dashboard/JARVIS show the company-2 data-as-of badge (`b183591`)
`get_current_outstanding_intelligence()` now attaches `tally_data_as_of` whenever
`data_source == "tally_ledger_level"` (reuses `get_tally_data_as_of_date()`, derived from real
vouchers every time). `OutstandingIntelligenceCurrent` type + dashboard's "Top outstanding
customers" card both updated to show the existing shared `TallyDataAsOfBadge` component. Live-
verified: `data_source: tally_ledger_level`, `tally_data_as_of: 2026-10-09`. `DATA_SOURCE`
rollback path (Excel fallback) untouched and still works — this is purely additive.

### Verification this pass
Scoped pytest: 325 passed + 5 subtests (company guard/merge/quarantine, master override, ledger
rollup, data-as-of). tsc/eslint clean on touched frontend files. Express `vitest`: 387/387 (2
apparent failures in a full parallel run — `app.cors.test.ts`/`app.integration.test.ts` timeouts —
isolated re-run: 21/21 passing; resource-contention flakiness, unrelated to this task's files, same
class as previously documented). Next.js `vitest`: 1039/1041 — 2 pre-existing failures
(`voice-command-matcher.test.ts`, `voice-transcript-suggestions.test.tsx`), both in voice-feature
files not touched this phase, not caused by this work. Both FastAPI and Express restarted and
live-verified through the real HTTP chain (fresh JWT via `signAccessToken()`,
`/api/tally-connect/ingestion-status` through Express→FastAPI).

### Open items, unchanged or newly found
1. P&L wrong-schema bug — still open, not fixed.
2. Stock app-vs-Tally matching coverage — still low, unchanged.
3. CTRL/Primary service-item stock classification gap (company 2) — newly found this phase, not
   fixed (see step 5).
4. Dashboard/desk pages other than the outstanding card still don't show the Tally data-as-of
   badge for sales/stock (those remain Excel-sourced, unchanged from TASK B/C).

### Status
**Steps 1-6 of the multi-company instruction complete and committed** (`0241e55` through
`b183591`). **Do not push. Part 3 not started.**

---

## ⚠️ CORRECTION (2026-11-05) — the bill-wise outstanding figure was mis-grouped in this document; not a code bug

The owner noticed the bill-wise outstanding total appeared twice in this session with the same
trailing digits but different magnitude: "₹20,01,368.28" vs. "₹2,00,01,368.28". Investigated
read-only, no code changed.

**Correct figure: ₹2,00,01,368.28 (84 bills, 52 customers)** — ≈ ₹2.00 Crore, not ≈ ₹20 lakh.

**Root cause confirmed**: re-fetched "Bills Receivable" live from Tally (company 2, currently
open) and summed the raw XML directly — 84 `<BILLFIXED>` blocks, parsed sum `20001368.28`,
cross-checked 3 bills' raw `<BILLCL>` values against the parsed `pending` field (exact match,
e.g. `-92870.60` → `92870.6`). The same raw number (`20001368.28`) was independently reproduced
from the historical store's own rollup (`smart_accounts._tally_bill_wise_outstanding()`:
`52 customers, 84 bills, total 20001368.28`). **No parsing, sign, or comma-stripping bug exists
anywhere in the pipeline** — `utils/tally_connector.py::_parse_outstanding()`,
`agent_core/tally_history/outstanding_rollup.py`, `smart_accounts.py`, and
`next-app/lib/utils/format.ts`'s `Intl.NumberFormat("en-IN")`-based formatters were all checked
directly and are all correct. The error was this document's own prose: "₹20,01,368.28" mis-groups
the digits of `20001368.28` by one place (should be "₹2,00,01,368.28") — a manual typing mistake
made when first describing the number in text, repeated by copying that same wrong string into
later sections, not a bug reproduced by any code path.

**Corrected in this document**: every "₹20,01,368.28"/"₹20.01L"/"₹20.00L" mention of this figure
(Part 2's outstanding-parser fix note, the "THREE different outstanding receivables figures"
section — including striking through its now-invalid "subset of #2" hypothesis, since that
reasoning assumed the smaller, wrong number — the Part 2 "still to do" checklist, the GATE 2
summary (two places), the "CRITICAL CORRECTION (2026-11-04)" section's own bill-wise mention, and
this file's own just-added multi-company Step 5 section).

**Also corrected**: the "₹93.22L ledger-level / ₹20.01L bill-wise side by side" comparison text
read as if both numbers came from one coherent Tally snapshot. They did not — the "CRITICAL
CORRECTION (2026-11-04)" section above already established that the ₹93,22,162.27 ledger-level
figure was confirmed sourced from the WRONG company's 2026-10-15 batch, while re-running the
bill-wise call against that same wrong company returned 0 bills, not 84 — meaning the two numbers
were captured under two different (and for the ledger figure, known-wrong) company-open states,
not a matched pair. Flagged inline at that comparison rather than implying they reconcile or
even belong together.

**Not touched**: `reference/SPOT_CHECK_SHEET.md`/`.xlsx` never had the wrong *value* — they
already carried the correct raw number (`20001368.28`), just in international-style grouping
("Rs 20,001,368.28") instead of Indian-style ("₹2,00,01,368.28"). Regenerated separately (see
below) to use Indian grouping with ₹ throughout, for consistency and to avoid exactly this kind
of visual ambiguity going forward.

### SPOT_CHECK_SHEET.md/.xlsx — reformatted to Indian digit grouping with ₹
Both files converted from "Rs X,XXX,XXX.XX" (international grouping) to "₹X,XX,XXX.XX" (Indian
grouping) throughout — 63 monetary values in each, byte-verified identical digit-for-digit against
the pre-conversion version (every paisa preserved exactly, only the comma placement and symbol
changed; confirmed via an automated diff of every value's raw digits before/after). One shared
conversion helper used for both files — reuses the existing `_indian_digit_grouping()` primitive
already in `agent_core/llm/system_prompt.py` (previously only used for voice/TTS text), wrapped
with a `₹`-prefix and the same regex-based "Rs X,XXX,XXX.XX" → digits" extraction for both the
Markdown and the Excel cells, so neither file has its own duplicate grouping logic. One bug caught
and fixed during this pass before committing: the first version of the conversion regex also
consumed a sentence's own trailing comma immediately after a number (e.g. "Rs 2,223,255, Tally
shows..."), silently dropping that punctuation — caught by reviewing the diff, fixed by requiring
each comma in the matched digit-group to be followed by exactly 3 digits (a real thousands
separator) before being treated as part of the number, re-verified clean on a second pass.

### Status
Correction complete, both documents and the spot-check sheet regenerated, committed. **Do not
push. Part 3 not started.**
