# LIVE_SYSTEM_MAP.md

Traces Frontend → Express Routes → FastAPI APIs → Python Services → AI/Business Logic
for every service confirmed reachable from the live application. Compiled from the
full endpoint-by-endpoint audit conducted earlier in this session (all ~90 Express
routes and ~90 FastAPI routes were read in full) plus the spot re-checks in
`PHASE1_ARCHITECTURE_VERIFICATION.md`.

---

## Overview

SERVICE: Web frontend
ENTRY FILE: `web/src/main.tsx` → `web/src/App.tsx`
CALLED BY: browser
LIVE: YES
DEPENDENCIES: `web/src/lib/apiClient.ts` (all network I/O), `web/src/store/authStore.ts`
(session state)

SERVICE: Express API gateway
ENTRY FILE: `server/src/index.ts`
CALLED BY: `web/` via `/api/*` (Vite dev proxy → `http://localhost:4000`)
LIVE: YES
DEPENDENCIES: `server/src/services/pyClient.ts` (→ FastAPI), `server/src/auth/*.ts`
(JWT + `users.json`/`login_history.json`), `server/src/services/scheduler.ts` (node-cron),
`server/src/services/cache.ts` (in-memory)

SERVICE: FastAPI business backend
ENTRY FILE: `fastapi_service/main.py`
CALLED BY: Express (`pyClient.ts`), exclusively, via `x-internal-secret` header;
loopback-bound (`127.0.0.1:8000`)
LIVE: YES
DEPENDENCIES: `fastapi_service/core/config.py` (sys.path setup), `fastapi_service/services/
{cache,data_helpers,quotation_pdf}.py`, ~20 root-level Python modules, `utils/*_loader.py`

---

## Per-domain trace

### Overview / dashboard KPIs
SERVICE: Overview
ENTRY FILE: `fastapi_service/routers/overview.py`
CALLED BY: `server/src/routes/overview.routes.ts` → `web/src/pages/Overview.tsx`
LIVE: YES
DEPENDENCIES: `utils/sales_loader.py`, `fastapi_service/services/data_helpers.py::
load_billing_df` (→ `agents/accounts_agent.py::_load_billing`), `utils/stock_loader.py`,
`utils/tender_loader.py`, `smart_accounts.py::load_outstanding` (fallback:
`utils/outstanding_loader.py`)

### Sales
SERVICE: Sales
ENTRY FILE: `fastapi_service/routers/sales.py`
CALLED BY: `server/src/routes/sales.routes.ts` → `web/src/pages/Sales.tsx`
LIVE: YES
DEPENDENCIES: `utils/sales_loader.py` only

### Accounts (P&L / GST / cash flow / OD)
SERVICE: Accounts
ENTRY FILE: `fastapi_service/routers/accounts.py`
CALLED BY: `server/src/routes/accounts.routes.ts` → `web/src/pages/Accounts.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `smart_accounts.py` (`calculate_pl`, `calculate_working_capital`,
`calculate_gst_analysis`, `calculate_salary_analysis`, `calculate_outstanding_analysis`,
`ask_ca_agent`)

### Tender
SERVICE: Tender
ENTRY FILE: `fastapi_service/routers/tender.py`
CALLED BY: `server/src/routes/tender.routes.ts` → `web/src/pages/Tender.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/tender_loader.py`, `modules_data.py` (saved/awarded tender JSON CRUD),
writes cross-desk notifications to `data/cross_desk_notifications.json`

### Stock
SERVICE: Stock
ENTRY FILE: `fastapi_service/routers/stock.py`
CALLED BY: `server/src/routes/stock.routes.ts` → `web/src/pages/StockIntelligence.tsx`
LIVE: YES
DEPENDENCIES: `utils/stock_loader.py`

### Data entry
SERVICE: Data Entry
ENTRY FILE: `fastapi_service/routers/data_entry.py`
CALLED BY: `server/src/routes/dataEntry.routes.ts` → `web/src/pages/DataEntry.tsx`
LIVE: YES
DEPENDENCIES: `utils/data_entry.py`, `fastapi_service/services/data_helpers.py::
append_row_creating_file`, `utils/sales_loader.py`, `utils/tender_loader.py`,
`modules_data.py`

### Invoices
SERVICE: Invoices
ENTRY FILE: `fastapi_service/routers/invoices.py`
CALLED BY: `server/src/routes/invoices.routes.ts` → `web/src/pages/Invoices.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `modules_data.py` (`calculate_gst`, `get_next_invoice_no`,
`save_sales_invoice`), `utils/stock_loader.py::update_stock_dispatch` (auto stock deduction)

### Quotation
SERVICE: Quotation
ENTRY FILE: `fastapi_service/routers/quotation.py`
CALLED BY: `server/src/routes/quotation.routes.ts` → `web/src/pages/Quotation.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `fastapi_service/services/quotation_pdf.py` (reportlab, ported from
`login_dashboard.py`)

### Tally (Excel/batch path)
SERVICE: Tally (analytics)
ENTRY FILE: `fastapi_service/routers/tally.py`
CALLED BY: `server/src/routes/tally.routes.ts` → `web/src/pages/Tally.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `tally_master.py`, `utils/tally_loader.py`, `utils/tally_purchase_loader.py`,
`tally_mcp.py::is_connected`, `tally_agent.py::ask_tally_agent_simple` (conditional)

### Tally (live-connect path)
SERVICE: Tally Connect
ENTRY FILE: `fastapi_service/routers/tally_connect.py`
CALLED BY: `server/src/routes/tallyConnect.routes.ts` → `web/src/pages/TallyConnect.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/tally_connector.py`

### Command Center
SERVICE: Command Center
ENTRY FILE: `fastapi_service/routers/command_center.py`
CALLED BY: `server/src/routes/commandCenter.routes.ts` → `web/src/pages/CommandCenter.tsx`
LIVE: YES
DEPENDENCIES: `agents/orchestrator.py` (`MasterOrchestrator`, `get_orchestrator`,
`get_dollar_trend`) → `agents/{accounts_agent,gmail_agent}.py` (partially, via its own
sub-agents) → `utils/ai_helper.py::ask_claude`

### Global search / "Ask Anything"
SERVICE: Search
ENTRY FILE: `fastapi_service/routers/search.py`
CALLED BY: `server/src/routes/search.routes.ts` → `web/src/pages/GlobalSearch.tsx`
LIVE: YES
DEPENDENCIES: `utils/sales_loader.py`, `fastapi_service/services/data_helpers.py::
load_billing_df`, `utils/tender_loader.py`, `utils/stock_loader.py`, `utils/ai_helper.py::
ask_claude` — NOT RAG-based (bypasses `rag/` and root `rag_manager.py` entirely)

### Forecasting
SERVICE: Forecasting
ENTRY FILE: `fastapi_service/routers/forecasting.py`
CALLED BY: `server/src/routes/forecasting.routes.ts` → `web/src/pages/Forecasting.tsx`
LIVE: YES
DEPENDENCIES: `forecasting.py` (root) — `forecast_next_month_revenue`,
`predict_stock_demand`, `analyze_business_risks`, `get_ai_forecast`

### Predictions
SERVICE: Predictions
ENTRY FILE: `fastapi_service/routers/predictions.py`
CALLED BY: `server/src/routes/predictions.routes.ts` → `web/src/pages/Predictions.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/ai_helper.py::ask_claude`, `utils/sales_loader.py`,
`utils/tender_loader.py`, `data_helpers.py::load_billing_df` — deliberately NOT
`agents/prediction_agent.py` (see DUPLICATION_ANALYSIS.md)

### Import planning
SERVICE: Import Planning
ENTRY FILE: `fastapi_service/routers/import_planning.py`
CALLED BY: `server/src/routes/importPlanning.routes.ts` → `web/src/pages/ImportPlanning.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `import_planning.py` (root)

### Quarter validation
SERVICE: Quarter Validation
ENTRY FILE: `fastapi_service/routers/quarter_validation.py`
CALLED BY: `server/src/routes/quarterValidation.routes.ts` → `web/src/pages/QuarterValidation.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `quarter_validation.py` (root)

### Live sync
SERVICE: Live Sync
ENTRY FILE: `fastapi_service/routers/live_sync.py`
CALLED BY: `server/src/routes/liveSync.routes.ts` → `web/src/pages/LiveSync.tsx` (inferred)
LIVE: YES (on-demand only, not scheduled)
DEPENDENCIES: `live_sync.py` (root) → `database_builder.py` → `data/permaweld.db`

### Document reader
SERVICE: Doc Reader
ENTRY FILE: `fastapi_service/routers/doc_reader.py`
CALLED BY: `server/src/routes/docReader.routes.ts` → `web/src/pages/DocReader.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `document_reader.py` (root, Claude Vision)

### Presentation
SERVICE: Presentation
ENTRY FILE: `fastapi_service/routers/presentation.py`
CALLED BY: `server/src/routes/presentation.routes.ts` → `web/src/pages/PresentationMaker.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `presentation_maker.py` (root)

### Gmail
SERVICE: Gmail
ENTRY FILE: `fastapi_service/routers/gmail.py`
CALLED BY: `server/src/routes/gmail.routes.ts` → `web/src/pages/Gmail.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `agents/gmail_agent.py::GmailAccount`

### Notifications
SERVICE: Notifications
ENTRY FILE: `fastapi_service/routers/notifications.py`
CALLED BY: `server/src/routes/notifications.routes.ts` (also called directly by
`scheduler.ts`'s cron jobs)
LIVE: YES
DEPENDENCIES: `utils/whatsapp_sender.py`, `report_sender.py` (root)

### Reports (PDF)
SERVICE: Reports
ENTRY FILE: `fastapi_service/routers/reports.py`
CALLED BY: `server/src/routes/reports.routes.ts` → `web/src/pages/Reports.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/pdf_generator.py::PermaweldPDFGenerator`

### Backup
SERVICE: Backup
ENTRY FILE: `fastapi_service/routers/backup.py`
CALLED BY: `server/src/routes/backup.routes.ts`
LIVE: YES
DEPENDENCIES: `backup_system.py` (root) — NOT wired into `scheduler.ts` (see
DUPLICATION_ANALYSIS.md — a real gap)

### Visit tracker
SERVICE: Visit Tracker
ENTRY FILE: `fastapi_service/routers/visit_tracker.py`
CALLED BY: `server/src/routes/visitTracker.routes.ts` → `web/src/pages/VisitTracker.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `visit_tracker.py` (root)

### Analytics
SERVICE: Analytics
ENTRY FILE: `fastapi_service/routers/analytics.py`
CALLED BY: `server/src/routes/analytics.routes.ts` → `web/src/pages/Analytics.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/sales_loader.py` only

### Client profile
SERVICE: Client
ENTRY FILE: `fastapi_service/routers/client.py`
CALLED BY: `server/src/routes/client.routes.ts` → `web/src/pages/ClientProfile.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `utils/sales_loader.py`, `data_helpers.py::load_billing_df`,
`utils/tender_loader.py`, `utils/outstanding_loader.py`

### Admin / users
SERVICE: Admin
ENTRY FILE: `server/src/routes/admin.routes.ts` (no FastAPI counterpart — self-contained
on the Express side)
CALLED BY: `web/src/pages/Admin.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `server/src/auth/users.ts` (`users.json`), `server/src/auth/loginHistory.ts`
(`login_history.json`)

### Settings
SERVICE: Settings
ENTRY FILE: `server/src/routes/settings.routes.ts` (no FastAPI counterpart)
CALLED BY: `web/src/pages/Settings.tsx` (inferred)
LIVE: YES
DEPENDENCIES: `server/src/services/envFile.ts` (reads/writes `.env` directly)

### Alerts
SERVICE: Alerts
ENTRY FILE: `fastapi_service/routers/alerts.py`
CALLED BY: `server/src/routes/alerts.routes.ts` → `web/src/pages/Alerts.tsx` (inferred);
ALSO called directly by `scheduler.ts`'s `dailyAlertCheck` cron job
LIVE: YES
DEPENDENCIES: `utils/outstanding_loader.py`, `data_helpers.py::load_billing_df`,
`utils/stock_loader.py`, `utils/tender_loader.py`

### Scheduler control
SERVICE: Scheduler (status/manual-run API)
ENTRY FILE: `server/src/routes/scheduler.routes.ts` (Express-only, no FastAPI proxy)
CALLED BY: not confirmed wired to a specific frontend page in this pass — likely
`Admin.tsx` or `Settings.tsx` (UNCONFIRMED)
LIVE: YES
DEPENDENCIES: `server/src/services/scheduler.ts`

---

## Confirmed NOT live (for contrast — full detail in the other two documents)

- `agents/orchestrator.py`'s counterpart at repo root (`orchestrator.py`) — dead
- All of `rag/` and root `rag_manager.py` — dead (disconnected)
- `agents/sales_agent.py`, `agents/tender_agent.py`, `agents/financial_agent.py`,
  `agents/prediction_agent.py`, `agents/data_analysis_agent.py`, root
  `data_analysis_agent.py` — dead or Streamlit/CLI-only
- `api/main.py` — confirmed broken on import
- `financial_ai.py`, `intelligent_stock.py` — Streamlit-only
- `alerts/alert_agent.py`, `run_daily_alerts.py` family, `live_sync.py`'s scheduler thread — legacy/orphaned automation
- `voice_assistant.py` — no importers anywhere in the repo

No modifications were made to any file while producing this document.
