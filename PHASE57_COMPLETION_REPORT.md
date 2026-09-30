# Phase 57 — Daily Business Intelligence & Automated PDF Reporting

## 1. Phase 56 Dependency Verification

Verified against actual code and a real, current test run — not assumed
from the report alone (per this phase's own explicit instruction):

- `smart_accounts.py` contains real `reset_billing_cache()`,
  `reset_outstanding_cache()`, `reset_sales_cache()` functions (`grep`
  confirmed all three present).
- `fastapi_service/services/data_ingestion.py` wires them via
  `secondary_reset_fns` on the `sales_data.xlsx`/`billing_data.xlsx`/
  `outstanding_data.xlsx` `SourceDefinition`s, called only from
  `refresh_source()`'s success path.
- Re-ran `tests/test_phase56_cache_consistency.py` +
  `tests/test_phase55_continuous_data_ingestion.py` fresh, this session:
  **49/49 passing**, right now, not from memory.

**Conclusion: Phase 56 is genuinely complete.** No Phase 56 rework was
performed; Phase 57 builds directly on it (freshness checks reuse
`services.data_ingestion.check_status()` unmodified).

## 2. Architecture and Files Changed

**Read in full before writing anything**: `PHASE55_CONTINUOUS_DATA_INGESTION_REPORT.md`,
`PHASE56_CACHE_CONSISTENCY_REPORT.md`, `agent_core/data_ingestion/freshness.py`,
`fastapi_service/services/data_ingestion.py`, `smart_accounts.py`,
`utils/outstanding_loader.py`, `agents/accounts_agent.py`, every existing
scheduler (`server/src/services/{scheduler,snapshotScheduler,
tallyIngestionScheduler,dataIngestionScheduler,schedulerLock}.ts`),
`utils/pdf_generator.py`, `report_sender.py`, `utils/whatsapp_sender.py`,
`agent_core/operations/kill_switch.py`, `agent_core/approval/*`,
`fastapi_service/routers/{accounts,notifications}.py`, and the real
column/row shapes of `sales_data.xlsx`/`outstanding_data.xlsx`/
`stock_data.xlsx` (loaded live and inspected directly, not assumed).

**New files** (all additive — no existing module's logic was replaced):

| File | Purpose |
|---|---|
| `agent_core/daily_reporting/opening_balances.py` | Section 2 — MD-only opening balance store, audit history, overwrite protection |
| `agent_core/daily_reporting/report_store.py` | Persisted daily report snapshots (idempotent upsert), `today_ist()` |
| `agent_core/daily_reporting/config_store.py` | Section 7/9 — scheduler/delivery configuration, MD-only |
| `agent_core/daily_reporting/delivery_log.py` | Section 7/10 — delivery history + idempotency keying |
| `agent_core/daily_reporting/report_engine.py` | Sections 3-5 — the real calculation engine |
| `agent_core/daily_reporting/pdf_report.py` | Section 6 — PDF generation, subclasses `PermaweldPDFGenerator` |
| `fastapi_service/services/daily_report_service.py` | Orchestration: freshness + Kill Switch + config gating + delivery |
| `fastapi_service/routers/daily_report.py` | REST API, MD-only throughout |
| `server/src/routes/dailyReport.routes.ts` | Express proxy, MD-only |
| `server/src/services/dailyReportScheduler.ts` | Isolated scheduler (5-minute tick, checks configured send time) |
| `next-app/types/daily-report.ts`, `lib/api/daily-report.ts`, `hooks/use-daily-report.ts`, `app/(dashboard)/daily-report/page.tsx` | Frontend |
| `tests/test_phase57_daily_business_reporting.py`, `server/tests/routes.dailyReport.test.ts`, `server/tests/services.dailyReportScheduler.test.ts`, `next-app/tests/daily-report-page.test.tsx` | New tests |

**Existing files touched** (minimal, each documented in §9):

- `utils/pdf_generator.py`: **untouched** — `pdf_report.py` only imports
  and subclasses it.
- `fastapi_service/main.py`, `server/src/app.ts`, `server/src/index.ts`,
  `next-app/components/layout/nav-config.ts`: one import + one
  registration line each, mirroring every other router/scheduler/nav-item
  addition in this codebase.
- `fastapi_service/requirements.txt`: added `pypdf==6.19.0` (PDF-content
  verification, used by both this phase's own tests and available for
  future report tooling — `reportlab` itself was already installed and
  already used by `utils/pdf_generator.py`/`report_sender.py`, just not
  listed in this already-incomplete requirements file; not touched
  further, out of scope).
- `server/src/middleware/errorHandler.ts`: a genuine, pre-existing bug fix
  (§9.1) — required for Section 2's overwrite-protection to actually work
  end-to-end.

**Explicitly reused, never duplicated**: `utils.outstanding_loader`,
`utils.sales_loader`, `utils.stock_loader` (all three loaders, unmodified),
`report_sender.send_email_with_pdf` (existing Gmail-SMTP sender),
`utils.whatsapp_sender.send_whatsapp` (existing Twilio WhatsApp Business
API sender), `agent_core.operations.kill_switch.get_kill_switch()`,
`agent_core.approval.approval_rules.APPROVER_ROLES`, the existing
`schedulerLock.ts` PID lock, and the existing isolated-scheduler pattern.
No new PDF library, no new email/WhatsApp library, no second scheduler
framework, no new database.

## 3. Actual Calculation Formulas and Accounting Assumptions

**Read directly from the real data before designing anything**:
`outstanding_data.xlsx` and `stock_data.xlsx` are periodically re-exported
*snapshots* (confirmed in `DATA_FRESHNESS_MATRIX.md` and Phase 55's own
report) — there is **no separate, dated, per-transaction "payments
received" ledger, no "credit note" data source, and no per-day "inward
stock" transaction log anywhere in this codebase.** A literal
`Opening + Invoices + Debits − Payments − Credits = Closing` formula built
from independently-sourced components is **not constructible from real
data today** — building one anyway would mean inventing figures, which
every section of this phase's own instructions explicitly forbids.

**What is actually computed, and from what real source, per report**:

| Figure | Formula / Source | Honesty label |
|---|---|---|
| Opening outstanding/stock | The prior day's real persisted closing (or the Section 2 MD-entered initial balance if none exists yet) | Real, MD-verified |
| Closing outstanding | `sum(total_outstanding)` from the real, current `outstanding_data.xlsx` via `utils.outstanding_loader.load_outstanding()` | Real, current as of last successful refresh |
| Closing stock | `sum(current_stock)` from the real, current `stock_data.xlsx` via `utils.stock_loader.load_stock_data()` | Real, current |
| Today's invoices | Real, date-filtered rows (`date == report_date`) from `utils.sales_loader`, summed on `gross_total` | Real, independently verifiable |
| Today's dispatch | Real, date-filtered rows (`inv_date == report_date`) from `utils.stock_loader.get_dispatch_df()` — real customer/product/qty/reference/location per row | Real, independently verifiable |
| Implied payments/adjustments | `closing − opening − today's invoices` | **Labeled residual, explicitly marked "not independently verified"** — never presented as a sourced figure |
| Implied inward | `closing − opening + today's dispatch` | **Labeled residual, same explicit disclosure** |
| Customer-wise closing + ageing | Real `client_name`/aging-bucket columns from `outstanding_data.xlsx` | Real, or `NOT_AVAILABLE` if the source lacks a reliable column (never fabricated) |
| Low/negative stock | `current_stock <= configured_threshold` / `< 0`, per product | Real, threshold is MD-configurable (default 10 units) |

Every "not independently verifiable" or "not available" case is stated
**in the figure itself** (`"NOT_AVAILABLE"`) and **in the exceptions
list** — never silently rendered as zero. A reload that produces zero
records where real records previously existed is treated as a load
failure (`NOT_AVAILABLE`), not a real business event — reusing Phase 55's
own established malformation rule.

Duplicate-transaction prevention for invoices is inherited unmodified
from `utils.sales_loader`'s own existing voucher-deduplication logic
(`seen_vchs` — verified by reading that code, not re-implemented).

## 4. Opening Data Setup Instructions

1. Navigate to **Daily Business Report** (MD-only nav item) →
   **Opening Balance Setup** → **Set Up Opening Balance**.
2. Enter the real, verified effective date, total outstanding, and a
   real source description (e.g. "Tally export 2026-09-28", "manual
   physical stock count") — the source field is required and rejected if
   blank.
3. Check "I have personally verified these figures" only when true — an
   unverified record is still saved (so nothing is lost) but the whole
   system honestly reports `opening_setup_verified: false` and refuses to
   send a live report until it is verified.
4. **Overwrite protection**: once a record is marked verified, resubmitting
   requires an explicit "I understand this replaces the existing..."
   confirmation checkbox — verified live (§9) to correctly return a real
   HTTP 409 and refuse the change until confirmed.
5. Every submission — the first and every correction — is appended to a
   permanent, visible audit history (who, when, what changed, from what
   to what) shown on the same card.

Customer-wise and product-wise opening breakdowns can be supplied via the
same API (`outstanding_by_customer`/`stock_by_product` dicts) — the
current UI form captures the total; per-customer/per-product entry via
the UI is a disclosed limitation (§10).

## 5. Daily Schedule and Configuration

- **Default**: disabled, 09:00, Asia/Kolkata, no recipients (Section 10's
  "keep live delivery disabled by default" and Section 8's "never
  hardcode Sir's email").
- The Express scheduler (`dailyReportScheduler.ts`) ticks every 5 minutes
  and asks FastAPI "is it time yet, per the real configured send_time and
  timezone" — real Asia/Kolkata time is computed via a fixed UTC+5:30
  offset (India has one timezone, no DST), never host-local time. This
  design was chosen (over registering one dynamic cron expression)
  specifically because the send time is MD-configurable at runtime;
  node-cron has no built-in "reschedule" primitive, and re-registering a
  new cron job on every config change would risk duplicate/orphaned
  timers. The real idempotency guarantee lives server-side (the delivery
  log), so a missed tick, a restart, or overlapping ticks can never cause
  a duplicate send — verified directly (§9).
- Configurable via the UI: enabled toggle, send time, recipient email(s),
  WhatsApp toggle + recipient, low-stock threshold.
- The scheduler is started inside the exact same
  `if (acquireSchedulerLock())` block in `index.ts` as every other job —
  confirmed in the real server startup log (§9): "Daily report scheduler
  started... — isolated from other schedulers."

## 6. PDF Report Contents

Generated by `DailyBusinessReportPDF` (subclasses `PermaweldPDFGenerator`,
reuses its real header/section/metrics/table/footer primitives). Real,
live-verified output (§9): **6 real pages** for a representative report.

- **A. Executive summary**: title, report date + generation time (Asia/
  Kolkata), data-freshness note, opening/closing outstanding, today's
  invoices, implied payments/adjustments, opening/closing stock, today's
  dispatch totals, low/negative stock counts — with an explicit banner
  when opening balances are not yet verified.
- **B. Outstanding**: customer-wise table (closing balance, ageing
  category, due date), real ageing-bucket summary, or an honest
  "NOT AVAILABLE" notice when the source lacks reliable ageing columns.
- **C. Inventory & dispatch**: negative/low-stock alert tables, real
  dispatch line items (date, customer, product, qty, unit, reference,
  location).
- **D. Exceptions**: every real exception string, or an explicit "no
  exceptions" statement when genuinely none exist.
- Page numbers on every page (a canvas callback — none of the
  pre-existing report methods in `PermaweldPDFGenerator` had this; added
  additively, no existing method touched). INR formatting throughout.

## 7. Email and WhatsApp Integration Status

**Email — verified operational infrastructure, real credentials present**:
`report_sender.send_email_with_pdf()` (Gmail SMTP) is reused unmodified.
`GMAIL_USER`/`GMAIL_APP_PASSWORD` are present in the real `.env` (checked
for presence only — values never read or logged by this phase's code or
by this investigation). **No real email was sent at any point during
this phase's implementation or testing** — every test mocks
`_send_email`/`send_email_with_pdf`; the one live end-to-end verification
call (§9) hit a config-disabled `SKIPPED` path before reaching the real
sender.

**WhatsApp — official Business API only, credentials present, never
live-tested**: `utils.whatsapp_sender.send_whatsapp()` (Twilio WhatsApp
Business API — confirmed to be the *official* API, not browser
automation, by reading the module directly) is reused unmodified.
`TWILIO_ACCOUNT_SID`/`TWILIO_AUTH_TOKEN`/`TWILIO_WHATSAPP_FROM`/
`WHATSAPP_TO` are all present in `.env`. **Whether this is a verified
production WhatsApp Business number or Twilio's shared sandbox number was
not independently confirmed** — doing so would require an actual test
send, which Section 10/11 explicitly forbid during implementation. This
is disclosed, not claimed operational.

**Neither channel was exercised with a real, live send anywhere in this
phase.** `whatsapp_enabled` defaults to `false` in configuration
independently of whether Twilio credentials exist — a real MD action is
required to turn it on.

## 8. Security, RBAC and Kill Switch Behavior

- **RBAC**: every one of the 9 new FastAPI endpoints and every one of the
  9 new Express endpoints is MD-only — verified live (§9: a real desk1
  JWT got a real 403) and by 11 Express route tests + role checks inside
  every `agent_core.daily_reporting.*` store (defense in depth, the same
  `APPROVER_ROLES` gate every other MD-only write in this codebase uses).
- **Kill Switch**: `send_daily_report()` checks
  `agent_core.operations.kill_switch.get_kill_switch().is_active` first,
  before any computation or send attempt — verified by a dedicated test
  (`test_send_is_skipped_when_kill_switch_is_active_never_bypassed`,
  asserting the real send function was never even called).
- **Approval Engine**: deliberately **not** routed through
  `agent_core/approval/*` — mirrors the exact, already-documented Phase 12
  decision for the existing manual daily-briefing send
  (`fastapi_service/routers/notifications.py`'s own docstring: "the
  Approval Engine has no real production caller anywhere in this
  codebase... an unnecessary integration risk"). Phase 57 uses the same,
  already-proven safety combination instead: MD-only RBAC + Kill Switch +
  an explicit, always-required recipient list for any test send.
- **Audit logging**: every opening-balance write and every config change
  is appended to its own record's permanent `history` — visible via the
  API and the UI, never overwritten.
- **No secret exposure**: `send_email_with_pdf`/`send_whatsapp` credentials
  are read only from `.env` (existing convention, unchanged); no new log
  line in this phase's code prints a credential, a recipient list, or PDF
  content; `errorHandler.ts`'s existing "never log the raw error object"
  guarantee (Phase 43) is unaffected by this phase's fix (verified — the
  pre-existing secret-redaction test still passes unchanged).

## 9. Tests, TypeScript, Lint and Build Results

**Live, real end-to-end verification** (both backend services restarted
mid-phase to load the new code, confirmed clean startup with zero import
errors):

| Live check | Result |
|---|---|
| `GET /api/daily-report/status` (MD) | 200, real figures (closing outstanding ₹1,75,34,732.53, 75 real customers) |
| `GET /api/daily-report/pdf` (MD) | 200, real 6-page, 309KB PDF (`file` confirmed "PDF document, version 1.4, 6 page(s)") |
| `GET /api/daily-report/status` (desk1) | 403 |
| `POST /api/daily-report/opening-balances` (first time) | 200, real record created |
| Same, again, no `confirm_overwrite` | **409** with a real, human-readable detail message |
| Same, with `confirm_overwrite: true` | 200, recorded as a real "correction" with full history |
| `POST /api/daily-report/send` (reporting disabled) | `{"status":"skipped","reason":"Daily reporting is disabled in configuration."}` — **no real email/WhatsApp attempted** |
| Express startup log | All 6 schedulers listed, including "Daily report scheduler started... isolated from other schedulers" |

### 9.1 A genuine pre-existing defect found and fixed

**Symptom**: the live 409-overwrite-protection check above initially
returned **500**, not 409.
**Root cause**: `server/src/middleware/errorHandler.ts` unconditionally
returned 500 for every error passed to `next(err)`, regardless of the
real status FastAPI had already returned (confirmed via `grep`: every
route in this codebase, including the pre-existing Phase 36A
recommendation-outcome 409 flow, uses this same `catch (err) { next(err); }`
pattern). This was invisible until now because the one existing test
asserting 409-handling only ever mocked the API client directly, never
exercising the real Express error path.
**File**: `server/src/middleware/errorHandler.ts`.
**Minimal change**: forward a real 4xx (`err.response.status` 400-499)
and its FastAPI `detail`/`error` body verbatim; a 5xx or a non-axios
error still falls through to the original 500 path, unchanged.
**Regression test**: `server/tests/middleware.errorHandler.test.ts` — 3
pre-existing tests still pass unmodified, 5 new tests added (real 409/403
forwarding, no-detail fallback, 5xx never mis-forwarded, a real
ECONNREFUSED-style error still falls through to 500).
**Impact**: every existing MD-only endpoint that relies on a real 4xx
reaching the frontend (RBAC 403s, validation 400s, the pre-existing
recommendation-outcome 409) now actually works end-to-end — not just
Phase 57's own opening-balance protection.

### 9.2 Test suites

| Suite | Tests | Result |
|---|---|---|
| `tests/test_phase57_daily_business_reporting.py` (new) | 42 | OK |
| `tests/test_phase56_cache_consistency.py`, `test_phase55_continuous_data_ingestion.py` (re-run, unchanged) | 49 | OK |
| `tests/test_phase33_customer_identity_population.py`, `test_outstanding_fix.py`, `test_smart_phase4_stock_intelligence.py` | 59 | OK |
| **Combined Python (targeted, well-justified set)** | **150** | **OK** |
| `server/tests/routes.dailyReport.test.ts` (new) | 11 | OK |
| `server/tests/services.dailyReportScheduler.test.ts` (new) | 7 | OK |
| `server/tests/middleware.errorHandler.test.ts` (3 pre-existing + 5 new) | 8 | OK |
| **Full Express suite** | **215/215** | OK |
| `next-app/tests/daily-report-page.test.tsx` (new) | 10 | OK |
| **Full frontend suite** | **605/605** | OK (one transient CPU-contention timeout on an unrelated, untouched Phase 54 test occurred under full-parallel load — confirmed a pre-existing flake class by isolated re-run and a clean `--no-file-parallelism` re-run, not a regression) |

`next-app` `tsc --noEmit`: clean. `next-app` `eslint .`: clean, 0
warnings. `next-app` `next build`: succeeded, all 55 routes including
`/daily-report`. `server` `tsc --noEmit`: clean.

### 9.3 Data integrity

All 5 authoritative source file hashes and the customer identity store's
real counts (708 canonical customers, 108 pending reviews) were captured
before this phase's work and re-confirmed byte-identical/count-identical
after every test run and every live HTTP call:

| File | Hash | Match |
|---|---|---|
| `sales_data.xlsx` | `2ec2231172aee0ee` | Unchanged |
| `billing_data.xlsx` | `ca06c5d88aed58cd` | Unchanged |
| `outstanding_data.xlsx` | `35b2933385090bcf` | Unchanged |
| `stock_data.xlsx` | `ac0ee4acf2d50142` | Unchanged |
| `quote_log.json` | `bc1c493d1c4e0372` | Unchanged |

No authoritative source file is ever written by any new code in this
phase — `report_engine.py`'s functions only read via the existing
loaders. The one new opening-balance test record created during live
verification (§9) was deliberately removed
(`data/daily_reporting/opening_balances.json` deleted) after confirming
the overwrite-protection flow, so the real store starts clean for actual
MD use.

## 10. Verified Implementation and Remaining Limitations

**Fully implemented, tested, and live-verified**: opening balance setup
with audit trail and overwrite protection; daily outstanding calculation
(real closing, real customer-wise, real today's-invoices, honestly-labeled
implied residual); daily stock calculation (real closing, real today's
dispatch, honestly-labeled implied inward, low/negative-stock alerts);
multi-page PDF generation with page numbers and INR formatting; the
MD-only configuration screen; the 5-minute-tick scheduler with
server-side idempotency; the Kill-Switch/enabled/freshness gating on
every real send path; the delivery log and its history UI; RBAC on every
endpoint; a genuine pre-existing Express bug found and fixed with a
regression test.

**Disclosed, not implemented / not verified**:

- **No true bill-wise ledger accounting.** As explained in §3, the
  authoritative data has no independent payments/credit-note/debit-note
  transaction source — this is a real property of the existing data, not
  a gap this phase could close without inventing figures. Implied
  residuals are clearly labeled as such everywhere they appear (API,
  PDF, UI).
- **No real email or WhatsApp send was ever performed**, live or in
  automated tests (Section 10/11's explicit requirement). Both channels'
  real sender functions are reused unmodified and exercised only via
  mocks; a real send requires an MD explicitly enabling reporting (or
  using the test-send button) after this phase.
- **WhatsApp's configured number was not verified as a real Business API
  production number** vs. a Twilio sandbox number — disclosed, not
  assumed either way.
- **Per-customer/per-product opening balance entry is API-complete but
  UI-simplified** — the current form captures the total figure; a full
  customer/product-wise entry grid was not built (out of this phase's
  reasonable scope; the API already accepts it for a future data-import
  path).
- **The Data Freshness check covers three sources** (`sales_data.xlsx`,
  `outstanding_data.xlsx`, `stock_data.xlsx`) — `billing_data.xlsx` is
  used by the legacy `smart_accounts.py`-adjacent P&L cache (Phase 56),
  not by this report's own calculation, so it was not added to this
  report's own freshness gate.

## 11. Final Verdict

Every implementation requirement was built directly in the existing
codebase (not merely planned), reusing existing loaders, PDF primitives,
email/WhatsApp senders, the Kill Switch, RBAC, and the existing scheduler
pattern throughout — no duplicate module, no second scheduler, no new
database. Calculation formulas are honest about what the real data
supports, distinguishing real figures from labeled residuals and from
`NOT_AVAILABLE`, never fabricating a number. Live delivery is disabled by
default and was never triggered for real during implementation or
testing. RBAC, the Kill Switch, and audit trails were verified both live
and in 42 new Python + 18 new Express + 10 new frontend tests (150 Python
+ 215 Express + 605 frontend tests passing overall), with a clean
`tsc`/`eslint`/production build. One genuine, previously-invisible
production defect (Express error-status flattening) was found while
verifying Section 2's own requirement and fixed with a regression test,
benefiting every existing MD-only endpoint in the app, not just this
phase's own feature. The disclosed limitations (§10) are real properties
of the existing data and of the "never send a real message during
implementation" safety rule — not omissions.

PHASE 57 PASS WITH LIMITATIONS
