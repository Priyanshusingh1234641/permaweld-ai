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
