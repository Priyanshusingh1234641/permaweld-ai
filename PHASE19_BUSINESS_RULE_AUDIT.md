# Phase 19, Part 1 & 2 — Business Rule Re-Audit

Every item below was independently re-verified against **current** source and data this session (not trusted from Phase 11/13's prose) — via direct grep, direct file reads, and one live Python execution. Where a prior phase's conclusion is confirmed unchanged, that is stated explicitly with the fresh evidence that confirms it, not merely cited.

## Method (Part 2 — searched before declaring "needs business rule")

Repo-wide search performed this session:
```
grep -rniE "sales_target|sales.?target|monthly_target|collection_target|min_stock|minimum_stock|reorder_qty|reorder_quantity|lead_time" --include="*.py" --include="*.ts" --include="*.tsx" --include="*.json" .
```
Result: every hit for `min_stock` is either (a) legacy `login_dashboard.py`/`orchestrator.py` code defensively checking `if "min_stock" in df.columns` — a column confirmed absent from the real `stock_data.xlsx` — or (b) the same file's own comment asking a human to add it (`login_dashboard.py:4447`). Every hit for "sales target" is an existing **safety comment** in `next-app` explicitly documenting that no target is shown or implied (`sales-intelligence/page.tsx`, `product-trends-card.tsx`). Zero hits for any real target, reorder quantity, or lead-time value anywhere. Also directly executed `smart_accounts.load_outstanding()` and inspected `agent_core/config/monitoring_thresholds.py` this session (not assumed) — see item G below.

## A. Sales Targets — **NEEDS BUSINESS RULE** (unchanged)

No sales-target concept exists anywhere in code, config, or data (confirmed by the search above). Corresponds to Phase 13's Q1, still unanswered. **Not implemented.**

## B. Collection Targets — **NEEDS BUSINESS RULE** (unchanged)

Zero hits for any collection-target concept. Outstanding Intelligence (`OutstandingAgent`) remains authoritative for current-state figures (aging, risk, priority) — a target/pace comparison would need an MD-approved number this does not have. Corresponds to Q2. **Not implemented.**

## C. Minimum Stock Levels — **NEEDS NEW DATA** (unchanged)

`stock_data.xlsx` (re-checked this session, `data/stock/stock_data.xlsx`, last modified 2026-06-29 — still ~2 months stale) has no `min_stock` column. The existing `<5 units` low-stock cutoff is a flat, undifferentiated engineering heuristic, not a per-product/per-category business minimum — and per this phase's explicit instruction, **it must not be silently promoted into one.** Corresponds to Q3. **Not implemented; not silently extended.**

## D. Reorder Quantity Rules — **NEEDS BUSINESS RULE + NEEDS NEW DATA**

No reorder-quantity field, no supplier lead-time data, no purchase-history data model exists anywhere (re-confirmed via the search above). The existing, already-live feature (`InventoryAgent._reorder_recommendations()`, wired into `/stock-intelligence` — confirmed live this session, see `PHASE19_DATA_READINESS_REPORT.md`) correctly stops at a STRONG/WEAK **candidate list**, never a quantity. Corresponds to Q4, whose own recommended default is "keep it as-is" (matches current practice). **Not implemented; current candidate-list behavior preserved unchanged.**

## E. Lost Customer Definition — **NEEDS BUSINESS RULE**

No "inactive for X months" definition exists anywhere. Underlying data (`utils/sales_loader.py`'s per-client year groupings) is REAL and would support a set-difference computation the moment a window is approved, but doing so now would mean inventing the window. Corresponds to Q5. **Not implemented.**

## F. Customer Risk Score — **NEEDS BUSINESS RULE, AND BLOCKED BY CUSTOMER IDENTITY**

The existing Critical/High/Medium/Low classification (`OutstandingAgent`'s risk field, real, authoritative, already live on `/outstanding`) must **not** be combined with sales/stock/quotation signals into a new composite score — that would both invent a weighting formula (no such formula exists anywhere) and require resolving customer identity across sources first (see Customer Intelligence Safety Boundary below), which Phase 13 explicitly decided **not** to do (Option E). Corresponds to Q6, whose own recommended default is to keep the current flag only. **Not implemented — the existing single-source risk flag is untouched and remains the only risk signal shown.**

## G. Significant Change Thresholds — **NEEDS BUSINESS RULE** (re-verified, not just cited)

Read `agent_core/config/monitoring_thresholds.py` directly this session: `REVENUE_DROP_PERCENT = 15.0`, `DISPATCH_TREND_CHANGE_PERCENT = 20.0`, `PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO = 0.5` do exist as real, currently-used constants (confirmed live in `business_monitoring_agent.py`, `financial_agent.py`, `sales_intelligence_agent.py`, `dispatch_trends.py`). **These are engineering defaults for those agents' own internal technical purposes (data-completeness filtering, an agent's own internal drop-flagging), not an MD-approved definition of "significant" for user-facing labeling** — this project's own Phase 13 audit reached the same conclusion and it remains true today; nothing has changed these values or their status since. Corresponds to Q7. **Not reused as a business-facing "significant" label; not replaced with a new invented number either.**

## H. Sales Opportunity Definition — **NEEDS BUSINESS RULE** (unchanged)

No definition of "opportunity" exists anywhere (unlike collection priority, which has a documented, already-approved rule). This remains the most open-ended gap in the whole audit — re-confirmed, no change since Phase 11. **Not implemented.**

## I. Repeat Customer Definition — **NEEDS BUSINESS RULE** (unchanged)

Either reasonable definition (≥2 financial years vs. ≥2 transactions) is defensible; underlying per-client grouping data is REAL. Corresponds to Q9 (repeat half). **Not implemented — no default was silently chosen.**

## J. New Customer Definition — **NEEDS BUSINESS RULE** (unchanged)

Same mechanism as I; either "first ever" or "first in selected year" is defensible. Corresponds to Q9 (new half). **Not implemented.**

## K. Department Comparability — **NEEDS BUSINESS RULE, LOW PRIORITY** (unchanged)

Sales entry, collections, tender, and stock desks don't produce an obviously comparable output unit. Corresponds to Q10, whose own recommended default is to skip this entirely. **Not implemented.**

## L. Recommendation Confidence — **ALREADY IMPLEMENTED (safe form); per-item confidence remains NEEDS BUSINESS RULE**

Re-checked `app/(dashboard)/recommendations/page.tsx` directly this session: every recommendation already displays its real `source` and real `severity` (via `RiskBadge`) — exactly the safe alternative Phase 11's own audit (item G2) recommended in place of a fabricated confidence tier. **No numeric or HIGH/MEDIUM/LOW confidence label exists anywhere, and none was added this phase.** Nothing further needed or safe to build here without a business rule for what "confidence" would even mean per-item.

---

## Customer Intelligence Safety Boundary — re-confirmed, not re-litigated

Per this phase's mandatory rule and Phase 13's own prior decision (Option E, `PHASE13_IMPLEMENTATION_REPORT.md`): exact-match remains the maximum allowed customer matching method. No file touched this phase reads, joins, or matches a customer name across sources. `GET /api/client/:name`'s existing substring-match behavior (flagged as a live risk since Phase 11) was **not** modified this phase — changing it is a separate decision (Gap 8) outside Phase 19's "which intelligence feature can we build" scope, and touching it without an explicit go-ahead would itself be an unrelated change this phase's instructions warn against.

## Summary classification table

| Item | Classification |
|---|---|
| A. Sales Targets | NEEDS BUSINESS RULE |
| B. Collection Targets | NEEDS BUSINESS RULE |
| C. Minimum Stock Levels | NEEDS NEW DATA |
| D. Reorder Quantity Rules | NEEDS BUSINESS RULE + NEEDS NEW DATA |
| E. Lost Customer Definition | NEEDS BUSINESS RULE |
| F. Customer Risk Score | NEEDS BUSINESS RULE (+ blocked on customer identity, itself already decided against) |
| G. Significant Change Thresholds | NEEDS BUSINESS RULE |
| H. Sales Opportunity Definition | NEEDS BUSINESS RULE |
| I. Repeat Customer Definition | NEEDS BUSINESS RULE |
| J. New Customer Definition | NEEDS BUSINESS RULE |
| K. Department Comparability | NEEDS BUSINESS RULE (low priority) |
| L. Recommendation Confidence | ALREADY IMPLEMENTED (safe form) — per-item scoring NEEDS BUSINESS RULE |

**Zero of the 12 items changed classification since Phase 11/13.** No MD decision on any of Phase 13's 10 questions has been received in this or any subsequent phase's conversation — every one of them remains exactly as open as it was when first asked.
