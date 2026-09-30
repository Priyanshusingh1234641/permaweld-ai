# FULL_MIGRATION_AUDIT.md

Complete, form/table/feature-level audit of all 27 pages in `web/`,
performed by reading every page file in full (not inferred from routes
alone). This supersedes `FRONTEND_PAGE_MIGRATION_MATRIX.md`'s page-level
summary with the detail needed to actually build each page in `next-app/`.

## Shared building blocks every page depends on

These need to exist in `next-app/` **before** migrating individual pages,
since nearly every page reuses them:

| Legacy component | Used by | Next.js equivalent needed |
|---|---|---|
| `MetricCard` (label/value/variant/delta/icon, gradient card) | ~20 pages | Extend `next-app`'s existing `MetricCard` (currently plainer) with variant colors + delta indicator |
| `Tabs`/`TabsList`/`TabsTrigger`/`TabsContent` | ~15 pages | Already exists in `next-app/components/ui/tabs.tsx` — reusable as-is |
| Generic `<table>` "dump columns from row keys" pattern | Tender (Data tab), Forecasting (Demand), ImportPlanning (4 tabs), VisitTracker (All Visits) | One shared `<DataTable rows={...} />` component, next-app has none yet |
| `ClientCombobox` (datalist-backed client-name autocomplete) | Quotation, Invoices, DataEntry (3 forms) | New component, backed by `/api/data-entry/meta`'s `clients` list or `/api/client/list` |
| `GstBreakdown` (CGST+SGST vs IGST live preview) | Quotation, Invoices, DataEntry (Sales Entry) | New component — pure calculation, straightforward port |
| `useDataEntryMeta` hook (`/api/data-entry/meta`) | DataEntry (all 4 role variants), Quotation, Invoices | New hook, same shape |
| Chat widget pattern (message list + input, AI response) | Accounts (CA Chat), Tally (AI Chat), GlobalSearch | One shared `<AgentChat endpoint={...} />` component |
| `useDuplicateCheck` (debounced live duplicate warning) | DataEntry (Sales/Billing/Tender entry) | New hook, 400ms debounce pattern |
| Recharts usage (Bar/Line/Area/Pie, consistent styling) | ~12 pages | `next-app` already has one Recharts chart (revenue trend) — needs a small shared theme/color-token helper so 12 more charts don't each hardcode colors |

## Page-by-page audit

### Sales domain (desk1)

| Page | Route | Tabs/sections | Forms | Tables | APIs |
|---|---|---|---|---|---|
| **Sales** | `/sales` | none (single view) | none | none | `GET /api/sales/years`, `GET /api/sales/overview?year=` — revenue/clients/transactions + monthly/quarterly/top-clients/product-mix chart data |
| **Quotation** | `/quotation` | New Quotation, Past Quotations | Full quote builder: category (Product/Service), client details (name/address/city/state/pincode/GSTIN), line items (part no/product/description/qty/uom/HSN/rate) with add/remove, P&F charges toggle, GST preview, terms/scope textareas | Past quotations list (search, edit, download PDF, delete) | `GET next-number`, `GET history`, `POST generate` (returns PDF blob), `GET download/:id`, `DELETE /:id`, `GET /api/stock/products` |
| **Invoices** | `/invoices` | New Invoice, All Invoices, Print | Invoice builder: PO-link dropdown (from Awarded tenders), client/state/PO, line items with live stock-lookup-per-product (rate/unit/stock autofill + low-stock warning), GST toggle+rate | All invoices list; Print tab renders a full HTML invoice preview in an iframe + downloads it | `GET next-number`, `GET awarded`, `POST /api/invoices` (auto-deducts stock server-side), `GET /api/invoices`, `GET /api/stock/products/:name` |
| **Customers** *(named in target structure — does not exist as a distinct page)* | — | — | — | — | Closest existing equivalent: **ClientProfile.tsx** (`/client-profile`) — single-client lookup only (revenue/billed/collected/tenders/outstanding for one selected client), not a customer list/management page. **No customer CRUD exists anywhere in this codebase.** |
| **Visit Tracker** | `/visit-tracker` | Log Visit, All Visits, Follow-ups Due | Visit log form (date/client/location/purpose/contact/discussion/outcome/next follow-up date+action/salesperson) | All visits table; overdue/due-in-7-days follow-up lists | `POST /api/visit-tracker`, `GET /api/visit-tracker`, `GET /api/visit-tracker/followups-due?days=7` |

### Accounts domain (desk3)

| Page | Route | Tabs | Content | APIs |
|---|---|---|---|---|
| **Accounts** | `/accounts` | P&L, Cash Flow, GST, Working Capital, Salary, CA Chat | P&L: revenue/gross profit/EBITDA/net profit + margins. Cash Flow: revenue/outstanding + payment-status pie + monthly billing bar. GST: Karnataka vs other-state revenue, CGST/SGST/IGST totals. Working Capital: stock value/receivables/net working capital/OD used/cash conversion cycle/import capital. Salary: employee count/monthly+annual CTC/% of revenue. CA Chat: free-text Q&A against P&L/cashflow/GST/salary data | `GET /api/accounts/{pl,cashflow,gst,working-capital,salary}`, `POST /api/accounts/ask` |

**Note**: the target structure's "Outstanding" tab under Accounts is **not
a separate tab in the legacy Accounts page** — `total_outstanding` appears
inside the Cash Flow tab's metric cards. A first-class "Outstanding" page/
tab (with aging, top clients, discrepancy handling per
`DATA_AUTHORITY_FINAL_AUDIT.md`) would be new UI, built on the already-real
`GET /api/accounts/outstanding` endpoint (not currently rendered by any
`web/` page tab directly — confirmed by grep, only `cashflow`'s aggregate
figure is shown today).

### Inventory domain (desk4)

| Page | Route | Content | APIs |
|---|---|---|---|
| **Stock Intelligence** | `/stock` | Total products/low stock/out of stock cards; per-category breakdown with sub-category counts/balances | `GET /api/stock/summary` |
| **Import Planning** | `/import-planning` | 5 tabs: Import Plan (budget input → recommended import list), Capital Allocation (available-capital input → per-product allocation), Sales Velocity, Stock Aging, FX Impact — all generic data tables | `GET /api/import-planning/{plan,capital-allocation,velocity,stock-aging,fx-impact}` |
| **Stock Movement** *(named in target — no distinct page exists)* | — | Closest existing data: `GET /api/stock/dispatch-log` (real API, confirmed to exist in `PHASE9_API_INVENTORY.md`) is never rendered by any current `web/` page — DataEntry's "View Entries" tab shows raw stock-in/dispatch rows per role, but there is no dedicated Stock Movement page. |
| **Reconciliation** *(named in target — does not exist at all)* | — | No backend endpoint, no page, no prior-phase mention. This would be new capability, not a migration. |

Stock-in and Stock-dispatch **forms** live inside `DataEntry.tsx`
(desk4's tabs), not `StockIntelligence.tsx` — see Data Entry section below.

### Tally domain

| Page | Route | Tabs | Content | APIs |
|---|---|---|---|---|
| **Tally** | `/tally` | Overview, Sales, Stock, Outstanding, Purchases, Analytics, AI Chat | Business health score; per-domain metrics+charts (each with a "No data yet — export X from Tally" empty state); FX impact simulator with editable current/simulated USD rate; free-text AI chat with quick-question chips | `GET /api/tally/{overview,sales,stock,outstanding,purchases,analytics,quick-questions}`, `POST /api/tally/ask` |
| **Tally Connect** | `/tally-connect` | none | Live HTTP-server connection status/company name, host/port config form, "Fetch Sales/Stock/Outstanding" test buttons | `GET status`, `POST config`, `GET fetch/{sales,stock,outstanding}` |
| **Live Sync** *(→ "Sync" in target)* | `/live-sync` | none | Manual "Run Sync Now" button (loads Tally Excel exports into local DB), today's revenue/transactions/outstanding/USD-INR cards, live alerts, per-file freshness status | `GET status`, `GET today-summary`, `POST sync` |
| **Tally Reports** *(named in target — no distinct page)* | — | Tally.tsx's own "Analytics" tab is the closest thing; no dedicated Tally-specific PDF report exists (general `Reports.tsx` is domain-agnostic, not Tally-specific). |

**Universal caveat, unchanged across all 9 prior phases**: Tally has never
been reachable from this development environment — every Tally-tab
empty-state and the Connect page's own status will show "not connected"
until tested against a real TallyPrime instance.

### AI Center domain

| Page | Route | Content | APIs | Note |
|---|---|---|---|---|
| **CommandCenter** (legacy) | `/command-center` | Daily Briefing (AI-generated text summary + critical/high alert counts + top actions, force-refresh button), Dollar Intelligence (live USD/INR, YoY/MoM change, rate-change alert) | `GET daily-briefing`, `GET dollar` | **Naming collision**: `next-app` already has an unrelated "AI Command Center" (Agent Core registry/health). This legacy page is a different system (`MasterOrchestrator`) and needs a different name if migrated (e.g. "Daily Briefing" or fold into the Dashboard). |
| **Forecasting** | `/forecasting` | Revenue Forecast (next-month figure + confidence + trend + monthly chart), Stock Demand (generic table), Business Risks (category/level/risk/impact/mitigation cards) | `GET /api/forecasting/{revenue,demand,risks}` | Already partly covered conceptually by `next-app`'s `ForecastingAgent` in AI Command Center, but this is the **direct business-logic forecast**, a different, real, already-live API not currently wired into `next-app` |
| **GlobalSearch** (→ "RAG Search" in target) | `/search` | Free-text chat against real business data | `POST /api/search` | This is the actual RAG-shaped feature in this codebase |
| **Predictions** | `/predictions` | Tender Win (client/value/product/competition → AI win-probability analysis), Cash Flow (months-ahead → AI prediction text), Pricing (client/service/scope/margin → AI pricing suggestion) | `POST /api/predictions/{tender-win,cash-flow,pricing}` | |
| **Financial Analysis** *(named in target — no distinct page)* | — | Closest real capability: Accounts' P&L/CashFlow tabs, or Agent Core's `FinancialAgent` (already surfaced in `next-app`'s AI Command Center as an agent card, not as a dedicated "Financial Analysis" page). |
| **QuarterValidation** | `/quarter-validation` | Current quarter revenue/orders, quarterly trend table, AI validation button | `GET report`, `GET ai-validation` | Not named in target tree at all — a real, working page with no assigned home |
| **Analytics** | `/analytics` | Year Comparison, Growth Dashboard, Seasonal Trends — all real chart-heavy | `GET /api/analytics/{year-comparison,growth,seasonal}` | Not named in target tree — no assigned home |
| **Reports** | `/reports` | Send Stock Report (real email/WhatsApp send, with a native confirm() before sending), 5 PDF report downloads | `GET /api/reports/*`, `POST /api/notifications/send-stock-report` | Matches target's "Reports" under AI Center directly |
| **PresentationMaker** | `/presentation` | Topic + slide-count → AI-generated outline → PPTX download | `POST generate-content`, `POST build` | Not in target tree |
| **DocReader** | `/doc-reader` | File upload (PDF/image) → AI extraction → review JSON → save to Billing/Tender | `POST extract`, `POST save-to-{billing,tender}` | Not in target tree |
| **Gmail** | `/gmail` | Per-role OAuth connect, email list, AI-drafted replies (send not wired up even in the legacy app) | `GET status/:role`, `GET connect/:role` (OAuth redirect), `GET emails/:role`, `POST generate-reply/:role` | Not in target tree |

### Automation/Approval/Insights (already built)

`next-app` already has real, working Automation Center, Approval Center,
and Insights pages (Phase 8) — **no migration needed**, these stay as-is.

### Admin domain

| Page | Route | Tabs | Content | APIs |
|---|---|---|---|---|
| **Admin** | `/admin` | Users, Login History, Backup | User CRUD (add/edit/delete/reset-password) with a live inline password-reset form; login history table with filters + CSV export + "clear all" (destructive, confirmed); backup stats + manual "Run Backup Now" + backup list | `GET/POST/PUT/DELETE /api/admin/users*`, `POST /reset-password`, `GET/DELETE /api/admin/login-history`, `GET /api/backup/{stats,list}`, `POST /api/backup/run` |
| **Settings** | `/settings` | WhatsApp, Email, Scheduled Jobs | WhatsApp/Twilio/GreenAPI/CallMeBot credential form (masked current values); Gmail SMTP credential form; scheduled-job status + manual "Run Now" per job | `GET/POST /api/settings/{whatsapp,email}`, `GET /api/scheduler/status`, `POST /api/scheduler/run/:job` |
| **Roles** *(named in target — does not exist as a feature)* | — | Role is just a `<select>` field within the Users tab's add/edit forms (`md`/`desk1-4`, hardcoded `ROLE_LABELS`) — there is no separate role-management page, no custom/configurable roles, no permission-matrix editor anywhere in this codebase. |

### Data Entry — used by every desk role, not in target tree at all

`DataEntry.tsx` (`/data-entry`) is the single biggest gap in the target
structure: it's the **primary daily-use page for desk1-4** (each role gets
a different subset of tabs — Sales Entry for desk1; Tender Entry +
Submission Log for desk2; Billing Entry + Outstanding Update for desk3;
Stock In + Stock Dispatch for desk4; `md` sees everything). Contains live
duplicate-detection (debounced API calls against existing records before
save), 6 distinct entry forms, and per-role "View Entries" tables. **This
page has no assigned location in the target tree at all** — if desk1-4
users are expected to keep using this app for daily entry, it needs a
home; if they're expected to keep using `web/` for this specifically,
that should be an explicit decision, not an oversight.

## Cross-cutting gaps in the requested target structure (flagged, not resolved)

Named in the target tree but **do not exist** as real features anywhere in
this codebase today:
1. **Customers** (under Sales) — only single-client lookup exists.
2. **Reconciliation** (under Inventory) — no backend, no page, nothing.
3. **Stock Movement** (under Inventory) — a real API exists
   (`/api/stock/dispatch-log`) but no page renders it.
4. **Tally Reports** (under Tally) — no distinct feature; closest is
   Tally's own Analytics tab.
5. **Financial Analysis** (under AI Center) — closest is Accounts' P&L tab
   or the already-integrated `FinancialAgent`.
6. **Roles** (under Admin) — role is a fixed dropdown, not a manageable
   entity.

Real, substantial, working pages **not mentioned anywhere** in the
requested target tree:
1. **Tender** (`/tender`) — desk2's entire domain (5 tabs, ~750 lines,
   the single largest page in the app).
2. **Data Entry** (`/data-entry`) — every desk's daily entry point.
3. **Analytics**, **QuarterValidation**, **PresentationMaker**,
   **DocReader**, **Gmail** — five more real, working pages.

These are not "coming soon" placeholders — they are live, used pages.
Silently dropping them would remove real functionality from desk1-4 users
per the explicit "Do not skip existing features" instruction. See
`NEXTAPP_MIGRATION_PLAN.md` for how this audit proposes to place them.
