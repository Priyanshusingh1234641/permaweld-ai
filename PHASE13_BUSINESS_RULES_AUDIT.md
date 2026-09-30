# Phase 13 — Business Rules Audit

Re-verified against current source this session (not just trusted from Phase 11). Confirms Phase 12 resolved none of these — it used disclosed engineering constants for its own internal trend classification (`DISPATCH_TREND_CHANGE_PERCENT = 20%`, `PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO = 50%`), which are **not** MD-approved business rules, the same status as the pre-existing `REVENUE_DROP_PERCENT = 15%` (Smart Features Phase 2). None of these are proposed as answers below — they are cited only where relevant for consistency awareness.

For the MD-facing version of this list, see `PHASE13_MD_DECISION_QUESTIONS.md`.

## 1. Sales Targets

- **Why useful**: Lets MD/desk1 see actual sales vs. plan, not just historical trend.
- **Real data available**: Full 5-year sales register — dates, revenue, product, client. Everything except a target figure.
- **Missing business rule**: **BUSINESS TARGET REQUIRED.** Confirmed by repo-wide grep (`sales_target`, `sales.?goal`, `monthly_target`, `target_revenue`, `annual_target`) — zero hits.
- **Who should decide**: MD (and desk1, if a per-salesperson target is wanted — note the `salesperson` field in the sales register is currently always empty, a separate data gap).
- **Example decision options**: (a) single company-wide monthly ₹ target; (b) per-product-category monthly target; (c) per-salesperson target, pending the salesperson-field gap; (d) decline this feature.

## 2. Collection Targets

- **Why useful**: Lets desk3/MD track collection performance against a plan, not just current outstanding.
- **Real data available**: Full authoritative OutstandingAgent data — aging, amounts, per-client risk.
- **Missing business rule**: **BUSINESS TARGET REQUIRED.** Zero hits for any collection-target concept anywhere in `outstanding_agent.py` or `agent_core/outstanding_intelligence/`.
- **Who should decide**: MD.
- **Example decision options**: (a) fixed monthly ₹ collection target; (b) weekly target; (c) target as a % of total outstanding to be collected per period; (d) decline this feature.

## 3. Minimum Stock Levels

- **Why useful**: Enables real per-product/category low-stock alerting instead of the current blanket &lt;5-unit heuristic.
- **Real data available**: Real current-stock quantities per product; an existing category grouping (OMEGA/CTRL/TLV/MAGNA/VELPLEX) a category-level minimum could attach to cheaply.
- **Missing business rule**: **MINIMUM STOCK BUSINESS RULE REQUIRED.** Confirmed: `data/stock/stock_data.xlsx`'s real "Stock" sheet has no `min_stock`/`reorder_level` column. The legacy code itself already documents this gap (`login_dashboard.py`: "Add a 'min_stock' column to stock_data.xlsx to see Low Stock alerts.").
- **Who should decide**: MD / desk4.
- **Example decision options**: (a) one minimum per product (140 values — most precise, most maintenance); (b) one minimum per category (5 values — coarser, cheaper to start); (c) manual, ad hoc judgment by desk4 with no formal field; (d) decline — keep the existing blanket heuristic.

## 4. Reorder Quantity

- **Why useful**: Turns a "what's out of stock" candidate list (already built, Phase 12) into an actual "how much to order" number.
- **Real data available**: Real current stock; real (though stale/thin) dispatch history.
- **Missing business rule**: **REORDER RULE REQUIRED.** Confirmed: no lead-time, no purchase-order/purchase-history data, no safety-stock concept exists anywhere in the codebase. Also confirmed: nothing today computes reorder quantity via a naive Opening-minus-Current formula — there is no such bug to fix, the gap is purely an absence.
- **Who should decide**: MD / desk4.
- **Example decision options**: (a) fixed reorder lot size per product; (b) a formula based on historical dispatch rate × a chosen safety margin, once dispatch data entry resumes; (c) manual judgment only — system continues to show STRONG/WEAK candidates without a quantity (current Phase 12 state); (d) decline quantity suggestions entirely.

## 5. Lost Customer Definition

- **Why useful**: Flags customers who have gone quiet, for proactive win-back outreach.
- **Real data available**: Full multi-year sales register with real client names and dates.
- **Missing business rule**: No "no purchase in N days/months" window is defined anywhere. Confirmed: zero such logic in `sales_intelligence_agent.py` or anywhere else.
- **Who should decide**: MD / desk1.
- **Example decision options**: (a) no purchase in the trailing 12 months; (b) no purchase since the start of the current fiscal year; (c) no purchase across 2 consecutive fiscal years; (d) decline this feature.

## 6. Customer Risk Score (composite)

- **Why useful**: A single number combining multiple signals (aging, payment behavior, sales trend) could prioritize account-management attention better than aging alone.
- **Real data available**: OutstandingAgent's real aging/amount-based risk classification (CRITICAL/HIGH/MEDIUM/LOW) already exists and already drives collection priority.
- **Missing business rule**: No weighting/combination formula exists anywhere — confirmed the aging classification is the *only* real risk concept in the codebase (zero hits for `risk_score`, `composite.?risk`, `customer_risk_score`). This is also compounded by the still-unresolved customer-identity gap (`PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md`) — combining signals across sources would multiply whatever matching risk exists there.
- **Who should decide**: MD.
- **Example decision options**: (a) keep using the existing aging/amount classification only, do not build a new score; (b) a simple weighted formula, but only once payment-history data and customer identity are both resolved; (c) decline entirely — this was already flagged in Phase 11 as something not to build even if a rule existed.

## 7. "Significant Change" Thresholds

- **Why useful**: Lets alerts/trend views say "this changed enough to matter" instead of showing raw numbers only (customer growth/decline, sales-drop alerts, automation-failure alerts).
- **Real data available**: Real revenue/outstanding/failure-count figures already computed.
- **Missing business rule**: No MD-approved "significant" threshold exists for any of these. (`REVENUE_DROP_PERCENT=15%`, Phase 12's `DISPATCH_TREND_CHANGE_PERCENT=20%` and `PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO=50%` are disclosed engineering defaults, cited for consistency awareness only — not proposed as the answer.)
- **Who should decide**: MD.
- **Example decision options**: (a) a percentage-change threshold (which could match an existing engineering default for consistency, or be a different MD-chosen number); (b) an absolute ₹ threshold; (c) a consecutive-occurrence count instead of a single-period threshold.

## 8. Sales Opportunity Definition

- **Why useful**: Would let the system proactively suggest accounts worth pursuing.
- **Real data available**: Full sales history, existing customer/product trend data (Phase 12).
- **Missing business rule**: Completely undefined — no precedent anywhere in the codebase, unlike collection priority (which has a documented rule). The most open-ended gap in this entire audit.
- **Who should decide**: MD.
- **Example decision options**: (a) spend decline without full churn; (b) a customer buying only one of several available product lines; (c) decline this feature.

## 9. Repeat / New Customer Definitions

- **Why useful**: Needed to honestly report retention vs. acquisition.
- **Real data available**: Multi-year real sales register.
- **Missing business rule**: "Repeat" and "new" are both undefined.
- **Who should decide**: MD.
- **Example decision options** — repeat: (a) ≥2 distinct fiscal years; (b) ≥2 transactions regardless of year. New: (a) first-ever appearance in the full register; (b) first appearance in the selected fiscal year only.

## 10. Department/Desk Performance Comparability Metric

- **Why useful**: Would let MD compare desk output at a glance.
- **Real data available**: None structurally comparable — the desks (sales entry, collections, tender, stock) do fundamentally different work.
- **Missing business rule**: No comparable metric exists or obviously should — Phase 11 already flagged the fundamental comparability problem.
- **Who should decide**: MD.
- **Example decision options**: (a) decline this feature; (b) define a narrow, desk-specific metric per desk rather than one shared metric.

## 11. Per-Item Recommendation Confidence

- **Why useful**: Would let the Phase 12 Recommendation Feed show graded confidence per item, not just per-section.
- **Real data available**: Section-level `data_quality` already exists and is shown; per-item confidence does not.
- **Missing business rule**: What a per-item confidence would even be based on is undefined.
- **Who should decide**: MD / dev — low priority.
- **Example decision options**: (a) decline — section-level quality already shown is sufficient; (b) a simple 3-tier confidence tag once a basis is defined.
