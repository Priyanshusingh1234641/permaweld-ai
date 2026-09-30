# FORECASTING_CAPABILITY_AUDIT.md

Every forecasting-related function in the codebase, inspected and tested against real
data this session — not assumed from prior phases.

---

## `forecasting.py::forecast_next_month_revenue()`

FORECASTING_DATA_SOURCE: `data/permaweld.db`'s `sales` table (SQLite,
Tally-derived), via `SELECT substr(date,1,7) as month, SUM(amount)... GROUP BY month`.
MODEL/METHOD: 3-month simple moving average, with a growth-rate adjustment
(`ma3 * (1 + growth*0.5)`) — a real, if simple, statistical method, not a
fixed-percentage-of-revenue guess.
INPUT REQUIREMENTS: at least 2 months of real chronological data (3+ for "High"
confidence).
OUTPUT: `forecast`, `current_month`, `avg_3months`, `growth_rate`, `trend`, `confidence`,
`monthly_data`.
DATA LIMITATIONS: source table is confirmed **60 days stale** this session (only updated
by an on-demand sync, `POST /api/live-sync/sync`, never automatically).
CURRENT STATUS: confirmed working this session — real output: `forecast: ₹5,139,220`,
`confidence: High`, based on genuinely chronological monthly aggregates.
LIVE: **YES** — reachable via `fastapi_service/routers/forecasting.py::/revenue`
(`GET /api/forecasting/revenue`).

## `forecasting.py::predict_stock_demand()`

FORECASTING_DATA_SOURCE: `data/permaweld.db`'s `stock` table (same SQLite DB, ~60 days
stale — confirmed in Phase 3).
MODEL/METHOD: **not a real demand model** — `monthly_demand_est = value * 0.15 /
(rate+1)`, a fixed-percentage-of-value formula. `days_remaining` is derived from that
same synthetic figure.
INPUT REQUIREMENTS: non-empty `stock` table.
OUTPUT: `product_name`, `category`, `closing_bal`, `days_remaining`, `restock_by`,
`urgency`.
DATA LIMITATIONS: both stale (~60 days) AND heuristic (the formula, not real velocity).
CURRENT STATUS: confirmed working (returns real rows), but the "demand" figure itself
is not derived from real historical movement.
LIVE: **YES** — `GET /api/forecasting/demand`. Already reused, with this exact caveat,
by Phase 3's `InventoryAgent`'s `FORECAST` mode.

## `forecasting.py::analyze_business_risks()`

FORECASTING_DATA_SOURCE: mixed — live USD/INR rate (`get_usd_rate()`, external API);
`data/permaweld.db`'s `outstanding` table (SQLite); `data/permaweld.db`'s `stock` table;
`data/permaweld.db`'s `sales` table.
MODEL/METHOD: four independent deterministic threshold checks (FX rate > ₹95;
outstanding > ₹10L; single stock category > 60% of total value; single customer > 30% of
revenue) — real thresholds, real underlying real data, not synthetic estimates.
OUTPUT: a list of `{category, level, risk, impact, mitigation}` dicts.
DATA LIMITATIONS: **confirmed this session — the "Collection Risk" item's outstanding
figure comes from `data/permaweld.db`'s `outstanding` table, a THIRD, SEPARATE
outstanding data pipeline distinct from both `smart_accounts.py` (corrected in Phase 2.5)
and `utils/outstanding_loader.py`.** Spot-checked this session: one row showed
`overdue_days: 1819` (~5 years) — this table's data does not appear to be reconciled
with or as current as the corrected Excel-based pipeline Phase 2.5/3 fixed and verified.
**This specific risk item must not be treated as authoritative outstanding data** — the
already-built `OutstandingAgent` (Phase 3) remains the correct source for that. The other
three risk checks (FX, stock concentration, customer concentration) don't have this
issue — they're each single-source and real.
CURRENT STATUS: confirmed working — all four `try/except` blocks executed successfully
against real tables this session (no silent failures).
LIVE: **YES** — reachable via `GET /api/forecasting/risks`.

## `forecasting.py::get_ai_forecast()`

An AI-narrated summary combining the three functions above via `utils/ai_helper.ask_claude`
— single-shot, not itself a forecast, just a natural-language wrapper. Live via
`GET /api/forecasting/ai-summary`. Not independently audited further — it doesn't compute
anything new beyond what's already characterized above.

## `import_planning.py::get_sales_velocity()` — investigated, NOT reused

Despite its name, this does **not** measure real sales velocity. It reads the same
`stock` table and computes a `velocity_score` via `pd.qcut` on **stock value**
(quartile-bucketed), and a `days_remaining` from **yet another** fixed-percentage
assumption — "monthly consumption = 10% of stock value" (note: a *different* percentage
than `predict_stock_demand()`'s 15%, despite modeling the same concept — the two
functions are not reconciled with each other). This is a misleadingly-named heuristic,
not a real movement-based measure. **Not exposed by the Forecasting Agent** — Phase 3's
`InventoryAgent` already has a genuinely real movement signal
(`utils/stock_loader.get_dispatch_df()`, 115 real dispatch transactions), and that is
reused instead (see Part 4 below) rather than this misleading alternative.

---

## Summary table

| Function | Real or heuristic? | Fresh or stale? | Live today? |
|---|---|---|---|
| `forecast_next_month_revenue()` | Real (moving average on real chronological data) | Stale (~60 days) | Yes |
| `predict_stock_demand()` | Heuristic (fixed 15%-of-value formula) | Stale (~60 days) | Yes |
| `analyze_business_risks()` (FX/stock/customer) | Real (threshold checks on real data) | Live-ish (FX rate live; stock/sales table ~60 days stale) | Yes |
| `analyze_business_risks()` (Collection Risk item) | Real query, but a THIRD, unreconciled outstanding pipeline | Unknown/unverified freshness, one sampled row 1819 days overdue | Yes, but flagged as non-authoritative |
| `get_sales_velocity()` | Misleadingly-named heuristic (value quartiles, not movement) | Stale | Not exposed by this phase's agent |
