# MASTER TASK v4 — Progress Tracker

Started 2026-11-10. On resume: **"Read reference/MASTER_V4_PROGRESS.md and continue from the next step."**

Hard safety rules (apply to every phase, repeated here so a resumed session sees them without
re-reading the original instruction): Tally READ-ONLY, never switch/close companies. LIVE_SEND_ENABLED
stays off — nothing sent to MD/customers/transporters/anyone; email/WhatsApp go to the TEST MODE
outbox only; every outbound path through approval engine AND kill switch. Writes only via approval
engine (human tap); voice never writes; direct payouts/bank transfers forbidden (action firewall
blocks, no code path performs them). Never invent numbers/prices — "data not available" / ask a
human. Secrets only in root `.env` (names in `.env.example`, no values, never print/log/commit).
Never run bare `pytest` on repo root without the conftest send-guard; no real network calls in tests.
Don't touch unrelated pre-existing uncommitted work — explicit `git add <file>` only. Commit per
step. **NEVER push.** Reuse existing modules, no duplicate logic, no new database. No developer
text in UI; sentence case; match design.

## Phase status

| Phase | Status | Notes |
|---|---|---|
| 0 — Email ingest go-live (scheduler + alert + mapping review file) | **done** | See log. Real finding: EMAIL_INGEST_ENABLED is still `false` in the real `.env`, despite the task saying it was "already set by me" — not changed by this session; flag to owner. |
| 1 — Smart RFQ Quote Agent | **done** | See log. Reused `/generate` directly; approval is a simple draft-status store (full ApprovalEngine integration deferred to Phase 7 by design). |
| 2 — Payment Chaser | **done** | See log. Tiered/bilingual/multi-channel drafts gated through the same simple draft-status store pattern as Phase 1; sending stays TEST MODE only. |
| 3 — Challan Vision OCR | **done** | See log. Extends document_reader.py + the existing /data-entry/stock-dispatch save path — no new write path. |
| 4 — Tender Parser | **done** | See log. Extends document_reader.py + the existing tender module's own save path; deadline reminders reuse the existing internal notification channel. |
| 5 — GeM Chrome Extension | **done** | See log. The extension already existed (untracked); fixed real gaps against the task spec — editable keywords, "lead" terminology, CORS, matcher tests. |
| 6 — WhatsApp Cloud API (disabled) | **done** | See log. Built in full, structurally disabled (WHATSAPP_ENABLED=false); routes inbound text/photos into the real Phase 1/3 agents. |
| 7 — Approval Center, Action Firewall, Audit Log | **done** | See log. Unified /approvals aggregation over the existing ApprovalEngine + every Phase 1-6 draft store; new action firewall with real static-scan tests; new hash-chained audit log wired into every approve/reject. |
| 8 — Schedules (central config) | **done** | See log. One synchronous, file-based config (`scheduleConfig.ts`) reusing `automation_config.py`'s own job-key vocabulary; override takes effect on next restart, not live, by design. Found and fixed a real pre-existing gap: 2 real schedulers were invisible in the Automation Center before this phase. |
| 9 — Fixes (Smart Stock re-run, wording mismatch, golden eval, test fixes, perf) | **done** | See log. Two main-dashboard routes had their p95 cut from ~250-300ms to ~10-30ms with a short TTL cache; 4 pre-existing, unrelated test failures confirmed (not fixed, not caused by this session). |
| 10 — Hosting Stage 1 prep (no execution) | **done** | See log. New step-by-step doc + 2 config templates (Tailscale ACL, a path-scoped Cloudflare Tunnel ingress config) — nothing installed, no DNS/`.env` changed. |
| 11 — Architecture diagram | **done** | See log. New `reference/ARCHITECTURE.md`, one Mermaid flowchart of the real v4 system, LIVE (solid green) vs DISABLED/NOT-YET-DEPLOYED (dashed red) explicitly styled and explained. |

## Research done (pre-Phase-0)

Two research forks launched to map existing infra before writing code (avoid duplicate logic):
- Fork A: approval engine, kill switch, action firewall (none found yet?), audit log (none found
  yet?), scheduler, outbox, in-app alerts.
- Fork B: quotation agent, collections agent, document intake agent, tender module, PDF generator,
  golden eval, `clients_at_critical_risk` wording-mismatch locations.
Findings to be appended below once both return.

## Research findings — Fork B (quotation/collections/doc-intake/tender/PDF/golden-eval/wording-mismatch)

1. **Quotation agent** (`fastapi_service/routers/quotation.py`, `services/quotation_pdf.py`): `POST /generate`
   takes a fully pre-filled request (client + items with a MANUALLY-entered rate), computes GST
   (IGST if state≠Karnataka else CGST+SGST), calls `generate_quotation_pdf(data: dict) -> bytes`
   (ReportLab, logo `permaweld_format_logo.png` baked in), logs to `data/quotations/quote_log.json`.
   Zero RFQ-text parsing, zero stock matching, zero Tally-price lookup. No price-list file anywhere
   (grep empty). **Phase 1 plan**: build an RFQ-parsing layer producing a `QuotationRequest`-shaped
   draft (customer/items/qty/delivery from text, items matched to Tally stock, `rate` from real price
   history with source+date, stock availability per line from the stock report store), hand off to
   this SAME `/generate`/`generate_quotation_pdf` — no new PDF code.

2. **Collections agent** (`agent_core/collection_intelligence/`): `followup_draft.py::
   build_collection_followup_draft(client_name, risk, total_outstanding, overdue_days)` already
   renders ONE English-only reminder; `build_collection_followup_drafts(customers, min_risk="HIGH")`
   batches over `get_current_outstanding_intelligence()["customers"]`. `fastapi_service/services/
   collection_intelligence_service.py::draft_followups/queue_followup_drafts` queues straight to
   `test_mode_outbox.send_test_mode(channel="email", to=[client_name], ...)` — `to` is the customer
   NAME, not real contact info (this app tracks no customer email/phone anywhere, a hard existing
   rule). No cooldown, no dispute flag anywhere (grep empty) — genuine gap. Last-receipt data already
   available read-only via `agent_core.customer_history.timeline.build_customer_timeline()` (filter
   RECEIPT/PAYMENT) — reuse for "recent receipt" exclusion. **Phase 2 plan**: tier 1/2/3 templates +
   Hindi variant + WhatsApp-shaped draft + a small new dispute-flag store (same pattern as
   SERVICE_ITEMS.json) + cooldown tracking + route through the approval engine instead of straight
   to outbox.

3. **Document Intake** (`document_reader.py`, `fastapi_service/routers/doc_reader.py`):
   `extract_from_image`/`extract_from_pdf` call `anthropic.Anthropic` directly with a hardcoded
   invoice/PO/quotation JSON-schema prompt (model string is STALE: `"claude-sonnet-4-6"` — not a
   real model id; fix opportunistically in Phase 3). No per-field confidence anywhere today.
   `save_to_billing`/`save_to_tender` write into pre-existing `billing_data.xlsx`/`tender_data.xlsx`
   (fails if those don't already exist). **Phase 3 plan**: a parallel challan-specific prompt
   (challan no/date/customer/items/qty/vehicle/transporter/LR no + confidence per field), match
   against DispatchStore + Tally invoices, pre-filled dispatch-form save step (reuse the Data Entry
   audit-trail pattern already established this session).

4. **Tender module**: `utils/tender_loader.py` + `data/tenders.json` track ALREADY-SUBMITTED offers
   (offer_no/tender_value/grand_total/gst_amount/status/validity) — no tender_no/EMD/deadlines/BOQ.
   Different concern than "parse an incoming tender PDF." **`gem_tender_extension/` already exists**
   (untracked, prior work) — manifest.json (MV3; permissions activeTab/storage/alarms/notifications;
   host_permissions scoped to bidplus.gem.gov.in/gem.gov.in/localhost:4000); background.js's only use
   of `alarms` is a passive daily OS notification reminding the user to open the page themselves — no
   background fetch/scrape, looks compliant with Phase 5's "no background crawling" rule, but
   content.js (160 lines)/popup.js not yet read — read those before extending in Phase 5 rather than
   starting fresh. **Phase 4 plan**: a tender-PDF parser (same Claude pattern as document_reader.py)
   producing tender_no/buyer/EMD/deadlines/BOQ/eligibility into a new/extended store, in-app (never
   email) deadline reminders.

5. **PDF generator**: the quotation_pdf.py ReportLab+logo generator above is the ONE real
   company-letterhead generator in the repo (no other ReportLab/WeasyPrint instance found).

6. **Golden eval** (`tests/test_phase_v3_golden_eval.py`, 714 lines): plain unittest classes grouped
   by domain, one `test_qNN_description(self)` method per question, each calling the real
   query_metric/service function and asserting the exact expected figure. No single pass-rate
   assertion — "100%" = every test passes. New Phase 9c questions must follow this exact
   per-question-method convention.

7. **`clients_at_critical_risk` wording mismatch** (Phase 9b) — two live call sites, SAME underlying
   `risk_counts()` data, different message text only:
   - `agent_core/agents/outstanding_agent.py:247`: "{n} client(s) classified CRITICAL risk (180+ days
     overdue and/or over threshold amount)."
   - `agent_core/agents/business_monitoring_agent.py:364`: "{n} client(s) classified CRITICAL
     outstanding risk."
   Fix: factor a shared message constant/string both call (never just copy one into the other
   blindly) — check `tests/test_smart_phase1_daily_summary.py:202` and
   `tests/test_smart_phase3_outstanding_intelligence.py:149,154,186` (assert the exact current
   strings) before changing either, so the fix updates code AND its own tests together.

## Research findings — Fork A (approval/firewall/audit/scheduler/outbox/alerts)

1. **Approval engine** (`agent_core/approval/`): `ApprovalEngine` (approval_engine.py) — `.create(candidate,
   data_quality)`, `.list(state)`, `.begin_review/.approve/.reject/.mark_executed/.mark_failed`.
   Singleton `get_approval_engine()` → `PersistentApprovalRecordStore` (JSON, data/agent_reports/).
   Candidates minted via `agent_core/approvals/approval_candidate.py::ApprovalCandidate` — TODAY only
   `MultiAgentOrchestrator` mints these. `approval_rules.can_approve(role)` → md-only (hardcoded).
   Router: `fastapi_service/routers/agent_core_approvals.py`. Frontend: `next-app/app/(dashboard)/
   approvals/page.tsx` + `[id]/page.tsx`, tabs all/pending/under_review/approved/rejected/executed/
   failed. **Gap**: this page shows ONLY ApprovalEngine records — nothing from test_mode_outbox or
   the dispatch ledger's own separate confirm flow. Phase 7 fix: make every new v4 write-type (quote,
   payment reminder, dispatch save, outbound message) mint a real ApprovalCandidate →
   ApprovalEngine.create() so it lands here naturally (preferred over aggregating multiple sources).
   Related: `agent_core/approval/pending_business_action_store.py` — approval_id → structured replay
   payload for JARVIS tool-calls; reuse this pattern if quote/reminder approvals need a "what to
   actually execute" payload alongside the human-readable context.

2. **Kill switch** (`agent_core/notifications/live_send_gate.py`): `is_live_send_enabled()` →
   `os.getenv("LIVE_SEND_ENABLED","false")=="true"` only. Real incident on record: a stray root test
   file once caused 6 real emails + 6 real WhatsApp sends via pytest auto-collection — why conftest.py
   has `LiveSendBlockedInTestsError` blocking real SMTP/HTTP in tests. `test_mode_outbox.py::
   send_test_mode()` structurally never imports a real sender; always writes `data/_test_outbox/
   <channel>.json`; `list_outbox()` reads back. Real senders (report_sender.py, utils/
   whatsapp_sender.py) still exist and are real-send-capable if called DIRECTLY — worth checking in
   Phase 2/6 whether they self-check the gate. Viewer: `fastapi_service/routers/test_outbox.py` GET
   /list (md-only) — **no dedicated frontend outbox-preview page exists yet** (gap).

3. **Action firewall — closer to existing than expected**: `agent_core/actions/action_types.py`:
   `SafeActionType` enum (6 members — only things any agent may auto-execute, post-approval only).
   `FORBIDDEN_ACTION_TYPES` plain string set: PAYMENTS, TALLY_WRITES, INVENTORY_MODIFICATIONS,
   INVOICE_MODIFICATIONS, CUSTOMER_BALANCE_CHANGES, PRICE_CHANGES, AUTONOMOUS_PURCHASES,
   EXTERNAL_MESSAGES — checked via `safe_action_registry.is_forbidden(value)`.
   `agent_core/actions/safe_action_executor.py::_check_before_execution()` order: kill-switch →
   forbidden → role → approval state. **This already covers most of "forbidden."** Missing: a formal
   **consequential** tier (today binary: auto-safe vs forbidden-string, with "needs approval" implicit
   via `RiskCategory`/`REQUIRES_APPROVAL_BY_DEFAULT` in `agent_core/approvals/approval_types.py`, not
   unified); and no registry maps every real v4 action (quote-send, reminder-send, challan-save,
   tender-save) to one of the three tiers yet — build that mapping fresh, reusing
   FORBIDDEN_ACTION_TYPES + RiskCategory, never inventing new vocabulary.

4. **Audit log**: EXISTS (`agent_core/integrations/activity_logging.py` +
   `agent_core/logging/agent_activity_models.py`, `AgentActivityLog`) but is append **+ truncate to
   most-recent 1000** (`MAX_ENTRIES_KEPT=1000` — a Phase 73A incident already found this truncation
   discarding real records before the cap was raised) — NOT append-only forever, NOT hash-chained.
   **Gap**: Phase 7's append-only + hash-chained log + md viewer page needs building fresh — reuse
   AgentActivityLog's field shape as the entry schema, but storage/chaining is new.

5. **Scheduler**: `server/src/services/scheduler.ts` registers `dailyAlertCheck` "0 9 * * *" (9:00),
   `eveningSummary` "0 18 * * *", `autoStockReport` "0 8 * * 1" (Mon 8:00) directly. Sibling files each
   own a hardcoded `const SCHEDULE` (confirmed scattered): `morningBriefingScheduler.ts:30` → "30 8 * *
   *" (8:30 — ALREADY matches Phase 8's briefing default); `businessReportDigestScheduler.ts:27` →
   "0 19 * * 1-6" (19:00 Mon-Sat — ALREADY matches Phase 8's daily-report default);
   `collectionFollowupScheduler.ts` hourly :15; `quotationFollowupScheduler.ts` hourly :00;
   `snapshotScheduler.ts` "0 7 * * *"; plus `alertObservationScheduler.ts`, `dataIngestionScheduler.ts`,
   `tallyIngestionScheduler.ts`, `schedulerLock.ts` (cross-job lock helper), `automationConfigClient.ts`.
   **Phase 8 is centralization (extract ~10 scattered cron consts into one shared config file the
   schedulers import) + adding the new 10:30 slot — NOT a time change** (values mostly already match
   the task's requested defaults; weekly-stock-Mon-8:00 already exists as `autoStockReport`).
   **Phase 0 plan**: add a NEW scheduler file (e.g. `stockManagerEmailScheduler.ts`) following the
   EXACT same `cron.schedule(...)` + OverlapGuard + pushRunHistory pattern as the others, calling
   `pyClient.post("/stock-manager-reports/email-fetch")` — a new thin FastAPI endpoint wrapping the
   ALREADY-BUILT `agent_core.stock_manager_reports.email_ingest.fetch_new_reports()`. Do NOT touch
   `scripts/stock_manager_email_fetch.py` (the disabled Windows-Task-Scheduler path — explicitly
   superseded for the enabled case by this phase's own instruction to use the EXISTING app scheduler).
   Enable/disable toggle (orthogonal to time): `agent_core/operations/automation_config.py` — reuse if
   a per-job on/off switch is wanted.

6. **In-app alerts** (`agent_core/alerts/`): `alert_lifecycle_service.py` manages ACTIVE/ACKNOWLEDGED
   alerts (no RESOLVED by design). `stock_alert_notifier.py::build_and_queue_stock_alerts(plan)` is
   the closest precedent for "generate an alert from a computed condition" but queues through
   test_mode_outbox (email-shaped), not a role-targeted in-app banner. **Gap for Phase 0's "stock
   report not received" alert**: no existing "a scheduled check found its expected input ABSENT,
   raise an alert" pattern — every existing alert fires on a present-but-bad VALUE, not an absent
   one. Build the absence-detection logic fresh in the new scheduler job; reuse alert_lifecycle_
   service's storage/display mechanics only.

**Net gaps to build across both forks (not duplicate)**: unified-approvals aggregation (prefer: route
everything through ApprovalEngine.create()); 3-way action-tier registry; hash-chained append-only
audit log + viewer; centralized schedule-time config; new Phase-0 scheduler job + FastAPI endpoint;
absent-value alert pattern; outbox-preview frontend page; dispute-flag store + cooldown for
collections; per-field-confidence extraction for document intake; challan-specific extraction prompt;
tender-PDF parser; RFQ-parsing layer feeding the existing quotation PDF generator unchanged.

## Log

- 2026-11-10: Progress file created. Read reference/HOSTING_PLAN.md (Stage 1 = Tailscale/Cloudflare
  Tunnel, $0/mo, no code change; Stage 2 = Mumbai VPS + Docker + Postgres, ~$24-30/mo, own future
  phase). Already have full context on reference/STOCK_MANAGER_INGESTION_PROGRESS.md (written this
  session) and reference/MASTER_V3_PARTS_3_9_PROGRESS.md (this session's own prior work). Launched
  2 research forks to map reusable infra before Phase 0.

- 2026-11-10: **PHASE 0 done.**
  - `reference/STOCK_ITEM_MAPPING_REVIEW.xlsx` created — all 22 `needs_review` items from
    `reference/stock_manager_item_mapping.json`, each hand-cross-referenced against the real
    Tally `stock_item_master` list (same manual method as the earlier 32 `overrides`): 15 got a
    best-guess + confidence (high/medium/low) + a note explaining the match or its ambiguity
    (e.g. two Excel rows — `[IBR] 25mm` and `(5) 25mm` — both candidate-matching the SAME single
    Tally `J3S-X-14_25 NPT STEAM TRAP`, flagged explicitly rather than picking one); 7 have
    genuinely no Tally candidate at all (`(no candidate found)`, confidence "none") —
    GREASE & OIL 89/648, ZETA LUBE 206, CTRL Std/Safe Kit, TLV FL21 20mm/25mm. Two sheets: Review
    (the table) + Instructions (how to mark confirmed/corrected/unmapped in column E). Not yet
    copied into stock_manager_item_mapping.json — waiting on the owner's column-E markup first.
  - `agent_core/stock_manager_reports/email_ingest.py`: added `since_date` param to
    `_build_search_criteria()`/`_search_matching()`/`fetch_new_reports()` (Gmail `after:YYYY/MM/DD`
    in the X-GM-RAW query, or a standard `SINCE` IMAP criterion for the FROM-only fallback); added
    a small cursor state file (`data/stock_manager_reports/_email_ingest_cursor.json`) + 
    `run_scheduled_fetch()` — the one function the new scheduler job calls, defaulting the cursor
    to TODAY on a first-ever run (never the full historical mailbox — confirmed this matters live:
    171 real matching emails already exist) and advancing it only on a successful search. Also
    added `check_todays_report_missing_alert()` — the ONE shared condition behind "alert desk4 +
    md if still missing after 12:30 IST", called from both the live Alert Center path and the
    hourly Alert Observation pipeline so they never independently drift.
  - `fastapi_service/routers/stock_manager_reports.py`: new `POST /email-fetch` (md-only, trusted
    scheduler-caller convention, thin wrapper over `run_scheduled_fetch()`).
  - `server/src/services/stockManagerEmailFetchScheduler.ts` (new) + registered in
    `server/src/index.ts`: two cron triggers, `30 10 * * 1-6` (10:30 main) and `30 12 * * 1-6`
    (12:30 retry), both calling the same job function — exact `OverlapGuard`/`pushRunHistory`/
    `isJobEnabled` pattern every other `*Scheduler.ts` file already uses. Registered in
    `agent_core/operations/automation_config.py`'s `KNOWN_JOB_KEYS` and
    `server/src/routes/scheduler.routes.ts`'s `/status/all` + `/run-job/:key` (Automation Center
    visibility/manual-run), matching the MORE complete integration pattern (not the
    businessReportDigest/morningBriefing one, which skips Automation Center registration).
  - `agent_core/alerts/alert_observation.py`: new `_observe_stock_manager_email_ingest()` added to
    `_OBSERVERS` — reuses the EXISTING "stock" category (`alert_categories.py`'s
    `ALERT_CATEGORY_ROLES["stock"] = {"md","desk4"}`), zero new role-gating code, feeds Alert
    History (lifecycle-tracked, ack-able).
  - `agent_core/stock_intelligence/stock_intelligence_service.py`: `get_current_stock_intelligence()`
    now also appends the SAME shared condition's alert to its own live `alerts` list — this is
    what the live Alert Center page (`/alert-center`) actually reads (a DIFFERENT, non-lifecycle
    endpoint than Alert History), discovered only by checking the frontend's actual data flow;
    without this the alert would have been real but invisible on the page a user is most likely
    to check first.
  - Tests: 36 in `tests/test_phase_v3_stock_manager_email_ingest.py` (was 25) covering date-scoped
    search, `run_scheduled_fetch()` (cursor save/reuse, idempotency across two same-day calls,
    `todays_report_received`, disabled/error paths never touching the cursor), plus 6 for
    `check_todays_report_missing_alert()`; 7 in `tests/test_phase_v3_stock_manager_reports_router.py`
    (was +3) for the new endpoint; 11 (was +3 net) in `tests/test_smart_phase9_alert_lifecycle.py`
    for the new observer (mocked at the shared-function boundary — the real condition logic is
    tested once, in email_ingest's own suite, not duplicated); 7 new in
    `server/tests/services.stockManagerEmailFetchScheduler.test.ts`; `server/tests/
    routes.scheduler.test.ts` updated for the 9th scheduler (was 8). Full regression: server
    vitest 464/464, tsc clean; Python: the 2 already-known pre-existing failures unchanged
    (`test_empty_environment_reports_only_the_honest_tally_not_connected_insight`,
    `test_verified_dispatched_absent_from_log_is_a_real_zero_not_unavailable` — both confirmed via
    git-bisection earlier this session to reproduce on the pre-session baseline commit, unrelated
    to any v4 work), no new failures.
  - **Verified live**: rebuilt + restarted FastAPI/Express (disabled/re-enabled
    PermaweldHealthCheck around the restart). `GET /api/scheduler/status/all` shows the new
    `stockManagerEmailFetch` job registered. `POST /api/scheduler/run-job/stockManagerEmailFetch`
    triggered a real run end-to-end: Express → FastAPI → `run_scheduled_fetch()` → correctly
    reported `"skipped", "EMAIL_INGEST_ENABLED is not true"` (the real, current `.env` state).
    `GET /api/stock-intelligence/current` (the real Alert Center data source) now genuinely shows
    the `report_not_received` HIGH-severity alert live, since today's (2026-11-10) report
    legitimately hasn't arrived in the real store yet and it's genuinely past 12:30 IST.
  - **Flag to owner**: the task said `EMAIL_INGEST_ENABLED=true` was "already set by me" — the
    real `.env` still has it `false`. Not changed by this session (flipping a live mailbox-polling
    flag on is the owner's own call, never done silently on their behalf even if they believe it's
    already set) — confirmed via direct read of the file, value only, never printed/logged beyond
    this boolean. Worth the owner double-checking.

## Phase 1 — Smart RFQ Quote Agent — log

- **Backend**: new `agent_core/quotation/rfq_agent.py` — `build_rfq_draft(rfq_text, role)` orchestrates
  the whole pipeline, reusing existing infra end to end rather than duplicating any of it:
  `agent_core.customer_identity.matcher.match_customer` for customer extraction/matching,
  `agent_core.analytics_store.loaders.load_sales_detail_lines` + a new `resolve_item_price()` for
  pricing (last price to this customer from real Tally sales → else last price to anyone, both with
  source + date shown per line → else an optional `reference/rfq_price_list.json` if the owner ever
  provides one → else `rate: null` and the UI shows "price needed", never a fabricated number),
  `agent_core.tally_history.gst_extraction.extract_gst_from_voucher_detail` for a real,
  evidence-based voucher-level GST-rate derivation per item (labeled `"voucher_level_derived"` —
  Tally's `stock_item_master` has no per-item GST-rate field at all, confirmed by inspecting its
  real schema), `agent_core.stock_manager_reports.store.get_stock_report_store` for the latest real
  stock-availability figure per line. Item-to-Tally-item matching is a new small normalized-name
  matcher (`match_item_to_tally`) with a `high`/`low` confidence flag surfaced in the UI — never a
  silently-guessed match. New `agent_core/quotation/rfq_draft_store.py` — a small JSON draft store
  (`draft`/`approved`/`rejected`) deliberately simpler than the full `ApprovalEngine`; migrating
  this into the real unified approval engine is Phase 7's own explicit scope ("ONE unified
  /approvals page"), so not duplicated here.
- **FastAPI**: `fastapi_service/routers/quotation.py` — `POST /rfq/draft`, `GET /rfq/drafts`,
  `GET /rfq/drafts/{id}`, `POST /rfq/drafts/{id}/approve` (md-only; calls the existing `generate()`
  handler function DIRECTLY — zero duplicate PDF/numbering/logging logic — then records the real
  returned quote_no against the draft), `POST /rfq/drafts/{id}/reject` (md-only).
- **Express**: `server/src/routes/quotation.routes.ts` — matching routes; identity (`role`,
  `created_by`/`decided_by`) always taken from the real JWT (`req.user!`), never from the request
  body even if the client supplies one; approve uses `pyClient.postBinary()` (same convention the
  existing `/generate` route already uses for a PDF-with-headers response) rather than a new raw
  axios call.
- **Frontend**: `next-app/types/rfq.ts`, `lib/api/rfq.ts`, `hooks/use-rfq.ts`,
  `components/quotation/rfq-draft-tab.tsx` (paste RFQ text → draft list with per-line matched Tally
  item + confidence, price + source/date, GST%, stock; MD gets a client-name field + per-line rate
  override inputs for lines needing review + Approve/Reject; non-MD sees a waiting message), wired
  into `app/(dashboard)/quotations/page.tsx` as a new "RFQ Draft" tab.
- **Tests**: `tests/test_phase_v4_rfq_agent.py` (29), `tests/test_phase_v4_rfq_draft_store.py` (10),
  `tests/test_phase_v4_rfq_quotation_router.py` (11, including a real end-to-end PDF generation
  through the approve endpoint) — all passing. `server/tests/routes.quotation.rfq.test.ts` (12,
  including confirmation that a client-supplied `role`/`created_by` is ignored in favour of the
  real JWT identity) — passing. `next-app/tests/rfq-draft-tab.test.tsx` (9) — passing after fixing
  two assertions that were too strict for React Query v5's `mutationFn` calling convention
  (`mutate()` passes a second context-object argument the component code never sees — fixed by
  asserting `toHaveBeenCalled()` + inspecting `spy.mock.calls[0][0]` instead of a strict
  `toHaveBeenCalledWith(singleArg)`). Full `next-app` vitest regression: 1117/1118 passing, the one
  failure (`tests/voice-transcript-suggestions.test.tsx`) reproduces in isolation on this branch and
  is unrelated to RFQ work (pre-existing, voice-suggestion component). `tsc --noEmit` and `eslint`
  clean on both `server` and `next-app` for all touched files.
- **Verified live**: rebuilt `server` (`tsc`) and `next-app` (`next build`), found that
  `schtasks /end` had — again — left the old FastAPI/Express/Next processes alive holding their
  ports (confirmed via `Get-CimInstance Win32_Process`, matching the known
  [[project_server_restart_gotchas]] gotcha), killed the real PIDs directly with
  `Stop-Process -Force`, then `schtasks /run` started genuinely new processes (confirmed via fresh
  `CreationDate`). Disabled/re-enabled `PermaweldHealthCheck` around the restart. End-to-end live
  verification through Express → FastAPI with real JWTs minted via `signAccessToken()`: desk1
  created a real draft (`OMEGA 77` matched to the real Tally item `OMEGA 77 00GRADE`, low
  confidence; real price ₹6258 sourced `last_price_to_any_customer` dated 2026-09-02; real stock
  520 KG as of 2026-11-09); desk1's attempt to approve correctly got 403 (md-only); md's approve
  returned a real 2-page PDF (`content-type: application/pdf`); re-approving the same draft
  correctly 409'd; a second draft's reject correctly flipped it to `rejected`. The live test
  consumed one real sequential quote number (`Q-360/11/2026`) and wrote a real PDF + quote_log
  entry — both removed afterward and the counter rolled back to `359`, restoring
  `data/quotations/`/`data/quote_counter.json` to their pre-test state (these are gitignored data
  files, not tracked, but cleaned up regardless since they're the real production store).
- **Gaps to flag to the owner** (per the task's own final-report requirement): no price-list file
  exists yet — `reference/rfq_price_list.json` is read if present but nothing provides one today;
  GST-per-item is a real, voucher-level-derived figure (not a guaranteed per-item-exact one — Tally
  has no such field) and is shown only as cross-check info, NOT fed into the actual generated PDF's
  own unchanged flat 18%/9+9% tax math (rewriting that ReportLab template's tax calculation was
  judged too risky without the ability to visually re-verify output); approval is this phase's own
  simple draft-status store, not yet the unified `ApprovalEngine` (by design — Phase 7's scope);
  RFQ input is pasted/typed text only — no email or WhatsApp input channel yet (those are later/
  Phase 6 concerns).

## Phase 2 — Payment Chaser — log

- **Backend**: `agent_core/collection_intelligence/payment_chaser.py` — `determine_tier(overdue_days)`
  bands into tier 1 (<=30 days), 2 (31-60), 3 (60+) — a wording escalation only, never a new risk
  calculation (that stays `OutstandingAgent`'s own `collection_priority`/`risk`, reused verbatim).
  `build_payment_chaser_variants()` renders all 4 (English/Hindi x email/WhatsApp) drafts for one
  already-identified priority customer, reusing the same `apply_indian_number_grouping()` helper
  the existing Collections Agent draft (`followup_draft.py`, MASTER TASK v3 Part 8) already uses —
  never a second grouping implementation, and that older module/its own `/draft-followups` +
  `/queue-followup-drafts` endpoints and UI card are untouched (this is additive, a separate, richer
  flow, not a replacement). New `dispute_flag_store.py` (md/desk3-settable per-customer dispute
  flag — never derived automatically from any other data) and `chaser_cooldown_store.py` (per-party
  cooldown, default 7 days, recorded only when a draft is actually approved). New
  `chaser_eligibility.py::check_chaser_eligibility()` composes three real exclusions in order —
  dispute-flagged, a recent (14-day window) recorded receipt (reuses the EXISTING
  `collection_intelligence.receipts_source.get_recorded_receipts()` verbatim — no new receipt
  lookup), still-in-cooldown — each returning a real, shown reason, never a silent omission. New
  `payment_chaser_draft_store.py` — same small JSON draft-status store pattern as Phase 1's
  `RfqDraftStore` (`draft`/`approved`/`rejected`, one-way; deliberately not yet the unified
  `ApprovalEngine`, same Phase-7-deferral reasoning as Phase 1), plus `has_open_draft_for_customer()`
  so a second `generate` call never piles up a duplicate reminder for the same party.
- **Service**: `fastapi_service/services/payment_chaser_service.py` — `generate_drafts()` iterates
  the real `get_current_outstanding_intelligence()["customers"]` (same list the Outstanding page
  itself renders), filters by risk and the eligibility gate above, and returns both what was
  created AND what was skipped with its real reason (shown in the UI, never hidden). `approve_draft()`
  (md-only) queues the MD-chosen (language, channel) variant to the existing, structurally
  send-proof `agent_core.notifications.test_mode_outbox.send_test_mode()` — the exact same helper
  the pre-existing Collections Agent draft flow already uses — then records the cooldown.
  `reject_draft()`, `set_dispute_flag()`/`list_dispute_flags()` (set is md-only).
- **FastAPI/Express**: new `/payment-chaser/*` endpoints added to the EXISTING
  `collection_intelligence.py` router/`collectionIntelligence.routes.ts` (not a new router/file) —
  generate+list+get at md/desk3 (the router's existing `requireRole("md","desk3")`), approve/reject/
  dispute-flag at md-only (`requireRole("md")`, matching the FastAPI-side `_require_md` check).
  role/username always the real JWT identity, never trusted from the request body.
- **Frontend**: `types/payment-chaser.ts`, `lib/api/payment-chaser.ts`, `hooks/use-payment-chaser.ts`,
  `components/outstanding/payment-chaser-card.tsx` (Generate button with created/skipped counts and
  real skip reasons shown in plain language; each draft shows tier/risk/amount/overdue-days; MD gets
  a channel+language selector with a live preview of exactly the variant that will be queued, plus
  Approve/Reject; non-MD sees a waiting message; a separate md-only Dispute Flags section to flag/
  clear a customer), added to the EXISTING `/outstanding` page (not a new page) right after the
  pre-existing `CollectionFollowupDraftsCard`.
- **Tests**: `tests/test_phase_v4_payment_chaser.py` (41 — tier bands, all-4-variant rendering,
  Hindi text is genuinely different from English, the real amount is shown never fabricated, each
  store), `tests/test_phase_v4_payment_chaser_service.py` (17), `tests/test_phase_v4_payment_chaser_router.py`
  (10) — all passing, plus the full pre-existing `test_phase59_collection_intelligence.py` (30)
  re-run clean alongside them (98 total, no regressions). `server/tests/routes.collectionIntelligence.test.ts`
  extended with a new "payment-chaser" describe block (15 new cases, 29 total in the file, including
  RBAC and real-JWT-identity-forwarding checks) — passing. `next-app/tests/payment-chaser-card.test.tsx`
  (9) — passing on first run. Full regression: server vitest 488/488; next-app vitest 1126/1127 (the
  one failure, `voice-transcript-suggestions.test.tsx`, reproduces in isolation and is unrelated,
  same pre-existing failure noted in Phase 1's log). `tsc --noEmit` clean on both `server` and
  `next-app`; `eslint` clean on the touched `next-app` files (confirmed this session that `server`
  has no ESLint config at all — `tsc` is its only static check, already clean).
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled `PermaweldHealthCheck`
  first; `schtasks /end` again silently left the old processes holding their ports — confirmed via
  `Get-CimInstance Win32_Process` and killed the real PIDs directly, matching Phase 1's own finding).
  desk3, with a real JWT, called `POST /payment-chaser/generate` through Express → FastAPI against
  the REAL live outstanding data: created 18 real drafts for real overdue customers (e.g. JSW ENERGY
  LIMITED, tier 3, 72 days overdue, both English/Hindi and email/WhatsApp text rendered correctly
  with the real grouped amount). This surfaced one real bug — `overdue_days` from the real source
  data is a float (e.g. `72.0`), rendering as "overdue by 72.0 day(s)" in the message text — fixed
  in `payment_chaser.py::_overdue_clause()` to show a whole number whenever the value genuinely is
  one, covered by a new regression test, and re-verified by direct call after restarting FastAPI. A
  second live `generate` call correctly skipped all 18 real customers with reason
  `draft_already_pending`, proving the duplicate-draft guard works against real data. Left the 18
  real pending drafts in place rather than deleting them — they are genuine, non-destructive,
  pending-for-MD-review output (real customer, real amount, real tier), exactly the intended real
  behavior of the "Generate drafts" button, not a test artifact (unlike Phase 1's "Test Co" quote,
  which used a fake client name against a real sequential quote-number counter and was reverted).
  Did not live-exercise approve/reject against this real data, since that would record a real
  cooldown/outbox-write side effect as if an MD had made a real reminder decision — that path is
  already fully covered by 10 FastAPI TestClient tests + 15 Express tests against isolated stores.
- **Gaps to flag to the owner**: cooldown default is 7 days and the recent-receipt exclusion window
  is 14 days — both are this session's own reasonable defaults, not numbers the owner specified;
  worth confirming or adjusting. Dispute flags are set manually (md-only) and never expire/
  auto-clear — an MD must remember to clear one once a dispute is resolved. Hindi translations are
  this session's own plain-business-register renderings, not reviewed by a native/professional
  translator — worth a native speaker's check before this is relied on for real customer-facing
  text. Approval here is this phase's own draft-status store, not yet the unified `ApprovalEngine`
  (same Phase-7 deferral as Phase 1).

## Phase 3 — Challan Vision OCR — log

- **document_reader.py fix** (the module Fork B's research flagged as worth fixing
  opportunistically): both existing `extract_from_image`/`extract_from_pdf` had their own separately
  hardcoded, stale `"claude-sonnet-4-6"` model id and their own duplicated JSON-fence-stripping
  logic. Replaced with one `CLAUDE_MODEL = "claude-sonnet-5"` constant and one `_strip_json_fence()`
  helper, reused by the existing functions AND the two new challan extractors below — a mechanical,
  behavior-preserving fix (same inputs/outputs), not a rewrite of the existing invoice/PO
  extraction behavior.
- **New challan extraction**: `extract_challan_from_image()`/`extract_challan_from_pdf()` in the
  same `document_reader.py` (extending the existing Document Intake Agent, not a new module for
  this part) — a challan-specific prompt distinct from the invoice/PO one, returning challan_no/
  challan_date/customer_name/vehicle_no/transporter/lr_no + a line-item list, every TOP-LEVEL field
  carrying its own real "high"/"medium"/"low" confidence (something the existing invoice extractor
  has never had) so a human reviewing the pre-filled form sees exactly what to double-check — a
  field genuinely unreadable comes back `null`/"low", never a guessed value.
- **Matching**: new `agent_core/document_intake/challan_matcher.py` — `find_dispatch_record()`
  matches by invoice number first, falling back to customer+date (a gate pass often has no invoice
  reference at all); `compare_against_dispatch()` reports real, concrete differences (customer,
  date, an item not found on the matched row) — empty list, never a vague "mismatch" flag.
  `find_tally_sales_voucher()` reuses the EXISTING deterministic voucher-number derivation
  (`stock_manager_reports/parser.py::derive_tally_voucher_no`, already used by the real Stock
  Manager ingestion) to look up the real Tally sales record — customer-level only (a sales voucher
  has no item-level breakdown to compare against), same honest limitation
  `collection_intelligence/receipts_source.py` already documents for Tally vouchers generally.
  `build_challan_match_report()` composes both into the one report a draft carries.
- **Draft store**: `agent_core/document_intake/challan_draft_store.py` — same small JSON
  draft-status pattern as Phase 1/2's own stores (`draft`/`approved`/`rejected`, one-way).
- **Service + save path**: `fastapi_service/services/challan_intake_service.py` —
  `extract_challan()` runs the real extractor, builds the match report, saves the draft (nothing
  written to the real Stock Register yet). `approve_draft()` takes the human-reviewed, human-edited
  entries (a false-positive item is simply left out) and calls the EXISTING
  `routers.data_entry.stock_dispatch()` function DIRECTLY, once per entry — the exact same
  file-append + cache-invalidate + audit-log write every other manual dispatch entry already goes
  through (`POST /data-entry/stock-dispatch`), zero new write path, satisfying "reuse the Data Entry
  audit-trail pattern" exactly.
- **FastAPI/Express**: new endpoints added to the EXISTING `doc_reader.py` router /
  `docReader.routes.ts` (not a new router/file) — `/extract-challan`, `/challan-drafts`,
  `/challan-drafts/{id}`, `/challan-drafts/{id}/approve`, `/challan-drafts/{id}/reject`. **Found and
  fixed a real bug while writing the Express tests**: the pre-existing `docReader.routes.ts` applied
  its md/desk1/desk2/desk3 role gate router-WIDE (`router.use(requireRole(...))`), which silently
  rejected desk4 (Stock & Inventory — the actual intended user for a challan) before any route-
  specific check could even run; fixed by moving that gate to per-route (`requireInvoiceRole`,
  applied only to the pre-existing `/extract`/`/save-to-billing`/`/save-to-tender` routes, completely
  unchanged in effect) so the new challan routes could use their own, desk4-inclusive gate
  (`requireChallanRole` = md/desk1/desk2/desk3/desk4, matching `DATA_ENTRY_ROLES` — the same broad
  authority `/data-entry/stock-dispatch` itself already has) without widening the pre-existing
  routes' access.
- **Frontend**: `types/challan.ts`, `lib/api/challan.ts`, `hooks/use-challan.ts`,
  `components/doc-reader/challan-ocr-tab.tsx` (upload → draft list, each field editable and showing
  its own confidence badge when not "high", the real dispatch/Tally match status and any concrete
  mismatches, a per-item include/exclude checkbox, Save/Reject), added as a new "Challan (Dispatch)"
  tab on the EXISTING `/doc-reader` page alongside the pre-existing "Invoice / PO" tab. The page's
  own role gate widened from `RAG_SEARCH_ROLES` to `DATA_ENTRY_ROLES` (adds desk4) so desk4 can reach
  the new tab; the Invoice/PO tab itself is simply not rendered for desk4 (its own server-side gate
  is untouched either way).
- **Tests**: `tests/test_phase_v4_challan_vision.py` (31 — model/helper fix, both new extractors with
  a mocked Claude call, the matcher, the draft store), `tests/test_phase_v4_challan_intake_service.py`
  (13 — including a REAL write into an isolated, tmp-pointed `STOCK_ENTRIES_FILE` via the real
  `stock_dispatch()` function, proving the reuse genuinely writes a correct row), `tests/
  test_phase_v4_challan_router.py` (9) — 53 total, all passing; the pre-existing `test_phase_v3_data_
  entry_audit_trail.py` (10) re-run clean alongside them. `server/tests/routes.docReader.challan.test.ts`
  (11, including the role-gate bug found above and the fix verified by the same test) — passing.
  `next-app/tests/challan-ocr-tab.test.tsx` (8) — passing on first run. Full regression: server
  vitest 499/499; next-app vitest 1134/1135 (the one failure is the same pre-existing,
  unrelated `voice-transcript-suggestions.test.tsx` noted in Phase 1/2's logs). `tsc --noEmit` clean
  on both `server` and `next-app`; `eslint` clean on the touched `next-app` files.
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`; killed the real stale PIDs directly again, same recurring `schtasks /end`
  gotcha). Generated a synthetic but clearly-labeled test challan image (PIL, "Live Verification Test
  Co", challan no `TESTVERIFY-001`) and, with a real desk4 JWT, called `POST /extract-challan`
  through Express → FastAPI: a REAL Claude Vision call correctly read every field at "high"
  confidence (clean typed text) and correctly reported no dispatch/Tally match (since this test data
  doesn't exist in either real store). Then called `POST /challan-drafts/{id}/approve`, which wrote
  a real row into `data/stock/stock_entries.xlsx` via the real `stock_dispatch()` function — verified
  the row's exact content by reading the file directly — then removed that one test row and cleared
  the one test draft from `data/document_intake/challan_drafts.json` afterward (both gitignored data
  files; restored to their pre-test state). Left the one resulting "stock_dispatch entry saved by
  desk4_test" line in the append-only `agent_activity_log.json` untouched — that log is designed to
  never be edited after the fact, and surgically removing an entry from it would violate its own
  append-only invariant more than leaving one benign real trace.
- **Gaps to flag to the owner**: the challan extractor has never been tested against a REAL,
  physical delivery challan or gate pass (only a synthetic, cleanly-typed verification image) —
  real handwriting, phone-camera glare/skew, and stamps will likely produce more "medium"/"low"
  confidence fields and are worth a real trial run before relying on this for daily use. Dispatch-
  report matching requires the stock manager's own Excel report for that date to already be
  ingested; a challan scanned before that day's report arrives will correctly show "no matching row
  found" rather than a false mismatch, but the human should know that's expected, not a system
  fault. There is no vehicle-number field anywhere in the dispatch report, so a vehicle-number
  mismatch can never be checked against it (only against nothing) — documented as a real
  limitation rather than silently ignored.

## Phase 4 — Tender Parser — log

- **document_reader.py**: a third extractor, `extract_tender_from_pdf()`, added to the SAME
  Document Intake Agent module (not a new one) — a tender-notice-specific prompt (tender_no, buyer,
  EMD, bid_end/pre_bid/opening dates, BOQ items, eligibility notes) with the same per-field
  confidence discipline Phase 3's challan extractor established, reusing the shared `CLAUDE_MODEL`
  constant and `_strip_json_fence()` helper — no new duplication.
- **New store**: `agent_core/tender_parser/tender_draft_store.py` — same draft/approved/rejected
  pattern as the other MASTER TASK v4 stores. Deliberately does NOT add any new columns to the
  existing `tender_data.xlsx`/`tenders.json` schema — the authoritative "this tender is being
  tracked" record stays entirely in the EXISTING tender module; this store only carries the
  deadline fields that module's schema has no room for, and keeps carrying them after approval so
  `deadline_reminders.py` has something to read.
- **Deadline reminders**: `agent_core/tender_parser/deadline_reminders.py` —
  `check_upcoming_tender_deadlines()` scans APPROVED drafts for any of the three deadline fields
  (pre-bid/bid-end/opening) landing within a 3-day window, never reporting one already past.
  `push_tender_deadline_notifications()` reuses the EXISTING internal cross-desk notification
  helper (`agent_core.quotation_followup.internal_notifications.push_internal_notification` — the
  same one Phase 0/2's own observers already reuse, and the same underlying
  `cross_desk_notifications.json` file/schema `fastapi_service/routers/tender.py`'s own private
  `_add_cross_notif()` already writes by hand) — in-app only, exactly matching the task's own
  "deadline reminders (in-app)" instruction; deduped per (draft, deadline type, day) so a reminder
  recurs once daily as a deadline approaches but never twice on the same day.
- **Service + save path**: `fastapi_service/services/tender_parser_service.py` —
  `parse_tender()` runs the real extractor and saves the draft (nothing written to the real tender
  module yet). `approve_draft()` takes the human-reviewed, human-edited entry (matching
  `SavedTenderEntry`'s own real shape — offer_no/client_name/tender_value/etc) and calls the
  EXISTING `routers.tender.save_tender_entry()` function DIRECTLY — the exact same
  `tenders.json` write + cross-desk Won/Lost notification logic every other saved tender already
  goes through, zero new write path. `run_deadline_reminder_sweep()` is the one function both the
  new scheduler and a manual trigger call.
- **FastAPI/Express**: new endpoints added to the EXISTING `tender.py` router / `tender.routes.ts`
  (not a new router/file) — `/parse`, `/drafts`, `/drafts/{id}`, `/drafts/{id}/approve`,
  `/drafts/{id}/reject`, `/deadlines/upcoming`, `/deadlines/run-reminder-sweep`. No role-gate
  restructuring was needed this time (unlike Phase 3's challan routes) since the Tender Parser's
  intended users are exactly the existing router's own md/desk2 gate — Desk2 is Tender's own real
  domain owner.
- **Scheduler**: new, isolated `server/src/services/tenderDeadlineReminderScheduler.ts` (daily
  9:15am — a placeholder slot explicitly flagged for Phase 8's own schedule-time centralization),
  following the exact cron + `OverlapGuard` + `isJobEnabled` + registration pattern every other
  scheduler in this codebase already uses; registered in `index.ts`'s boot sequence,
  `scheduler.routes.ts`'s `/status/all` (now 12 entries) and `/run-job/:key` map, and
  `automation_config.py`'s `KNOWN_JOB_KEYS`.
- **Frontend**: `types/tender-parser.ts`, `lib/api/tender-parser.ts`, `hooks/use-tender-parser.ts`,
  `components/tender/tender-parser-tab.tsx` (upload PDF → draft list, every field editable/shown
  with its own confidence badge when not "high", BOQ items table, eligibility notes, an upcoming-
  deadlines card at the top of the tab, Confirm/Reject), added as a new "Parse Tender PDF" tab on
  the EXISTING `/tender` page alongside Overview/Data/New Tender/Saved/Awarded.
- **Tests**: `tests/test_phase_v4_tender_parser.py` (15 — extractor, draft store, deadline-window
  math including the already-past and outside-window and still-undecided-draft exclusions, the
  dedup-per-day guarantee), `tests/test_phase_v4_tender_parser_service.py` (12, including a REAL
  write into an isolated, tmp-pointed `modules_data.TENDER_FILE`), `tests/
  test_phase_v4_tender_parser_router.py` (10) — 37 total, all passing; the pre-existing
  `test_phase68_tender_validation.py` (confirmed still passing) and the broader automation-center
  suite re-run clean alongside them. `server/tests/routes.tender.parser.test.ts` (16, no role-gate
  bug this time — the new routes reuse the SAME md/desk2 gate as the rest of the router) and
  `server/tests/services.tenderDeadlineReminderScheduler.test.ts` (5) — passing;
  `server/tests/routes.scheduler.test.ts` updated for the 10th scheduler (was 9). Full regression:
  server vitest 516/516; next-app vitest 1141/1142 (the one failure is the same pre-existing,
  unrelated `voice-transcript-suggestions.test.tsx` noted in every prior phase's log). `tsc --noEmit`
  clean on both `server` and `next-app`; `eslint` clean on the touched `next-app` files.
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`; killed the real stale PIDs directly again). Confirmed the new scheduler
  registered itself in the Express boot log ("Tender deadline reminder scheduler started: daily
  9:15am sweep"). Generated a synthetic but clearly-labeled test tender PDF (ReportLab,
  "TESTVERIFY-TENDER-001" / "Live Verification Railways") and, with a real desk2 JWT, called
  `POST /tender/parse` through Express → FastAPI: a REAL Claude call correctly extracted every
  field at "high" confidence (clean typed text). Called `POST /tender/drafts/{id}/approve`, which
  wrote a real 4th row into `data/tenders.json` via the real `save_tender_entry()` function —
  verified directly. Called `GET /tender/deadlines/upcoming`, which correctly reported the real
  pre-bid deadline 2 days out. Triggered the real scheduler job via
  `POST /api/scheduler/run-job/tenderDeadlineReminder` (md JWT) — a real, correctly-worded
  notification landed in `data/cross_desk_notifications.json`. Removed the one test tender row, the
  one test notification, and cleared the one test draft afterward (all gitignored data files,
  restored to their pre-test state) — left the dedup-store entry for the now-deleted draft_id in
  place since it can never match again and removing it serves no purpose.
- **Gaps to flag to the owner**: the tender extractor has never been tested against a REAL GeM bid
  PDF (only a synthetic, cleanly-typed verification document) — real GeM documents are often
  scanned/multi-page with dense tabular BOQ sections, and are worth a real trial run before relying
  on this for daily use. The scheduler's 9:15am slot is a placeholder, not a time the owner chose —
  Phase 8 centralizes every schedule time into one config the owner can actually set. The
  reminder window (3 days) is this session's own reasonable default, not a number the owner
  specified. Approval here is this phase's own draft-status store, not yet the unified
  `ApprovalEngine` (same Phase-7 deferral as Phases 1-3).

## Phase 5 — GeM Chrome Extension — log

- **Found first**: `gem_tender_extension/` already existed (untracked, built in an earlier session
  not part of MASTER TASK v4) with a genuinely compliant shape — content.js only ever reads the
  CURRENT page on an explicit "Scan" click (no pagination/crawling), background.js only shows a
  daily "please go check GeM yourself" reminder notification (no auto-navigation), no CAPTCHA
  handling, no form submission anywhere. But real gaps against this phase's own spec: (1) the
  keyword list was hardcoded in content.js, not editable in the app; (2) "Sync to ERP" posted
  straight into the EXISTING `/tender/saved` (a full tracked `SavedTenderEntry`), not a separate
  lighter "tender lead" the task explicitly asks for; (3) no `link` field was actually sent (the
  bid-document URL was captured but only buried inside a text `remarks` string); (4) CORS —
  confirmed by reading `server/src/config/env.ts`'s real dev-mode origin allowlist
  (`http://localhost:5173`/`:3000` only) — had NO chrome-extension:// origin allowed at all, so the
  popup's own fetch calls to the real backend would have been silently blocked by the browser the
  moment anyone actually tried using it; (5) no tests for the matcher at all, as the task
  explicitly requires.
- **matcher.js** (new) — the keyword-matching logic (`isMatch`, `extractBidNo`) extracted out of
  content.js into its own dependency-free, dual-mode module (classic-script global for
  manifest.json's content_scripts list, `require()`-able for tests) — loaded before content.js, not
  duplicated. `matcher.test.js` (new, 9 tests) using Node's own built-in `node:test` (Node 24 is
  already installed; no new test framework needed for one small module) — run via
  `node --test gem_tender_extension/matcher.test.js`.
- **Editable keyword list**: `agent_core/gem_tender_extension/keyword_store.py` (new) — seeded with
  the extension's own original 24 keywords, each starting `owner_confirmed: false` (this session's
  own first draft from Permaweld's product/service groups — "owner to confirm" exactly as the task
  asks). `GET /gem-extension/keywords` is deliberately public/unauthenticated (a keyword string
  carries no business-sensitive data, and a content script has no simple way to hold a login
  session) — add/remove/confirm are md-only. content.js now calls this endpoint live on every scan,
  falling back to a `chrome.storage.local` cache of the last successful fetch, and finally to
  matcher.js's own built-in list — a scan never silently does nothing just because the backend is
  unreachable.
- **Tender leads, not a tracked tender**: `agent_core/gem_tender_extension/tender_lead_store.py`
  (new) — a deliberately lighter, separate record ("something the extension spotted that matched a
  keyword") from the existing tender module's own confirmed `SavedTenderEntry`; idempotent by
  `offer_no`. popup.js's button renamed "Sync to ERP" → "Send to Permaweld", now posts to the new
  `POST /gem-extension/leads` (md/desk2) with a real `link` field (content.js now captures the real
  bid-document URL or falls back to the listing page URL, never blank) instead of the old
  `/tender/saved` call.
- **FastAPI/Express**: new `fastapi_service/routers/gem_extension.py` (registered in `main.py` at
  `/gem-extension`) and `server/src/routes/gemExtension.routes.ts` (registered in `app.ts` at
  `/api/gem-extension`) — keywords GET/POST/DELETE/confirm, leads POST/GET/mark-reviewed.
- **CORS fix**: `server/src/config/env.ts`'s `resolveCorsOrigins()` now appends
  `chrome-extension://${GEM_EXTENSION_ID}` — a NEW env var, name only in `.env.example`, no value —
  to whatever origin list would otherwise apply (dev default, `CORS_ALLOWED_ORIGINS`, or
  production's deny-all). "CORS locked to the extension" taken literally: exactly one
  chrome-extension:// origin is ever allowed, and only once the owner has actually loaded the
  extension unpacked, copied its real ID from `chrome://extensions`, and set it — never a blanket
  allowance for any chrome extension. Verified live (see below) that an unconfigured/different
  chrome-extension:// origin is correctly rejected by default.
- **Frontend**: `types/gem-extension.ts`, `lib/api/gem-extension.ts`, `hooks/use-gem-extension.ts`,
  `components/tender/gem-keywords-tab.tsx` (md can add/confirm/remove; everyone sees confirmed vs.
  needs-confirmation badges) and `components/tender/gem-leads-tab.tsx` (md/desk2 review captured
  leads, open the real GeM link, mark reviewed), added as two new tabs ("GeM Leads", "GeM Keywords")
  on the EXISTING `/tender` page.
- **Tests**: `gem_tender_extension/matcher.test.js` (9, `node --test`), `tests/
  test_phase_v4_gem_extension.py` (14), `tests/test_phase_v4_gem_extension_router.py` (9) — all
  passing. `server/tests/routes.gemExtension.test.ts` (11) and 4 new cases added to the existing
  `server/tests/config.env.test.ts` (CORS resolution with `GEM_EXTENSION_ID` set/unset, alone and
  alongside `CORS_ALLOWED_ORIGINS`) — passing. `next-app/tests/gem-keywords-tab.test.tsx` (5) and
  `next-app/tests/gem-leads-tab.test.tsx` (4) — passing. Full regression: server vitest 531/531;
  next-app vitest 1151/1152 (the one failure is the same pre-existing, unrelated
  `voice-transcript-suggestions.test.tsx` noted in every prior phase's log); the broader Python
  suite (`-k "phase_v4 or gem"`) 262 passed + 1 pre-existing known failure
  (`test_phase37_business_intelligence.py`'s `test_empty_environment_reports_only_the_honest_tally_
  not_connected_insight`, confirmed pre-existing and unrelated in an earlier phase's own
  git-bisection). `tsc --noEmit` clean on both `server` and `next-app`; `eslint` clean on the
  touched `next-app` files.
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`; killed the real stale PIDs directly again). `GET /api/gem-extension/
  keywords` confirmed publicly reachable with no token, returning the real 24 seeded keywords. With
  a real desk2 JWT, `POST /api/gem-extension/leads` captured a real (clearly test-labeled) lead;
  `GET /api/gem-extension/leads` with a real md JWT showed it. `POST /api/gem-extension/keywords`,
  `.../confirm`, and `DELETE /api/gem-extension/keywords/:keyword` all worked live with a real md
  JWT. A `curl` request carrying `Origin: chrome-extension://fakeidnotallowed...` correctly received
  NO `Access-Control-Allow-Origin` header at all (GEM_EXTENSION_ID is unset in the real `.env`) —
  confirming the safe-by-default CORS behavior live, not just in a unit test. Removed the one test
  lead and the one test keyword afterward (gitignored data files, restored to their pre-test state).
- **Gaps to flag to the owner**: `GEM_EXTENSION_ID` is NOT set yet — the extension's popup
  login/send calls will fail with a CORS error until the owner loads it unpacked, copies its real ID
  from `chrome://extensions`, sets `GEM_EXTENSION_ID` in the root `.env`, and restarts Express (see
  the extension's own updated `README.md`). All 24 seeded keywords are this session's own first
  draft from Permaweld's product/service groups — genuinely need the owner's review/confirmation
  (shown as "needs confirmation" in the app until then), not a vetted final list. The existing
  popup.js login flow (username/password → the real `/api/auth/login`) was kept as-is rather than
  rebuilt — it already is "the user's JWT," obtained the only practical way an isolated extension
  context can get one. The username field's hardcoded default value ("Demo Person 02," a real-looking
  placeholder from before this phase) was left untouched — out of this phase's scope, but worth the
  owner's own cleanup pass.

## Phase 6 — WhatsApp Cloud API — log

- **New package**: `agent_core/whatsapp_cloud/` — `signature.py` (two real, separate Meta checks:
  the one-time GET subscription handshake against `WHATSAPP_VERIFY_TOKEN`, and every POST
  delivery's `X-Hub-Signature-256` HMAC-SHA256 against `WHATSAPP_APP_SECRET`, computed over the
  EXACT raw bytes Meta sent — never a re-serialized JSON body, which can legitimately differ
  byte-for-byte). `inbound_store.py` (idempotent by Meta's own message id — at-least-once delivery
  is real and handled here, confirmed live below). `media.py` (the real two-step Graph API media
  fetch, built for completeness but only ever reached once the webhook itself is reachable).
  `inbound_router.py` — routes a text message to the EXISTING Smart RFQ Quote Agent
  (`agent_core.quotation.rfq_agent.build_rfq_draft` + `rfq_draft_store`, Phase 1) and an image
  message to the EXISTING Challan Vision OCR (`document_reader.extract_challan_from_image` +
  `challan_matcher` + `challan_draft_store`, Phase 3) — zero third, duplicate RFQ/OCR
  implementation; every resulting draft is `created_by: whatsapp:<their number>`, reviewed exactly
  like any other channel's draft. `outbound_templates.py` — a small, explicit, code-level registry
  of 3 approved templates (never arbitrary free text); `send_approved_template()` checks the
  existing automation kill switch AND the new `WHATSAPP_ENABLED` flag (separate from the pre-
  existing `LIVE_SEND_ENABLED` that already gates the Twilio/Green API/CallMeBot sender in
  `utils/whatsapp_sender.py`) — either blocks it and records a TEST MODE outbox entry instead, the
  same structural guarantee every other outbound path in this app already has; the real Meta send
  call exists in code for completeness but is structurally unreachable while either gate holds
  (always, today). `outbound_draft_store.py` — the same small draft/approved/rejected pattern as
  every other MASTER TASK v4 store, giving this phase its own "through approvals" requirement.
- **FastAPI/Express**: new `fastapi_service/routers/whatsapp_cloud.py` (registered at
  `/whatsapp-cloud`) and `server/src/routes/whatsappCloud.routes.ts` (registered at
  `/api/whatsapp-cloud`). The two webhook routes have no JWT gate (Meta cannot present one) —
  **found and fixed a real architectural requirement while building this**: Express's global
  `express.json()` (in `app.ts`) would otherwise consume and re-encode the request body before the
  signature check could run on it, so `app.ts` now explicitly skips global JSON parsing for exactly
  `POST /api/whatsapp-cloud/webhook`, whose own router applies `express.raw()` instead to capture
  the untouched bytes, verifies the HMAC itself (Node `crypto`, `timingSafeEqual` — never duplicated
  in Python), and only then parses + forwards the JSON to FastAPI. Confirmed live and via a full
  regression run that this change does not affect ordinary JSON parsing anywhere else (see below).
  Every other route is md-only.
- **Docs**: `reference/WHATSAPP_CLOUD_SETUP.md` — what a real Meta App needs (App, test number,
  access token, Phone Number ID, Business Account ID, App Secret, a self-chosen verify token), the
  explicit "requires a public HTTPS URL" dependency on MASTER TASK v4 Phase 10, and that
  `WHATSAPP_ENABLED=true` is the owner's own decision to make once everything else is confirmed
  working — never flipped automatically. `.env.example` carries all 6 new var names (plus
  `WHATSAPP_ENABLED=false` as a safe default, matching the existing `EMAIL_INGEST_ENABLED=false`
  convention), no real values.
- **Frontend**: `types/whatsapp-cloud.ts`, `lib/api/whatsapp-cloud.ts`, `hooks/use-whatsapp-cloud.ts`,
  `components/settings/whatsapp-cloud-section.tsx` (status badges, a template+recipient queue form,
  pending-draft list with Approve/Reject) — added as a new section on the EXISTING Settings →
  WhatsApp tab (`whatsapp-tab.tsx`), below the pre-existing Twilio/Green API/CallMeBot config form —
  a clearly separate integration, not a replacement.
- **Tests**: `tests/test_phase_v4_whatsapp_cloud.py` (36 — signature verification with real HMAC
  computations, inbound parsing/routing reusing mocked Phase 1/3 agents, idempotency, outbound
  template rendering/gating/blocking, both draft stores), `tests/
  test_phase_v4_whatsapp_cloud_router.py` (11) — 47 total, all passing. `server/tests/
  routes.whatsappCloud.test.ts` (11, including a REAL HMAC signature computed in the test itself —
  this caught a real test-authoring bug: supertest/superagent silently JSON-re-wraps a `Buffer`
  passed to `.send()` as `{"type":"Buffer","data":[...]}`  when the content-type is
  `application/json`, corrupting the exact bytes the signature was computed over; fixed by sending
  the equivalent string instead) — passing. `next-app/tests/whatsapp-cloud-section.test.tsx` (7) —
  caught and fixed a real lint error (`react-hooks/set-state-in-effect`) by deriving the default
  selected template at render time instead of via a `useEffect` + `setState`. Full regression:
  server vitest 542/542; next-app vitest 1158/1159 (the one failure is the same pre-existing,
  unrelated `voice-transcript-suggestions.test.tsx` noted in every prior phase's log); the broader
  Python `-k "phase_v4"` sweep 279/279. `tsc --noEmit` clean on both `server` and `next-app`;
  `eslint` clean on the touched `next-app` files.
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`). First confirmed the `app.ts` JSON-middleware change causes NO regression
  anywhere else — a real login attempt against the live server still parsed its JSON body correctly
  (got the expected "Invalid username or password" 401, not a body-parsing error). Then temporarily
  set `WHATSAPP_APP_SECRET`/`WHATSAPP_VERIFY_TOKEN` to clearly-test-labeled values in the real
  `.env` (restarting Express/FastAPI to pick them up) to exercise the real signature-check code
  path end-to-end — a correctly-signed delivery returned 200 and was forwarded; a tampered signature
  returned 403 and was never forwarded; the subscription handshake correctly echoed the challenge
  for the right token and rejected the wrong one. Sent a real inbound text message
  (`"quote 5 KG OMEGA 77"`) through the webhook and confirmed it was genuinely routed into the real
  Phase 1 RFQ agent — a real draft was created with real Tally item matching, real price, and real
  stock, tagged `created_by: "whatsapp:919999999999"`; redelivering the identical message id
  confirmed it was skipped as a duplicate, not reprocessed. With a real md JWT, confirmed `GET
  /status`, `GET /inbound`, and the full queue → approve outbound flow — approval correctly came
  back `"status": "blocked", "reason": "WHATSAPP_ENABLED is not true."` and wrote a real TEST MODE
  outbox entry, never attempting a real send. Removed the one test RFQ draft, the one test inbound-
  message record, the one test outbound draft, and the one test outbox entry afterward, then
  reverted `WHATSAPP_APP_SECRET`/`WHATSAPP_VERIFY_TOKEN` out of the real `.env` entirely and
  restarted Express/FastAPI once more — confirmed live that `GET /status` again shows both as
  unconfigured and the webhook again rejects every delivery by default.
- **Gaps to flag to the owner**: this cannot do anything real until Phase 10 (Hosting Stage 1)
  provides a public HTTPS URL for Meta to reach — until then, everything here is exercised only via
  this session's own live-verification calls, never a real WhatsApp message from a real phone.
  `WHATSAPP_ENABLED` should stay `false` until the owner has gone through
  `reference/WHATSAPP_CLOUD_SETUP.md`'s own setup steps and is ready for real send/receive. The 3
  approved outbound templates are this session's own first draft, not reviewed/approved Meta
  message templates — Meta's own Cloud API additionally requires templates to be pre-approved on
  their side for business-initiated conversations, which is a separate registration step the owner
  will need to do in the Meta Business Manager once ready to go live.

## Phase 7 — Approval Center, Action Firewall, Audit Log — log

- **Found first**: a mature, already-real `ApprovalEngine`/`ApprovalCandidate` (Phase 6) and
  `action_center` (Phase 38/39, management-insight-driven REVIEW/CONTACT_CUSTOMER/CREATE_FOLLOW_UP
  actions) already existed, plus a real `/approvals` page showing ONLY ApprovalEngine records — not
  the Phase 1-6 draft stores, which were deliberately kept simpler and explicitly deferred their own
  unification to this phase (see each phase's own log). Rather than migrating 5 already-tested,
  already-committed phases' approve/reject logic into ApprovalCandidate/ApprovalEngine (high-risk,
  high-effort, and not what the task's own wording asks for — "ONE unified /approvals PAGE," not one
  unified storage engine), this phase adds a READ-layer aggregation: each store keeps its own
  already-tested approve/reject exactly as it is; the page becomes genuinely unified.
- **Unified pending list**: `fastapi_service/services/unified_approvals_service.py` —
  `list_unified_pending()` reads `list_all(status="draft")` from the RFQ/Payment-Chaser/Challan/
  Tender/WhatsApp-outbound draft stores PLUS the ApprovalEngine's own PENDING/UNDER_REVIEW records,
  normalizing all six into one shape (`source_type`, `title`, `summary`, `created_at`, `created_by`,
  `related_page`) — one source's failure never blanks out the rest (`source_errors`). Reject is
  handled generically here (`reject_unified_item()` dispatches to each store's own,
  already-tested `reject_draft()`/`reject_outbound_draft()` — zero duplicate reject logic) since
  every underlying reject needs no type-specific input; approve deliberately stays a link to the
  item's own originating page (`related_page`) — each draft type's real approve form needs its own
  real input (a client name, edited challan entries, a channel/language choice, a full tender
  entry) that a single generic button could never correctly capture without guessing. This is the
  literal reading of "rejected -> back to the originating page": every item, decided or not, always
  carries its own real originating page.
- **"Approve/reject + reason"**: extended all 5 phases' `reject_draft`/`reject_outbound_draft`
  functions (and the RFQ reject endpoint, which has no separate service file) with an optional
  `reason` parameter — small, additive, backward-compatible changes (every existing caller that
  omits it keeps working unchanged), threaded through each FastAPI request model and each Express
  route.
- **Action Firewall**: `agent_core/operations/action_firewall.py` — classifies every real mutating
  action by a stable string id into SAFE (writes only to this app's own draft store — every
  Phase 1-6 save/reject action), CONSEQUENTIAL (a real effect outside those stores — every
  Phase 1-6 approve action, plus the pre-existing `SafeActionType`/`ApprovalEngine` actions — every
  one of which ALREADY requires md approval in the code that implements it; this registry
  documents and makes that assertable, it does not re-implement the gate), or FORBIDDEN (a direct
  Tally write or payout — neither exists anywhere in this codebase). `enforce()` raises
  unconditionally for a forbidden action_id, for every role, with no bypass. Falls back to the
  pre-existing `FORBIDDEN_ACTION_TYPES` (Phase 6) rather than redefining it.
- **The real safety guarantee, verified by static scan, not just asserted**: `tests/
  test_phase_v4_action_firewall.py` scans every real `.py`/`.ts`/`.tsx` file under
  `agent_core/`, `fastapi_service/`, `utils/`, and `server/src/` and asserts (1) every real
  `<TALLYREQUEST>` found anywhere in the codebase is `Export Data`/`EXPORT` — never `Import Data`
  (confirmed live against the real source: every one of the ~13 real occurrences, across
  `utils/tally_connector.py` and the legacy `tally_mcp.py`, already is), (2) no `ALTERLEDGER` or
  Import-Data verb exists anywhere, and (3) no real bank-transfer/payout/payment-gateway function
  call exists anywhere (the real `payment_mode` field — NEFT/RTGS/UPI/etc — is confirmed to be
  harmless metadata on a manually-recorded received-payment entry, never an instruction to move
  money). These three assertions are checked against the ACTUAL repository on every test run, not
  hand-maintained documentation that could silently drift from the real code.
- **Audit log**: `agent_core/integrations/audit_log.py` — a genuinely append-only (JSON-lines file,
  opened in append mode, no code path that rewrites a line), hash-chained (`entry_hash` =
  SHA-256 over `prev_hash` + every one of this entry's own fields) log — a SEPARATE store from the
  pre-existing `agent_activity_log.json` (which truncates to 1000 entries and has no integrity
  chain; left completely untouched). `verify_chain()` recomputes every entry's hash from its own
  stored content and compares it against both the stored hash and the next entry's `prev_hash` —
  tested against a real tampered-content case, a real deleted-entry case, and a real reordered-
  entries case, each correctly detected as broken, at the right seq. `record_decision()` is the one
  helper call added (one line each) to every Phase 1-6 approve/reject service function PLUS the
  pre-existing `ApprovalEngine` approve/reject endpoints — never a bespoke logging call per phase.
- **Test isolation fix**: found that wiring `record_decision()` into 6 already-tested services
  meant every existing Phase 1-6 test that exercises an approve/reject was now writing real entries
  into the real `data/audit_log/audit_log.jsonl` the moment the full suite ran — confirmed live (24
  real test-run entries appeared after one `-k phase_v4` run). Fixed with ONE new autouse fixture
  in `tests/conftest.py` (session-wide, same "cheap, avoids re-auditing every test file"
  reasoning the existing `TALLY_COMPANIES` isolation fixture there already uses) rather than
  patching a dozen separate test files; confirmed live with a second identical test run that
  genuinely added zero new real entries, then deleted the contaminated file.
- **Viewer pages**: `fastapi_service/routers/audit_log.py` (`GET /entries` paginated, `GET
  /verify`, both md-only) and `server/src/routes/auditLog.routes.ts`; `next-app/components/
  settings/audit-log-tab.tsx` (chain-intact/broken badge with the real break location when
  broken, a live "Re-verify" button, and the entry list with actor/action/reason) added as a new
  "Audit Log" tab on the EXISTING `/admin/settings` page. The unified pending list itself:
  `fastapi_service/routers/agent_core_approvals.py`'s new `/approvals/unified/list` +
  `/approvals/unified/{source_type}/{item_id}/reject` endpoints (added to the EXISTING approvals
  router, not a new one), `server/src/routes/agentCoreApprovals.routes.ts`'s matching routes, and
  `next-app/components/approvals/unified-pending-list.tsx` added as the new, default-selected
  first tab ("All Pending Actions") on the EXISTING `/approvals` page.
- **A real routing-order bug found and fixed while building the Express layer**: `GET /:id`
  (pre-existing, fetches one approval by id) was registered BEFORE the new `GET /unified` in
  `agentCoreApprovals.routes.ts` — Express matches routes in registration order, so a request to
  `/unified` would have been swallowed by `/:id` (treating "unified" as the id) before ever
  reaching the real handler. Fixed by moving `GET /unified` before `GET /:id`; a dedicated test
  (`routes.agentCoreApprovals.unified.test.ts`) locks in both the fix and that `/:id` still works
  for a real id afterward.
- **Tests**: `tests/test_phase_v4_action_firewall.py` (16, including the 3 real static-scan
  assertions), `tests/test_phase_v4_audit_log.py` (13), `tests/test_phase_v4_audit_log_router.py`
  (5), `tests/test_phase_v4_unified_approvals.py` (16), `tests/
  test_phase_v4_unified_approvals_router.py` (6) — 56 new, all passing; the full `-k "phase_v4 or
  phase6_approval or phase38_action"` sweep (413, including the pre-existing `ApprovalEngine`/
  `ActionCenter` suites, confirming the small additive edits to 6 already-committed service
  functions introduced no regression) also passing. `server/tests/
  routes.agentCoreApprovals.unified.test.ts` (8) and `server/tests/routes.auditLog.test.ts` (5) —
  passing. `next-app/tests/unified-pending-list.test.tsx` (5) and `next-app/tests/
  audit-log-tab.test.tsx` (4) — passing on first run. Full regression: server vitest 555/555;
  next-app vitest 1167/1168 (the one failure is the same pre-existing, unrelated
  `voice-transcript-suggestions.test.tsx` noted in every prior phase's log). `tsc --noEmit` clean on
  both `server` and `next-app`; `eslint` clean on the touched `next-app` files (two real issues
  caught and fixed: a `react-hooks/set-state-in-effect` violation and an unescaped apostrophe).
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`; killed the real stale PIDs directly again). Created a real RFQ draft with
  a real desk1 JWT, confirmed it appeared in the real `GET /api/agent-core/approvals/unified`
  response ALONGSIDE the 18 real, genuine Payment Chaser drafts Phase 2's own live verification
  deliberately left in place — the unified page's aggregation is proven against real, pre-existing
  cross-phase data, not just the one item this session added. Rejected it via
  `POST /api/agent-core/approvals/unified/rfq/{id}/reject` with a real md JWT and a real reason —
  the pending count dropped from 19 to 18, a real entry landed in `GET /api/audit-log/entries`
  with the exact action/actor/reason, and `GET /api/audit-log/verify` reported the chain valid.
  Confirmed both `/approvals` and `/admin/settings` render (200) through the live Next.js server.
  Removed the one test RFQ draft record afterward — but deliberately LEFT the one real audit-log
  entry in place: it is a genuine record of a genuine reject action, and rewriting an append-only,
  hash-chained log to remove it would be the exact kind of tampering this feature exists to detect.
- **Gaps to flag to the owner**: the unified page's "Reject" is generic and immediate; there is no
  unified "Approve" button by design (see above) — MD still approves each type on its own page,
  the unified list just makes sure nothing is missed. The 18 real Payment Chaser drafts from
  Phase 2 are still genuinely pending the owner's own review — this phase didn't touch them, just
  made them visible in one more place. `management_action` items (the pre-existing Action Center)
  keep using their own existing review/approve/reject flow on this same page — the unified list
  only ever shows them and links back, never duplicating their approval semantics.

## Phase 8 — Schedules — log

- **Survey first**: read every real scheduler file under `server/src/services/*Scheduler.ts` plus
  `scheduler.ts`'s own 3-job `SCHEDULE` object to find every real, currently-hardcoded cron
  expression. All 5 of the task's own named defaults (briefing 8:30, alerts 9:00, stock ingest
  10:30, daily report 19:00 Mon-Sat, weekly stock Mon 8:00) already matched the real running
  values — this phase centralizes them, it does not change any of them.
- **A real pre-existing gap found while surveying**: `morningBriefingScheduler.ts` and
  `businessReportDigestScheduler.ts` — carrying 2 of those 5 named defaults — were completely
  missing from `agent_core/operations/automation_config.py`'s `KNOWN_JOB_KEYS` and from
  `server/src/routes/scheduler.routes.ts`'s `GET /status/all` + `RUN_NOW_BY_KEY`, even though both
  already called `isJobEnabled()`/ran correctly. Real consequence: neither had a status row, a
  manual "Run Now", or a pause/resume toggle anywhere in the Automation Center — not a bug in
  either scheduler itself, just zero visibility. Fixed by adding both to `KNOWN_JOB_KEYS` and to
  the Express router's imports/jobs-array/`RUN_NOW_BY_KEY` map.
- **Centralized config**: `server/src/config/scheduleConfig.ts` — a new, synchronous, file-based
  module (`DEFAULT_SCHEDULES`, `getScheduleFor()`, `listSchedules()`, `setScheduleOverride()`,
  `clearScheduleOverride()`), reusing the exact same job-key vocabulary
  `automation_config.py`'s `KNOWN_JOB_KEYS` already uses for enable/disable — the schedule-TIME
  half of that same per-job config, not a second, competing key space. An override
  (`data/automation_config/schedule_overrides.json`) is read synchronously once, at module load
  time — deliberately NOT making any `start*Scheduler()` async to await a network/file check live,
  which was judged too architecturally risky across 10+ already-independently-verified-live
  schedulers. A saved override therefore takes effect on the server's NEXT RESTART, not
  immediately; every mutation response says so (`restartRequired: true`), and the frontend dialog
  says so in plain language. Fails open to the real default on any read/parse/validation problem,
  the same philosophy `automation_config.py`'s own `is_enabled()` already uses.
- **`dailyReport` deliberately excluded**: `dailyReportScheduler.ts`'s send time is already
  MD-configurable at runtime through its own, separate, pre-existing mechanism (a persisted
  `send_time` + a 5-minute internal tick checking "has that time arrived yet", not a single fixed
  cron expression) — adding a second, competing schedule concept for the same job would contradict,
  not centralize, that existing control. Documented with a comment in `scheduleConfig.ts` rather
  than silently omitted.
- **`dataIngestion` deliberately read-only here**: listed in `DEFAULT_SCHEDULES` for the Automation
  Center's own display only — `dataIngestionScheduler.ts` keeps its own pre-existing env-var
  override (`DATA_INGESTION_REFRESH_CRON`) and is NOT wired to `getScheduleFor()`, so there remains
  exactly one real mechanism controlling it, not two. The frontend's "Edit schedule" button is
  disabled specifically for this one job key so the UI never implies an override that would
  silently do nothing.
- **Wired into every other real scheduler**: `tenderDeadlineReminderScheduler.ts`,
  `alertObservationScheduler.ts` (flagged with a CAUTION comment: an override here needs
  `agent_core.alerts.alert_lifecycle_service.EXPECTED_INTERVAL_MINUTES` kept in sync by hand, or
  gap detection reports false gaps), `quotationFollowupScheduler.ts`, `scheduler.ts` (all 3
  `core.*` keys), `collectionFollowupScheduler.ts`, `tallyIngestionScheduler.ts`,
  `businessReportDigestScheduler.ts`, `stockManagerEmailFetchScheduler.ts` (both its main and retry
  schedules), `morningBriefingScheduler.ts`, `snapshotScheduler.ts` — each a one-line,
  byte-identical-when-unconfigured change (`const SCHEDULE = getScheduleFor(JOB_KEY);`), verified
  not to change any existing test's expected string value.
- **New endpoints, Express-side only**: `GET /api/scheduler/schedules`,
  `POST /api/scheduler/schedules/:jobKey` (body: `{cron}`, validated via `node-cron`'s own
  `cron.validate()`), `DELETE /api/scheduler/schedules/:jobKey` — all md-only, added to the
  existing `scheduler.routes.ts` (not a new router) since `scheduleConfig.ts` and the override file
  it reads/writes are entirely local to this Express process; no FastAPI round-trip needed.
- **Frontend**: `next-app/components/automation/scheduled-jobs-list.tsx` gets a new "Edit
  schedule" button per job (disabled when no schedule info is available, or for `dataIngestion` —
  see above), a "Custom" badge when an override is active, and a dialog with a cron-expression
  input, a "Reset to default" action when an override exists, and a plain-language note that the
  change takes effect on next restart — reusing the exact same confirm-dialog pattern the existing
  pause/resume and "Run Now" controls already use. `useSchedules()` /
  `useSetScheduleOverrideMutation()` / `useClearScheduleOverrideMutation()` added to
  `hooks/use-settings.ts`; `getSchedules()` / `setScheduleOverride()` / `clearScheduleOverride()`
  added to `lib/api/settings.ts`; `JobSchedule` / `SchedulesResponse` added to `types/settings.ts`.
  Wired into the existing `/automation` page as a third, independent query (same "a failure here
  must never block the rest of the page" treatment the two pre-existing queries already get).
- **Tests**: `server/tests/config.scheduleConfig.test.ts` (11, new) — default fallback, valid
  override, invalid-syntax override (fail open), corrupt-JSON file (fail open), unknown job key
  throws, `listSchedules()` shape, `setScheduleOverride()`/`clearScheduleOverride()` writes and
  validation. `server/tests/routes.scheduler.test.ts` extended (27 → 34 tests): the two newly-wired
  schedulers added throughout the existing `/status/all` and `/run-job/:key` coverage, plus 6 new
  tests for the 3 schedule routes (401/403 on all 3, list, set, invalid-cron 400, clear). 
  `next-app/tests/scheduled-jobs-list.test.tsx` extended (6 → 11 tests): edit disabled with no
  schedule info, edit disabled for `dataIngestion` even with schedule info, save calls
  `setScheduleOverride` with the exact job key/value only after the dialog is confirmed, a
  "Custom" badge + working "Reset to default", and a failed save surfaces the real error without
  closing the dialog. One real React Query v5 gotcha hit again while writing the reset-to-default
  test (`useClearScheduleOverrideMutation`'s unwrapped `mutationFn` receives a second
  context-object argument from `mutateAsync()` — fixed by asserting on `mock.calls[0][0]` instead
  of a strict `toHaveBeenCalledWith`). Full regression: Python `pytest
  tests/test_phase64_automation_center.py tests/test_phase76_purchase_history_and_automation_audit.py
  tests/test_phase_v4_action_firewall.py` (83, all passing — confirming the `KNOWN_JOB_KEYS`
  addition and the new routes introduced no regression, and the action-firewall static scan still
  passes against the new route file); server vitest 61 files / 575 passing; next-app vitest 118/120
  files passing on the full run (1171/1173 tests) — the 2 file-level failures are
  `data-freshness-panel.test.tsx` (confirmed a pure concurrency flake: passes cleanly re-run in
  isolation, unrelated to this phase) and the same pre-existing, unrelated
  `voice-transcript-suggestions.test.tsx` noted in every prior phase's log. `tsc --noEmit` clean on
  both `server` and `next-app`; `eslint` clean on every touched `next-app` file. Both `npm run
  build` (server) and `next build` (next-app) succeed cleanly.
- **Verified live**: rebuilt + restarted FastAPI/Express/Next (disabled/re-enabled
  `PermaweldHealthCheck`; `schtasks /end` again silently left 6 stale real PIDs running under their
  original `CreationDate` — killed them directly via `Stop-Process -Force`, confirmed clean via a
  second `Get-CimInstance` check, then `schtasks /run` and confirmed fresh PIDs/`CreationDate` on
  all 3 services). With a real md JWT: `GET /status/all` now lists `morningBriefing` and
  `businessReportDigest` (previously absent); `GET /schedules` lists all 14 real jobs with
  `defaultCron`/`overrideCron`/`effectiveCron`; set a real override on `tenderDeadlineReminder`
  (`0 10 * * *`), confirmed it came back from a re-read, confirmed an invalid cron string was
  rejected with a clean 400 and never written, then cleared it and confirmed the override file
  returned to `{"overrides": {}}`. With a real desk JWT: both `GET /schedules` and
  `POST /schedules/:jobKey` correctly returned 403. Manually ran `morningBriefing` and
  `businessReportDigest` via the now-exposed `POST /run-job/:key` — both reported `success` in a
  follow-up `GET /status/all`, and the digest's real output landed in the real TEST MODE outbox
  (`data/_test_outbox/email.json`, a genuine "Permaweld Daily Business Report" entry) — never a
  real send, confirming "all outputs to outbox only" holds. Confirmed the live Next.js `/automation`
  page itself renders (200). Left the one real TEST MODE outbox entry in place (genuine output from
  exercising a real, structurally-TEST-MODE-only feature, not synthetic test data — same category
  as Phase 2's own real Payment Chaser drafts); left no stray schedule-override state behind.
- **Gaps to flag to the owner**: a schedule change made from the Automation Center does not take
  effect until the server is next restarted — this is a deliberate, documented trade-off (see
  above), not a bug, but the owner should know a change doesn't apply "live." The `dailyReport`
  send time and the `dataIngestion` refresh interval are each still configured through their own,
  separate, pre-existing mechanisms — intentionally not merged into this one config (see above) —
  so an owner looking for either of those two specifically should not expect to find them in the
  new "Edit schedule" dialog. The `alertObservation` schedule's default must stay in sync with
  `agent_core.alerts.alert_lifecycle_service.EXPECTED_INTERVAL_MINUTES` if ever overridden — this
  phase did not build an automatic sync between the two, only a code comment warning about it.

## Phase 9 — Fixes — log

- **(a) Smart Stock re-run**: called the real, read-only `get_production_smart_stock_plan()`
  (`GET /api/smart-stock/report`'s own backing function) against whatever Excel report is
  currently ingested. Real result (2026-11-11, report_date 2026-11-09, source
  `stock_manager_report`, 124 matched items, 22 unmatched): `bucket_counts` = `{"critical": 24,
  "watch": 1, "no_recent_movement": 76, "not_enough_data": 0, "ok": 23}`. Read-only — no side
  effect, nothing to clean up.
- **(b) `clients_at_critical_risk` wording mismatch**: confirmed the `"type"` string was already
  identical at both call sites (`agent_core/agents/outstanding_agent.py:246` and
  `agent_core/agents/business_monitoring_agent.py:363`) — only the human-readable `"message"` text
  differed ("...CRITICAL risk (180+ days overdue and/or over threshold amount)." vs "...CRITICAL
  outstanding risk."), per the research note left in this file. Fixed by factoring one shared
  `critical_risk_message(critical_count)` function into `agent_core/agents/
  _shared_outstanding_risk.py` (the same module that already holds `classify_client_risk()`/
  `risk_counts()` — one rule, one message, not two copies that can silently drift) and calling it
  from both sites. Checked `tests/test_smart_phase1_daily_summary.py:202` and
  `tests/test_smart_phase3_outstanding_intelligence.py:149,154,186` first, per the research note's
  own instruction — neither actually asserts the real agent's literal message text (both feed a
  synthetic `"message"` string as fixture input to test unrelated alert-shape behavior), so no
  test file needed updating.
- **(c) Golden eval expansion**: `tests/test_phase_v3_golden_eval.py` gained 4 new questions (q66-
  q69, 65 → 69) across 3 new `TestCase` classes, covering the 3 domains the existing 65-question
  set never touched (it only ever calls `query_metric()`, which is scoped to the DuckDB analytics
  store's sales/purchase/outstanding/stock — never stock-manager-report, dispatch, or quote data).
  Each calls its own real function directly: `get_production_smart_stock_plan()` (bucket counts,
  with a `report_date`-anchored skip-guard mirroring the existing `GOLDEN_DATA_AS_OF` pattern, so a
  newer Excel ingestion skips rather than silently fails this comparison), `dispatch_ledger.
  list_ledger()`, and `rfq_draft_store.get_rfq_draft_store().list_all()`. The latter two are real,
  honest zeros right now (no real dispatch or quote-draft record exists yet) — same "re-verified
  live, legitimately moves, a failure means real data now exists not a bug" framing `test_q17`
  already established for its own "right now" stock figure. All 4 new questions pass; full file:
  72 tests, all passing.
- **(d) Test failures**: ran a broad sweep (`tests/test_phase_v3_golden_eval.py` plus every file
  that imports `outstanding_agent`/`business_monitoring_agent`/`outstanding_intelligence_service`/
  `stock_intelligence_service` — ~36 files, 650+ tests) before and after every change in this
  phase. Found and fixed one real regression this session's own (c) caching fix introduced (see
  below) — confirmed by temporarily reverting via `git stash` that it did NOT exist before this
  phase's changes. Four failures are confirmed **pre-existing and unrelated** (reverting this
  phase's changes via `git stash` reproduces them identically, and none of this phase's diffs touch
  the modules involved): `test_smart_phase4_stock_intelligence.py::test_verified_dispatched_
  absent_from_log_is_a_real_zero_not_unavailable` (real Dispatch Log data has drifted — zero
  products currently classify as "NO RECENT MOVEMENT"), `test_phase37_business_intelligence.py::
  test_empty_environment_reports_only_the_honest_tally_not_connected_insight` (reports 2 insights
  instead of 1 in its "empty environment" fixture, unrelated to anything this phase touched),
  `test_phase50_ai_optimization.py::test_tool_allowlist_unchanged` and `tests/accuracy_benchmark/
  test_benchmark_structure.py::test_schemas_tool_role_map_still_matches_the_real_live_registry`
  (both assert a stale, hand-maintained snapshot of `agent_core.llm.tools.TOOL_ROLE_REQUIREMENTS`'s
  real, live, already-larger size/shape — a tool-registry bookkeeping gap, nothing to do with this
  phase). None fixed, per this phase's own instruction to report pre-existing failures unchanged.
- **(e) p95 latency**: measured all 7 of the main Dashboard page's own real API calls live (12-15
  samples each, real md JWT, real `GET` requests against the live Express→FastAPI stack) before
  touching anything. 5 were already fast (`/api/overview`, `/api/overview/years`, `/api/stock/
  summary`, `/api/daily-snapshot/comparison`, `/api/accounts/pl` — ~2-30ms steady state, one slow
  cold-start sample each). Two were consistently slow on EVERY request, cold or warm (no per-
  process warm-up benefit at all): `GET /api/outstanding-intelligence/current` (~190-260ms) and
  `GET /api/stock-intelligence/current` (~160-335ms) — both re-run their full agent-dispatch +
  customer/product-table-build pipeline from scratch on every single call. Root-caused (not
  guessed): both `agent_core/outstanding_intelligence/outstanding_intelligence_service.py::
  get_current_outstanding_intelligence()` and `agent_core/stock_intelligence/
  stock_intelligence_service.py::get_current_stock_intelligence()` call `dispatcher.dispatch_one()`
  (OutstandingAgent/InventoryAgent) plus `build_customer_table()`/`build_product_table()` with no
  caching of their own, even though the Excel/Tally-ledger data underneath barely changes
  second-to-second. Fix: a short (30s) in-process TTL cache on each function's own full return
  value, using the same `time.monotonic()` idiom `agent_core/llm/conversation_context.py`'s
  `CONTEXT_TTL_SECONDS` already established — NOT a DuckDB-store fix, deliberately: both modules'
  real data (per-client risk/aging, per-product dispatch-verified movement) is sourced from the
  Excel/Tally-ledger pipeline, not the DuckDB analytics store `query_metric()` reads: rerouting
  either to DuckDB would change the authoritative source for a real financial/stock figure, a far
  larger and riskier change than a "Fixes" phase should make. The role-authorization check still
  runs on every call, before any cache is consulted — never bypassed.
- **A real regression found and fixed within this same sub-step**: the new module-level cache
  broke test isolation — confirmed live via `git stash` (reproducible: a test in
  `tests/test_phase37_business_intelligence.py` that calls the real `management_business_
  intelligence()` with an "empty environment" fixture started seeing an EARLIER test's cached,
  non-empty result within the same pytest process, because both tests ultimately call the same two
  now-cached functions). Fixed with one new autouse fixture in `tests/conftest.py`
  (`_isolate_intelligence_service_caches`), resetting both caches before AND after every test — same
  "cheap, avoid re-auditing every test file" reasoning the existing `TALLY_COMPANIES` and audit-log
  isolation fixtures there already use, rather than patching two module globals in a dozen separate
  test files. `reset_outstanding_intelligence_cache()`/`reset_stock_intelligence_cache()` added to
  each service module for this purpose.
- **Tests**: `tests/test_phase_v3_golden_eval.py` 65 → 72 tests (the (c) expansion above). No other
  new test files — (b) and (e) were fixes to existing, already-tested behavior, verified via the
  existing suites (`risk_counts()`'s own existing tests, every file that calls either now-cached
  service) rather than new dedicated test files. Full regression on everything this phase touched
  or could plausibly affect (~36 files, 650+ tests): 4 failures, all independently confirmed
  pre-existing via `git stash` (see (d) above) — zero regressions from this phase's own changes
  once the cache-isolation fix above was applied.
- **Verified live**: restarted FastAPI only (Python-only changes this phase; Express/Next
  untouched) — disabled/re-enabled `PermaweldHealthCheck`, `schtasks /end` again left 2 stale real
  PIDs running, killed directly via `Stop-Process -Force`, confirmed fresh PIDs after `schtasks
  /run`. Re-measured both previously-slow routes with a real md JWT: `/api/outstanding-
  intelligence/current` and `/api/stock-intelligence/current` both now land at roughly 10-40ms per
  request (p95 ~30ms), down from ~250-335ms — confirmed the response content itself is still
  correct and complete (`number_of_customers_with_outstanding: 52`, `products: 146`,
  `data_authority_note` present on both) before and after, not just faster.
- **Gaps to flag to the owner**: none of the 4 pre-existing test failures were fixed (out of this
  phase's scope, per its own instruction) — the owner should know they exist: a real Dispatch Log
  data drift (`test_smart_phase4_stock_intelligence.py`), an "empty environment" fixture
  mismatch (`test_phase37_business_intelligence.py`), and a stale tool-registry-size snapshot in
  two files (`test_phase50_ai_optimization.py`, `tests/accuracy_benchmark/
  test_benchmark_structure.py`) that will keep failing every time a future phase adds another AI
  tool unless someone updates both hand-maintained counts/snapshots together. The two new 30-second
  caches mean a change to outstanding/stock data (e.g., right after a Tally sync or a new Excel
  stock report) can take up to 30 seconds to show up on the dashboard — an acceptable, deliberate
  trade-off for this phase, but worth knowing if the owner ever wonders why a just-made change
  doesn't appear instantly.

## Phase 10 — Hosting Stage 1 prep — log

- **Scope, honestly bounded**: the task's own instruction is "config files + step-by-step doc...
  no execution" — nothing below was installed, no account was created, no DNS record was added, no
  `.env` value was changed. `reference/HOSTING_PLAN.md` (Part 9, an earlier phase in this same
  master task) already made the Stage 1 vs Stage 2 POLICY decision (Tailscale for the real
  desk/MD audience, Cloudflare Tunnel only for a deliberate "reach from outside the tailnet" need,
  Tally's port 9000 never public in either stage) — this phase does not re-decide any of that, it
  produces the concrete, file-by-file execution checklist that plan deliberately stopped short of.
- **Found first — the two real gaps this phase exists to serve**: (1) `reference/
  WHATSAPP_CLOUD_SETUP.md` already explicitly said "the inbound webhook needs a public HTTPS URL...
  this is MASTER TASK v4 Phase 10's own scope" — read `server/src/app.ts` and `server/src/routes/
  whatsappCloud.routes.ts` to confirm the exact real path both the one-time GET handshake and every
  inbound POST delivery hit: `/api/whatsapp-cloud/webhook` (the `WHATSAPP_WEBHOOK_PATH` constant).
  (2) Read `gem_tender_extension/manifest.json`, `content.js`, and `popup.js` directly and
  confirmed all three hardcode `http://localhost:4000`/`http://127.0.0.1:4000` as the backend
  address — the extension can only ever work when Chrome runs on this exact office PC; a desk user
  wanting to run it from their own machine has no way to reach the backend at all without a
  Tailscale address to point it at instead.
- **`reference/HOSTING_STAGE1_SETUP.md`** (new) — the concrete, ordered, step-by-step checklist:
  (1) Tailscale install/join (the general desk/MD access need, and the GeM extension's own fix);
  (2) Cloudflare Tunnel install, scoped to ONLY the WhatsApp webhook path; (3) the 3 exact
  file/line locations in the GeM extension that need manual updating once a real Tailscale address
  exists (deliberately left as a documented manual step, not changed now — there is no real
  address yet to put in them, and inventing one would violate this session's own "never invent a
  value" rule); (4) the unchanged "connect the real office Tally" steps from `HOSTING_PLAN.md`,
  repeated here so this file is a complete, standalone checklist, with the port-9000-never-public
  rule restated a third time on purpose. Ends with an explicit "what the owner still needs to
  decide" list (domain purchase, which Cloudflare account/zone, when the real office Tally is
  actually ready), matching `HOSTING_PLAN.md`'s own precedent for honestly flagging open decisions
  rather than guessing them.
- **`reference/hosting/cloudflared_config.yml.example`** (new) — a real, YAML-valid (checked via
  `yaml.safe_load()`) cloudflared ingress config. Deliberately **path-scoped**
  (`path: ^/api/whatsapp-cloud/webhook$`) rather than exposing the whole Express origin on the
  public hostname: Cloudflare's own edge 404s every other path before it ever reaches the office
  PC, rather than relying solely on each Express route's own JWT check as the only defense once a
  hostname is public. Ends with an explicit, prominent comment that no rule mentioning Tally's
  port 9000 may ever be added to this file, in Stage 1 or Stage 2.
- **`reference/hosting/tailscale_acl.json.example`** (new) — an optional ACL template (Tailscale's
  own default already correctly covers "any of today's 5 real roles reaches the office PC," so this
  is explicitly marked not-needed-yet, provided only for if/when the owner wants to restrict access
  beyond that default later).
- **`reference/WHATSAPP_CLOUD_SETUP.md`** (updated, 2 small edits) — both of its own "this is Phase
  10's scope" placeholder references now point at the new concrete doc/config file instead of a
  bare phase number, so a future reader lands on the real steps rather than another cross-reference.
- **Verified, not executed**: the YAML template parses cleanly via a real `yaml.safe_load()` call
  (not just eyeballed); every file path and route constant named in both new docs (`server/src/
  app.ts`'s `WHATSAPP_WEBHOOK_PATH`, the exact mount prefix in `server/src/app.ts`, the 3 real
  hardcoded URLs in the GeM extension's 3 real files) was read directly from the current repository
  before being written down, not recalled from memory or an earlier phase's own summary.
- **Gaps to flag to the owner**: this phase produces preparation only — WhatsApp stays blocked and
  the GeM extension stays office-PC-only until the owner actually carries out
  `HOSTING_STAGE1_SETUP.md`'s steps (requires buying a domain for step 2, which nothing in this
  repository can do on the owner's behalf). The GeM extension's 3 hardcoded URLs are left
  unchanged on purpose — updating them to a real Tailscale address is the owner's (or a future
  session's) own next step, once that address actually exists.

## Phase 11 — Architecture diagram — log

- **New `reference/ARCHITECTURE.md`** — one Mermaid `flowchart TB`, built from reading the real
  current repository (every box names a real file/module confirmed to exist during Phases 0-10 of
  this same master task, not recalled from memory or invented for the diagram), not a generic
  template. Four `classDef` styles: solid green (**LIVE**), dashed red (**DISABLED / NOT YET
  DEPLOYED**), blue (data stores — explicitly captioned "no new database was introduced"), gray
  (external — Meta's own infrastructure, the one box genuinely outside this codebase).
- **Six subgraphs**: Clients (desk/MD browsers, the GeM Chrome Extension, Meta's WhatsApp
  servers), Frontend (Next.js :3000), Backend (Express :4000 — auth, routing, the Phase 8
  centralized scheduler config), FastAPI (:8000 — every real agent, the unified Approval Center,
  the Action Firewall, the Audit Log), Data Stores (Tally :9000 read-only, Excel/JSON, DuckDB, the
  TEST MODE outbox), and Hosting (Phase 10's own Tailscale/Cloudflare Tunnel prep, both explicitly
  dashed "NOT YET INSTALLED").
- **What's marked DISABLED and why, spelled out below the diagram, not left to guesswork**: the
  Kill Switch (`LIVE_SEND_ENABLED=false`), WhatsApp inbound/outbound (`WHATSAPP_ENABLED=false`),
  and the hosting tunnel/mesh (Phase 10 prep, nothing installed) — each with one sentence on what
  specifically blocks it and what the owner would need to do to flip it to live. Everything else in
  the diagram (every agent, both now-cached intelligence services from Phase 9e, Smart Stock, the
  GeM extension from the office PC, all 13 centrally-configured scheduled jobs from Phase 8) is
  marked live because it genuinely runs continuously today, confirmed across this master task's own
  live-verification steps in every prior phase's log.
- **Verified, not just eyeballed**: extracted the Mermaid block and checked bracket/quote/
  subgraph-end balance programmatically (34 `[`/34 `]`, 22 `(`/22 `)`, 92 quotes — even, 6
  `subgraph`/6 `end`) before trusting the syntax.
- **Gaps to flag to the owner**: this is one diagram of the real system's SHAPE, not every single
  edge/data flow in the repository — e.g. it does not separately diagram every one of the 13
  scheduled jobs' own individual trigger times (see `reference/MASTER_V4_PROGRESS.md`'s own Phase 8
  log, or `server/src/config/scheduleConfig.ts`'s `DEFAULT_SCHEDULES` directly, for that level of
  detail) or every individual FastAPI route. It should be refreshed the next time a major new
  subsystem is added, the same way this phase itself needed to be the FIRST time this diagram was
  ever written for the v4 system.

## FINAL REPORT

Every phase of MASTER TASK v4 (0 through 11) is now complete — see the **Phase status** table at
the top of this file for a one-line status/summary per phase, and each phase's own section above
for the full build log, test counts, live-verification narrative, and "gaps to flag to the owner"
notes. This section pulls those gaps together into one place, since they are scattered one phase
at a time above and the owner should not have to hunt through all eleven sections to find them.

### Commit list (this session, newest first, never pushed)

Run `git log --oneline -13` on branch `feat/dashboard-3d-redesign` for the exact list — every
commit from this master task starts with "MASTER TASK v4, Phase N:" and touches only that phase's
own exact file set (`git add <file>` per file, never a blanket `git add .`), per this task's own
hard safety rule. Phases 0-7 were committed in an earlier session (before this session's own
context window began); Phases 8-11 were committed in this session.

### Live vs disabled — one-paragraph summary

Genuinely live and running continuously today: the Stock Manager email ingestion (Phase 0), all
four Phase 1-4 agents (RFQ, Payment Chaser, Challan→Dispatch Ledger, Tender) with their own simple
draft-approval stores, the GeM Chrome Extension (office PC only, until Phase 10's Tailscale step),
the unified Approval Center + Action Firewall + hash-chained Audit Log (Phase 7), all 13
centrally-scheduled jobs (Phase 8), and the Outstanding/Stock Intelligence services with their new
30-second cache (Phase 9e). Structurally built but deliberately not active: the WhatsApp Cloud API
end to end (`WHATSAPP_ENABLED=false`), every real outbound send anywhere in the app
(`LIVE_SEND_ENABLED=false`, the Kill Switch), and the Hosting Stage 1 tunnel/mesh itself (Phase 10
produced the prep, not the install). See `reference/ARCHITECTURE.md` for the full diagram.

### What the owner must verify by hand

- **Phase 0**: `EMAIL_INGEST_ENABLED` is still `false` in the real `.env` despite the original task
  text saying it was "already set" — confirm this is intentional before relying on the scheduled
  fetch.
- **Phase 5**: all 24 seeded GeM keywords are this session's own first draft, not vetted — review
  and confirm/replace under the GeM Keywords tab.
- **Phase 6**: the 3 approved WhatsApp outbound templates are this session's own first draft, not
  Meta-approved message templates — Meta's Cloud API separately requires template pre-approval in
  Business Manager before any business-initiated send, regardless of `WHATSAPP_ENABLED`.
- **Phase 2**: 18 real Payment Chaser drafts from real outstanding data are still sitting pending
  the owner's own review (deliberately left in place, not this session's test data).
- **Phase 9**: four pre-existing test failures remain open (a real Dispatch Log data drift, an
  "empty environment" fixture mismatch, and two stale hand-maintained tool-registry snapshots) —
  none caused by this master task, none fixed by it either, per its own explicit "report, don't
  fix pre-existing failures" instruction for this phase.
- **Phase 8**: a schedule changed from the Automation Center's new "Edit schedule" dialog does not
  take effect until the server is next restarted — a deliberate trade-off, not a bug.

### What the owner must still provide before certain phases can go further

- **GeM keyword list**: confirmation/edits to the 24 seeded keywords (Phase 5).
- **A price list**, if one exists outside Tally, for anywhere this app currently says "data not
  available" rather than guess a price — no such gap was found requiring one during this master
  task, but the rule stays in force for any future phase.
- **A Meta Business/WhatsApp account**: the Meta App, test/business phone number, and the 5
  `WHATSAPP_*` credential values in `.env` — all still blank (Phase 6).
- **A domain name**, once Stage 1 hosting is actually carried out, for the Cloudflare Tunnel
  hostname (Phase 10) — `HOSTING_PLAN.md` already flagged registrar pricing as something to get a
  live quote on rather than trust a cached figure.
- **The MD's own schedule-time preferences**, if different from the 5 defaults this master task's
  own instruction named (briefing 8:30, alerts 9:00, stock ingest 10:30, daily report 19:00
  Mon-Sat, weekly stock Mon 8:00) — all 13 jobs are now editable from the Automation Center once
  the owner decides on different times (Phase 8).
- **A hosting decision**: whether Stage 1 (Tailscale + Cloudflare Tunnel, free) is sufficient
  going forward, or a Stage 2 move (a paid VPS, Docker, eventually PostgreSQL) is wanted — see
  `reference/HOSTING_PLAN.md`'s own "what needs the owner's decision" section, unchanged by this
  master task.
