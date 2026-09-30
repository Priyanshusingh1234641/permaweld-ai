# Phase 11 — Data Gaps & Requirements

Everything that must be collected, decided, or accumulated before the Priority C (and some Priority B) features in `PHASE11_SMART_FEATURE_ROADMAP.md` can honestly exist. Each gap lists exactly what's blocked, what's needed, where it should come from, and who owns providing it.

---

### Gap 1 — Minimum stock level per product
**FEATURE BLOCKED**: A1 (smart reorder recommendations), A2 (product-specific minimum stock levels), A5 (expected stock requirement).
**REQUIRED DATA**: a `min_stock` (or equivalent) numeric field per product. Confirmed absent from `data/stock/stock_data.xlsx` — the legacy dashboard's own code already asks for this (`login_dashboard.py:4447`).
**WHERE THE DATA SHOULD COME FROM**: a new column in the stock master data, populated by whoever manages inventory policy (likely desk4) — this is a one-time master-data entry task, not a per-transaction one.
**BUSINESS OWNER REQUIRED**: MD / desk4.

### Gap 2 — Supplier lead time
**FEATURE BLOCKED**: A1, A5 (any reorder-timing feature).
**REQUIRED DATA**: a structured supplier master record with lead time per supplier/product. Confirmed: `supplier` currently exists only as free text per stock-in transaction, no master record, no lead-time field anywhere.
**WHERE FROM**: procurement records, if they exist outside this system, or a new supplier master table.
**BUSINESS OWNER REQUIRED**: desk4 / MD.

### Gap 3 — Purchase order / purchase history data
**FEATURE BLOCKED**: any purchase-suggestion feature that goes beyond a candidate list (A1, A5) into real order-quantity or spend-history intelligence.
**REQUIRED DATA**: structured purchase order records (product, quantity, date, supplier, cost). Confirmed: no such data model exists anywhere in the repo (the `document_reader.py`'s "purchase_order" is a document-classification label for an AI reader, not a data store).
**WHERE FROM**: a new purchase-tracking process/table, or import from an external procurement system if one exists.
**BUSINESS OWNER REQUIRED**: desk4 / MD.

### Gap 4 — Payment date / payment history per outstanding bill
**FEATURE BLOCKED**: B3 (customer payment behaviour trends), B4 (expected collection forecasting).
**REQUIRED DATA**: a payment-received date (and ideally partial-payment amounts) per invoice/bill. Confirmed: `outstanding_data.xlsx` has only aging-bucket columns and a current `Pending` balance — no payment-date or payment-history column exists.
**WHERE FROM**: a data-entry process change at desk3/accounts — recording payment date at the time a payment is received, not just updating the balance.
**BUSINESS OWNER REQUIRED**: desk3 / MD.

### Gap 5 — Collection target
**FEATURE BLOCKED**: B2 (collection target vs actual), the target component of B8 (MD daily collection briefing).
**REQUIRED DATA**: an MD-approved numeric collection target and period (monthly/quarterly). Confirmed: zero hits repo-wide for any collection-target concept.
**WHERE FROM**: a business decision, then a small config value (not a calculation).
**BUSINESS OWNER REQUIRED**: MD.

### Gap 6 — Sales target
**FEATURE BLOCKED**: C1 (monthly target vs actual).
**REQUIRED DATA**: an MD-approved numeric sales target and period. Confirmed: zero hits repo-wide for any sales-target concept.
**WHERE FROM**: business decision + config value.
**BUSINESS OWNER REQUIRED**: MD.

### Gap 7 — Salesperson / rep field
**FEATURE BLOCKED**: C2 (salesperson performance).
**REQUIRED DATA**: a populated salesperson/rep identifier per sales transaction. Confirmed structurally absent — the sales loader's own column-detection logic finds no matching header in any real sheet; the field is always empty.
**WHERE FROM**: a data-entry process change at desk1 — recording who made each sale at entry time.
**BUSINESS OWNER REQUIRED**: desk1 / MD.

### Gap 8 — Canonical customer ID / name-normalization policy
**FEATURE BLOCKED**: D1-D8 (all Customer Intelligence features), C3/C5/C6/C7 (to the extent name-variant fragmentation affects them), I1/I4 (voice queries about a specific customer).
**REQUIRED DATA**: either (a) a maintained canonical customer ID that every desk's data entry maps to, or (b) an explicit, approved policy of exact-match-only (accepting undercounting as the safer failure mode over the current substring-match overmerging). Confirmed real evidence of name fragmentation across sales/outstanding/tender/quotation data (e.g. four distinct "Demo Customer 35" variants; three different Federal-Mogul spellings).
**WHERE FROM**: this is a process decision affecting every data-entry point (sales, accounts, tender, quotation, visits), not something a single fix can retrofit safely.
**BUSINESS OWNER REQUIRED**: MD (policy decision) + each desk (implementation at entry time).

### Gap 9 — Per-client daily outstanding capture
**FEATURE BLOCKED**: B5 (customers whose outstanding is increasing).
**REQUIRED DATA**: `agent_core/snapshots/snapshot_capture.py` currently stores only the aggregate `total_outstanding`/`overdue_count`, not a per-client breakdown. A per-client capture would need to be added to the snapshot schema, then run for weeks to accumulate a real trend.
**WHERE FROM**: a scoped code extension (small, low-risk) plus real elapsed time.
**BUSINESS OWNER REQUIRED**: MD approval for the schema extension; no new business decision needed for the data itself (it already exists per-client today, just isn't captured historically).

### Gap 10 — Accumulated daily snapshot history (elapsed time, not a code gap)
**FEATURE BLOCKED**: B1 (daily collection progress), B8's trend component, E2 (biggest changes — already partly blocked), E6 (business anomaly detection).
**REQUIRED DATA**: the existing 7am snapshot job needs to run, uninterrupted, for a real number of days/weeks/months. Confirmed: zero `daily_snapshots.json` records exist anywhere in this environment right now, despite the mechanism being real and correct.
**WHERE FROM**: N/A — this is elapsed operational time, not a data-collection task. Nothing to build; keep the server running.
**BUSINESS OWNER REQUIRED**: Operations (whoever is responsible for keeping the app server running continuously) — not a development task.

### Gap 11 — "Significant change" thresholds
**FEATURE BLOCKED**: C3 (customer growth/decline), F4 (major sales drop alert), F5 (automation failure alert threshold), E6 (once historical data exists, still needs a threshold rule).
**REQUIRED DATA**: none — this is purely a business decision (a %, an absolute ₹ amount, or a consecutive-occurrence count).
**WHERE FROM**: a short conversation with MD; can be revisited/tuned later without a data-collection dependency.
**BUSINESS OWNER REQUIRED**: MD.

### Gap 12 — Sales opportunity definition
**FEATURE BLOCKED**: C8 (sales opportunity detection).
**REQUIRED DATA**: none structurally — a definition of what signal(s) constitute an "opportunity" (e.g. spend decline without full churn, single-product-line customers, etc.). Confirmed: unlike collection priority (which has a documented rule), no such definition exists anywhere.
**WHERE FROM**: MD input — this is the most open-ended business-rule gap in the whole audit.
**BUSINESS OWNER REQUIRED**: MD.

### Gap 13 — Department/desk performance comparability metric
**FEATURE BLOCKED**: E4 (department performance comparison).
**REQUIRED DATA**: a metric that's genuinely comparable across functionally different desks (sales entry, collections, tender, stock) — none currently exists, and it's not obvious one should, since the desks don't produce comparable output units.
**WHERE FROM**: MD decision on whether/how to define this at all.
**BUSINESS OWNER REQUIRED**: MD. Recommend treating this as low priority given the fundamental comparability problem.

### Gap 14 — Customer risk scoring rule
**FEATURE BLOCKED**: D7 (customer risk summary).
**REQUIRED DATA**: an approved weighting/scoring rule combining real inputs (aging, trend, payment history — which itself depends on Gap 4). Confirmed: no such rule exists anywhere in the repo.
**WHERE FROM**: MD-approved formula, only after Gap 4 (payment history) and Gap 8 (customer identity) are both resolved — this gap is downstream of two others.
**BUSINESS OWNER REQUIRED**: MD. **Recommend not building even after the rule exists, until Gap 8 is resolved**, since a risk score compounds the identity-matching risk rather than just inheriting it.

---

## Gaps by owner (for scheduling business conversations)

| Owner | Gaps |
|---|---|
| MD only (policy/target/threshold decisions, no data-entry change needed) | 5, 6, 8 (policy half), 11, 12, 13, 14 |
| MD + desk3 | 4 |
| MD + desk4 | 1, 2, 3 |
| MD + desk1 | 7 |
| MD + all desks | 8 (implementation half) |
| Operations (no business decision, just uptime) | 10 |
| Dev + MD approval (small scoped extension) | 9 |

Recommend batching gaps 5, 6, 11, 12, 13 into a single MD conversation — they're all short, independent numeric/definitional decisions with no data-collection dependency, and resolving them unlocks a disproportionate number of Priority B features cheaply.
