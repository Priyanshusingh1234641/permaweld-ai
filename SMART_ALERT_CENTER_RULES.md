# Smart Alert Center — Rules

`next-app/lib/domain/alert-center.ts` (pure logic) + `next-app/components/alerts/alert-list.tsx` (rendering) + `next-app/app/(dashboard)/alert-center/page.tsx` (route `/alert-center`).

## What it is

A read-only aggregation of alerts that already exist in five separate, already-authoritative sources. It computes nothing new about business risk — every severity, source, and explanation is either copied verbatim from an existing field, or (where a category has no native severity field) assigned from a small, fixed, fully-documented table below — never a computed financial-risk formula.

## Sources and how each is reshaped

| Category | Source | Severity | Freshness label |
|---|---|---|---|
| `outstanding` | `OutstandingIntelligenceCurrent.alerts[]` (Phase 3, already `LOW/MEDIUM/HIGH/CRITICAL`) | **Verbatim from the source** | `real` |
| `stock` | `StockIntelligenceCurrent.alerts[]` (Phase 4, already `LOW/MEDIUM/HIGH/CRITICAL`) | **Verbatim from the source** | `real` |
| `quotation` | `QuotationIntelligenceSummary.possible_duplicates.groups[]` (Phase 5, no native severity) | **Fixed: `MEDIUM`** for every duplicate group — never a computed count-based score | `real` |
| `automation` | `AutomationStatus.recent_failures[]` + `AutomationStatus.circuit_breakers` (open/half_open only) | Failure: **derived from the real `recoverable` boolean** (`false` → `CRITICAL`, `true` → `HIGH`). Circuit breaker: **fixed** `open` → `HIGH`, `half_open` → `MEDIUM` (closed breakers never produce an alert) | `real` |
| `data_quality` | `ApprovalRecord[]` filtered by the **existing** `hasDataSourceDiscrepancy(context.reason)` (`components/shared/discrepancy-warning.tsx`, unchanged) | **The approval's own real `context.risk_level`**, uppercased — never a fixed constant | `unknown` (by definition: the whole point of this category is that a non-authoritative figure's currency cannot be confirmed) |

No category's severity is a fabricated financial-risk formula. Two are copied verbatim from an existing field, one reuses an existing real boolean (`recoverable`), one reuses an existing real field (`risk_level`), and only the quotation-duplicate and circuit-breaker-state mappings are fixed constants — both fully disclosed above.

## Recommended action (fixed, per category — UI copy, not a business rule)

| Category | Recommended action |
|---|---|
| outstanding | "Review customer collection status." |
| stock | "Review stock levels and reconcile if needed." |
| quotation | "Review possible duplicate quotations before sending." |
| automation | "Investigate the automation failure or circuit breaker." |
| data_quality | "Review the flagged data-source discrepancy before acting on this figure." |

## Role-based access (Part 8 — reuses existing role arrays exactly, no new roles)

| Category | Who sees it | Mirrors |
|---|---|---|
| outstanding | md, desk3 | `ACCOUNTS_ROLES` — the exact array `/outstanding`'s own `RequireRole` uses |
| stock | md, desk4 | `STOCK_ROLES` |
| quotation | md, desk1, desk2 | `QUOTATION_ROLES` |
| automation, data_quality | md only | the real backend gate on `agent-core/operations/*` and `agent-core/approvals/*` (both `requireRole("md")`-only, confirmed in the Phase 7 architecture audit) |

`app/(dashboard)/alert-center/page.tsx` checks `role && CATEGORY_ROLES.includes(role)` **before** calling `useQuery` (via `enabled`) for each category — a desk role's browser never even issues the request for a category it isn't authorized for, not merely a UI element it can't see. Verified in `tests/alert-center-page.test.tsx` (asserts the underlying API function was never called for an unauthorized category, for every one of the 4 desk roles).

## Never fabricated

- No new discrepancy-detection logic — reuses the exact same `hasDataSourceDiscrepancy()` the existing Insights page (`/insights`) already uses.
- Never fetches `forecasting_agent` alongside `outstanding_agent` to manufacture a discrepancy warning that wasn't already there (Part 5's explicit instruction) — only surfaces a discrepancy if an already-existing approval already carries one.
- Draft-quotation counts, discount logic, and business trends are never invented — the quotation category only ever reads `possible_duplicates`, exactly as Phase 5 already computed it.

See `ALERT_DEDUPLICATION_RULES.md` for identity/dedup rules and `SMART_PHASE7_DATA_AUTHORITY_REPORT.md` for the full data-authority reasoning.
