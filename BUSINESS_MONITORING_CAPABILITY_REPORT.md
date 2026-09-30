# BUSINESS_MONITORING_CAPABILITY_REPORT.md

Which of the "possible signals" listed in the Phase 2 spec (Revenue, Profit, Expenses,
Outstanding, Inventory, Sales) are actually backed by real, currently-computable data —
and why the other two were excluded — verified empirically against real data this
session (see `FINANCIAL_AGENT_CAPABILITY_REPORT.md` for the underlying source audit;
this document focuses on what's specific to monitoring/threshold behavior).

---

## Enabled signals

### Revenue
SOURCE: `forecasting.py::forecast_next_month_revenue()` (root), via
`data/permaweld.db`'s `sales` table — a real chronological time series.
COMPARISON TYPE: genuinely historical — real month-over-month growth rate from real
prior months, not a synthetic estimate.
FRESHNESS CAVEAT: `data/permaweld.db` is only updated by an on-demand sync
(`POST /api/live-sync/sync`), never automatically — confirmed this session to be ~60
days stale (last sync 2026-07-05, `data/sync_status.json`). The agent surfaces this
warning on every call rather than silently trusting the number.
THRESHOLD: `REVENUE_DROP_PERCENT = 15.0` (configurable, `agent_core/config/
monitoring_thresholds.py`) — a month-over-month drop at or beyond this percentage is a
HIGH-severity finding.
VERIFIED LIVE: yes — this session's real-data run returned `growth_rate_pct: 24.3`,
`trend: "Growing"`, `confidence: "High"` (12+ months of history), i.e. no finding
triggered on the day this was written, which is itself evidence the threshold logic
correctly distinguishes "fine" from "significant drop."

### Outstanding
SOURCE: `utils/outstanding_loader.py`'s pre-aggregated category/aging summary sheet —
the same verified-correct source `FinancialAgent` uses, NOT
`smart_accounts.calculate_outstanding_analysis()` (confirmed broken, see
`PHASE2_PREFLIGHT_REPORT.md` Issue 8).
COMPARISON TYPE: **threshold only** — the source is a single current snapshot; no prior
period's total is persisted anywhere in this codebase to compare against, so there is no
real "increase vs. last period" trend available today. This is stated plainly in the
agent's own output (`comparison_type` field) rather than implying a trend exists.
THRESHOLD: `OUTSTANDING_AGING_CRITICAL_AMOUNT = ₹500,000` — combined amount in the
180+/360+ day aging buckets at or above this triggers a HIGH-severity finding.
VERIFIED LIVE: yes — real data this session showed ₹607,061 in the 180+ day bucket,
correctly triggering the HIGH finding.

### Inventory (stock)
SOURCE: `utils/stock_loader.py::get_stock_summary()` — real product counts
(`total_products`, `low_stock`, `out_of_stock`; `low_stock` already uses a
`0 < current_stock < 5` rule baked into that function itself).
COMPARISON TYPE: threshold only, same reasoning as Outstanding — no persisted history of
prior stock counts exists.
THRESHOLDS: `OUT_OF_STOCK_COUNT_THRESHOLD = 5` (HIGH), `LOW_STOCK_COUNT_THRESHOLD = 10`
(MEDIUM).
VERIFIED LIVE: yes — real data this session showed 140 products, 44 low-stock, 25
out-of-stock, correctly triggering a HIGH finding (25 ≥ 5).
NOTE: `get_stock_summary()['total_value']` is hardcoded to `0` in the existing function
(not computed) — this agent does not surface it as if it were real.

---

## Excluded signals, and why

### Profit
Every profit-related figure available in this codebase
(`smart_accounts.calculate_pl()`'s `gross_profit`, `ebitda`, `net_profit`, margins) is
computed as a fixed percentage of revenue or a hardcoded constant — not from real
expense/payroll records (see `FINANCIAL_AGENT_CAPABILITY_REPORT.md`'s "What IS real
data" table). A "profit drop" threshold against a number that is definitionally a fixed
multiple of revenue would only ever fire in lock-step with the Revenue signal — it would
not add new information, and presenting it as an independent monitored signal would
imply a level of data reliability that doesn't exist. Excluded per "only include metrics
that actually exist."

### Expenses
Same reasoning as Profit — `cogs`, `salaries_est`, `rent_est`, `admin_est` are all
synthetic. Excluded for the same reason.

### Sales (as a signal distinct from Revenue)
Considered and folded into Revenue rather than added separately: both draw from the same
underlying `sales_data.xlsx`/`data/permaweld.db` sales records. A separate SALES
threshold would either duplicate the Revenue finding exactly or require inventing a
different metric (e.g. transaction count) that wasn't asked for and isn't validated
against real thresholds here. Not implemented as its own signal in Phase 2.

---

## Threshold configuration

All thresholds live in `agent_core/config/monitoring_thresholds.py` as a single
`MonitoringThresholds` frozen dataclass with a module-level `DEFAULT_THRESHOLDS`
instance — a business owner (or a future settings UI) can override defaults without
touching agent logic. Only the three fields backing enabled signals exist;
`PROFIT_DROP_PERCENT`/`EXPENSE_INCREASE_PERCENT`/`OUTSTANDING_INCREASE_PERCENT` (all
listed as "possible structure" in the Phase 2 spec) were deliberately NOT added, per the
exclusions above and per "only include metrics that actually exist."

## Output shape

Every run returns, per the Phase 2 spec's required shape: `findings` (list of
`{signal, type, severity, message, value, threshold}`), `recommendations` (deterministic,
rule-based strings — no LLM call), `data.automation_events` (plain-dict
`AutomationEvent`-shaped records — returned, never dispatched; see
`agent_core/integrations/automation_trigger.py` for the separate, opt-in mechanism that
would actually run something in response to one), and an overall `risk_level` (the
highest severity across all three signals). The agent never sets `requires_approval`
and never appears in `actions` beyond descriptive `{"type": "suggested", ...}` entries —
it takes no action itself.
