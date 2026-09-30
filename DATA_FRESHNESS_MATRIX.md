# DATA_FRESHNESS_MATRIX.md — Part 8

All figures computed live this session against actual file timestamps/max
record dates — never inferred. Today's date: **2026-09-03**.

| Source | Latest real data point | Method | Days stale | Classification |
|---|---|---|---|---|
| Sales register (`data/desk1_sales/sales_data.xlsx`) | 2026-06-10 (max `date` in latest fiscal-year sheet) | Direct max-date query via `utils.sales_loader` | 85 | **STALE** |
| Outstanding (`data/desk3_accounts/outstanding_data.xlsx`) | file mtime 2026-06-15 | `os.path.getmtime` | 79 | **STALE** |
| Stock (`data/stock/stock_data.xlsx`) | file mtime 2026-06-29 | `os.path.getmtime` | 65 | **STALE** |
| Dispatch/movement log (via `utils.stock_loader.get_dispatch_df()`) | 2026-06-26 (max `inv_date`) | Direct max-date query | 69 | **STALE** |
| SQLite (`data/permaweld.db`: sales/stock/outstanding/fx_rates tables) | file mtime 2026-07-05 | `os.path.getmtime` | 59 | **STALE** |
| FX rate (`fx_rates` table, sourced from a live API per Phase 4) | not independently re-verified this session — no live network fetch performed | — | UNKNOWN (not tested this session) | **UNKNOWN** |
| Tally (`tally_mcp.is_connected()`) | never connected, any phase | Direct live check this session: `is_connected() == False` | N/A — no connection ever established | **UNKNOWN / NEVER LIVE** (not "stale" — there has never been a live reading to become stale) |
| Agent Core activity log (`data/agent_reports/agent_activity_log.json`, when the FastAPI process's cwd is the repo root) | grows on every workflow/approval action | Direct read of latest entry | 0 (as fresh as the last action taken) | **LIVE** (append-only, always current as of the last write) |

## Definitions used (per instruction — not inferred, only what a metadata
timestamp or explicit code label actually supports)

- **LIVE**: data reflects an event that just happened (activity log, Tally
  if it were ever connected).
- **RECENT**: none of the sources above qualify — the freshest business
  data source (SQLite, 59 days) is still well past what this audit
  considers "recent" for a system whose own agents label anything
  contributing real numbers as `data_quality: real` but separately flag
  staleness via each agent's own `freshness_warning` field (see below).
- **STALE**: every Excel/SQLite business data source, by the plain
  arithmetic above.
- **UNKNOWN**: FX rate (not independently re-checked this session — the
  underlying provider was not called), Tally (no live connection to
  measure freshness of, ever).

## How the system itself already labels this (cross-checked, matches the table above)

Every agent's own `data_quality`/`freshness_warning` fields (Phase 2-4's
own convention, unchanged) independently confirm the same staleness this
audit just measured directly — e.g. `financial_agent.period_comparison`'s
`freshness_warning` is exactly the field `MULTI_AGENT_WORKFLOW_REPORT.md`
(Phase 5) cited as the reason a workflow's overall `data_quality` came
back `MEDIUM`, re-confirmed live again this phase (Part 10's workflow
re-run). This audit did not need to override or correct any agent's
self-reported freshness — they already tell the truth about their own
data age; this document exists to state it once, system-wide, in one
place, using the raw file evidence rather than trusting the labels alone.

## What this means for production readiness

None of the business data sources are "live" in the sense of reflecting
today's transactions — this is a batch-refreshed system (someone
periodically re-exports/updates the Excel workbooks and rebuilds the
SQLite cache), not a real-time one. This is not a defect this phase
introduced or found newly — it has been true and documented since Phase
2-4 — but it is a material fact for `DEPLOYMENT_READINESS.md` and the
Production Readiness Score (Part 21): any pilot deployment should set
expectations accordingly (decisions made from this data are as current as
the last manual data refresh, not as current as "today").
