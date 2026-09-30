# FORECASTING_AGENT_CAPABILITY_REPORT.md

Built as `agent_core/agents/forecasting_agent.py` — a thin, honest wrapper over
`forecasting.py`'s existing functions (see `FORECASTING_CAPABILITY_AUDIT.md` for the
full function-by-function audit). `forecasting.py` itself was **not rewritten** — nothing
found during the audit required it.

## Capabilities — all 4 implemented, each explicitly labeled

| Capability | Status label | Method | Freshness |
|---|---|---|---|
| SALES_FORECAST | `STALE_DATA` (when the source DB is >14 days old, which it currently is) | `forecasting.forecast_next_month_revenue()` — real 3-month moving average on real chronological data | ~60 days stale (on-demand sync only) |
| DEMAND_FORECAST | `HEURISTIC_FORECAST` (always) | `forecasting.predict_stock_demand()` — fixed 15%-of-value formula, not real velocity | ~60 days stale |
| INVENTORY_FORECAST | `OK` | Real dispatch-log velocity ranking (Phase 3's `_shared_inventory_data.py` — reused, not duplicated); deliberately does NOT use `import_planning.get_sales_velocity()`, whose "velocity_score" is a misleading stock-value quartile, not real movement | ~3-month-old dispatch window |
| TREND_PROJECTION | `OK` | `forecasting.analyze_business_risks()` — 4 real deterministic threshold checks, wrapped as-is | Mixed (FX rate live; other checks ~60-day-stale SQLite) |

Every non-`DATA_NOT_AVAILABLE` result includes, per Phase 4's explicit requirement:
`method`, `data_period`, `data_freshness`, `confidence`, `limitations` — verified by a
dedicated test (`tests/test_phase4_agents.py::test_every_forecast_reports_required_confidence_fields`).

## No forecast is ever presented as guaranteed

Every `limitations` list includes an explicit statement to that effect (e.g. SALES_FORECAST's
limitations include "This is an estimate, not a guaranteed figure."), and the `status`
field itself (`STALE_DATA` / `HEURISTIC_FORECAST` / `OK`) makes the reliability level
visible at a glance rather than requiring the caller to read prose to find out.

## The Collection Risk discrepancy — surfaced, not hidden

`TREND_PROJECTION`'s wrapped `analyze_business_risks()` includes a "Collection Risk"
item when triggered. **Confirmed this session**: it reads `data/permaweld.db`'s
`outstanding` table — a third, separate outstanding pipeline, distinct from the
corrected `smart_accounts.py` source `OutstandingAgent` uses. Live-tested this session:
the SQLite pipeline reported **₹2.45 crore** ("Rs 245.0L") outstanding, while the
corrected, verified `OutstandingAgent`/`smart_accounts.py` pipeline reports **₹1.75
crore**. These are genuinely different figures from genuinely different, unreconciled
data pipelines — not a rounding difference. Every Collection Risk item this agent
returns carries an explicit `source_caveat` field pointing the caller to
`OutstandingAgent` for the authoritative figure, rather than silently presenting a
second, conflicting number as if it were equally trustworthy.

## What is real vs. estimated (summary)

| Field | Real or estimated? |
|---|---|
| `sales_forecast.forecast_next_month_revenue` | Real (moving average), but on stale data |
| `demand_forecast.*` | Fully heuristic — fixed formula |
| `inventory_forecast.fastest_moving_products` | Real (actual dispatch quantities) |
| `trend_projection.risks[FX Risk]` | Real (live FX rate) |
| `trend_projection.risks[Collection Risk]` | Real query, but non-authoritative source (see above) |
| `trend_projection.risks[Stock/Customer Concentration]` | Real (SQLite `stock`/`sales` tables) |

## Safety

Never writes anywhere. Never sets `requires_approval`. `actions` is always empty.
