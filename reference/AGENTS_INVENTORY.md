# Agents Inventory

MASTER TASK v3, Part 1 — read-only discovery, compiled by reading `agent_core/agents/*.py`,
`agents/*.py` (root), `fastapi_service/routers/*.py`, `server/src/services/*Scheduler.ts`,
`server/src/index.ts`, and `next-app/lib/api/*.ts` directly. No code was changed. Cross-checked
against (and in places correcting/updating) `LIVE_SYSTEM_MAP.md`, which was written against the
now-deleted `web/` Vite frontend — several of its "dead" calls are superseded here by what
`next-app/` actually wires up.

"Actually running" is judged from: (a) the Express scheduler's own in-memory `status` object
(real last-run/result, exposed by `server/src/routes/scheduler.routes.ts`, surfaced in
`next-app/app/(dashboard)/automation/page.tsx` + `components/automation/scheduled-jobs-list.tsx`)
for scheduled jobs, and (b) a real frontend `lib/api/*.ts` caller for on-request ones. No
persistent `data/activity_log.*` file was found — `agent_core/logging/agent_activity_models.py`
defines a schema but I could not confirm where (or whether) it is actually written to disk; flag
this for Part 2/5 (the scheduler's own run history is real but lives only in server memory, reset
on every restart).

---

## 1. Conversational AI / JARVIS pipeline (the main LLM agent)

| Field | Value |
|---|---|
| Name | AI Chat / JARVIS service |
| Path | `agent_core/llm/service.py` (+ `tools.py`, `actions.py`, `system_prompt.py`, `client.py`) |
| What it does | The single LLM pipeline behind Command Deck's chat panel and the global JARVIS voice assistant — takes a user question (typed or spoken), calls Claude with a tool-use loop over `agent_core/llm/tools.py`'s real business-data tools, returns a grounded answer + optional `ui_action` |
| Type | **LLM** (real `claude-*` calls via `agent_core/llm/client.py`) |
| Trigger | On-request — every typed/spoken question in Command Deck or the JARVIS panel |
| Read-only or writes | Read-only answers; any `ui_action` is navigation only (never a data write) — see `lib/actions/action-registry.ts` on the frontend, which validates every action against a fixed allow-list |
| Actually running | Yes — `fastapi_service/routers/ai_chat.py` → `server/src/routes/aiChat.routes.ts` → `next-app/lib/api/ai-chat.ts`, called live from `business-ai-chat-panel.tsx` and `use-voice-commands.ts` on every turn |
| Shown in UI | Command Deck chat panel, global JARVIS voice overlay (`components/voice/voice-assistant.tsx`), every desk page's header "Ask Permaweld AI" bar |

---

## 2. Rule-based intelligence agents (`agent_core/agents/*.py`, Phases 2–4)

None of these 6 import Claude/Anthropic directly (confirmed via grep) — each is deterministic
Python over real data, reusing `smart_accounts.py` / `utils/*_loader.py` / `forecasting.py`
rather than recalculating. None is imported by any FastAPI router directly; all 6 are reached
through one shared test/demo-style router, `fastapi_service/routers/agent_core_test.py`
(`/api/agent-core-test/*`) — despite the "test" name in the path, this router is genuinely live
and called from real UI code (`next-app/lib/api/sales-intelligence.ts`,
`next-app/lib/api/daily-intelligence.ts`). **Flag:** the internal route/file name "agent-core-test"
and "capabilities" request shape leak developer vocabulary into a URL a browser devtools user
could see — not user-visible text, but worth renaming in a later part for hygiene.

| Name | Path | What it does | Trigger / reached via | Writes? | Actually running | Shown in UI |
|---|---|---|---|---|---|---|
| FinancialAgent | `agent_core/agents/financial_agent.py` | P&L, cash flow, GST, salary, outstanding capabilities over real `smart_accounts.py` calcs | On-request, `POST /agent-core-test/test/financial` | Read-only | Reachable; no confirmed live frontend caller found this pass (only `daily-summary` below clearly fires) — **unconfirmed live use**, flag for Part 1 follow-up/Part 3 | — |
| InventoryAgent | `agent_core/agents/inventory_agent.py` | Stock health, low/out-of-stock, fast/slow movement, reorder candidates | On-request, `POST /agent-core-test/test/inventory`; also the real source for `stock_intelligence` reorder recommendations (confirmed earlier this session: `StockReorderRecommendationsCard` renders its `strong_candidates`/`weak_candidates`) | Read-only | **Yes** — Stock Intelligence page | `/stock-intelligence` |
| ForecastingAgent | `agent_core/agents/forecasting_agent.py` | Thin wrapper over root `forecasting.py` (next-month revenue, stock demand, risk) | On-request, `POST /agent-core-test/test/forecasting` | Read-only | Reachable; root `forecasting.py` is also called directly by `fastapi_service/routers/forecasting.py` (the `/forecasting` page) — the agent wrapper itself has no confirmed live UI caller found this pass | Possibly none directly (superseded by the direct router) |
| OutstandingAgent | `agent_core/agents/outstanding_agent.py` | Outstanding/collection-priority/risk logic, built on `smart_accounts.py::calculate_outstanding_analysis` | On-request, `POST /agent-core-test/test/outstanding`; same findings/explanation strings surface in `/outstanding`'s "Daily Outstanding Status" card (confirmed live this session — raw `OutstandingAgent.findings` text was found leaking there) | Read-only | **Yes** — `/outstanding` | `/outstanding` |
| BusinessMonitoringAgent | `agent_core/agents/business_monitoring_agent.py` | Deterministic threshold rules over the same shared data accessors as FinancialAgent | On-request, `POST /agent-core-test/test/business-monitoring` | Read-only | Reachable; no confirmed live UI caller found this pass | — |
| SalesIntelligenceAgent | `agent_core/agents/sales_intelligence_agent.py` | TOP_PRODUCTS / PRODUCT_TRENDS / growth / anomaly capabilities over `utils/sales_loader.py` | On-request, `POST /agent-core-test/test/sales` | Read-only | **Yes** — confirmed this session via live `curl` to `/api/agent-core-test/sales`, and it's the real source for Sales Intelligence's Top Products / Product Trends cards | `/sales-intelligence`, `/sales`'s hero card |

`POST /agent-core-test/daily-summary` combines SALES_SUMMARY/GROWTH_ANALYSIS/SALES_ANOMALIES/
SALES_RISK capabilities in one call — this is the real data source `daily-intelligence.ts` uses
for the dashboard's "Daily Business Intelligence" card; worth reusing directly for Part 6's
morning briefing rather than rebuilding.

---

## 3. Root-level `agents/*.py` (pre-dates `agent_core/`)

| Name | Path | Type | Actually running | Notes |
|---|---|---|---|---|
| MasterOrchestrator | `agents/orchestrator.py` | **LLM** (calls `utils/ai_helper.py::ask_claude` directly, confirmed) | **Yes** — `fastapi_service/routers/command_center.py` is still mounted (`/command-center` prefix, `fastapi_service/main.py:133`) and still called from `server/src/app.ts` (`/api/command-center`); `next-app/app/(dashboard)/command-center/page.tsx` still exists | Pulls in `accounts_agent.py` and `gmail_agent.py` as sub-agents; this is a SECOND, older LLM pathway alongside `agent_core/llm/service.py` above — worth checking in Part 3 whether Command Center and JARVIS are answering the same questions two different ways |
| GmailAccount agent | `agents/gmail_agent.py` | Rule-based + Gmail API, no direct Claude call found | Likely yes — `fastapi_service/routers/gmail.py` is mounted and `next-app` still has a Gmail surface | — |
| AccountsAgent | `agents/accounts_agent.py` | Rule-based wrapper, sub-agent of orchestrator | Yes, via orchestrator | — |
| sales_agent.py, tender_agent.py, financial_agent.py (root), prediction_agent.py, data_analysis_agent.py | `agents/*.py` | — | **Not imported by any current FastAPI router** (confirmed via grep against `fastapi_service/routers/`) — `LIVE_SYSTEM_MAP.md` already flagged these as dead/Streamlit-only against the old `web/` frontend; re-confirmed dead against the current `next-app/` stack too | Dead code — candidate for deletion, not touched this pass |

---

## 4. Scheduled automation (10 cron jobs, 8 separate scheduler files, all started in `server/src/index.ts`)

Each is deterministic Python invoked over HTTP by Express — not an LLM agent itself, but real
automated business logic. Every job: checks a per-job Automation Center toggle
(`automationConfigClient.ts` → `agent_core/operations/automation_config.py`) and the global Kill
Switch before running, uses an `OverlapGuard` so a slow run can't overlap itself, and records
`lastRun`/`lastResult`/`history` in server memory (exposed by `scheduler.routes.ts`, shown in
`next-app/app/(dashboard)/automation/page.tsx`) — this IS the "existing scheduler" Global rule 15
says every new v3 job must reuse.

| Job | File | Schedule | Hits (FastAPI) | Does |
|---|---|---|---|---|
| dailyAlertCheck | `server/src/services/scheduler.ts` | 9:00 AM daily | `GET /alerts`, `POST /notifications/send-email` | Emails critical/high alerts if any exist |
| eveningSummary | `server/src/services/scheduler.ts` | 6:00 PM daily | `GET /sales/years`, `GET /overview`, `POST /notifications/send-email` | Emails a plain revenue/clients/outstanding/stock summary — **this is the closest existing thing to Part 6's "Daily Business Report"; extend, don't duplicate** |
| autoStockReport | `server/src/services/scheduler.ts` | Mon 8:00 AM | `POST /notifications/send-stock-report` | Weekly stock PDF/email |
| snapshot | `snapshotScheduler.ts` | 7:00 AM daily | `POST /daily-snapshot/capture`, `POST /learning/evidence/capture-recommendations` | Captures a daily business snapshot (feeds the comparison "vs yesterday"/"vs last week" logic seen across stock/outstanding comparison endpoints) |
| alertObservation | `alertObservationScheduler.ts` | hourly | `POST /agent-core/alert-lifecycle/observe` | Alert lifecycle sweep (clears stale alerts, re-evaluates) |
| tallyIngestion | `tallyIngestionScheduler.ts` | 5:30 AM daily | `POST /tally-connect/ingest-historical` | Historical Tally ingestion — **directly relevant to Part 2/Part 1's TALLY_LIVE_PLAN.md**, ahead of the 7am snapshot |
| dataIngestion | `dataIngestionScheduler.ts` | configurable (`resolveSchedule()`) | `POST /data-ingestion/refresh` | Freshness check + refresh across data sources — **directly relevant to DATA_SOURCES_AND_FRESHNESS.md** |
| dailyReport | `dailyReportScheduler.ts` | every 5 min (checks configured send time) | `GET /daily-report/config`, `POST /daily-report/send` | A SECOND report-sending path, distinct from `eveningSummary` — `agent_core/daily_reporting/` already has `report_engine.py`, `pdf_report.py`, `delivery_log.py`, `config_store.py` built. **This may already BE most of Part 6's Daily Business Report** — confirm scope before building a third one. |
| quotationFollowup | `quotationFollowupScheduler.ts` | hourly | `POST /quotation-followup/sweep` | Tender/quotation validity-expiry + follow-up task sweep — overlaps Part 8's Tender & Quotation Agent scope |
| collectionFollowup | `collectionFollowupScheduler.ts` | hourly, :15 | `POST /collection-intelligence/sweep` | Overdue-bill follow-up task sweep — overlaps Part 8's Collections Agent scope |

**Important for Part 6 and Part 8 scoping:** `dailyReportScheduler.ts` +
`agent_core/daily_reporting/*` and `collectionFollowupScheduler.ts` +
`agent_core/outstanding_intelligence/`'s collection logic already cover meaningful ground that
Parts 6 and 8 ask for again. Re-read these before writing new code — likely an "extend" job, not
a "build new" job.

---

## 5. Other real rule-based intelligence (not LLM agents, but data+logic units worth knowing about)

| Name | Path | Reached via | Notes |
|---|---|---|---|
| Outstanding Intelligence service | `agent_core/outstanding_intelligence/*.py` | `fastapi_service/routers/outstanding_intelligence.py` → `/outstanding`, dashboard | Customer risk classification, aging, collection priority — real, live, confirmed throughout this session's live-review work |
| Stock Intelligence service | `agent_core/stock_intelligence/*.py` | `fastapi_service/routers/stock_intelligence.py` → `/stock-intelligence` | Product table, reconciliation, reorder recommendations, dispatch trends — real, live, extensively verified this session |
| Pattern Intelligence | `agent_core/pattern_intelligence/*.py` | has its own next-app page per nav-config | Customer pattern/trend detection — not deeply audited this pass |
| Customer Identity matching | `agent_core/customer_identity/*.py` | used by data entry + outstanding/sales flows | Real alias/fuzzy-matching logic — **Part 7 should reuse this directly for smart-form customer autocomplete**, per Global rule 10 |
| Snapshot / comparison | `agent_core/snapshots/*.py` | feeds the "vs yesterday" comparisons seen in stock/outstanding pages | — |
| Learning / evaluation | `agent_core/learning/*.py` | feeds `/learning-intelligence` page, captures recommendation outcomes from the snapshot job above | Closest existing thing to Part 3's "golden eval set + feedback" loop — review before building a parallel one |

---

## Totals

- **~16 distinct "agent"-shaped units** found: 1 main LLM pipeline (JARVIS/Command Deck), 1
  second LLM pathway (MasterOrchestrator, Command Center), 6 rule-based Phase 2–4 agents, 2 live
  orchestrator sub-agents (accounts, gmail), 5 confirmed-dead root agents, plus several
  non-"agent" rule-based intelligence services (outstanding, stock, pattern, customer identity).
- **Genuinely AI (LLM) vs rule-based:** 2 LLM-based (JARVIS/Command Deck pipeline, Command
  Center's MasterOrchestrator — two SEPARATE pathways, same underlying `ask_claude`/Claude client,
  worth unifying or at least documenting the split in Part 3). Everything else (6 Phase 2–4
  agents, outstanding/stock/pattern intelligence, every scheduled job) is deterministic Python —
  no model inference, matching Global rule 2's "code calculates, AI explains" principle already
  in practice, good news for Part 3.
- **Confirmed dead / never actually run:** `agents/sales_agent.py`, `agents/tender_agent.py`,
  `agents/financial_agent.py` (root — NOT the same file as `agent_core/agents/financial_agent.py`),
  `agents/prediction_agent.py`, `agents/data_analysis_agent.py` — none imported by any current
  router. Also flagged but not confirmed dead (reachable, but no live frontend caller found this
  pass): `agent_core/agents/financial_agent.py`, `forecasting_agent.py`,
  `business_monitoring_agent.py` via the `/agent-core-test` router — worth a direct
  grep-for-callers pass before Part 3 decides whether to reuse or retire them.
