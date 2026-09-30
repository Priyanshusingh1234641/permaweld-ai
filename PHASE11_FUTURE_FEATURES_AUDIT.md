# Phase 11 — Future Smart Features Audit

Audit only. No code, data, schema, agent, scheduler, or Git changes were made in this phase. Every claim below was verified this session against current source code and current data files (pandas reads of live Excel/JSON, direct code reads) — prior phase reports (INVENTORY_AGENT_CAPABILITY_REPORT.md, AGING_ANALYSIS_REPORT.md, INSIGHT_ENGINE_RULES.md, etc.) were used only as navigation pointers, never trusted directly.

## How to read this document

For every candidate feature, all 11 required questions are answered. Labels used exactly as specified: **REAL**, **STALE**, **ESTIMATED**, **HEURISTIC**, **DATA NOT AVAILABLE**, **BUSINESS RULE REQUIRED**, **HISTORICAL DATA REQUIRED**. Priority letters (A/B/C/D) refer to the categories defined in `PHASE11_SMART_FEATURE_ROADMAP.md`.

## Headline findings (read this first)

1. **Several "future" features are already built and live.** Fast-moving product intelligence, no-recent-movement alerts, collection follow-up priority, collection ageing intelligence, the Management Attention Panel, and the Data Quality Summary all already exist and ship today via `/stock-intelligence`, OutstandingAgent, and Command Center. Purchase/reorder candidate suggestions and the deterministic recommendation composer (`build_daily_briefing()`) are fully implemented but not yet wired into a live UI surface.
2. **A live, shipped feature already carries an identity-matching risk.** `GET /api/client/:name` (md-only) matches customer identity across sales/billing/tender/outstanding data using case-insensitive **substring** matching, with no canonical customer ID anywhere in the system. Concrete real-data evidence found: `'Demo Customer 35'` / `'Demo Customer 22'` / `'Demo Customer 35'` / `'Demo Customer 22'` as four distinct strings in tender data; three different spellings of Federal-Mogul across three data sources. This is a **present-day risk**, not a future one, and should be considered regardless of Phase 12 scope.
3. **The Approval Engine and Safe Action Framework are fully built, tested, and reachable — but have zero real production callers today.** The only `create()` call site is a manually-triggered MD-only test endpoint (`/workflow/test`). Any future feature routed through approval would be the first real, live use of this machinery — treat as new integration risk, not a well-worn path.
4. **Zero daily snapshots currently exist on disk.** `snapshot_capture.py`/`snapshot_comparison.py` are real and correct, but there is nothing yet to compare against — several features (biggest-changes-since-yesterday, anomaly detection, sales-drop alerts) are blocked purely by elapsed real-world time with the existing 7am job running, not by missing code.
5. **`data/stock/stock_data.xlsx` was last modified 2026-06-29** — roughly two months stale as of today (2026-09-05). Every dispatch-derived stock feature inherits this staleness; it is an operational data-entry gap, not a code defect.
6. **No sales target, collection target, minimum stock level, supplier lead time, or salesperson field exists anywhere in the codebase.** Confirmed by direct grep and column inspection, not inference.

---

## A. Smart Stock Automation

Investigated: `fastapi_service/routers/stock.py`, `utils/stock_loader.py`, `agent_core/agents/inventory_agent.py`, `agent_core/stock_intelligence/*`, real columns of `data/stock/stock_data.xlsx`.

### A1. Smart reorder recommendations (quantity-level)
1. Avoid stockouts by telling desk4/md how much to reorder.
2. Would need current_stock + a minimum-stock threshold + a reorder-quantity rule.
3. Current stock = REAL but STALE (source file 2 months old). Minimum threshold and reorder quantity = **DATA NOT AVAILABLE**.
4. No.
5. No — `InventoryAgent._reorder_recommendations()` flags candidates (see A6), not quantities.
6. **BUSINESS RULE REQUIRED** — MD/desk4 must define minimum stock + reorder quantity policy per product/category.
7. md/desk4.
8. No — should stay a displayed recommendation, never an automatic purchase.
9. No trigger today; if ever automated, `AUTONOMOUS_PURCHASES` is explicitly forbidden in `agent_core/actions/action_types.py`.
10. Fabricated quantities would look authoritative and could cause real over/under-ordering.
11. Safe in principle, only if never shown without the missing policy.
**Priority C** (blocked on missing master data, not on code).

### A2. Product-specific minimum stock levels
1. Flag "below minimum" per product instead of one blanket threshold.
3. **DATA NOT AVAILABLE** — no `min_stock` column exists; the legacy dashboard's own code says so (`login_dashboard.py:4447`: *"Add a 'min_stock' column to stock_data.xlsx to see Low Stock alerts."*).
6. **BUSINESS RULE REQUIRED** (really: master-data collection) — MD/desk4 must supply real values.
10. If invented instead of collected, this becomes fabricated intelligence dressed as real logic.
**Priority C** — root blocker for A1 and A5 too.

### A3. Stock shortage prediction (date-based)
3. Dispatch history feeding a consumption rate is REAL but **STALE** (115 rows, 2026-04-01 to 2026-06-26, ended 2.5 months ago) — a stockout-date projection built on it is HEURISTIC at best.
5. `InventoryAgent._forecast()` exists but is explicitly labeled `"estimated"` in its own code, described as a fixed formula, not real velocity-based prediction.
10. The single biggest labeling risk in this section — a 2.5-month-stale rate presented as "will run out on [date]" is actively misleading without a loud staleness caveat.
**Priority B** — technically buildable now from real data, but should ship only with a prominent "based on data ending 2026-06-26" disclosure, or wait for dispatch entry to resume.

### A4. Dispatch-based stock consumption trends (time series)
2. Real Dispatch Log dates/quantities.
3. REAL but STALE and short (<3 months) — adequate for "recent activity within available data," not seasonality.
5. No true time-bucketed trend exists yet (`MOVEMENT_ANALYSIS` gives only a lifetime aggregate) — pure arithmetic on already-loaded real data, no judgment call needed.
6. Not required.
**Priority A** — ready now, only caveat is honest window labeling.

### A5. Expected stock requirement
Same root gap as A1/A2 (no minimum-level policy, no lead time). **Priority C** — do not build as a separate feature; fold into whatever addresses A1/A2.

### A6. Purchase/reorder suggestions (candidate list, not quantities)
3. **Derived** (the code's own label) — STRONG (out of stock AND real recent dispatch activity) vs. WEAK (out of stock, no recent activity), a legitimate non-fabricated classification.
4. Only via the manual test endpoint (`/agent-core/test/inventory`), not wired into any real product route.
5. **Yes — fully implemented and tested** (`InventoryAgent._reorder_recommendations()`, `tests/test_phase3_agents.py`).
9. No — read-only suggestion list, never an executed purchase.
**Priority A — already built and tested; only work is wiring it into `stock_intelligence_service.py`'s live mode list and the `/stock-intelligence` page.**

### A7. Fast-moving product intelligence
**Already built and live** — `GET /stock-intelligence`, `InventoryAgent._fast_moving()`, md/desk4-gated, shipped on `next-app/app/(dashboard)/stock-intelligence`. Not a future feature.

### A8. No recent movement alerts
**Already built and live** — `stock_alerts.py`'s `no_recent_movement_elevated`, with its own already-written staleness caveat in code. Not a future feature.

---

## B. Outstanding & Collection Intelligence

Investigated: `agent_core/agents/outstanding_agent.py`, real columns of `data/desk3_accounts/outstanding_data.xlsx`, `agent_core/snapshots/*`.

**Structural finding**: real outstanding columns are `Date, Ref. No., Party's Name, [product], Pending, (<30 days), 30-60, 60-90, 90-180, 180-360`. **No payment-date or due-date column exists** — this is a current-balance snapshot per bill, not a payment ledger. `data/desk3_accounts/outstanding_entries.xlsx` (listed in `backup_system.py`) **does not exist on disk**. `OutstandingAgent`'s own `TREND_ANALYSIS` capability already self-reports `{"status": "DATA_NOT_AVAILABLE", "reason": "No persisted historical snapshot..."}`.

### B1. Daily collection progress
3. REAL for the aggregate total; operationally **DATA NOT AVAILABLE today** — zero snapshot history exists yet.
4/5. API and calculation both exist (`GET /outstanding-intelligence/comparison`).
**Priority A** once snapshots accumulate — purely operational/time, no code or rule blocking it.

### B2. Collection target vs actual
3. **DATA NOT AVAILABLE — BUSINESS TARGET REQUIRED** (zero hits repo-wide for any collection-target concept).
**Priority B.**

### B3. Customer payment behaviour trends
3. **DATA NOT AVAILABLE** — no payment-date/payment-history column exists anywhere.
6. Needs new operational data collection (accounts desk recording payment dates), not just a rule.
**Priority C.**

### B4. Expected collection forecasting
3. **DATA NOT AVAILABLE** — same root cause as B3.
10. Highest financial-planning risk in this whole audit if fabricated.
**Priority C — do not attempt until real payment history exists.**

### B5. Customers whose outstanding is increasing
3. **DATA NOT AVAILABLE at per-client level** — only the aggregate total is snapshotted daily.
6. A legitimate extension (add a per-client capture to `snapshot_capture.py`) but net-new development requiring weeks of accumulated history before it's useful.
**Priority C.**

### B6. Follow-up priority recommendations
3. **REAL** — already computed deterministically (`_collection_priority`, CRITICAL-first then amount).
5. Already exists.
**Priority A — effectively already built; a "feature" here is UI surfacing, not new logic.**

### B7. Collection ageing intelligence
3. **REAL** — already computed exactly as intended (`_aging_analysis`, `_overdue_analysis`), reconciled against the total.
**Priority A — already built.**

### B8. MD daily collection briefing
Composite of B6 + B7 (real, ready) plus B1/B5's trend component (blocked on accumulated history). **Priority A** for the real parts, with an honest "insufficient history yet" caveat for the trend component.

---

## C. Sales Performance Intelligence

Investigated: `utils/sales_loader.py` (the real production loader used by `SalesIntelligenceAgent` — not the older, broken `smart_accounts.load_sales_data()`), `agent_core/agents/sales_intelligence_agent.py`.

**Structural finding**: real sales columns are `date, client_name, product, product_category, gross_total, quantity, rate, salesperson`. `client_name` is REAL and usable. **`salesperson` is always empty** — the column-detection logic finds no matching header in any real sheet; no rep/salesperson identity exists in the source data at all. ~4 years of history exist (2022-23 through 2026-27).

### C1. Monthly target vs actual
3. **DATA NOT AVAILABLE — BUSINESS TARGET REQUIRED** (zero hits repo-wide for any sales-target concept).
**Priority B.**

### C2. Salesperson performance
3. **DATA NOT AVAILABLE** — confirmed structurally, not just "unpopulated"; no salesperson field exists in the source data.
6. Would require the sales register to start recording a rep field per transaction — a data-collection change, not a calculation.
**Priority C.**

### C3. Customer growth/decline
3. **REAL** underlying data; the specific year-over-year per-client comparison is not yet computed (only the aggregate `_growth_analysis` exists).
6. Needs a business-approved "significant" threshold — a reasonable default could be proposed to MD, not invented silently.
10. Exact-string name matching (no fuzzy dedup) could produce a false "decline" if a customer's name varies slightly between years.
**Priority B.**

### C4. Product sales trends
3. **REAL** — `_product_analysis`/`_top_products` already exist; a trend-over-time view is a direct, low-risk extension.
10. Product-category classification is keyword-prefix based with an "OTHER" bucket — worth disclosing its size.
**Priority A.**

### C5. Lost customer detection
3. **REAL** underlying data; the "bought last year, silent this year" comparison isn't computed yet, but is a straightforward set-difference over existing groupings.
6. Needs a business-defined window (trailing 12 months vs. fiscal-year boundary) — the answer changes the output materially.
10. The current partial-year sheet (2026-27, fewer rows than a full year) could wrongly flag a customer who simply hasn't ordered yet this year.
**Priority B.**

### C6. Repeat customer analysis
3. **REAL**, straightforward extension of the existing per-client grouping.
6. Minor definitional rule needed ("repeat" = ≥2 years or ≥2 transactions) — a reasonable default exists but should be confirmed with MD.
**Priority B** (close to A).

### C7. New customer analysis
Same mechanism/data as C6, same **REAL** status, same definitional-rule need (first-ever vs. first-in-selected-year).
**Priority B** (close to A).

### C8. Sales opportunity detection
3. **DATA NOT AVAILABLE / BUSINESS RULE REQUIRED** — no existing definition anywhere of what counts as an "opportunity" (unlike B6, which has a documented rule). Building without an approved definition would mean inventing business advice.
**Priority B**, contingent entirely on MD engagement to define the signal.

---

## D. Customer Intelligence

Investigated: `server/src/routes/client.routes.ts`, `fastapi_service/routers/client.py`, real customer-name columns across sales/outstanding/tender/quotation/visit data.

**Central finding**: `GET /api/client/:name` (md-only) **already exists and is live** — it joins sales, billing, tender, and outstanding data by case-insensitive substring match on free-text customer names. No shared customer ID exists anywhere in the system; each data source populates its own independent free-text name column via a different heuristic. Real evidence of variant spellings found in the live data (see Headline Findings #2 above) proves this is not a hypothetical risk.

### D1. Customer 360 profile
3. **HEURISTIC** (the aggregation is a name-matching heuristic) built on REAL underlying transaction data.
4/5. **Already implemented** — `client_profile()`.
6. **BUSINESS RULE REQUIRED** — a canonical customer-name/ID policy does not exist and must be a business decision, not an inferred code fix.
10. **Already happening today**: silent merging of distinct customers/sites under substring match (e.g. a query for "Demo Customer 55" would combine Demo Customer 55, Demo Customer 34, Demo Customer 39, and Demo Customer 55(Bangalore) into one reported figure with no indication to the viewer).
**Priority D for further extension without a rule** — this existing feature itself should be flagged for review independent of Phase 12 scope.

### D2. Sales history (per customer) / D3. Outstanding history (per customer)
Already integrated into `client_profile()`, same HEURISTIC join, same risk as D1. Outstanding history specifically must never be presented as reconciling against the authoritative category-level total (which itself has no per-customer breakdown). **Priority D for further extension.**

### D4. Quotation history (per customer)
3. Quote data is REAL but **not currently joined** into `client_profile()` — confirmed by reading the full function, no quotation reference exists.
6. **BUSINESS RULE REQUIRED** (the same identity-matching policy) before integrating.
**Priority B.**

### D5. Tender history (per customer)
Already integrated, same substring-match risk — and tender data showed the clearest internal name fragmentation (Demo Customer 35 ×4, Demo Customer 55 ×4). **Priority D for further extension.**

### D6. Visit history (per customer)
3. Visit data has a free-text `client_name` field but is **not joined** into `client_profile()` at all.
**Priority B** — needs the identity rule before integrating.

### D7. Customer risk summary
3. **DATA NOT AVAILABLE / BUSINESS RULE REQUIRED** — inherits the identity-matching problem from every source above, compounded by having no existing risk-scoring rule, weighting, or threshold anywhere in the repo.
10. Would be exactly the "fabricated customer risk score" explicitly prohibited if built without an approved rule.
**Priority D — do not build without an explicit, approved scoring rule.**

### D8. Customer activity timeline
Chronological merge across sources inherits the full identity-matching risk, plus a new one: misattributing one customer's event to another's page.
**Priority B — business rule required before building.**

---

## E. Management Decision Intelligence

Investigated: `next-app/app/(dashboard)/command-center/page.tsx`, `fastapi_service/services/daily_summary.py`, `agent_core/snapshots/*`.

**Structural finding**: Command Center already implements Top Priority Issues, a real snapshot-diff "What Changed" panel, a Management Attention Panel, a Sales Attention Summary, Historical Intelligence (Phase 9 alert lifecycle), a Data Quality Summary, System/Agent Health, and a deterministic Daily Briefing (risks/actions) — most of Section E already exists in some form.

### E1. Top 5 business risks today
3/4/5. REAL, API and calculation exist — this is the existing "Top Priority Issues" list, currently sliced to 3.
6. Not needed — trivially extend the slice to 5.
**Priority A.**

### E2. Biggest changes since yesterday
3. **REAL calculation, but currently DATA NOT AVAILABLE operationally** — zero `daily_snapshots.json` records exist anywhere in this environment right now. The comparison logic is real and correctly designed (it discloses `previous_snapshot_date` explicitly rather than assuming literal "yesterday").
6. The current 4 metrics (outstanding total, sales revenue, low_stock count, out_of_stock count) need no new rule. Extending to more metrics (e.g. quotation count) needs `snapshot_capture.py`'s schema extended — a scope decision.
**Priority A once snapshots accumulate** (operational, not a build gap); extending metrics is **Priority B.**

### E3. Areas requiring management attention
**Already built** — the existing Management Attention Panel. Not a future feature.

### E4. Department performance comparison
3. **DATA NOT AVAILABLE** — no per-desk/department section exists in any snapshot or agent output.
6. **BUSINESS RULE REQUIRED** — the desks (sales entry, collections, tender, stock) don't map to an obvious comparable output unit; MD must define the metric first.
**Priority C — recommend not building until MD defines a genuinely comparable metric.**

### E5. Data quality warnings
**Already built** — the existing Data Quality Summary card. Not a future feature.

### E6. Business anomaly detection
3. **DATA NOT AVAILABLE** — no statistical baseline exists anywhere beyond fixed heuristic thresholds (already disclosed as such, e.g. stock's flat <5-unit cutoff). With zero accumulated snapshots, there is no historical series to compute a baseline from even if the code existed.
6. **HISTORICAL DATA REQUIRED**, explicitly — a "baseline" from zero or one data point would fabricate confidence.
**Priority C — blocked purely on accumulating real history via the already-existing snapshot job.**

---

## F. Notification & Daily Briefing System

Investigated: `.env` (real, non-empty Gmail and Twilio credentials confirmed), `utils/whatsapp_sender.py`, `agent_core/operations/kill_switch.py`, `agent_core/approval/approval_engine.py`.

**Infrastructure reality**: Gmail and WhatsApp (Twilio-primary, Green API/CallMeBot fallback) send infrastructure is real and configured, not aspirational. Kill Switch is real, persisted, and (as of Phase 10.1) actually checked by all 3 legacy scheduled jobs. **The Approval Engine has a real, tested, working review/execute/reject API and UI — but no real production code path creates an approval candidate today** (the only `create()` call site is the MD-only manual test endpoint `/workflow/test`).

### F1. Daily MD briefing (sent notification, not just the Command Center view)
2. The exact same real, deterministic `build_daily_briefing()` output already shown on Command Center.
4/5. Compose logic exists; the SEND does not (the 3 legacy jobs send a different, older-format email).
6. A small **BUSINESS RULE REQUIRED** for delivery parameters only (recipient, time, channel) — not for content.
9. Kill-Switch check only (informational send, same class as the existing 3 legacy jobs).
**Priority A** for content reuse, pending the small delivery-parameter decision.

### F2. Critical outstanding alert / F3. Critical stock alert
Real data already computed and already shown as alerts on Command Center. No new calculation needed — just a new scheduled check + Kill-Switch-gated send.
**Priority A both.**

### F4. Major sales drop alert
3. Depends on `snapshot_comparison.py`'s sales delta — currently **DATA NOT AVAILABLE** (zero snapshot history).
6. **BUSINESS RULE REQUIRED** regardless — no threshold exists anywhere for what counts as "major" (%, absolute ₹, consecutive days).
**Priority B — blocked on both a threshold decision and accumulated history.**

### F5. Automation failure alert
3/4/5. REAL, already queried (`failure_tracker.py`, `getSchedulerStatus()` including the new Phase 10.1 "skipped" state) — just not alerted on.
6. Minor rule needed: what failure pattern triggers an alert vs. tolerating one transient error.
**Priority B** (small rule needed; data/API otherwise ready).

### F6. Data quality alert
Same real data as E5. Turning it into a push notification is a straightforward reuse.
**Priority A.**

**Cross-cutting for F**: none of these 6 need anything beyond the Kill Switch — every one is a READ + SEND action, never a payment/Tally/invoice/balance/purchase action.

---

## G. Smart Business Recommendation Engine

**Key finding**: `fastapi_service/services/daily_summary.py::build_daily_briefing()` **is already a real, deterministic, non-LLM recommendation composer** — its risks/actions sections pull directly from the four dispatched agents' real `findings`/`recommendations` fields, each traceable to a named source. This already satisfies "why/which data produced it" by construction. A separate, older LLM-generated briefing also exists (`/daily-intelligence`) — pre-existing, out of this audit's scope, not to be confused with the deterministic one.

### G1. Standalone recommendation feed
2/5. Same real data and real compose function as the Command Center's briefing box.
4. Partial — the compose function exists; there's no dedicated `/recommendations` endpoint or page today.
6. Not needed — pure re-presentation of existing real data.
10. Underlying findings carry only a message + severity string, no structured confidence field beyond that — must not overstate confidence beyond what the source already discloses.
**Priority A — real data, real compose function, just needs a dedicated surface.**

### G2. Data quality / confidence labeling on recommendations
3. Section-level `data_quality` already exists and is REAL where present (and the UI's `DataQualityBadge` already surfaces it elsewhere). Per-item (per-recommendation) confidence does not exist.
6. **BUSINESS RULE REQUIRED** for per-item granularity — do not fabricate a confidence score.
**Priority A for section-level (already real); Priority B for per-item.**

**Overall verdict for G: build G1 now; do NOT add any LLM layer that invents business advice — none is needed, since the existing deterministic composition already satisfies the transparency requirement.**

---

## H. Automation Opportunities

All 5 `cron.schedule(` call sites in the repo, verified directly:

| Job | Schedule | Sends externally? | Kill-Switch checked? | Approval Engine? |
|---|---|---|---|---|
| `dailyAlertCheck` | 9am daily | Yes (email) | Yes (Phase 10.1) | No |
| `eveningSummary` | 6pm daily | Yes (email) | Yes (Phase 10.1) | No |
| `autoStockReport` | Mon 8am | Yes (email, WhatsApp hardcoded off) | Yes (Phase 10.1) | No |
| Daily Snapshot | 7am daily | No — internal write only | No (by design, documented) | No |
| Alert Observation | hourly | No — internal write only | No (by design, documented) | No |

The Phase 10.1 claims (Kill-Switch gating on the 3 legacy jobs, `requireRole` on `/dispatch-log`) were independently re-verified true in current source, not just trusted.

**Still open from Phase 10** (unfixed, not new): no cross-process duplicate-execution guard on any of the 5 jobs (only an in-process `started` boolean) — two Express processes running simultaneously would still double-fire every job.

**Approval Engine / Safe Action Framework**: both fully built and tested, reachable end-to-end via `/agent-core/approvals/*` and a real next-app Approvals UI — but the only real `.create()` call site in the entire codebase is the manual, MD-only `/workflow/test` endpoint. No scheduled job or live UI path creates a real approval candidate today.

### Future automation candidates, classified

| Candidate | Classification | Reasoning |
|---|---|---|
| Daily MD briefing generation (compose, write to internal store) | **SAFE AUTOMATION** | Reads existing real data, writes only an internal artifact. |
| Sending that briefing via email/WhatsApp | **REQUIRES APPROVAL** (or at minimum Kill-Switch-gated like the legacy jobs) | External send. |
| Report preparation (internal file only) | **SAFE AUTOMATION** |  |
| Report preparation with auto-send | **REQUIRES APPROVAL** |  |
| Reminder/follow-up record creation (`GENERATE_FOLLOWUP_REMINDER`, `MARK_FOLLOWUP_REQUIRED` — already-defined `SafeActionType` members) | **SAFE AUTOMATION** for the record itself | Would be the first real, live consumer of the existing Safe Action Framework. |
| Reminder reinterpreted as auto-sent external message | **NEVER AUTOMATE** | Falls under `EXTERNAL_MESSAGES`, explicitly forbidden. |
| Any reorder/purchase suggestion becoming an actual purchase | **NEVER AUTOMATE** | `AUTONOMOUS_PURCHASES` explicitly forbidden. |
| Any auto-adjustment of a balance, invoice, or price | **NEVER AUTOMATE** | `CUSTOMER_BALANCE_CHANGES`, `INVOICE_MODIFICATIONS`, `PRICE_CHANGES` explicitly forbidden. |

---

## I. Voice AI Future Features

Investigated: `next-app/lib/voice/command-intents.ts` (332 lines, 28 intents), `next-app/hooks/use-voice-commands.ts` (307 lines).

**Current state, verified**: matching is fully deterministic (substring/longest-match against a static intent array — no LLM, confirmed by the file's own comment). Every intent's role list reuses `lib/domain/roles.ts` — no new permission concept. **Zero write intents exist today** — every non-blocked intent is navigation or read-only query; 7 intents explicitly recognize and refuse blocked actions (payment, invoice modification, Tally write, balance modification, purchase execution, WhatsApp send, email send) rather than attempting them.

### I1. More specific stock/outstanding queries
Buildable now using existing endpoints (`GET /stock/products/:name`) for stock; outstanding per-customer queries depend on Section D's identity-matching findings for reliability. **Priority A (stock) / Priority B (outstanding, pending D).**

### I2. Follow-up/context-aware commands ("show me more")
Needs new frontend session-state tracking (last intent/params) — no new backend calculation, no business rule, purely unbuilt engineering. **Priority A.**

### I3. Role-aware "what needs my attention" queries
**Already exists** (`critical_issues`, `alert_history` intents, deferring to each page's own real per-role filtering).

### I4. MD-only deeper intelligence questions
Depends entirely on whether Section E's Management Decision Intelligence features get built first — trivial and low-risk to wire once an upstream endpoint exists. **Priority B (dependency on E).**

### I5. "Do X" style action commands (e.g. "send a reminder to customer X")
Would need to create a `SafeActionType` record via the Approval Engine's `/execute` path — **must never execute directly from voice**. The project's own existing pattern (recognize + refuse, as the 7 blocked intents already do) is the correct template for anything not yet safely routed.
**Priority D as direct execution; only buildable if strictly routed through the existing (currently production-unused) Approval Engine.**

**No candidate in this section requires or implies unrestricted freeform LLM command execution.**

---

## J. Data & Infrastructure Gaps

See `PHASE11_DATA_GAPS_AND_REQUIREMENTS.md` for the full structured list (14 gaps) compiled from every DATA NOT AVAILABLE / BUSINESS RULE REQUIRED / HISTORICAL DATA REQUIRED finding above.
