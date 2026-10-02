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

OUTSTANDING_AGING_CRITICAL_AMOUNT (below) predates the Phase 2 Daily
Snapshot Store (agent_core/snapshots/daily_snapshot_store.py) — at the time
it was written, the outstanding data source really was a single current
snapshot with no stored history anywhere, so a period-over-period
percentage could not be computed. It remains useful as a real,
currently-computable signal (rupee amount sitting in the oldest aging
bucket of the correct, verified outstanding source — see
PHASE2_PREFLIGHT_REPORT.md Issue 8) and is NOT replaced by the thresholds
below.

OUTSTANDING_CHANGE_PERCENT and STOCK_COUNT_CHANGE_PERCENT (Phase 65) ARE
now computable: agent_core.snapshots.snapshot_comparison.build_daily_comparison()
already compares the two most recently captured daily snapshots and
returns a real percentage_change for outstanding, low_stock, and
out_of_stock — this module only supplies the materiality bar for when that
real, already-computed change counts as a business-intelligence insight
worth surfacing, the same role REVENUE_DROP_PERCENT already plays for
sales. When fewer than two snapshots exist yet, that comparison honestly
reports DATA_NOT_AVAILABLE — these thresholds are never applied to an
estimated or interpolated figure.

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

    # Proactive Business Analyst (Phase 65): the materiality bar for the two
    # most recently captured daily snapshots' real percentage_change
    # (agent_core.snapshots.snapshot_comparison.build_daily_comparison())
    # to become a BUSINESS_INTELLIGENCE insight, the same role
    # REVENUE_DROP_PERCENT plays for sales. Set to match REVENUE_DROP_PERCENT
    # exactly — one consistent materiality bar across sales, outstanding,
    # and stock, rather than three independently-tuned numbers with no
    # principled reason to differ.
    OUTSTANDING_CHANGE_PERCENT: float = 15.0
    STOCK_COUNT_CHANGE_PERCENT: float = 15.0

    # Customer Intelligence (Phase 65): a VERIFIED customer with no real
    # recorded sales activity (from Customer 360's own already-computed
    # sales_history/timeline — no new data source) for at least this many
    # days is classified "inactive/declining" for evidence-based follow-up
    # suggestions. One fiscal quarter of silence — a documented, explicit,
    # tunable definition, not an inferred one; a customer with insufficient
    # history to evaluate this (too few recorded events, or none at all) is
    # reported DATA_NOT_AVAILABLE rather than guessed.
    CUSTOMER_INACTIVITY_DAYS: int = 90


DEFAULT_THRESHOLDS = MonitoringThresholds()
