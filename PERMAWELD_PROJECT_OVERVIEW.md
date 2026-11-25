# Permaweld AI — Project Knowledge Overview

Read-only document. Built entirely by reading source files, business data, phase-report `.md` files, and running read-only commands (`git log`, `git status`, `pytest --collect-only`, `vitest run`, file/data inspection). No code, config, or data was changed to produce this. Where evidence was insufficient, the text says **"unknown"** rather than guessing.

---

## 1. Business

**What Permaweld is, inferred from real transactional data (no standalone "company profile" document exists in the repo — `README.md` is empty):**

- Real tender records (`data/tenders.json`) show Permaweld bidding for **industrial inspection/survey services** at oil & gas refineries — e.g. "Compressed Air Leak Survey," "PSV Leak Survey" (Pressure Safety Valve), "PSV, Air, N2 and Insulation" audits — for clients including **Demo Customer 28** and **Demo Customer 17 (Digboi)**.
- Real stock data (`data/stock/stock_data.xlsx`) shows an inventory of branded product lines (**OMEGA**, **CTRL**, **TLV**) including industrial **grease, oil, and paint** (NLGI-graded greases, "NANO PAINT"), tracked by Pack/Grade/Qty/Dispatch/Balance.
- Live Tender-page data captured during this session's own testing showed further refinery/PSU clients: Demo Customer 49, Demo Customer 58, Demo Customer 45/SEZ, Demo Customer 43, GAIL.
- Tender addresses span multiple states (Gujarat, Assam confirmed in real records), and tenders use both `IGST` (inter-state) and presumably `CGST`/`SGST` for intra-state billing — consistent with a business operating pan-India, not regionally.
- **Conclusion (inferred, not stated anywhere explicitly):** Permaweld appears to be a B2B industrial services and MRO (maintenance, repair & operations) supplier/contractor to oil & gas refineries and similar heavy industry — combining tendered inspection/audit services with supply of branded industrial consumables. The name itself ("Perma" + "weld") is consistent with a permanent-sealing/leak-repair positioning, matching the "Leak Survey" tender category, but this specific etymology is **unknown** (never stated in the repo).
- **Who uses the app:** an owner/MD role (`md`) plus four desk roles (`desk1`–`desk4`), each scoped to one business area (see §5). Real user accounts in `users.json`: `Demo Person 02` (md — appears to be the actual business owner/MD based on being the one non-generic, non-desk username), `desk1`, `desk2`, `desk3`, `desk4`, and a `test_qa` (md) account used for non-destructive QA token-minting.
- **Problem it solves:** replaces what was originally a set of Excel workbooks (`sales_data.xlsx`, `stock_data.xlsx`, `accounts_data.xlsx`, `outstanding_data.xlsx`, etc. — still the live data source today, see §5) with a unified web ERP: sales, tenders, quotations, invoices, stock, accounts/outstanding, Tally sync, plus an AI layer (JARVIS/Command Deck) that answers business questions and performs a small number of approved write actions.

---

## 2. Feature map

Status legend: **Complete** = built, wired end-to-end, used by the live app · **Partial** = built but with known gaps or in-flight changes · **Not wired** = code exists but isn't reachable from the UI/registry · **Experimental** = audit/contract-only, not implemented.

| Feature | What it does for the business | Main routes | Main frontend files | Backend endpoints | Data source | Status | Evidence |
|---|---|---|---|---|---|---|---|
| **Command Deck** | JARVIS-style AI hub: voice/text chat, quick actions, memory, a daily bento stat grid | `/command-deck` | `app/(dashboard)/command-deck/page.tsx`, `components/dashboard/command-deck-grid.tsx` | `/api/ai/chat`, `/api/agent-core-test/daily-summary` (via `useDailySummary`), `/api/...` snapshot/comparison hooks | Live agent/tool results + `data/agent_reports/` | **Complete** (richest page in the app) | Live-screenshotted this session; md-only |
| **Voice Assistant (JARVIS)** | Global voice+text AI overlay: ask business questions, navigate by voice, limited write actions | Global (every route) | `components/voice/voice-assistant.tsx`, `ai-orb.tsx`, `hooks/use-voice-*`, `stores/voice-store.ts`, `lib/voice/*` | `/api/ai/chat` | Same as Command Deck's AI layer | **Complete** for Q&A + navigation; **Partial** for write actions (see Approval engine row) | This session's own live testing (Phase A/B work) |
| **Approval engine (Safe Action Framework)** | Human-in-the-loop approval workflow for consequential AI/automation actions | `/approvals`, `/approvals/[id]` | `components/approvals/*`, `lib/api/approvals.ts`, `hooks/use-approvals.ts` | `/api/agent-core/approvals/*` → `fastapi_service/routers/agent_core_approvals.py` → `agent_core/approval/approval_engine.py` | `data/agent_reports/approval_records.json` | **Partial** — the engine, UI, and state machine are complete and md-only; but the two real write-capable AI tools (`control_automation`, `record_payment_received`) still use a **separate, older** propose/confirm mechanism (`agent_core/communication/send_confirmation.py`), not this engine. A new file (`agent_core/approval/pending_business_action_store.py`) exists to bridge this gap but is **not yet imported anywhere** — an explicitly paused, in-progress integration from this session series. | Direct code read; `grep` confirms the new store file has zero callers |
| **Alerts (Smart Alert Center + Alert History)** | Surfaces business risk signals (stock, outstanding, quotation, data-quality) with an acknowledge/lifecycle workflow | `/alert-center`, `/alert-history` | `components/alerts/*` | `/api/alerts`, `/api/alert-acknowledgements`, `/api/alert-history` | `agent_core/alerts/*` services, own JSON stores | **Complete** | Full module tree confirmed (`acknowledgement_service.py`, `alert_lifecycle_service.py`, `alert_observation.py`, 3 FastAPI routers, matching Express routes) |
| **Multi-agent system** | 7 specialized read-only "agents" (Financial, Inventory, Outstanding, SalesIntelligence, Forecasting, BusinessMonitoring, Tally adapter) that the orchestrator/tool layer dispatches | `/sales-intelligence`, `/stock-intelligence`, `/forecasting`, `/outstanding`, etc. | various intelligence pages | `/api/agent-core-test/test/*`, plus direct tool calls from `/api/ai/chat` | Real Excel/JSON data via each agent's own service layer | **Complete** | `agent_core/integrations/registration.py::register_phase2_agents()` — the authoritative, explicit registration list; 4 other agents (sales_agent, tender_agent, data_analysis_agent, prediction_agent) are **explicitly excluded** in that same file's own docstring as broken/superseded |
| **Tally integration** | Pulls real TallyPrime ledger/voucher/GST data over local XML-over-HTTP (port 9000) into the app's own historical store | `/tally`, `/tally-connect`, `/tally-sync`, `/purchase-history` | `components/tally/*` | `/api/tally`, `/api/tally-connect` | `agent_core/tally_history/*` (ingestion, normalize, master_sync, gst_extraction, outstanding_rollup, purchase_history, voucher_detail_ingestion) → `data/tally_history/` | **Complete**, actively being extended (most of the untracked `tests/test_phase100-105_*.py` files are Tally-specific fixes: read-only connection, business-unit classification, non-customer-ledger exclusion, store concurrency, MCP fixes, GST extraction) | `tally_mcp.py`'s own architecture docstring (XML over HTTP to Tally port 9000); large untracked test cluster |
| **Purchase History** | Per-supplier/party purchase history sourced from real Tally vouchers | `/purchase-history` | `app/(dashboard)/purchase-history/` (untracked, new), `hooks/use-purchase-history.ts` | `/api/purchase-history` (Express, untracked route) → `fastapi_service/routers/purchase_history.py` (untracked) | `agent_core/tally_history/purchase_history.py` | **Complete but fully uncommitted** (Phase 77, per the router's own docstring) | Router docstring explicitly says "Phase 77," read-only, reuses the same function the AI tool calls |
| **Dispatch Ledger** | Tracks confirmed physical dispatches against calculated stock, flags over-dispatch for review, never auto-posts | `/stock` (embedded panel) | `components/stock/dispatch-ledger-panel.tsx` (untracked) | `fastapi_service/services/dispatch_ledger.py` (untracked) | `data/dispatch_log.json`, a new (unseen) ledger file, quarantines 3 known-bad entries into `data/dispatch_quarantine.json` | **Complete but fully uncommitted** | Module docstring enumerates 5 approved business rules explicitly; `tests/test_phase98/99_*.py` |
| **Sales/Dispatch Excel Import** | Lets desk1 bulk-import new sales rows from an uploaded workbook into the same real `sales_data.xlsx` the manual Data Entry form writes to | `/stock` (embedded panel) | `components/stock/sales-import-panel.tsx` (untracked) | `fastapi_service/services/sales_excel_import.py` (untracked) | `data/desk1_sales/sales_data.xlsx` (the real, live register) | **Complete but fully uncommitted** | Module docstring; reuses `utils.data_entry.add_sales_entry()` — the exact function the manual form calls |
| **Omega Magna** | Planned future product-line/customer-dataset integration | none yet | none yet | none yet | none yet | **Experimental — contract-only, explicitly not implemented.** `agent_core/omega_magna/contract.py` (133 lines) defines only the *required shape* a future import must satisfy; its own docstring says it contains "NO normalize function, NO file parsing, NO column mapping, and NO calculation," blocked on obtaining one real sample export | `OMEGA_MAGNA_DATA_READINESS_AUDIT.md` + direct read of `contract.py` |
| **Auth / Roles (RBAC)** | Login, JWT session, 5-role permission system enforced at 3 layers (Express, FastAPI re-check, frontend `RequireRole`) | `/login` | `app/login/`, `components/shared/auth-guard.tsx`, `stores/auth-store.ts` | `/api/auth/login` (+ refresh) | `users.json` (bcrypt/legacy-sha256 passwords) | **Complete** | `server/src/auth/jwt.ts` (15m access / 7d refresh tokens), `lib/domain/roles.ts`'s per-page role arrays |
| **Automation Center / Kill Switch** | Enable/disable/manually-run scheduled jobs; a global emergency stop for all automated workflows | `/automation` | `app/(dashboard)/automation/page.tsx` | `/api/agent-core/operations/*` | `data/automation_config/`, `data/agent_reports/automation_kill_switch.json` | **Complete** | `agent_core/operations/kill_switch.py`, `agent_core/operations/automation_config.py` |
| **Action Center** | md's "what needs a decision" feed, turning Business Intelligence insights into approvable action proposals | `/action-center` | `app/(dashboard)/action-center/page.tsx` | via the same Approval Engine | `agent_core/action_center/{service,action_store}.py` | **Complete**, but scoped to only 2 safe, record-only side-effect types (follow-up reminder, internal task) — never a real business-data write | `agent_core/action_center/service.py`'s own module docstring |
| **Learning / Memory** | Tracks AI feedback, conversation memory per user, continuous-learning proposal review | `/ai-memory`, `/learning-intelligence`, `/learning-review` | respective pages | `/api/learning`, tool: `get_conversation_memory`, `get_preferences` | `data/learning/`, `data/memory/`, `data/ai_feedback/`, `data/ai_improvement_candidates/` | **Complete** | Dedicated routers + data directories confirmed |
| **Daily Reporting / Snapshots** | Automated daily business-health snapshot + PDF report | `/daily-report` | `app/(dashboard)/daily-report/page.tsx` | `/api/daily-report` | `agent_core/snapshots/`, `data/daily_reporting/` | **Complete** | Dedicated module + data dir |
| **Quotations & Follow-up** | Create/track quotations, auto-detect duplicate quotes, follow-up task workflow (quote → order conversion) | `/quotations`, `/quotation-followup` | `components/quotation/*` | `fastapi_service/routers/{quotation,quotation_followup}.py`, Express `/api/quotation`, `/api/quotation-followup` | `data/quotations/`, `data/quote_counter.json`, `data/quotation_followup/` | **Complete** | Dedicated routers confirmed; `generate_quotation_pdf` AI tool reuses the same PDF path |
| **Invoices** | Invoice listing, lookup by reference, stock deduction on real invoice creation | `/invoices` | `components/invoices/*` | `/api/invoices` | `data/sales_invoices.json`, `data/stock_transactions.json` | **Complete** | `fastapi_service/routers/invoices.py::_deduct_stock()` referenced by the Dispatch Ledger module's own isolation note (§2 above) |

---

## 3. All 53 routes

(Animation level reused from this session's own prior code audit — `none`/`basic`/`rich`, unchanged since that audit, re-verified via the same grep this session.)

| Route | Purpose | Layout | Key components | Data/API | Animation |
|---|---|---|---|---|---|
| `/dashboard` | Business overview: revenue, outstanding, clients, invoices, stock, tenders | dashboard | `MetricCard`×8, `RevenueTrendChart`, `DailyBusinessIntelligenceCard`, `FailureList` | `GET /api/overview?year=`, automation status, pending approvals | basic |
| `/command-center` | Daily business intelligence summary | dashboard | summary cards | daily-summary agent dispatch | basic |
| `/daily-intelligence` | AI briefing / "Dollar Intelligence" | dashboard | — | daily-intelligence endpoint | none |
| `/data-entry` | Manual data-entry forms (sales, outstanding, etc.) | form | tabbed forms | `/api/data-entry/*` | none |
| `/sales` | Sales overview | dashboard | — | `/api/sales` | none |
| `/sales-intelligence` | Sales AI insights | dashboard | — | SalesIntelligenceAgent | none |
| `/quotations` | Quotation list | table-list | — | `/api/quotation` | none |
| `/invoices` | Invoice list | table-list | — | `/api/invoices` | none |
| `/tender` | Tender pipeline | table-list | — | `/api/tender` | none |
| `/visits` | Visit tracker | table-list | — | `/api/visit-tracker` | none |
| `/pnl` | Profit & loss | dashboard | `MetricCard` | `get_financial_summary`/accounts | basic |
| `/cash-flow` | Cash flow | dashboard | `MetricCard` | accounts | basic |
| `/gst` | GST summary | dashboard | `MetricCard` | accounts/Tally GST | basic |
| `/outstanding` | Outstanding/collections | dashboard | `MetricCard` | OutstandingAgent | basic |
| `/salary` | Payroll | dashboard | `MetricCard` | accounts | basic |
| `/working-capital` | Working capital | dashboard | `MetricCard` | accounts | basic |
| `/customer-lookup` | Customer profile search / Customer 360 | detail | `MetricCard` | `get_customer_360`, customer_identity store | basic |
| `/customer-identity-review` | Identity dedup review queue | table-list | — | `/api/customer-identity` | none |
| `/pattern-intelligence` | Pattern/anomaly intelligence | dashboard | — | `agent_core/pattern_intelligence` | none |
| `/stock` | Stock overview (+ dispatch ledger & sales import panels) | dashboard | `MetricCard`, `dispatch-ledger-panel`, `sales-import-panel` | `/api/stock`, dispatch ledger service | basic |
| `/stock-movement` | Stock movement | dashboard | `MetricCard` | `/api/stock` | basic |
| `/stock-intelligence` | Stock AI insights | dashboard | — | InventoryAgent | none |
| `/import-planning` | Import planning | table-list | — | `/api/import-planning` | none |
| `/tally` | Live Tally view | dashboard | — | `/api/tally` | none |
| `/tally-connect` | Tally connection setup | form | `MetricCard` | `/api/tally-connect` | basic |
| `/tally-sync` | Tally sync status | dashboard | `MetricCard` | `/api/tally` sync | basic |
| `/purchase-history` | Tally-sourced purchase history per party | table-list | `MetricCard` | `/api/purchase-history` (untracked) | basic |
| `/historical-intelligence` | Historical analysis | dashboard | — | `/api/tally` history | none |
| `/analytics` | Analytics | dashboard | — | `/api/analytics` | none |
| `/quarter-validation` | Quarter validation | table-list | `MetricCard` | `/api/...` quarter validation | basic |
| `/predictions` | Predictions | dashboard | — | `/api/predictions` | none |
| `/reports` | Report generation | other | — | `/api/reports` | none |
| `/presentation` | Presentation maker | other | — | — | none |
| `/doc-reader` | Document reader / RAG | other | — | doc reader service | none |
| `/command-deck` | JARVIS voice/chat hub | chat | `AiOrb`, `BusinessAiChatPanel`, `CommandDeckGrid` | `/api/ai/chat`, daily-summary | **rich** |
| `/agents` | AI Command Center (agent registry health) | table-list | `AgentCard` | agent registry status | basic |
| `/forecasting` | Forecasting | dashboard | — | ForecastingAgent | none |
| `/rag-search` | Document search | other | — | RAG search service | none |
| `/insights` | Agent insights feed | dashboard | `MetricCard`-style | Business Intelligence | basic |
| `/alert-center` | Active alerts | table-list | `AlertList` | `/api/alerts` | basic |
| `/alert-history` | Alert history | table-list | `LifecycleRecordCard` | `/api/alert-history` | basic |
| `/recommendations` | AI recommendations | table-list | — | `get_recommendations` | none |
| `/ai-memory` | AI memory & privacy settings | other | — | `get_conversation_memory`/preferences | none |
| `/learning-intelligence` | Learning intelligence | dashboard | — | `/api/learning` | none |
| `/learning-review` | Learning data review | table-list | — | `/api/learning` proposals | none |
| `/daily-report` | Daily business report | other | — | `/api/daily-report` | none |
| `/quotation-followup` | Customer follow-up | table-list | — | `/api/quotation-followup` | none |
| `/automation` | Automation Center + Kill Switch | dashboard | `MetricCard` | `/api/agent-core/operations` | basic |
| `/approvals` (+`[id]`) | Approval Center | table-list + detail | `ApprovalActions`, `ApprovalDetailView` | `/api/agent-core/approvals` | none |
| `/action-center` | Management action center | table-list | — | `/api/action-center` | none |
| `/gmail` | Gmail integration | other | — | `/api/...` gmail | none |
| `/admin/users` | User admin | table-list | — | `/api/admin` | none |
| `/admin/settings` | App settings | form | — | `/api/admin` | none |

---

## 4. AI capabilities

**Model:** `claude-sonnet-5` (`agent_core/llm/config.py:22`), via the official Anthropic SDK (`anthropic==0.120.2`). Single request/response per turn — **no token streaming** anywhere in the app (confirmed in both the prior UI audit and this read-only pass).

**Where things live:**
- System prompt: `agent_core/llm/system_prompt.py` (321 lines).
- Tool definitions + RBAC allowlist: `agent_core/llm/tools.py` (`TOOL_ROLE_REQUIREMENTS`, `TOOL_SCHEMAS`).
- Additional tool executors needing FastAPI-layer imports: `fastapi_service/routers/ai_chat.py` (merged in via `extra_tool_executors`).
- The bounded tool-calling loop itself: `agent_core/llm/client.py::run_chat()`.
- UI-action (navigation/PDF hint) allowlist: `agent_core/llm/actions.py` (17 types, all `READ_ONLY`), re-validated independently in `client.py` and again in `next-app/lib/actions/action-registry.ts` (3-gate trust chain).
- Conversation entity context (e.g. "its sales history" resolving to the last-discussed customer): `agent_core/llm/conversation_context.py` (untracked — in-flight).

**The 27 registered tools** (from `TOOL_ROLE_REQUIREMENTS`, the single authoritative allowlist):

| Category | Tools |
|---|---|
| Business Q&A (read-only) | `get_customer_360`, `get_sales_intelligence`, `get_outstanding_intelligence`, `get_inventory_intelligence`, `get_business_intelligence`, `get_recommendations`, `get_tally_intelligence`, `get_business_performance`, `get_collection_intelligence`, `get_forecast`, `get_financial_summary`, `get_daily_briefing`, `get_purchase_history` |
| Document lookup (read-only) | `get_quotation_by_reference`, `get_invoice_by_reference`, `get_latest_invoice_for_customer`, `get_latest_quotation_for_customer` |
| PDF generation (read-only, re-renders existing data) | `generate_quotation_pdf`, `generate_customer_history_pdf`, `generate_sales_report_pdf`, `generate_stock_report_pdf` |
| Self/memory (read-only, self-scoped) | `get_conversation_memory`, `get_preferences`, `record_task_progress` |
| Automation status (read-only) | `get_automation_status` |
| **Write-capable (consequential)** | `control_automation` (md-only; enable/disable/run-now a job), `record_payment_received` (md/desk3; records a received payment) |

**Confirmation/approval flow for the 2 write tools — important, current limitation:** both use a **propose → explicit user confirmation in the same conversation → execute** pattern backed by `agent_core/communication/send_confirmation.py` (an in-memory, single-use token store, originally built for an Email Copilot feature). This is **not** the real Approval Center (`agent_core/approval/`) the rest of the app uses — a known architectural gap, already documented in `JARVIS_VOICE_AUDIT_AND_ROADMAP.md`, and a fix was in progress but paused mid-way this session series (see §2's Approval-engine row).

**Voice input/output:**
- Browser Web Speech API (`SpeechRecognition`), single language per session — `en-IN` or `hi-IN`, user-selectable (`hooks/use-voice-recognition.ts`, `stores/voice-store.ts`).
- **Hinglish (Hindi written in Roman script) works regardless of the selected recognition language**, since it only affects what the *microphone* listens for — the text itself (in any script/language mix) reaches Claude as plain text and is understood by the model, not by any app-side translation logic.
- TTS: native browser `window.speechSynthesis` only — **no ElevenLabs or other paid TTS integration exists** (explicitly deferred per this session's own prior instructions).
- Wake-word support exists (`hooks/use-wake-word.ts`, untracked/in-flight).

**Navigation via voice/chat:** a local, deterministic intent matcher (`lib/voice/command-intents.ts` + `command-matcher.ts`) covers all 53 real routes (confirmed this session's own prior Phase B work) for direct English/Hinglish-Roman-script commands, separate from the AI's own `ui_action` mechanism (used when a tool call resolves a specific record, e.g. "open this customer").

**Memory:** per-user conversation memory and preferences (`get_conversation_memory`/`get_preferences` tools, `data/memory/`), plus a continuous-learning feedback loop (`data/ai_feedback/`, `data/ai_improvement_candidates/`, reviewed via `/learning-review`).

**Safety guardrails (structural, not just prompt instructions):**

- **Structurally forbidden action types.** These 8 strings can never be selected as an executable action by any code path, regardless of what Claude says, because the validator checks against this exact set before anything else (`agent_core/actions/action_types.py::FORBIDDEN_ACTION_TYPES`):
  - `PAYMENTS`
  - `TALLY_WRITES`
  - `INVENTORY_MODIFICATIONS`
  - `INVOICE_MODIFICATIONS`
  - `CUSTOMER_BALANCE_CHANGES`
  - `PRICE_CHANGES`
  - `AUTONOMOUS_PURCHASES`
  - `EXTERNAL_MESSAGES`
  (Note: `record_payment_received` is a narrow, explicitly-designed exception to the "payments" restriction — it writes to the same outstanding-entries register the manual Data Entry form writes to, via the exact same function, not a new payment-execution path.)
- **Kill Switch** — a single global on/off flag (`agent_core/operations/kill_switch.py`), md-only to change, checked before any automated workflow or `control_automation` "run now" action; explicitly documented to "block everyone, including md" once active, with no override.
- **Three-gate `ui_action` trust chain** — a tool's navigation/PDF hint is built server-side by trusted code only, then re-validated independently in `agent_core/llm/client.py`, then re-validated a third time in the frontend's own allowlist (`action-registry.ts`) — no code path turns Claude's free-form text directly into a route change or file download.
- **Per-tool RBAC re-check** — every tool's role requirement is checked centrally (`is_tool_allowed()`) before the tool-calling loop runs it, and several tools (e.g. `record_payment_received`) re-check role a second time inside their own executor as defense-in-depth, since `agent_core` is reachable in-process and doesn't solely rely on the Express gate holding.

---

## 5. Architecture & data flow

**Request flow:**
```
Browser (Next.js 16 app, :3001)
   │  fetch() with Authorization: Bearer <JWT>
   ▼
Express gateway (server/, :4000)
   │  requireAuth + requireRole(...) — THE real authorization boundary
   │  axios (pyClient) forwards role/username from the verified JWT, never from the request body
   ▼
FastAPI service (fastapi_service/, :8000)
   │  re-checks role server-side (defense-in-depth, FastAPI has no session of its own)
   │  routers/*.py — thin HTTP layer
   ▼
agent_core/ (pure Python library, no server of its own)
   │  tool executors, agents, approval engine, business services
   ▼
Data: Excel/JSON files under data/ (+ Tally over local XML/HTTP for live sync)
```

**Auth/JWT:** `server/src/auth/jwt.ts` — `signAccessToken()` issues a 15-minute JWT (username, role, name); a 7-day refresh token is separate. 5 roles total: `md` (owner/MD — cross-desk authority, the only approver role anywhere in the app), `desk1` (Sales), `desk2` (Tender), `desk3` (Accounts/Outstanding), `desk4` (Stock/Inventory). Per-page role arrays live in `next-app/lib/domain/roles.ts`, enforced at 3 independent layers: Express `requireRole`, FastAPI's own re-check, and the frontend's `RequireRole`/`useVoicePermissions` gates.

**The exact named role-array constants** (`next-app/lib/domain/roles.ts`), each matched to its real Express `requireRole(...)` call per that file's own comments:

| Constant | Roles | Governs |
|---|---|---|
| `DATA_ENTRY_ROLES` | all 5 | `/data-entry` |
| `TENDER_ROLES` | md, desk2 | `/tender` |
| `SALES_ROLES` | md, desk1 | `/sales`, `/sales-intelligence`, `/visits` |
| `QUOTATION_ROLES` | md, desk1, desk2 | `/quotations` |
| `INVOICES_ROLES` | md, desk1 | `/invoices` |
| `ACCOUNTS_ROLES` | md, desk3 | `/pnl`, `/cash-flow`, `/gst`, `/outstanding`, `/salary`, `/working-capital` |
| `STOCK_ROLES` | md, desk4 | `/stock`, `/stock-movement`, `/stock-intelligence` |
| `TALLY_ROLES` | md only | `/tally`, `/tally-connect`, `/tally-sync`, `/purchase-history`, `/import-planning` |
| `INTELLIGENCE_ROLES` | md only | `/analytics`, `/forecasting`, `/predictions`, `/reports`, `/customer-lookup`, `/pattern-intelligence`, and most other "intelligence" pages |
| `RAG_SEARCH_ROLES` | md, desk1, desk2, desk3 (not desk4) | `/rag-search`, `/doc-reader`, `/gmail` |
| `ADMIN_ROLES` | md only | `/admin/users`, `/admin/settings` |

Every desk role's own "home page" after login (`ROLE_HOME` in `stores/auth-store.ts`): desk1→`/sales`, desk2→`/tender`, desk3→`/outstanding`, desk4→`/stock` — each landing on their own scoped domain, never the md-only `/dashboard`.

**Data storage — no traditional database is the primary store.** The real "database" for this app is a collection of:
- **Excel workbooks** (the original, still-live source of truth): `data/desk1_sales/sales_data.xlsx`, `data/desk3_accounts/{accounts_data,billing_data,outstanding_data}.xlsx`, `data/stock/stock_data.xlsx`.
- **Flat JSON stores** for everything agent_core/FastAPI owns: `data/tenders.json`, `data/awarded.json`, `data/sales_invoices.json`, `data/dispatch_log.json`, `data/stock_transactions.json`, `data/agent_reports/*.json` (approval records, safe-action records, activity log, kill switch, automation config), `data/customer_identity/`, `data/tally_history/`, `data/learning*/`, `data/memory/`.
- `data/permaweld.db` exists but is documented elsewhere (per a prior phase's own finding, referenced in this session's earlier work) as a **stale, unrelated legacy artifact**, not the real application database.

**Customer Identity — a dedicated matching/dedup system, not a plain customer table.** `agent_core/customer_identity/` (9 modules: `matcher`, `models`, `store`, `lookup`, `review`, `population`, `customer_360`, `customer_learning`, `service`) resolves a raw name string (from a sale, a tender, a voice/chat mention) against a canonical customer record through an explicit status model (`agent_core/customer_identity/models.py`):
- `VERIFIED` — a confirmed canonical customer record (`CanonicalCustomerRecord`) — the only tier the AI is ever allowed to attach a real `canonical_customer_id` to, per repeated "never fuzzy-merges, never auto-creates" language found throughout `agent_core/llm/tools.py`.
- `REVIEW_REQUIRED` / `MATCH_REVIEW_REQUIRED` — a single best-guess candidate (`ReviewCandidate`), needs human confirmation via `/customer-identity-review` before it becomes VERIFIED.
- `CONFLICT` — more than one plausible existing customer matched; never auto-resolved.
- `UNMATCHED` — no existing record matched at all.
This exact-match/tiered design is reused, not re-implemented, by every feature that needs to resolve "who is this customer" — Customer 360, `record_payment_received`, Action Center's `CONTACT_CUSTOMER` proposals, and the voice/chat AI layer all call the same `lookup.py`/`matcher.py` functions.

**Main data entities, with real fields observed in the live data this session:**

| Entity | Real fields (from `data/tenders.json`, `data/stock/stock_data.xlsx`, model files) | Source |
|---|---|---|
| Tender | `offer_no`, `date`, `category` ("Service" confirmed), `client_name`, `address`, `state`, `tender_value`, `status`, `validity`, `subtotal`, `gst_type`, `gst_amount`, `grand_total`, `service_type` (e.g. "PSV Leak Survey"), `no_audits` | `data/tenders.json` |
| Stock item | `Product`, `Pack`, `Grade`, `Qty`, `Dispatch`, `Bal. Qty` (one sheet); `Customer`/`Place of Delivery`/`Product`/`Qty`/`Courier-Transport`/`Dkt. No.`/`Remarks` (dispatch sheet) | `data/stock/stock_data.xlsx` |
| Canonical Customer | canonical id, display name, source record refs, verification tier (see above) | `agent_core/customer_identity/models.py` |
| Approval Record | `approval_id`, `context` (candidate_id/event_id/recommended_action/reason/risk_level/supporting_agents/data_quality), `state` (7-value enum), `reviewer`/`reviewer_role`, `decision_reason`, `history[]` | `agent_core/approval/approval_models.py` |
| Outstanding/Payment entry | client, amount, payment_date, invoice_no, payment_mode, transaction_no, remarks | `data/desk3_accounts/outstanding_data.xlsx` + `record_payment_received` tool's own payload shape |

**Other business-intelligence modules confirmed present** (beyond the 7 formally-registered agents in §2) — each is a service-layer module consumed either by a dedicated FastAPI router or directly by an AI tool executor, not by the formal agent-registry/orchestrator path:
- `agent_core/business_intelligence/` — cross-module insight composition (feeds `get_business_intelligence`, `/action-center`'s proposal generation).
- `agent_core/business_performance/` — period comparison, driver analysis (feeds `get_business_performance`).
- `agent_core/pattern_intelligence/` — anomaly/pattern detection (feeds `/pattern-intelligence`).
- `agent_core/collection_intelligence/` — collection-priority ranking for Outstanding (feeds `get_collection_intelligence`, Phase 63 per its own service filename).
- `agent_core/outstanding_intelligence/`, `agent_core/stock_intelligence/`, `agent_core/tally_intelligence/` — the deeper, page-specific intelligence layers behind `/outstanding`, `/stock-intelligence`, `/tally`.

**External integrations:**
- **TallyPrime** — local XML-over-HTTP to port 9000 (`tally_mcp.py`'s own documented architecture), read-only.
- **Anthropic API** (Claude).
- **Google** (Gmail integration — `google-auth`, `google-api-python-client` in `requirements.txt`; `/gmail` route; `credentials.json`/`token.json` present at repo root).
- No payment gateway, no SMS/WhatsApp API, no other external SaaS confirmed in dependencies.

---

## 6. History

**Git has only 48 commits total** — far fewer than the ~165 phase-report `.md` files in the repo root, meaning most development history was **never committed** and exists only as uncommitted working-tree state plus its own documentation. The timeline below is reconstructed primarily from phase-report filenames/dates and module docstrings, not git log alone.

| Era (approx. dates from file mtimes) | Phases | What was built, one line each |
|---|---|---|
| Sep 2 | Phase 1 | Architecture verification + completion — first working baseline |
| Sep 3 | Phase 2–7 | Preflight/completion pairs building out Financial, Business Monitoring, Inventory, Outstanding agents one at a time; Phase 6 specifically built the Approval Engine + Safe Action Framework (`APPROVAL_*` docs date from here); Phase 7 added the Automation Kill Switch |
| Sep 3–4 | Phase 8–9 | Frontend architecture audit (pre-Next.js, still the `web/` Vite app at this point) + full API inventory/security audit |
| Sep 5–6 | Phase 10–14 | Security fixes; data-gap/feature-matrix audits; **Customer Identity system** built (matching/dedup — `PHASE13_CUSTOMER_IDENTITY_*`); Express integration test hardening |
| Sep 6–7 | Phase 15–20 | Dashboard UX + feature-discoverability audits; Smart Feature Consolidation; **Smart Alert Center** built (`SMART_ALERT_CENTER_RULES.md`); responsive/mobile passes; deployment-readiness checklist |
| Sep 21–23 | Phase 42–51 | Claude API reasoning + controlled tool-calling layer introduced (the jump from "Phase 20" to "Phase 42" suggests an unlogged/undocumented Phase 21–41 — **unknown** what filled that gap); LLM evaluation security; real-data pilot; controlled production rollout; live Tally integration; business-AI optimization; controlled learning |
| Sep 21–23 | Phase 42–51 | Claude API reasoning + controlled tool-calling layer introduced; LLM evaluation security; production readiness checklist; real-data pilot; controlled production rollout; live Tally integration; business-AI optimization; controlled learning |
| Sep 28 | Phase 53 | Live voice validation (41KB report — the most extensively documented single phase in the repo) |
| Sep 29 | Phase 54–56 | Learning-outcome UI; continuous data ingestion; cache consistency |
| Sep 30 | Phase 57–59 | Daily Business Intelligence & automated PDF reporting (57); Customer Follow-up & Quotation-to-Order automation (58 — the `/quotation-followup` route's origin); Phase 59 (title not independently re-read) |
| Oct 1–2 | Phase 60–65 | Phase 60 (title not independently re-read); Phase 61–62 (not independently re-read); Collection Intelligence service (63, per `fastapi_service/services/collection_intelligence_service.py`'s own naming); **Advanced Business Automation** (64 — Kill Switch extensions + the `control_automation` tool, confirmed via this session's own direct code read); Phase 65 (not independently re-read) |
| Oct 5 | Phase 66–67 | **AI Memory & Continuous Learning Foundation** (66 — largest single report in the repo besides Phase 53, 31KB); Phase 67 (41KB, title not independently re-read) |
| Oct 6 | Phase 69, 71–73A | Data-integrity/backup hardening (69); **JARVIS Voice Business OS** (71 — Command Deck's origin, confirmed via direct code comments throughout `components/voice/`); **JARVIS Action Orchestration** (72 — the `ui_action` registry's origin, confirmed via `agent_core/llm/actions.py`'s own "Phase 72" docstring); data-integrity reconciliation (73A — fixed a real cross-process "split-brain" data bug across 9 files, per `agent_core/approval/approval_store.py`'s own comment referencing it) |
| Oct 6 onward (inferred from untracked test filenames, no completion report found) | Phase 73B–105 | `record_payment_received` write tool (73B); outstanding rollup from Tally (74A); voice-navigation `ui_action` ownership (75); purchase history + automation audit (76); Purchase History page (77); `get_financial_summary` migration off a legacy CA-Chat page (79); JARVIS tool-coverage audit (83A); conversation entity context (83B); voice-navigation safety (84A); Omega Magna isolation/contract (84B); screen-aware JARVIS (90); action planning (91); task-progress memory/recovery (92); proactive insights (93); daily briefing tool (94); insight follow-up (95); cross-source consistency (96); decision support (97); Sales/Dispatch Excel import (98–99); Tally read-only-connection/business-unit-classification/non-customer-ledger/store-concurrency/MCP/GST fixes (100–105) |
| Oct 11 | — | Omega/Magna Data Readiness Audit (planning only, see §2) |
| Oct 13 (per last 10 commits) | — | UI-match / visual-acceptance sweep across all routes (batches 10–17 + 2 fix commits) — the current `main` HEAD |
| Oct 30–31 (this session series) | JARVIS A/B/C + audits | See breakdown below |

**Oct 30–31 session series, in order:**
1. Full voice-system audit + 7-capability roadmap (`JARVIS_VOICE_AUDIT_AND_ROADMAP.md`).
2. **Phase A** — multilingual speech recognition: removed the hardcoded `en-IN`-only limitation, added Hindi/English selectable recognition language, fixed a real Zustand-vs-`useState` state-sharing bug found via live instrumentation.
3. **Phase B** — universal voice navigation: expanded local voice/chat navigation coverage from 19 to all 53 real routes via the existing deterministic intent matcher, zero new execution code needed.
4. **Phase C** — unify the two write-capable AI tools' confirmation mechanism with the real Approval Center instead of the older `send_confirmation.py` token store. **Started, paused mid-implementation** (one new, unwired file).
5. A separate, parallel 3D/animation reference-video audit (4 docs: `REFERENCE_VIDEO_DESIGN_ANALYSIS.md`, `PERMAWELD_3D_UI_GAP_AUDIT.md`, `PERMAWELD_3D_ANIMATION_SPEC.md`, `PERMAWELD_VISUAL_ACCEPTANCE_PLAN.md`) — audit/spec only, no implementation.
6. Two read-only status reports: `PROJECT_STATUS.md` and this document.

**Latest fully-completed, documented phase:** the Oct 13 UI-match/visual-acceptance sweep (last commit `86587dd`). The latest *attempted* phase (JARVIS Phase C) is incomplete.

---

## 7. Current state

**Uncommitted work, grouped by effort (124 tracked-file changes + 90 untracked entries = 214 total, confirmed via `git status`):**

| Effort | Files involved | Status |
|---|---|---|
| JARVIS voice/approval integration (this session series) | `agent_core/llm/{actions,client,service,system_prompt,tools}.py`, `fastapi_service/routers/{main,accounts,ai_chat,data_entry,stock}.py`, `server/src/*`, ~20 `next-app` voice/action files + their tests | **In progress, intentionally uncommitted**; Phase C (approval-center unification) is the specific piece left mid-way — one new file (`pending_business_action_store.py`) not yet wired in |
| Purchase History + Dispatch Ledger + Sales Import | New routers, services, hooks, types, one new page (`/purchase-history`), ~10 new test files | Appears **complete** per each module's own docstring, but fully uncommitted |
| Omega Magna | `agent_core/omega_magna/`, 2 audit docs | **Experimental / contract-only** (see §2) |
| Legacy `web/` app removal | 63 files under `web/` | Staged as deletions, **uncommitted** — old and new frontends still physically coexist |
| Miscellaneous root-level patch scripts | `fix_dashboard.py`, `login_dashboard.py`, `patch_pdf*.py` | Staged as deletions |
| This session's documentation | `REFERENCE_VIDEO_DESIGN_ANALYSIS.md`, `PERMAWELD_3D_*` ×3, `JARVIS_*` ×2, `PROJECT_STATUS.md` | New, untracked |

**Production-readiness history** (from `FINAL_PRODUCTION_READINESS_AUDIT.md`, Phase 68, dated after Phase 67 — **NOT independently re-verified this session** except where explicitly marked; later phases, 69–105+, may have changed some of this):

- **Verdict at that time: NOT PRODUCTION READY.** Not from one catastrophic flaw, but from the combination of an untrustworthy operational-log history and a missing safety net.
- **Two real security issues were found AND fixed in that same audit:**
  - A path-traversal vulnerability in PDF report filename generation — an attacker/user-reachable `client_name` could escape the output directory on Windows, because `os.path.join()` silently discards its base directory when the untrusted component looks like an absolute path.
  - Zero schema validation on two tender-write endpoints (`POST /tender/saved`, `POST /tender/awarded`) — any authenticated md/desk2 caller could write arbitrary fields into the real tender store.
- **Two real problems were found and left unfixed** at that time (both needed a service restart or careful data reconciliation, outside that audit's own safe scope):
  - 4 operational JSON stores (`agent_activity_log.json`, `alert_lifecycle.json`, `daily_snapshots.json`, `learning_evidence.json`) were actively split into two diverging copies, due to a cwd-relative-path bug affecting 9 files total. **This specific bug class was later addressed** — Phase 73A, confirmed this session via direct reads of `agent_core/approval/approval_store.py`'s and `agent_core/operations/kill_switch.py`'s own code comments describing exactly this fix.
  - The scheduled daily backup had not completed successfully in 3–4 consecutive days.
- **Also failing at that time:**
  - No HTTPS/TLS listener anywhere.
  - The live Next.js process was a manually-started `next dev`, not under the same Task-Scheduler supervision as Express/FastAPI. **This session's own observation:** the live Next.js process is still reachable on port 3001, the default `next dev` port — consistent with the finding still holding, though not freshly re-audited.
  - ~30 files hardcode this one machine's absolute path (`C:\Users\rajpu\Desktop\permaweld_ai\...`) — named in that audit as a likely-deliberate "runs permanently from this one machine" architectural choice, not an oversight.
- **AI security verdict at that time: PASS** (role-gating enforced in the real tool-execution loop, strong prompt-injection language in the system prompt, structural `tool_result` message types used throughout, zero training/activation code path found anywhere). That audit counted **14** Claude tools; this session's own direct count (§4) finds **27** today.

**Known bugs / failing tests (read-only runs performed this session):**
- **Frontend (`next-app`): 998/1000 Vitest tests pass.** Two confirmed failures:
  1. `tests/learning-intelligence-page.test.tsx` — *"Phase 24: shows manual outcome buttons and never pre-fills a fabricated outcome"*
  2. `tests/voice-transcript-suggestions.test.tsx` — *"shows desk1 a Sales-related suggestion, never the md-only Dashboard command"* — likely caused by this session's own Phase B work, which added a new "Sales Intelligence" voice-navigation suggestion whose text now ambiguously matches the test's `getByText(/sales/i)` query (a test-specificity issue, not necessarily a product bug) — **not independently re-verified against the actual UI this session; flagged, not fixed, per the read-only instruction.**
  - `tsc --noEmit` and `eslint`: clean (re-confirmed this session).
- **Backend gateway (`server/`, Express): 376/382 Vitest tests pass.** 6 failures across 2 files, both auth/CORS-related:
  - `tests/app.cors.test.ts` — *"allows a configured origin in production"* and *"denies an unconfigured origin in production (no ACAO header)"*
  - `tests/app.integration.test.ts` — *"returns 401 on a protected route with no token"*
  - These look like **environment-dependent tests** (production-mode CORS behavior, a specific protected-route expectation) rather than product regressions, but this was **not independently root-caused** this session — flagged as-is, per the read-only instruction. `server`'s own `tsc --noEmit`: clean.
- **Backend (Python): 2,524 tests collected.** A full run was not performed (a prior session's own finding: the real-store Pattern Intelligence suite alone takes ~30–40 minutes, out of scope for a read-only report). A **199-test representative subset** (approval engine, action center, automation center, record-payment-received, entity-context) was run to completion: **100% pass.**
- No `TODO`/`FIXME` sweep was performed this session.

**Testing conventions observed throughout the codebase** (consistent across dozens of files read this session and in prior sessions, not just one example):
- Every test that would otherwise touch a real business-data file uses an isolated `tmp_path` fixture and `monkeypatch`es the relevant module-level store/singleton getter (e.g. `get_send_confirmation_store`, `get_kill_switch`, `AutomationConfigStore(store_dir=tmp_path/"cfg")`) — the real `data/` directory is never written to by a test run.
- `persist_activity_log`/similar logging calls are routinely patched to a recording stub in tests, both to assert on what was logged and to avoid touching `data/agent_reports/agent_activity_log.json`.
- A recurring explicit test asserts "the real production file is never touched by any test in this file" as a sanity guard on the fixture's own scoping, not just on the feature under test.
- Role-gating tests consistently verify both directions: the allowed role succeeds, and every other real role is explicitly denied (never just "one disallowed role" as a token check).

---

## 8. Dashboard specifics

**Main landing page after login:** `/dashboard` (`app/(dashboard)/dashboard/page.tsx`) — confirmed by `ROLE_HOME.md === "/dashboard"` in `stores/auth-store.ts` for the `md` role (each desk role lands on its own domain page instead: desk1→`/sales`, desk2→`/tender`, desk3→`/outstanding`, desk4→`/stock`).

**What `/dashboard` shows today (md-only), confirmed live this session:**

| Widget | Value observed live | Fed by |
|---|---|---|
| Total Revenue | ₹2.66Cr | `GET /api/overview?year=` |
| Total Outstanding | ₹1.75Cr | same |
| Total Clients | 87 | same |
| Pending Invoices | 92 | same |
| Out of Stock | 25 | same |
| Low Stock | 44 | same |
| Tenders | 194 (6 PO received) | same |
| Tender Value | ₹6.73Cr | same |
| Revenue Trend chart | per-year history | `useOverviewHistory` → multiple `getOverview(year)` calls |
| Daily Business Intelligence card | composed summary | `DailyBusinessIntelligenceCard`, same daily-summary pipeline as Command Deck |
| Automation posture / failures | current job health | `useAutomationStatus` |

All 8 figures come from the **single `GET /api/overview` endpoint**, parameterized by fiscal year — i.e. one real backend aggregation, not 8 separate calls. The **most owner-relevant numbers**, based on which ones occupy the top row and are referenced across the most other features (Outstanding, Tenders), are **Total Revenue**, **Total Outstanding**, and **Tender Value/count** — these three also each have their own dedicated deep-dive route (`/pnl`/`/cash-flow`, `/outstanding`, `/tender`) and their own AI tool (`get_outstanding_intelligence`, tender data via `get_business_intelligence`).

**Command Deck's "Today's Business" grid:** an 8-card bento grid below the orb/chat panel, confirmed live this session to be backed by the **same slow, multi-agent daily-summary composition** as `/dashboard`'s own intelligence card (`useDailySummary`, `useSnapshotHistory`, `useDailyComparison` — all imported in `command-deck-grid.tsx`) — it was observed sitting in a flat grey skeleton state for several seconds on live load, consistent with a previously-documented known characteristic of that endpoint (not a new regression).

---

## Summary (plain language)

Permaweld AI is a web-based ERP for what appears to be an industrial inspection-services and MRO-supply business serving oil & gas refineries, built on Next.js + Express + FastAPI with Claude as its AI layer. One MD-level owner and four desk staff (sales, tender, accounts, stock) use it daily for real sales, tenders, outstanding, stock, and Tally-synced accounting data, still ultimately backed by the original Excel workbooks plus a large set of flat JSON stores rather than a traditional database. All 53 real pages share one consistent indigo/sage color system, though only the "Command Deck" AI hub has the full glow/voice/chat treatment — most other pages are visually plain. The AI (Claude Sonnet 5) can answer a wide range of business questions through 27 registered tools and navigate voice/chat commands across every route, but its two consequential write actions (recording a payment, controlling automation) still run through an older, separate confirmation mechanism rather than the app's real Approval Center — a known, partially-fixed gap left paused mid-session. The git history (48 commits) badly undercounts real progress, since the bulk of ~100+ documented development phases were never committed; the working tree currently holds 214 uncommitted changes spanning several large, largely-complete features (purchase history, dispatch ledger, sales import) plus the legacy frontend's pending removal. Tests are in good shape: 998/1000 frontend tests and a representative 199/199 backend subset pass clean, with two known, specifically-identified frontend test failures. The dashboard's 8 headline numbers (revenue, outstanding, clients, invoices, stock, tenders) all come from one real backend endpoint, not fabricated figures.

## Open questions (could not be answered from the code)

1. What does "Permaweld" / "Perma-weld" literally refer to as a company name — is there an actual welding product/service line not currently reflected in the live data, or is the name purely brand-historical? Unknown.
2. Is `Demo Person 02` (the one non-generic `md` username) the actual business owner, or an admin/implementer account? Unknown — inferred only from it being the sole non-desk, non-test real username.
3. What exactly is `data/permaweld.db` (a real SQLite-looking file) if it's genuinely unused — was it ever the primary store, and is it safe to delete? Unknown (a prior phase reportedly found it "stale," but that finding's own report was not independently re-verified this session).
4. Why do Phases 73B through 105 have no individual completion-report `.md` files (unlike every earlier phase), when their test files clearly exist? Unknown — possibly written elsewhere and not found, or simply not produced this round.
5. Is the Gmail integration (`credentials.json`/`token.json` present) actually connected to a real mailbox right now, or only configured/dormant? Unknown — not tested this session (would require a live, non-read-only check).
6. Are the Purchase History / Dispatch Ledger / Sales Import features (fully built, fully uncommitted) actually in active use by desk1/desk4 today, or built but not yet rolled out to real users? Unknown.
7. What specific real-world event prompted "Phase 73A"'s data-integrity fix (a "split-brain" bug across 9 files) — was real business data actually corrupted, or was this caught before impact? Partially documented in `PHASE73A_*` reports, not independently re-read in full this session.
8. Is there a plan/date for when the legacy `web/` app's deletion will actually be committed, or is it being kept temporarily for a specific reason? Unknown.
