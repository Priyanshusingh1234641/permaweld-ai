"""Configurable default thresholds for Business Monitoring / Financial Agent
anomaly detection.

Per Phase 2 instructions: "Only include metrics that actually exist." The
Financial Data Capability Audit (FINANCIAL_AGENT_CAPABILITY_REPORT.md) found
that PROFIT and EXPENSE figures in this codebase (smart_accounts.py's `cogs`,
`salaries_est`, `rent_est`, `admin_est`, `tax_est`, `net_profit`) are fixed
percentage-of-revenue assumptions, not real expense/payroll records — an
"anomaly" against a formula that is itself a fixed percentage of revenue is
definitionally impossible (it would just track revenue). PROFIT_DROP_PERCENT
and EXPENSE_INCREASE_PERCENT are therefore deliberately NOT defined here.

OUTSTANDING_INCREASE_PERCENT (period-over-period) is also not defined: the
outstanding data source is a single current snapshot with no stored history
of a prior period's total anywhere in the codebase, so a period-over-period
percentage cannot be computed today. OUTSTANDING_AGING_CRITICAL_AMOUNT is
used instead — a real, currently-computable signal (rupee amount sitting in
the oldest aging bucket of the correct, verified outstanding source — see
PHASE2_PREFLIGHT_REPORT.md Issue 8).

These are policy defaults a business owner can tune — nothing in this module
enforces anything by itself; agents read these values.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MonitoringThresholds:
    # Revenue: percentage month-over-month drop (from forecasting.py's real
    # chronological growth_rate) that counts as a significant decline.
    REVENUE_DROP_PERCENT: float = 15.0

    # Stock: absolute counts (get_stock_summary()'s low_stock/out_of_stock
    # fields are already real counts against the existing <5-units low-stock
    # rule baked into utils/stock_loader.py — these thresholds gate how many
    # such products before it's worth a finding, not the per-product cutoff).
    LOW_STOCK_COUNT_THRESHOLD: int = 10
    OUT_OF_STOCK_COUNT_THRESHOLD: int = 5

    # Outstanding: absolute rupee amount sitting in the oldest available
    # aging bucket(s) of the verified-correct outstanding source.
    OUTSTANDING_AGING_CRITICAL_AMOUNT: float = 500_000.0

    # Inventory (Phase 3): a product with this many units or more in
    # current_stock AND zero recorded dispatches in the movement log
    # (utils/stock_loader.get_dispatch_df()) is flagged as a candidate for
    # "excess stock" — a heuristic definition (see
    # INVENTORY_AGENT_CAPABILITY_REPORT.md), since no formal max-stock or
    # reorder-ceiling reference exists anywhere in the source data.
    EXCESS_STOCK_MIN_UNITS: float = 50.0

    # Inventory (Phase 3): how many slow-moving/excess products before it's
    # worth a BusinessMonitoringAgent finding (mirrors LOW_STOCK_COUNT_THRESHOLD's
    # "gate the count, not the per-product cutoff" pattern).
    INVENTORY_RISK_COUNT_THRESHOLD: int = 10

    # Dispatch Consumption Trends (Phase 12, Part 4): the real Dispatch Log
    # (utils/stock_loader.get_dispatch_df()) has only 115 rows across ~3
    # months in this environment — most individual products have only 1-2
    # recorded dispatch events. Calling something a "trend" below this many
    # distinct dispatch dates for a product would be a low-confidence guess
    # dressed as intelligence, so a product with fewer than this many
    # distinct dispatch dates is reported DATA NOT AVAILABLE rather than
    # classified increasing/decreasing/steady.
    DISPATCH_TREND_MIN_EVENTS: int = 3

    # Once a product has enough events to classify, this is the % difference
    # between the earlier and more recent half of the available window
    # required to call it INCREASING/DECREASING rather than STEADY — the
    # same kind of disclosed "significant change" threshold
    # REVENUE_DROP_PERCENT above already establishes for sales.
    DISPATCH_TREND_CHANGE_PERCENT: float = 20.0

    # Product Sales Trends (Phase 12, Part 5): a fiscal year still being
    # recorded (the real, currently-open year) has far fewer transactions
    # than a completed year purely because it isn't over yet — confirmed
    # live: the real 2026-27 sheet has 159 records vs 750-840 for each
    # complete prior year. Comparing against a year this thin would flag
    # almost every product as "DECREASING" for no real reason. A year with
    # fewer than this fraction of the highest transaction count seen across
    # all years is treated as still-accumulating and excluded from the
    # year-over-year comparison — an objective completeness check on real
    # transaction counts, not an invented fiscal-year-end date.
    PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO: float = 0.5


DEFAULT_THRESHOLDS = MonitoringThresholds()
