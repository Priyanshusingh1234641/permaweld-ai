# Alerts Guide — MASTER TASK v3, Part 1 (read-only discovery)

Sources: `agent_core/config/monitoring_thresholds.py` (central tunables), `agent_core/alerts/alert_observation.py`
(the 5-category observer feeding the Alert Lifecycle/Alert Center — `outstanding`, `stock`, `quotation`,
`sales`, `automation`), `agent_core/alerts/alert_lifecycle_store.py` + `alert_lifecycle_service.py`,
`agent_core/alerts/alert_categories.py` (role gating), `agent_core/stock_intelligence/stock_alerts.py`,
`agent_core/outstanding_intelligence/outstanding_alerts.py`, `agent_core/agents/business_monitoring_agent.py`,
`agent_core/agents/inventory_agent.py`, `agent_core/agents/outstanding_agent.py`, `agent_core/agents/_shared_sales_data.py`.

## How the lifecycle works (applies to every alert below unless noted)

- A scheduled **Alert Observation** job (expected every 60 minutes — `EXPECTED_INTERVAL_MINUTES`
  in `alert_lifecycle_service.py`) calls `observe_current_alerts()`, which re-runs the 5 category
  observers and diffs the result against the stored lifecycle records.
- **Clears automatically**: an alert's `status` flips `ACTIVE` → `RESOLVED` the next time the
  condition is no longer observed. There is no manual "resolve" action.
- **Acknowledgement is separate from resolution**: a user can mark an alert `ACKNOWLEDGED`
  (`alert_acknowledgement_store.py`) without the underlying condition clearing — an acknowledged
  alert can still be `ACTIVE`.
- **Role visibility** (`alert_categories.py`, mirrored in `next-app/lib/domain/alert-center.ts`):
  - `outstanding` → md, desk3
  - `stock` → md, desk4
  - `quotation` → md, desk1, desk2
  - `sales` → md only
  - `automation` → md only
  - `data_quality` → md only, **not persisted** to the lifecycle at all (Approval Engine
    discrepancy flags are in-memory only — Phase 9 Decision 2)
- **Critical notification**: if any alert newly becomes `ACTIVE`/reactivates this run AND its
  severity is `CRITICAL`, exactly one email fires (reuses `AlertAgent.send_email`, Gmail SMTP),
  gated on the Automation Kill Switch (skipped while automation is paused).

---

## Outstanding (md, desk3)

| Alert | Trigger + threshold | Data checked | Severity | Action | Hinglish gloss |
|---|---|---|---|---|---|
| `clients_at_critical_risk` | Republished from `OutstandingAgent.findings`. Rule: highest aging-bucket severity per client, escalated to CRITICAL if that client's total pending ≥ ₹5,00,000 (`OUTSTANDING_AGING_CRITICAL_AMOUNT`). Fires when count of CRITICAL clients > 0. | Per-client aging + `classify_client_risk()` | HIGH | None in the alert itself — Collection Priority list / Outstanding page is where this is actionable | "Kuch clients ka payment bahut purana ho gaya hai, risk zyada hai — collection follow-up pehle karo." |
| `aging_reconciliation_issue` | Sum of the aging buckets doesn't match the authoritative total outstanding figure. | `aging_analysis.reconciles_with_total` | HIGH | None given — just reported | "Outstanding ka total aur uski ageing table match nahi kar rahe — data check karo." |
| `high_overdue_amount` | 90+ day aging bucket total ≥ ₹5,00,000 (same `OUTSTANDING_AGING_CRITICAL_AMOUNT` reused). | `overdue_analysis.overdue_90_plus_days` | HIGH | None given | "90 din se zyada purana outstanding ₹5 lakh paar kar gaya — ye sabse zaroori hai." |

Rule-based (deterministic), all three. `OutstandingAgent` independently emits the identical
`clients_at_critical_risk` finding a second time inside `BusinessMonitoringAgent._check_outstanding_risk`
(same rule, same counts) — see "Duplication" below.

## Stock (md, desk4)

| Alert | Trigger + threshold | Data checked | Severity | Action | Hinglish gloss |
|---|---|---|---|---|---|
| `out_of_stock_high` | `out_of_stock` product count ≥ 5 (`OUT_OF_STOCK_COUNT_THRESHOLD`). Live data right now: **25** — well past the threshold. | `get_stock_summary()` | HIGH | None given — Stock Intelligence page | "25 products poori tarah khatam ho gaye hain — turant reorder socho." |
| `low_stock_elevated` | `low_stock` count ≥ 10 (`LOW_STOCK_COUNT_THRESHOLD`), only checked `elif` out-of-stock didn't already fire. Live data: **44**. | `get_stock_summary()` | MEDIUM | None given | "44 products kam stock mein hain — reorder planning karni padegi." |
| `no_recent_movement_elevated` | Count of products with zero recorded Dispatch Log activity ≥ 10 (`INVENTORY_RISK_COUNT_THRESHOLD`, reused from the excess-stock policy). | `product_intelligence.movement_classification` | MEDIUM | None given | "Bahut saare products mein koi dispatch record hi nahi hai recent history mein." |
| `stock_data_discrepancy` | Reconciliation `discrepancy_count > 0` (Opening − Verified Dispatched vs. entered Balance). Live data: **19 of 140 products**. The code's own explanation text says this "does not necessarily indicate an error." | `stock_reconciliation` | MEDIUM | "See Stock Reconciliation for detail" | "Stock ka hisaab thoda match nahi ho raha, par ye aam baat hai — jaroori nahi error ho." |

Rule-based, all four. `InventoryAgent._check_low_stock` computes the identical `out_of_stock_high`/
`low_stock_elevated` pair a second time (same thresholds) inside `BusinessMonitoringAgent._check_inventory`
— see "Duplication" below.

## Quotation (md, desk1, desk2)

| Alert | Trigger + threshold | Data checked | Severity | Action | Hinglish gloss |
|---|---|---|---|---|---|
| `possible_duplicate` | 2+ quotations for the same client name + same date in `data/quotations/quote_log.json`. | Quote log grouping (client+date) | MEDIUM | None given | "Ek hi client ko ek hi din do quotations bheji gayi hain — duplicate ho sakta hai, check karo." |

Rule-based, structural (string grouping only — no financial calculation, deliberately scoped out
of Phase 9 per the file's own comment).

## Sales (md only)

| Alert | Trigger + threshold | Data checked | Severity | Action | Hinglish gloss |
|---|---|---|---|---|---|
| `customer_concentration` | Top customer ≥ 30% of total sales revenue (`compute_concentration_risk`'s `customer_threshold_pct`). | All-years combined sales register | MEDIUM | None given | "Ek hi customer se aapki zyada sales aa rahi hai — risk hai agar wo chala gaya." |
| `product_concentration` | Top product category ≥ 60% of total sales revenue (`category_threshold_pct`). | Same | MEDIUM | None given | "Ek hi product category pe bahut depend ho — diversify karna chahiye." |
| `sales_data_freshness` | Most recent sales record is more than 30 days old. **Live right now: ~146 days old — this alert has effectively never cleared.** | `sales_freshness_warning()` vs. real max date in the register | MEDIUM | None given | "Sales ka data 146 din se update nahi hua — ye number purane data pe based hai." |

Other `SalesIntelligenceAgent.findings` (any type, via the `SALES_SUMMARY/GROWTH_ANALYSIS/
SALES_ANOMALIES/SALES_RISK` dispatch) also pass through verbatim with whatever severity the agent
assigned (defaults to MEDIUM if missing/unrecognized).

## Automation (md only)

| Alert | Trigger + threshold | Data checked | Severity | Action | Hinglish gloss |
|---|---|---|---|---|---|
| `{error_type}` from recent failures | Any entry in automation status `recent_failures`. | `get_automation_status()` | CRITICAL if not recoverable, else HIGH | None given | "Ek automated kaam fail ho gaya hai — check karo." |
| `circuit_{state}` | A circuit breaker not in `closed` state. | `circuit_breakers` map | HIGH if `open`, MEDIUM if `half_open` | None given | "Ek system component baar-baar fail ho raha hai, temporarily rok diya gaya hai." |

## data_quality (md only, not in the lifecycle)

Approval Engine discrepancy flags — computed live, in-memory, **never persisted** to the alert
lifecycle store (Phase 9 Decision 2, explicit). This means data_quality issues never show up in
Alert Center history, never get an "ACTIVE since" timestamp, and never trigger the critical-alert
email — worth reconsidering in Part 5 if MD wants these tracked the same way.

---

## Duplication found (same rule computed by two different agents)

These finding types are computed **twice**, independently, by two different agents, with
identical thresholds and identical logic — one copy feeds the Alert Lifecycle (above), the other
is a separate code path inside `BusinessMonitoringAgent` (`agent_core/agents/business_monitoring_agent.py`)
that is **not** wired into `alert_observation.py`'s 5 observers at all:

| Finding type | Lifecycle copy | BusinessMonitoringAgent copy |
|---|---|---|
| `out_of_stock_high` | `InventoryAgent._check_low_stock` (via `stock_alerts.py`) | `_check_inventory` |
| `low_stock_elevated` | same | `_check_inventory` |
| `clients_at_critical_risk` | `OutstandingAgent._risk_analysis` (via `outstanding_alerts.py`) | `_check_outstanding_risk` |

`BusinessMonitoringAgent` also independently computes **three finding types that never reach the
Alert Center / daily email at all**, because nothing in `alert_observation.py` calls it:
- `revenue_drop` — month-over-month revenue fell ≥ 15% (`REVENUE_DROP_PERCENT`)
- `excess_stock_elevated` — ≥ 10 products with ≥ 50 units and zero dispatch activity
  (`EXCESS_STOCK_MIN_UNITS`, `INVENTORY_RISK_COUNT_THRESHOLD`)
- `business_risk` — any HIGH-level item from `forecasting.analyze_business_risks()`

`BusinessMonitoringAgent` is reachable via `fastapi_service/routers/business_intelligence.py`
(on-request, not scheduled) — so these three only ever surface if something actively calls that
endpoint; they are not part of any alert a user passively sees. Worth a decision in Part 5:
either wire these three into the Alert Lifecycle too, or confirm they're intentionally a separate
on-demand "business health check" rather than an alert.

## Noisy / always-on alerts (low signal in the real, current data)

- **`out_of_stock_high`** and **`low_stock_elevated`** (stock) — real counts (25 out of stock, 44
  low) are several multiples past their thresholds (5 and 10). These are effectively a permanent
  ACTIVE state, not a signal of a new problem — the threshold was likely set against a much
  smaller/healthier baseline than current reality.
- **`stock_data_discrepancy`** — 19 of 140 products currently mismatch, and the alert's own
  generated text says this "does not necessarily indicate an error." A MEDIUM-severity alert that
  announces its own unreliability every time it fires is a strong candidate for either a higher
  bar, a different (informational, non-alert) surface, or investigating why ~14% of products
  always disagree.
- **`sales_data_freshness`** — has been continuously ACTIVE for ~146 days (see
  `DATA_SOURCES_AND_FRESHNESS.md` for why). Not "wrong," but until the underlying sales import
  cadence is fixed this alert can never clear, so it's permanent background noise rather than an
  actionable notification.

## Alerts that structurally cannot fire right now

- **`aging_reconciliation_issue`** — only fires if the aging buckets literally don't sum to the
  total; in a healthy data pipeline this should rarely-to-never trip, so its presence/absence is a
  genuine data-integrity canary, not something to tune.
- None of the thresholds found here look definitionally unreachable (unlike, say, a threshold
  compared against a field that's hardcoded) — the thresholds are all real, computed comparisons.

## A dead alert path (code exists, nothing calls it)

`alerts/alert_agent.py::check_outstanding_critical()` / `check_stock()` send email directly, but
only via `run_daily_alerts.py`, which is not registered with the scheduler — confirmed dead,
unreachable code (noted explicitly in `alert_lifecycle_service.py`'s own module docstring, citing
`PRODUCTION_READINESS_AUDIT.md`). The *live* critical-alert email path is
`alert_lifecycle_service.py::_notify_new_critical_alerts()`, described above.

## Thresholds that look arbitrary / worth a business owner's sign-off

- `OUT_OF_STOCK_COUNT_THRESHOLD = 5` / `LOW_STOCK_COUNT_THRESHOLD = 10` — no comment ties these to
  a real inventory policy; given current real counts are 25/44, these may simply need raising, or
  the per-product stock thresholds feeding `get_stock_summary()`'s low/out-of-stock classification
  (in `utils/stock_loader.py`) may need review instead.
- `OUTSTANDING_AGING_CRITICAL_AMOUNT = ₹5,00,000` — predates per-period comparison (own docstring
  says so); reused for three different outstanding alerts. Worth asking whether one number should
  really gate three distinct conditions (critical client, aging-bucket total, 90+ day total).
- `EXCESS_STOCK_MIN_UNITS = 50` — explicitly documented as a heuristic with "no formal max-stock
  or reorder-ceiling reference exists anywhere in the source data."
