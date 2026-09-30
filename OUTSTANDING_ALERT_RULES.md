# Outstanding Alert Rules (Smart Features Phase 3)

All alerts are **read-only**. None of the rules below sends a message, executes a payment, or modifies a business record — see the Automation Safety section at the end.

## Alert shape

Every alert is `{type, severity, source, timestamp, explanation}`. `severity` is one of `LOW`/`MEDIUM`/`HIGH`/`CRITICAL`. `source` always names the exact existing function/field the alert was derived from — never "AI" or an unnamed heuristic.

## 1. `clients_at_critical_risk` (HIGH)

**Not a new detection rule.** `OutstandingAgent` already generates this exact finding internally (`outstanding_agent.py::_risk_analysis()`) whenever at least one client is classified `CRITICAL` by `_shared_outstanding_risk.classify_client_risk()`. `outstanding_alerts.build_intelligence_alerts()` republishes `OutstandingAgent`'s own `findings` list verbatim, in the alert shape — it does not re-derive the condition. Live-verified this phase: real data currently produces this alert with the message "8 client(s) classified CRITICAL risk (180+ days overdue and/or over threshold amount)."

## 2. `aging_reconciliation_issue` (HIGH)

Fires when `OutstandingAgent`'s own existing `aging_analysis.reconciles_with_total` field is `False` (i.e., the sum of aging buckets does not match the authoritative total outstanding). This field already existed in `OutstandingAgent` before Phase 3 — nothing new was computed to detect this. Per the explicit Phase 3 instruction, values are **never modified to force agreement** — the mismatch is reported, not hidden. Live data currently reconciles (`True`); the alert path is covered by a unit test with a synthetic mismatch.

## 3. `high_overdue_amount` (HIGH)

Fires when `OutstandingAgent`'s `overdue_analysis.overdue_90_plus_days` (an existing computed field — the real rupee sum in the 90-180/180-360/360+ buckets) meets or exceeds `agent_core.config.monitoring_thresholds.OUTSTANDING_AGING_CRITICAL_AMOUNT` (₹500,000). **This threshold is not new** — it is the exact same constant `OutstandingAgent`'s own client-level risk escalation and `BusinessMonitoringAgent`'s aggregate outstanding signal already use. No new financial threshold was invented for this alert; an existing one was reused for a new (but conceptually identical — "a large rupee amount sitting in old aging buckets") purpose. Live-verified this phase: real 90+ day overdue amount (₹607,061) exceeded the threshold and correctly fired.

## 4. `outstanding_increased` (MEDIUM)

Fires only when the Outstanding-specific historical comparison (`agent_core/outstanding_intelligence/outstanding_comparison.py`, wrapping Phase 2's snapshot comparison unmodified) reports `direction: INCREASE` — i.e., the authoritative total outstanding is genuinely higher than the previous captured snapshot. Severity is fixed at `MEDIUM` (an increase is worth noting, not automatically a crisis — the `clients_at_critical_risk` and `high_overdue_amount` alerts above already cover the genuinely severe cases using their own real signals). This alert requires at least 2 real snapshots to exist; with fewer, no alert is produced (never a fabricated increase against ₹0). Live-verified this phase with real captures (a genuine `NO_CHANGE` case, correctly producing no alert) and with synthetic snapshots via unit tests (a genuine `INCREASE` case, correctly producing the alert with the real change amount).

## Explicitly NOT implemented, and why

- **`data_source_discrepancy`** — Phase 3's own instruction (§17) says: *"Never force extra data sources into the UI just to create warnings... ONLY where such data already exists."* Since no Phase 3 code path fetches an alternative outstanding source (§ Excluded sources, `OUTSTANDING_INTELLIGENCE_ARCHITECTURE.md`), there is nothing to compare against within this feature, and none was added solely to manufacture this alert type. If a future phase's workflow independently already fetches an alternative source for its own reason, a discrepancy notice can be surfaced then (the existing `next-app/components/shared/discrepancy-warning.tsx` component already exists for exactly this) — but Phase 3 does not do so.
- **A predictive "customer is likely to default" alert** — no existing deterministic model in this codebase produces that conclusion (per the explicit instruction not to invent one). Nothing resembling this was built.
- **Arbitrary new severity/percentage thresholds** for "outstanding increased by more than X%" — no such threshold exists anywhere in the audited codebase, and Phase 3 did not invent one; the alert instead fires on the deterministic, already-computed `direction` field alone.

## Automation safety

Every alert here is display-only data. None of `outstanding_alerts.py`, `outstanding_comparison.py`, `outstanding_status.py`, `customer_intelligence.py`, or `outstanding_intelligence_service.py` imports anything from `notifications`, `gmail`, `tally`, invoice/balance-write paths, the Approval Engine, or the Safe Action Framework. No alert is ever passed to the Kill Switch, the approval queue, or any external channel. Confirmed by direct inspection of every new file's imports — there are none of the above.
