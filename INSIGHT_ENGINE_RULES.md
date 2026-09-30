# Insight Engine Rules — Phase 5

Implemented in `agent_core/orchestration/insight_combiner.py`. These rules
are enforced **in code**, not only documented — every rule below has a
corresponding test in `tests/test_phase5_orchestration.py`.

## 1. Data Authority Rule

**OutstandingAgent (backed by `smart_accounts.py`, Phase 2.5-corrected) is
the single authoritative source for outstanding-receivables totals.** No
other figure — most importantly the SQLite `data/permaweld.db` "outstanding"
table that `forecasting.py::analyze_business_risks()` reads for its
"Collection Risk" item — may ever be treated as authoritative, averaged
with the authoritative figure, merged into it, or silently substituted for
it.

`check_outstanding_discrepancy(agent_results)`:
- Reads `outstanding_agent.data["total_outstanding"]["total_outstanding"]`
  as `authoritative_value`.
- If `forecasting_agent` is also present in the same workflow, scans its
  `trend_projection.risks` for a "collection"-category risk and extracts its
  `risk` string as `non_authoritative_value_description` (kept as a
  description, never parsed back into a number and combined arithmetically
  with the authoritative one).
- If both are present, returns a warning dict with
  `warning: "OUTSTANDING_DATA_SOURCE_DISCREPANCY"`, both values labeled
  by source, and an explicit `resolution` string stating the authoritative
  value is what's used for all correlation/insight generation and the
  non-authoritative figure is surfaced for transparency only.
- If only one source is present, returns `None` — no discrepancy claim is
  ever manufactured out of a single data point.

**Live-verified this session:** authoritative ₹1,75,34,732.53 (OutstandingAgent)
vs. non-authoritative "Rs 245.0L outstanding — Rs 6.2L over 90 days"
(forecasting_agent, reading the SQLite table) → warning correctly attached,
authoritative value used everywhere else in the same workflow run. See
`TestInsightCombinerDataAuthority` (both a synthetic-value test with exact
figures and a real-agent end-to-end test) and the live curl transcript in
`MULTI_AGENT_WORKFLOW_REPORT.md`.

## 2. Data Freshness Rule

**A combined result must never claim to be more reliable than its stalest
real input.** `assess_data_quality(components)` classifies each
contributing agent's own `data_quality` string plus any `freshness_warning`
into `real` / `estimated` / `heuristic` / `stale` / `unknown`, then:

| Components | Overall `DataQuality` |
|---|---|
| All `real`, none flagged stale | `HIGH` |
| Mix of `real` + `stale`, or `real` + `estimated`/`heuristic` | `MEDIUM` |
| All `stale`, or nothing classifiable | `LOW` |

The overall `data_quality` and a human-readable `data_quality_reason`
(naming which specific component was stale) are attached to every
`combine_insights()` result. **Live-verified**: the `OUTSTANDING_RISK`
workflow reports `MEDIUM` with the reason explicitly naming
`financial_agent.period_comparison` as the stale component — the workflow
never reports `HIGH` just because `outstanding_agent`'s data is current.

## 3. Cross-agent correlations

Two correlations are computed, both conservative (require two independent
real signals, never inferred from one agent alone):

- **`possible_excess_inventory_risk`**: sales declining
  (`sales_intelligence_agent`/`forecasting_agent` finding) **and**
  `inventory_agent.data["excess_stock"]["count"] > 0`.
- **`liquidity_risk`**: outstanding risk present
  (`outstanding_agent.data["risk_analysis"]["counts_by_risk"]` has
  CRITICAL/HIGH > 0) **and** sales declining. Documented explicitly as a
  *proxy* — no agent in this codebase computes a literal cash-flow metric,
  and the correlation's own message says so rather than implying a real
  liquidity calculation exists.

**Known limitation** (see `EVENT_ROUTING_MAP.md`): `InventoryAgent`'s
default capability set does not include `EXCESS_STOCK`, so
`possible_excess_inventory_risk` only fires when a workflow's payload
explicitly requests it. Deliberately not patched around with an
orchestrator-level default-injection layer — documented instead, and
covered by both a synthetic test and a real end-to-end
`/workflow/test` call with the mode explicitly requested.

## 4. ApprovalCandidate generation

Created only when `overall_risk` is `HIGH`/`CRITICAL` **or** a correlated
finding exists, and only if at least one agent succeeded. Always
`requires_human_review=True` and `status="pending_review"` — these two
fields are hard-set in `ApprovalCandidate.__post_init__`, so no caller
(including a bug in this same codebase) can construct one that skips human
review. There is no execution path anywhere in Phase 5 that consumes an
`ApprovalCandidate` and takes an action — approval/execution is explicitly
out of scope for this phase.

## 5. What the Insight Engine never does

- Never averages or merges the authoritative and non-authoritative
  outstanding figures.
- Never upgrades a MEDIUM/LOW-quality combined result to HIGH.
- Never manufactures a correlation from a single agent's data.
- Never creates an `ApprovalCandidate` that bypasses human review.
- Never hides which agent(s) failed or why (`warnings` always carries the
  original error text).
