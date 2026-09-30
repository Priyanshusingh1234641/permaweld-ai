# SALES_AGENT_CAPABILITY_REPORT.md

Built entirely on `utils/sales_loader.py`'s real, live sales register (3,309 records,
5 fiscal years — see `SALES_DATA_AUDIT.md`), via `agent_core/agents/_shared_sales_data.py`.
Does not reuse or adapt `agents/sales_agent.py` (confirmed broken — crashes with
`KeyError: 'status'` against real data).

## Capabilities — all 10 implemented, verified against real data

| Capability | Status | Basis |
|---|---|---|
| SALES_SUMMARY | Real | total revenue (₹33.17 crore across all years), transaction count (3,309), unique clients (506), unique products (304), date range, freshness warning |
| PERIOD_COMPARISON | Real | latest vs. previous fiscal year, explicitly caveated that the latest year may be partial |
| CUSTOMER_ANALYSIS | Real | top-10 client revenue share + per-client breakdown |
| PRODUCT_ANALYSIS | Real | revenue by `product_category` (12 real categories) |
| TOP_PRODUCTS | Real | top 15 products by revenue |
| TOP_CUSTOMERS | Real | top 15 clients by revenue |
| SALES_ANOMALIES | Real, deterministic | month-over-month revenue-drop threshold (reuses `REVENUE_DROP_PERCENT` from Phase 2's `monitoring_thresholds.py` — not a new threshold), explicitly caveated that the most recent month may be incomplete |
| REVENUE_ANALYSIS | Real | a genuinely chronological monthly series (51 real months, `YYYY-MM` keyed) — explicitly distinguished from `smart_accounts.calculate_pl()`'s month-name-only, cross-year-summed series |
| GROWTH_ANALYSIS | Real | year-over-year growth % across all 5 fiscal years |
| SALES_RISK | Real, deterministic | customer/product revenue-concentration threshold checks (shared with `BusinessMonitoringAgent`'s new `sales_risk` signal — one rule, not duplicated) |

No capability returns `DATA_NOT_AVAILABLE` by default against the current real data —
every one has genuine data support. `DATA_NOT_AVAILABLE` is still returned defensively
where a specific precondition isn't met (e.g. `PERIOD_COMPARISON` with fewer than 2
fiscal years present, or an empty DataFrame from a data-source failure).

## What is NOT fabricated

- No salesperson-based analysis is offered — the `salesperson` field is confirmed 100%
  empty across all 3,309 records (see `SALES_DATA_AUDIT.md`), so no capability
  references it.
- `SALES_ANOMALIES` explicitly flags that the most recent month in the register may be
  an in-progress period, not a genuine decline — verified this session: the real
  detected "84.3% drop" from 2026-05 to 2026-06 coincides exactly with the sales
  register's own last recorded date (2026-06-10), consistent with an incomplete month
  rather than an actual collapse. The finding is still surfaced (not suppressed — "do
  not hide discrepancies"), but with the caveat attached.

## `agents/sales_agent.py` — final status

**Not fixed. Not adapted. Not registered.** Per `SALES_DATA_AUDIT.md`'s investigation:
confirmed broken (crashes on first use against real data), not live, not used by the
production application. `SalesIntelligenceAgent` was built fresh against the real schema
instead, consistent with how `FinancialAgent` (Phase 2) was built fresh rather than
adapting the old, Streamlit-only `agents/financial_agent.py`.

## Safety

Never imports or calls `utils/data_entry.add_sales_entry` or any other write function.
Never sets `requires_approval`. `actions` is always empty — every finding surfaces only
as a plain-text recommendation for a human to act on.
