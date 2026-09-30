# Sales Intelligence Alert Rules

`next-app/lib/domain/alert-center.ts::salesAlertsToUnified()`. Category `sales` added to the Smart Alert Center's existing taxonomy (`outstanding`/`stock`/`quotation`/`automation`/`data_quality`).

## Source (real, already-shipped — nothing new computed)

`DailySummary.sales` — the SAME `["daily-summary"]` response (`POST /agent-core-test/daily-summary`, md-only) the MD Command Center already fetches. Two real fields are reshaped:

### 1. `sales.findings[]` — SalesIntelligenceAgent's own real, already-threshold-driven findings

| Finding type | Real rule (verbatim from `agent_core/agents/sales_intelligence_agent.py` / `_shared_sales_data.py`) | Severity source |
|---|---|---|
| `monthly_revenue_drop` | Compares the last two entries of the real chronological monthly revenue series; fires when the drop is ≥15% (`agent_core/config/monitoring_thresholds.py::DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT`) | The backend's own `severity` field on the finding (already `"high"`), uppercased |
| `customer_concentration` | Fires when the single top client's revenue share ≥30% (`compute_concentration_risk()`) | Backend's own `severity` (already `"medium"`), uppercased |
| `product_concentration` | Fires when the top product category's revenue share ≥60% (same function) | Backend's own `severity` (already `"medium"`), uppercased |

No other finding type exists in `SalesIntelligenceAgent` today. `mapFindingSeverity()` uppercases whatever real severity string the backend sends; if a finding ever arrived with a missing or unrecognized severity value, it falls back to a fixed, disclosed `MEDIUM` — never guessed as `CRITICAL`, and never silently dropped.

### 2. `sales.most_recent_day.freshness_warning` — real, already-computed data-freshness signal

`_shared_sales_data.py::sales_freshness_warning()` — real: computes `age_days` from the max date actually present in the 5-fiscal-year sales register; returns a real message when `age_days > 30`, otherwise `None`. Reshaped into its own alert with a fixed `MEDIUM` severity (a data-freshness note, not a computed business risk) and the real warning text as its explanation — never fabricated.

## What was deliberately NOT built

Per the audit (`SMART_PHASE8_ARCHITECTURE_AUDIT.md` §3): a separate "unusual sales pattern" category, distinct from `monthly_revenue_drop`, does not exist anywhere in this codebase — no seasonality/z-score/pattern-detection rule was found. Building one would mean inventing a new financial threshold, explicitly out of scope. If sales data cannot support a category honestly, it is simply not shown as an alert — never fabricated.

## Alert shape

Each sales alert carries the same `UnifiedAlert` fields as every other category:

- `id`: `sales:${type}:SalesIntelligenceAgent` (findings) or `sales:sales_data_freshness:SalesIntelligenceAgent` (freshness).
- `category`: `"sales"`.
- `source`: `"SalesIntelligenceAgent.findings"` or `"SalesIntelligenceAgent.most_recent_day"`.
- `timestamp`: the daily-summary's own real `generated_at` — the real time this specific finding was observed, not a fabricated detection time.
- `dataFreshness`: `"real"`.
- `recommendedAction`: fixed copy — "Review the sales finding and confirm whether follow-up is needed."
- `href`: `/command-center` (the Sales Attention Summary card).

## Role access

`sales` is **md-only**, mirroring `["daily-summary"]`'s own real backend gate (`_require_md` in `fastapi_service/routers/agent_core_test.py`) — not a separately-invented restriction. No desk role has any legitimate access path to `SalesIntelligenceAgent`'s findings today; inventing a desk1-facing route for this phase was out of scope (see `PHASE8_KNOWN_LIMITATIONS.md`).

## Where it appears

- `/alert-center` — an md-only "Sales Intelligence" source alongside Outstanding/Stock/Quotation/Agent Core monitoring.
- `/command-center` — its own "Sales Attention Summary" card, plus rolled into the Management Attention Panel and Top Priority Issues like every other category.
- Voice: "How are sales?" (new `sales_summary` intent, md-only) speaks the real most-recent-day figure plus the top finding, if any — see `VOICE_INTELLIGENCE_PHASE8_REPORT.md`.
