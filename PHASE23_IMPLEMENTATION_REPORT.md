# Phase 23 — Implementation Report

Continuous Learning Foundation: real, working evidence collection, feedback tracking, and honest readiness assessment — no model training, no fabricated data.

## Architecture discovery (targeted, not a repo-wide audit)

Verified directly from current source before writing any code:
- **Historical evidence persisted today**: `daily_snapshots.json` (zero records), `alert_lifecycle.json` (8 records, single day), `agent_activity_log.json`. All use the same `Path("data") / "agent_reports"` convention.
- **Real predictions**: none exist in a trackable form. `InventoryAgent._forecast()` and `/predictions/cash-flow|tender-win|pricing` are live, on-demand, recomputed-every-call analytical views with no persisted identity or target date — confirmed by reading each directly. Per this phase's own rule, no prediction was fabricated to populate the tracker; the Prediction category starts, and remains, genuinely empty.
- **Real recommendations**: `fastapi_service/services/daily_summary.py::build_recommendation_feed()` — real, deterministic, already-shipped (`/recommendations` page). Had no stable ID and no feedback tracking of any kind before this phase.
- **No existing acceptance/rejection/outcome/confidence tracking existed anywhere.**
- **Reused storage convention**: the exact dataclass + JSON-file pattern `agent_core/alerts/alert_acknowledgement_store.py` already established.
- **Scheduler chosen**: extended the existing 7am `snapshotScheduler.ts` (isolated, PID-locked, already tested) rather than adding a 6th cron job — it already runs once daily and, via a single new proxied call, reuses the exact same already-dispatched agent outputs recommendations are built from.

## What was implemented

**Python (`agent_core/learning/`)**: `evidence_store.py` (durable, deduplicated JSON store — doubles as Part E's "Learning Memory," not a separate parallel store), `recommendation_tracker.py` (assigns stable IDs, tracks NEW→VIEWED→ACCEPTED/REJECTED from real events only), `outcome_tracker.py` (honestly reports why no real outcome data exists, per category), `evaluation.py` (never returns CORRECT/INCORRECT without a real outcome — currently always INSUFFICIENT_DATA/PENDING), `training_readiness.py` (per-category NOT_READY/COLLECTING_DATA/READY_FOR_EVALUATION counts; `training_readiness` is always `THRESHOLD_NOT_DEFINED` — no minimum dataset size has ever been approved).

**FastAPI**: `routers/learning.py` (5 endpoints, md-only, thin HTTP layer only) reuses the existing `daily_summary()` function call-for-call for evidence capture — zero recommendation logic duplicated. Registered in `main.py`.

**Express**: `routes/learning.routes.ts` (proxies, `requireRole("md")`, forwards real FastAPI error codes). Registered in `app.ts`. `snapshotScheduler.ts`'s `runSnapshotJob()` now also calls the capture endpoint after its existing snapshot capture, wrapped in its own try/catch so a learning-evidence failure can never mark the snapshot job itself as failed.

**Frontend**: `/learning-intelligence` (md-only, matching `RequireRole allow={["md"]}`), covering all 6 requested sections. Every "no data" state says so explicitly (`DATA NOT AVAILABLE`, `NOT_READY`, `THRESHOLD_NOT_DEFINED`) — no chart, no fabricated trend. Nav item added (Brain icon, `AI & Automation` group, md-only).

## Data authority preserved

Zero files under `Outstanding`/`Stock`/`Sales`/`Quotation`-authoritative code paths were touched. The learning layer only ever reads the output of `daily_summary()` (itself unmodified) and writes to its own isolated `learning_evidence.json`. No Kill Switch, Approval Engine, or business-record code was touched.

## Files created

```
agent_core/learning/__init__.py
agent_core/learning/evidence_store.py
agent_core/learning/recommendation_tracker.py
agent_core/learning/outcome_tracker.py
agent_core/learning/evaluation.py
agent_core/learning/training_readiness.py
fastapi_service/routers/learning.py
server/src/routes/learning.routes.ts
server/tests/routes.learning.test.ts
server/tests/services.snapshotScheduler.test.ts
next-app/types/learning.ts
next-app/lib/api/learning.ts
next-app/hooks/use-learning.ts
next-app/app/(dashboard)/learning-intelligence/page.tsx
next-app/tests/learning-intelligence-page.test.tsx
tests/test_phase23_learning_foundation.py
PHASE23_IMPLEMENTATION_REPORT.md
PHASE23_TEST_REPORT.md
```

## Files modified

```
fastapi_service/main.py                          (+learning router registration)
server/src/app.ts                                (+learning route mount)
server/src/services/snapshotScheduler.ts         (+recommendation evidence capture after snapshot capture)
next-app/components/layout/nav-config.ts         (+Learning Intelligence nav item, md-only)
next-app/tests/nav-config.test.ts                (+1 assertion)
```

No file under `agent_core/agents/`, `fastapi_service/routers/{overview,accounts,client,outstanding_intelligence,stock_intelligence}.py`, or `web/` was touched.

## `web/` confirmation

```
$ git status --porcelain -- web
?? web/
```
Untracked directory only — unchanged.

## Git status

No `git init`, `add`, `commit`, `reset`, or `clean` command was run. No backup was created. The repository still has zero commits.
