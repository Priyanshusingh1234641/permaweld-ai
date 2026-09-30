# Daily Snapshot Data Model (Smart Features Phase 2)

## Storage decision

**JSON file**, one dict keyed by ISO date, at `data/agent_reports/daily_snapshots.json` (resolved relative to the running process's working directory — see "A pre-existing path convention, not a new issue" below).

### What was inspected before choosing this

- **SQLite (`data/permaweld.db`)**: 8 tables (`products`, `sqlite_sequence`, `customers`, `sales`, `stock`, `outstanding`, `fx_rates`, `sync_log`), all documented elsewhere (`SMART_STOCK_DATA_AUDIT.md`, `OUTSTANDING_INTELLIGENCE_AUDIT.md`) as a separate, already-known-**STALE**, sync-only artifact tied to the legacy forecasting/import-planning pipeline. Adding a new authoritative-snapshot table into this same file would risk exactly the "which source is this" confusion the Data Authority Rule exists to prevent — a reader could not tell at a glance whether a table in `permaweld.db` is the stale sync mirror or the new authoritative snapshot history.
- **Existing JSON persistence patterns**: `agent_core/integrations/activity_logging.py` (`agent_activity_log.json`), `agent_core/operations/kill_switch.py` (`automation_kill_switch.json`), `agent_core/actions/safe_action_executor.py`'s `SafeActionRecordStore` (`safe_action_records.json`) — three independent precedents, all already living under `data/agent_reports/`, all a plain JSON file, none using SQLite.
- **Activity logs**: same convention as above — a durable JSON append file, not a database.
- **Agent Core storage generally**: every persisted state in `agent_core/` (Phases 5–7) uses this exact pattern. No exceptions were found.

**Decision: follow the existing convention exactly.** A fourth JSON file in the same directory, using the same load/persist idiom, is far more consistent than introducing SQLite as a second storage technology into `agent_core` for the first time. At one snapshot per day, the file holds multiple years of history in a few hundred KB — no query engine is needed for "list all" or "get the two most recent."

### A pre-existing path convention, not a new issue

`Path("data") / "agent_reports"` is a relative path, resolved against the process's working directory. Verified this phase: the real, already-running `kill_switch.py` and `safe_action_executor.py` state files already live under `fastapi_service/data/agent_reports/`, not the repo-root `data/agent_reports/`, because the FastAPI process's cwd is `fastapi_service/`. `daily_snapshot_store.py` uses the identical `Path("data") / "agent_reports"` default, so it lands in the same place, for the same reason, consistent with both of its precedents. This is not a bug introduced by Phase 2 — it is the codebase's existing, already-accepted behavior, and Phase 2 deliberately did not deviate from it (see the Bug Discovery section of `SMART_PHASE2_IMPLEMENTATION_REPORT.md`).

## Idempotency: Option A chosen (update in place)

The store's `upsert()` is keyed by `snapshot_date`. Calling it twice for the same date does not create a second record — the dict-keyed-by-date structure makes a duplicate "official" record for one date impossible to represent. On a re-capture:
- `created_at` is preserved from the first capture.
- Every other field, including `updated_at`, is replaced with the freshly recomputed values.

**Why Option A over Option B (reject duplicates):** the point of "the daily snapshot" is to represent the best-known reading for that calendar date. If Option B were chosen, a snapshot captured once at 7 AM would stay locked in even if the underlying Excel data was corrected or updated later the same day — a legitimate re-run (manual, or a retried scheduled job) would be refused and the stale earlier reading would persist as "official." Option A always gives the most current, accurate reading for a date without ever creating a second record. Live-verified this phase (see `SMART_PHASE2_TEST_REPORT.md`): capturing `2026-09-01` twice, once with different underlying values, left exactly one record for that date holding the second capture's values, with `created_at` unchanged.

## DailySnapshot fields

```json
{
  "snapshot_date": "2026-09-04",
  "captured_at": "2026-09-04T11:39:09.345968+00:00",
  "created_at": "2026-09-04T11:39:09.345968+00:00",
  "updated_at": "2026-09-04T11:39:09.345968+00:00",
  "sales": {
    "data_quality": "real",
    "source": "utils/sales_loader.py via agent_core._shared_sales_data (authoritative sales register)",
    "most_recent_recorded_date": "2026-06-10",
    "most_recent_recorded_revenue": 30230.0,
    "most_recent_recorded_transaction_count": 2,
    "is_today": false,
    "freshness_warning": "Most recent sales record is 2026-06-10 — 86 days old. ..."
  },
  "outstanding": {
    "data_quality": "real",
    "source": "smart_accounts.calculate_outstanding_analysis() via OutstandingAgent (authoritative)",
    "total_outstanding": 17534732.53,
    "overdue_count": 75
  },
  "inventory": {
    "data_quality": "real",
    "source": "utils/stock_loader.get_stock_summary() via InventoryAgent",
    "total_products": 140,
    "low_stock": 44,
    "out_of_stock": 25
  },
  "metadata": {
    "triggered_by": "manual | scheduler",
    "captured_by_role": "md",
    "agent_errors": []
  }
}
```

Every numeric field above was live-verified this phase against the real running system (see `SMART_PHASE2_TEST_REPORT.md`) — this is not a hypothetical shape.

### What is deliberately NOT stored

- **No raw Excel rows or dataframes.** Only 3 outstanding fields, 5 sales fields, and 3 inventory fields are persisted per day — never a workbook dump.
- **No stock VALUE figure.** The only monetary stock figure in this codebase (`load_stock_value_from_sqlite()`) is the already-known-STALE SQLite one; snapshotting it daily would silently manufacture a false sense of a "tracked-over-time" figure for something that barely changes because its source barely changes. Only the live, real current-stock counts (`low_stock`, `out_of_stock`, `total_products`) are stored.
- **No `BusinessMonitoringAgent`-derived outstanding or inventory figures.** See the Data Authority section below.
- **No SQLite `outstanding` table figure, no billing-register figure, no forecasting-derived outstanding figure.** Only the one authoritative pipeline.

## Data Authority Rule — exactly one outstanding value per snapshot

`agent_core/snapshots/snapshot_capture.py` dispatches `OutstandingAgent` with `capabilities=["TOTAL_OUTSTANDING"]` only — the exact same call OutstandingAgent's own `TOTAL_OUTSTANDING` capability makes to `smart_accounts.calculate_outstanding_analysis()` (the sole authoritative pipeline, unchanged since Phase 2.5). It never calls:

- `agent_core.agents._shared_financial_data.load_correct_outstanding()` (`BusinessMonitoringAgent`'s own "outstanding" signal's source) — even though `DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md` §2 found this currently agrees with the authoritative figure exactly, it is a separate, independently-computed code path and was excluded from Phase 1's live dashboard for the same reason it is excluded from every snapshot here: two independently-computed "outstanding" numbers must never sit side by side, or be persisted side by side, regardless of whether they agree today.
- `data/permaweld.db`'s `outstanding` table (confirmed non-authoritative, ₹24,496,514.57 at last check).
- Any billing-register-derived figure (Predictions Cash Flow, Working Capital).

If `OutstandingAgent`'s `TOTAL_OUTSTANDING` capability itself returns anything other than `data_quality: "real"` (e.g. the agent is skipped for a non-`md` role, or the underlying Excel read fails), the snapshot's `outstanding` section is stored as `{"status": "DATA_NOT_AVAILABLE", "source": "..."}` — never a fallback to a different, non-authoritative source, and never a fabricated `0`.

## Freshness & quality metadata preserved per snapshot

Every section carries `data_quality` (`"real"` or the section is `DATA_NOT_AVAILABLE` outright — never silently upgraded) and `source` (a human-readable string naming the exact function/agent). The sales section additionally carries `freshness_warning`, reusing `agent_core.agents._shared_sales_data.sales_freshness_warning()` unchanged (the real, MAX-date-based check). No new freshness check was invented for the live stock source, consistent with `SMART_STOCK_DATA_AUDIT.md` §8's correction from Phase 1 — none exists, and Phase 2 does not fabricate one.
