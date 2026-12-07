# Permaweld AI — Tech Stack Inventory & Hostinger Hosting Requirements

**Compiled:** 2026-12-07 · **Method:** read-only inspection of this repo, `schtasks /query`,
`Get-NetTCPConnection`, `Get-CimInstance Win32_Process`, `du`.
**Branch:** `feat/dashboard-3d-redesign` @ `3ed424f`
**Machine inspected:** `LAPTOP-P73K6IE5`, Windows 11, 8 cores, 7.7 GB RAM.

Anything I could not verify from the repo or a live command is marked **UNVERIFIED**.
No secret values appear anywhere in this document — environment variables are listed by
**name only**, each tagged `secret` or `config`.

---

# PART A — TECH STACK

## A.1 Architecture overview

Three application services plus TallyPrime, all currently on one Windows PC.

```
                          ┌──────────────────────────────────────┐
   Browser (staff)        │  cloudflared QUICK TUNNEL            │
        │                 │  *.trycloudflare.com  (random host)  │
        │  HTTPS          │  running since 2026-12-02, PID 7764  │
        └────────────────▶│  --url http://127.0.0.1:3000         │
                          └──────────────────┬───────────────────┘
                                             │
                          ┌──────────────────▼───────────────────┐
                          │  Next.js 16.3.4  ·  :3000  (::)      │
                          │  `next start` (prebuilt .next/)      │
                          │  Task: PermaweldNextApp (at logon)   │
                          │  rewrites /api/* ──────────┐         │
                          └────────────────────────────┼─────────┘
                                                       │ same-origin proxy
                          ┌────────────────────────────▼─────────┐
                          │  Express 4.21  ·  :4000 (127.0.0.1)  │
                          │  node dist/index.js  (CommonJS, TS)  │
                          │  Task: PermaweldExpress (at logon)   │
                          │  • JWT auth + OTP + trusted device   │
                          │  • RBAC, rate limits, CSRF, helmet   │
                          │  • 14 node-cron schedulers           │
                          └────────────────────────────┬─────────┘
                                                       │ axios (pyClient)
                          ┌────────────────────────────▼─────────┐
                          │  FastAPI / uvicorn · :8000 (127.0.0.1)│
                          │  python -m uvicorn main:app          │
                          │  cwd MUST be fastapi_service/        │
                          │  Task: PermaweldFastAPI (at logon)   │
                          │  57 routers → agent_core/ (43 pkgs)  │
                          └───┬──────────┬──────────┬────────────┘
                              │          │          │
             XML over HTTP    │          │          │  HTTPS
                              ▼          ▼          ▼
                  ┌─────────────────┐ ┌────────┐ ┌──────────────────┐
                  │ TallyPrime      │ │ Local  │ │ api.anthropic    │
                  │ :9000 (0.0.0.0) │ │ data/  │ │ api.sarvam.ai    │
                  │ Windows only    │ │ DuckDB │ │ Gmail SMTP       │
                  │                 │ │ Chroma │ │ Google APIs      │
                  └─────────────────┘ └────────┘ └──────────────────┘
```

| Service | Port | Bind | How it starts | Status now |
|---|---|---|---|---|
| Next.js frontend | 3000 | `::` (all interfaces) | Task `PermaweldNextApp` → `task_launch_nextapp.bat`, trigger **at user logon** | Running |
| Express gateway | 4000 | `127.0.0.1` only | Task `PermaweldExpress` → `task_launch_express.bat`, at logon | Running |
| FastAPI backend | 8000 | `127.0.0.1` only | Task `PermaweldFastAPI` → `task_launch_fastapi.bat`, at logon | Running |
| TallyPrime | 9000 | `0.0.0.0` (**all interfaces**) | Manual (desktop app) | Running |
| cloudflared | — | outbound | Manual, PID 7764 since 2026-12-02 | Running |

**Call path:** browser → Next.js `/api/*` rewrite → Express `:4000` → `pyClient` axios → FastAPI
`:8000` → `agent_core` → Tally XML / DuckDB / Claude. The frontend never calls FastAPI directly;
Express is the only authenticated edge.

> **Finding — Express runs without `NODE_ENV=production`.** `task_launch_express.bat` deliberately
> omits it (comment says the TLS cutover hasn't been approved). `env.isProd` is therefore `false`,
> which turns **off the `Secure` flag on both auth cookies** (`server/src/routes/auth.routes.ts:42,48`)
> and skips the production CORS guard (`app.ts:105`). See §A.9 and Risk 1.

## A.2 Frontend — `next-app/`

| Item | Version / value |
|---|---|
| Next.js | **16.3.4** (App Router, Turbopack root pinned) |
| React / React DOM | **19.2.8** |
| TypeScript | ^5 |
| Tailwind CSS | **v4** via `@tailwindcss/postcss` |
| State | `zustand` ^5.0.15 (auth store, **in-memory only — no localStorage persistence**) |
| Server state | `@tanstack/react-query` ^5.102.8 |
| UI primitives | Radix UI — avatar, dialog, dropdown-menu, label, scroll-area, select, separator, slot, switch, tabs, tooltip |
| Styling helpers | `class-variance-authority`, `clsx`, `tailwind-merge`, `next-themes` |
| Icons | `lucide-react` ^1.40.0 |
| Animation | `motion` ^14.9.0 |
| Charts | `recharts` ^3.10.1 |
| Forms / validation | `react-hook-form` ^7.87.0 + `zod` ^4.5.4 + `@hookform/resolvers` |
| **3D** | **None.** No `three`, `@react-three/*`, or `spline` dependency. The "3D" look is CSS + `motion` only. |
| Fonts | **Self-hosted** via `next/font/local`: Inter, Manrope, Plus Jakarta Sans (`next-app/app/fonts/`). Switched off `next/font/google` on 2026-12-04 because the Turbopack build needs live network access. |
| Build / output | `next build` → `.next/` (default server output, **not** `standalone`, **not** `export`). Served by `next start`. |
| Tests | `vitest` ^4.1.11 + jsdom + Testing Library; `@playwright/test` present |

**Build artefact size: `next-app/.next` = 5,640 MB.** That is by far the largest thing in the repo
(see §A.6) and matters for VPS disk sizing.

## A.3 Gateway — `server/` (Express / Node)

| Item | Value |
|---|---|
| Node | **v24.18.0** (local); `@types/node` ^22 |
| Language | TypeScript ^5.7.3, `"type": "commonjs"`, built with `tsc -p .` → `server/dist/` |
| Framework | `express` ^4.21.2 |
| Security middleware | `helmet` ^8, `cors` ^2.8.5, `cookie-parser`, custom `middleware/csrf.ts` |
| Auth | `jsonwebtoken` ^9.0.2 + `bcrypt` ^5.1.1 |
| Validation | `zod` ^3.24.1 via `middleware/validate.ts` |
| Scheduling | `node-cron` ^4.5.0 |
| HTTP to FastAPI | `axios` ^1.7.9 (`services/pyClient.ts`) |
| Uploads | `multer` ^2.2.0, `form-data` ^4.0.5 |
| Rate limiting | `express-rate-limit` ^7.5.0 |
| Tests | `vitest` + `supertest`, **85 test files** |

### Auth / session method

JWT, with tokens minted in `server/src/auth/jwt.ts`:

| Token | Lifetime | Carrier |
|---|---|---|
| Access token | **15m** | `Authorization: Bearer` (held in memory by zustand) |
| Refresh token | **7d** | httpOnly cookie, `sameSite: strict`, `secure: env.isProd` ⚠️, `maxAge` 7d |
| 2FA-pending token | 10m | purpose-scoped |
| Identity-pending token | 10m | purpose-scoped |
| **Trusted-device token** | **30d** | httpOnly cookie, `maxAge` 30d |
| Password-reset token | 10m | purpose-scoped |

### OTP login flow

`server/src/routes/auth.routes.ts`:
`POST /login` → (optional) `POST /choose-person` → `POST /verify-code` → session.
Supporting: `POST /resend-code`, `POST /reset-password`, `POST /refresh`,
`POST /logout` (CSRF-protected), `POST /recovery-codes/generate` (`md` only).

Mode is driven by `LOGIN_EMAIL_CODE_MODE`, `LOGIN_EMAIL_CODE_ENFORCED_EMAILS` and
`LOGIN_CODE_ALLOWED_RECIPIENTS`. Trusted-device expiry is `LOGIN_TRUSTED_DEVICE_EXPIRY`.

### Permissions matrix

Five roles: `md`, `desk1` (Sales), `desk2` (Tender), `desk3` (Outstanding), `desk4` (Stock).
Enforced by `requireAuth` / `requireRole(...)` in `server/src/middleware/auth.ts`;
the frontend mirror lives in `next-app/lib/domain/roles.ts` and
`next-app/lib/voice/voice-permissions.ts`. Role homes: md→`/dashboard`, desk1→`/sales`,
desk2→`/tender`, desk3→`/outstanding`, desk4→`/stock`.

Note `auth.ts:146` records that `requireRole(...)` alone only proves the caller holds *some* desk
role — per-route ownership checks exist on top of it.

### Rate limiting

- Global: **120 requests / 60s** on `/api` (`app.ts:132`)
- Login: **5 attempts / 15 min** on `/api/auth/login` (`app.ts:135`)

### Live-send gate

`server/src/services/liveSendGate.ts` mirrors `agent_core/notifications/live_send_gate.py`.
Two env vars — `LIVE_SEND_ENABLED` (default `false`) and `LIVE_SEND_ALLOWED_RECIPIENTS` — form an
allow-list; nothing is emailed to an address outside it. The Express copy is explicitly a **UI hint
only**; the authoritative gate is `report_sender.send_email_with_pdf()` on the Python side.
`LOGIN_CODE_ALLOWED_RECIPIENTS` is a separate, wider list for OTP codes only (added 2026-12-04 so
staff could receive login codes without being added to the general send list).

## A.4 Backend — FastAPI / Python

| Item | Value |
|---|---|
| Python | **3.14.6** (venv at `.venv/`) |
| Server | `uvicorn main:app --host 127.0.0.1 --port 8000`, **cwd must be `fastapi_service/`** |
| LLM SDK | `anthropic` 0.120.2 |
| Data | `pandas` 2.0.3, `openpyxl` 3.1.2, **`duckdb` 2.0.0** |
| Vector store | `chromadb` 0.4.22 |
| PDF | `reportlab` 4.1.0, `pypdf` 6.19.0 |
| Google | `google-auth` 2.59.1, `google-auth-oauthlib` 1.5.0, `google-api-python-client` 2.201.0 |
| Misc | `requests` 2.31.0, `python-dotenv` 1.0.0, `schedule` 1.2.1, **`filelock` 3.32.2** (cross-process lock on the Tally JSON store — fixes a reproduced data-loss bug) |

**57 routers** in `fastapi_service/routers/` including `accounts`, `ai_chat`, `analytics`,
`audit_log`, `tally`, `tally_connect`, `outstanding_intelligence`, `stock_intelligence`,
`voice_tts`, `whatsapp_cloud`, `gmail`, `backup`, `health`.

**43 packages** under `agent_core/`, notably:
`llm/` (Claude client, tools, masking, system prompt, telemetry),
`analytics_store/` (DuckDB build, views, SQL tool, eval runner),
`tally_history/` (ingestion, store, snapshot manifests, balance-sheet totals, quarantine),
`approval/` + `approvals/` + `actions/` (safe-action executor, kill switch),
`agents/`, `alerts/`, `automation/`, `daily_reporting/`, `customer_identity/`,
`outstanding_intelligence/`, `collection_intelligence/`, `pattern_intelligence/`,
`integrations/` (audit log, Sarvam TTS), `notifications/`, `portal/`, `memory/`.

### PermaBot — guarded text-to-SQL

`agent_core/analytics_store/sql_tool.py`, **six independent layers**:

1. DuckDB connection opened `read_only=True` — the engine itself refuses writes
2. `SET enable_external_access=false` — no file/network reads from SQL
3. DuckDB's own parser via `json_serialize_sql()` rejects every non-`SELECT` statement
4. Parse-tree walk: `BASE_TABLE` references checked against a table allow-list
5. Same walk rejects any `TABLE_FUNCTION` node (blocks `read_csv`, `read_parquet`, etc.)
6. `MAX_ROWS = 500` hard truncation + `TIMEOUT_SECONDS = 20.0` on a worker thread

Every query is logged to `data/analytics_store/sql_query_log.jsonl`.
Alongside it, `tool_query_metric()` (`agent_core/llm/tools.py:1385`) serves fixed, precomputed
metrics without SQL.

**Model config** (`agent_core/llm/config.py`): `claude-sonnet-5`, `max_tokens` 2500,
`max_tool_calls` 12, timeout 30s, 2 retries. The API key is read from the environment on **every**
call — never cached at import, never logged.

### PII masking

`agent_core/llm/masking.py` — applied immediately before any text leaves the app for Claude, and
reversed on the structured fields that come back. Masks **customer/supplier names, emails, phones,
GSTIN, PAN, IFSC, bank account numbers**. Four mechanisms applied most-specific-first; name matching
runs against the real canonical identity store (`agent_core/customer_identity/store`), which covers
both sides of a Tally ledger.

Two callers: `rfq_agent.extract_rfq_text()` (one-shot) and `llm/client.run_chat()` +
`llm/service.ask_business_question()` (multi-turn, with a per-conversation `MaskingSession` so one
real party keeps one stable token across turns).

**Explicitly out of scope:** Path C, vision/OCR document extraction — a text masker cannot redact a
scanned letterhead or signature.

## A.5 AI & external services — what leaves the machine

| Service | Endpoint | Used by | Data that leaves |
|---|---|---|---|
| **Anthropic Claude** (`claude-sonnet-5`) | `api.anthropic.com` | PermaBot chat/voice, RFQ extraction, several legacy helpers via `utils/ai_helper.ask_claude()` | Business questions, tool results and figures — **with names/emails/phones/GSTIN/PAN/IFSC/bank numbers masked** (§A.4). Amounts, dates, quantities and product names are **not** masked. |
| **Sarvam AI TTS** | `api.sarvam.ai/text-to-speech` and `/stream` | `agent_core/integrations/sarvam_tts_client.py`, `routers/voice_tts.py` | The **answer text** to be spoken aloud. Not separately masked at this boundary — **UNVERIFIED** whether it receives already-unmasked real names. |
| **Speech-to-text** | Browser Web Speech API | `next-app/hooks/use-voice-conversation.ts`, `use-voice-commands.ts` | In Chrome this sends **microphone audio to Google's servers**. No Google STT API key in this repo — it's the browser's own service. |
| **Gmail SMTP** | `smtp.gmail.com` via `smtplib` | `report_sender.py` | Daily report PDFs, alert emails, OTP login codes. Gated by `LIVE_SEND_ENABLED` + allow-lists. |
| **Google APIs** | `www.googleapis.com` | `agents/gmail_agent.py`, `routers/gmail.py` | OAuth'd Gmail reads — fetching Manju's daily stock/dispatch Excel report. |
| **Green API** (WhatsApp) | `api.green-api.com` | WhatsApp integration | **UNVERIFIED** whether currently active; credentials present. |
| **Twilio** | `api.twilio.com` | WhatsApp/SMS | **UNVERIFIED** whether currently active. |
| **Meta Graph** | `graph.facebook.com` | `agent_core/whatsapp_cloud/` | WhatsApp Cloud API. **UNVERIFIED** if active. |
| **CallMeBot** | `api.callmebot.com` | legacy WhatsApp helper | Likely legacy. **UNVERIFIED**. |
| **Cloudflare** | `*.trycloudflare.com` | quick tunnel | **All frontend traffic**, including login POSTs. |

## A.6 Data layer

Repo total: **9,342 MB**. Breakdown:

| Path | Size | What it is | Backed up? |
|---|---:|---|---|
| `next-app/.next` | **5,640 MB** | Next.js build output | No (rebuildable) |
| `.venv` | 867 MB | Python virtualenv | No (rebuildable) |
| `next-app/node_modules` | 648 MB | npm deps | No (rebuildable) |
| **`data/`** | **811 MB** | all live stores — see below | Partly |
| `backups/` | 470 MB | local backup zips | n/a |
| `server/` | 91 MB | gateway + node_modules | No (rebuildable) |
| `tests/` | 13 MB | 215 Python test files | git |
| `reference/`, `logs/`, `agent_core/` | 12 / 12 / 7 MB | docs, logs, code | git (code/docs) |

### Inside `data/` (811 MB)

| Path | Size | Notes |
|---|---:|---|
| `data/_backup_before_system_test` | 332 MB | **stale ad-hoc snapshot** |
| `data/tally_history/` | 130 MB | append-only Tally snapshot store + snapshot manifests + `balance_sheet_totals.json` |
| `data/quotations/` | 118 MB | quote log + **28 generated PDFs** |
| `data/analytics_store/` | 88 MB | **`analytics.duckdb` = 14 MB** + `sql_query_log.jsonl` + rebuild artefacts |
| `data/_backup_before_master_resync` | 67 MB | stale ad-hoc snapshot |
| `data/_backup_before_company2_ingest` | 25 MB | stale ad-hoc snapshot |
| `data/_backup_before_company_fix` | 20 MB | stale ad-hoc snapshot |
| `data/diagnostics/` | 15 MB | |
| `data/customer_identity/` | 13 MB | canonical identity store (drives masking) |
| `data/stock_manager_reports/` | 3 MB | **Manju's daily Excel reports**, `raw/YYYY-MM-DD.xlsx` |
| `data/agent_reports/` | 2 MB | incl. `automation_kill_switch.json` |
| `data/audit_log/audit_log.jsonl` | **142,844 bytes, 351 entries** | hash-chained (§A.9) |
| `data/automation_config/` | <1 MB | `schedule_overrides.json`, per-job enable flags |
| `data/outstanding_intelligence/` | <1 MB | headline-source setting (new, 2026-12-07) |
| `data/incoming/stock_manager/` | <1 MB | inbound Excel landing zone |
| many small JSON stores | <1 MB each | `tenders.json`, `sales_invoices.json`, `stock_transactions.json`, `quote_counter.json`, `sync_status.json`, `tally_config.json`, `stock_mapping.json`, `tender_mapping.json`, … |

**~444 MB of `data/` is stale `_backup_before_*` snapshots** that could be archived before migration.

### Other stores outside `data/`

| Path | Size | Notes |
|---|---:|---|
| `permaweld.db` | 1 MB | legacy SQLite |
| `users.json` | 1 MB | accounts + bcrypt hashes |
| `rag/chroma/`, `rag/chromadb/`, `rag/chroma_db/` | 2 MB total | **three** Chroma sqlite3 stores — likely duplicates/legacy. **UNVERIFIED** which is live. |
| `private_docs/` | 1 MB | quotation format PDF, phase reports, QA backups, `real_data_test_fixtures.json` |
| `tokens/`, `token.json`, `credentials.json` | small | Google OAuth material — **secrets** |
| `login_bypass_codes.json`, `recovery_codes.json`, `otp_codes.json`, `login_history.json` | small | auth material |

### Remaining Excel/CSV (post-Task-2 cleanup)

Only these remain outside archives:

| File | Purpose |
|---|---|
| `data/desk2_tender/tender_data.xlsx` | desk2 tender register (kept deliberately) |
| `data/desk2_tender/tender_data2024-25.xlsx` | prior-FY tender register |
| `data/stock/stock_entries.xlsx` | desk4 manual stock entries (kept deliberately) |
| `data/stock_manager_reports/raw/*.xlsx` | **Manju's daily report** — an allowed source |
| `data/incoming/stock_manager/*.xlsx` | inbound copies of the same |

The archived Tally-duplicate workbooks are at `C:\Users\rajpu\Desktop\permaweld_excel_archive\2026-12-06\`
(see `reference/EXCEL_REMOVAL_INVENTORY.md`).

### Backups

`backup_system.py`, run by Task **`PermaweldDailyBackup` at 23:00 daily**.
Last scheduled run **2026-12-06 23:00:01, result 0**. Writes a verified zip to:

- primary `backups/` (same C: volume as the source)
- secondary `D:\PermaweldBackups` — **confirmed present and receiving copies**

Retention 30 days. Latest zip ≈ 3.6 MB, 63 files.

> **Finding — 5 of the 10 `BACKUP_FILES` entries no longer exist.** `sales_data.xlsx`,
> `billing_data.xlsx`, `outstanding_data.xlsx`, `stock_data.xlsx` and `finance_data.xlsx` were
> archived in the Task-2 Excel removal. The backup logs this as "8 skipped (not found)" and still
> reports success, so it is not failing — but the list is stale and should be pruned.

> **Finding — no offsite backup.** C: and D: are both in the same physical machine. A theft, fire or
> ransomware event loses both copies.

## A.7 Tally integration

- **Transport:** XML over HTTP POST to `http://localhost:9000`, 15s timeout.
  URL resolved by `utils/tally_xml_utils.get_url()` from `data/tally_config.json`
  (`{"host": "localhost", "port": 9000}`), overridable by `TALLY_HOST` / `TALLY_PORT`.
- **Single chokepoint:** `tally_mcp._post_xml()` stamps every request with `<SVCURRENTCOMPANY>`
  via `utils/tally_company.inject_current_company()`, so company targeting cannot drift between
  the two connector modules.
- **Companies:** one Tally company **per financial year**, listed in `TALLY_COMPANIES`.
  Current book is the last entry — live now: `Permaweld Private Limited 2026-27`.
  `verify_target_company` / `get_target_companies` are used across
  `tally_history/{ingestion,master_sync,bills_current,balance_sheet_totals,cross_company_dedup,quarantine}.py`,
  `stock_intelligence/tally_stock_reconciliation.py`, `data_accuracy/service.py`.
- **Reader functions** (`tally_mcp.py`): `get_sales_register`, `get_outstanding_bills`,
  `get_stock_summary`, `get_purchase_register`, `get_ledger_balance`, `get_profit_loss`,
  `get_balance_sheet_group_totals`, `get_stock_summary_total_value`, `is_connected`.
- **Snapshot manifests** (`agent_core/tally_history/snapshot_manifest.py`): the store is
  append-only with dedup by stable key, so `ingested_at` is *not* refreshed on unchanged records.
  A per-run manifest of the keys returned is the only correct way to read the current position.
  Entity types: `outstanding`, `payable`, `stock`, `ledger_outstanding`. 30 manifests kept.
- **Concurrency:** `filelock` guards `append_records()` across processes.
- **Quarantine:** `agent_core/tally_history/quarantine.py` isolates bad records.

### Sync schedules (all from `server/src/config/scheduleConfig.ts`)

| Job | Cron | What it does |
|---|---|---|
| `tallyIngestion` | `45 10 * * *` | 10:45 daily — vouchers, bills, **balance-sheet group totals** |
| `stockMasterSync` | `30 10 * * *` | 10:30 daily |
| `masterDataSync` | `35 10 * * *` | 10:35 daily |
| `snapshot` | `0 7 * * *` | 07:00 daily snapshot |
| `dataIngestion` | `*/15 * * * *` | every 15 min |

All three Tally jobs have **startup catch-up** (`catchUpTallyIngestionIfNeeded`,
`catchUpStockMasterSyncIfNeeded`, `catchUpMasterDataSyncIfNeeded`) because node-cron does not
replay a tick missed while the process was down (confirmed live 2026-11-11).
Overrides live in `data/automation_config/schedule_overrides.json`.

### If Tally is closed

`is_connected()` returns false and every reader raises/returns empty. Downstream behaviour is
**fail-honest, not fail-silent**: Outstanding shows "Not available" with a reason rather than a
stale or substituted figure (owner rule from Task 2/3). The `PermaweldHealthCheck` monitor has a
`tally_company` probe that reports the connection state. Already-synced data in
`data/tally_history/` and the DuckDB store stays queryable, so PermaBot still answers from the last
sync — labelled with its sync date.

## A.8 Schedulers & background jobs

### Windows Scheduled Tasks (verified via `schtasks /query /xml`)

| Task | Trigger | Action | Status |
|---|---|---|---|
| `PermaweldFastAPI` | at logon (`LAPTOP-P73K6IE5\rajpu`) | `task_launch_fastapi.bat` | **Running** |
| `PermaweldExpress` | at logon | `task_launch_express.bat` | **Running** |
| `PermaweldNextApp` | at logon | `task_launch_nextapp.bat` | Ready (process currently started manually) |
| `PermaweldHealthCheck` | from 2026-10-01T00:04, **every 5 min** | `health_monitor.py` | Ready |
| `PermaweldDailyBackup` | daily **23:00** | `backup_system.py` | Ready; last run 2026-12-06 23:00:01, result 0 |
| `PermaweldTunnelDemoAutoStop` | one-shot 2026-11-23T22:10 | `C:\Users\rajpu\stop_tunnel_demo.bat` | Ready (expired; **did not stop the current tunnel**) |

All run as the interactive desktop user, **not** a service account — so everything dies at logoff.

### In-app node-cron schedulers (14, started in `server/src/index.ts` under a `schedulerLock`)

| Job key | Cron | Meaning |
|---|---|---|
| `core.dailyAlertCheck` | `0 9 * * *` | alerts 09:00 |
| `core.eveningSummary` | `0 18 * * *` | evening summary 18:00 |
| `core.autoStockReport` | `0 8 * * 1` | weekly stock, Mon 08:00 |
| `snapshot` | `0 7 * * *` | daily snapshot |
| `tallyIngestion` | `45 10 * * *` | Tally sync |
| `stockMasterSync` | `30 10 * * *` | stock master |
| `masterDataSync` | `35 10 * * *` | master data |
| `alertObservation` | `0 * * * *` | hourly |
| `quotationFollowup` | `0 * * * *` | hourly |
| `collectionFollowup` | `15 * * * *` | hourly at :15 |
| `morningBriefing` | `30 8 * * *` | 08:30 |
| `businessReportDigest` | `0 19 * * 1-6` | 19:00 Mon–Sat |
| `stockManagerEmailFetch` | `30 10 * * 1-6` | Manju's report, 10:30 Mon–Sat |
| `stockManagerEmailFetchRetry` | `30 12 * * 1-6` | retry 12:30 |
| `tenderDeadlineReminder` | `15 9 * * *` | 09:15 |
| `dataIngestion` | `*/15 * * * *` | every 15 min |

`schedulerLock` ensures only one Express process registers crons — importing `app.ts` in a test does
not start them.

### Kill switch

`data/agent_reports/automation_kill_switch.json` → **`"active": true`**.
Enforced in `agent_core/actions/safe_action_executor.py` and surfaced as
`ActionBlockedReason.KILL_SWITCH_ACTIVE`; documented intent is "blocks everyone, including md".
Per-job enable flags live separately in `data/automation_config/` — `snapshot`, `tallyIngestion`
and `stockMasterSync` are all `enabled: true`.

> Confirmed in the previous task: the kill switch does **not** block PermaBot. Chat tools reach
> `AgentDispatcher.dispatch_one()`, which has no kill-switch check; only `control_automation`'s
> run-now path is blocked. That is the intended design, but worth stating plainly.

## A.9 Security

| Control | State |
|---|---|
| Authentication | JWT, 15m access + 7d refresh, bcrypt password hashes in `users.json` |
| OTP / 2FA | Email code flow, `LOGIN_EMAIL_CODE_MODE` + enforced-email list; recovery codes for `md` |
| Trusted device | 30d purpose-scoped JWT in an httpOnly cookie |
| RBAC | 5 roles, `requireRole()` + per-route ownership checks |
| Rate limiting | 120/min global on `/api`; 5 per 15 min on login |
| CSRF | `middleware/csrf.ts`, applied to `/api/auth/logout` and other mutating routes |
| Headers | `helmet` ^8 |
| CORS | `CORS_ALLOWED_ORIGINS` → `WEB_ORIGIN` → localhost dev fallback. **In prod, an empty list is a hard failure** (`app.ts:105`) — but `isProd` is false today, so that guard is inert. |
| Audit log | `data/audit_log/audit_log.jsonl`, **SHA-256 hash chain**: each entry stores `prev_hash` + `entry_hash` over `{prev_hash, seq, timestamp, actor, action, details}`, from a genesis hash. `verify()` recomputes the whole chain. 351 entries. |
| PII masking | §A.4 — outbound to Claude only |
| Kill switch | active |
| **HTTPS** | **Not terminated by this app.** Express and FastAPI are plain HTTP on loopback; Next.js is plain HTTP on `:3000`. TLS exists only because Cloudflare terminates it at the tunnel edge. `next-app` has a `start:tls` script (`node server.js`) — **UNVERIFIED** whether `server.js` exists/works; it is not what runs today. |
| **Public exposure** | **`cloudflared tunnel --url http://127.0.0.1:3000`, a *quick* tunnel, running since 2026-12-02 (5 days).** No `~/.cloudflared` config → not a named tunnel, no Cloudflare Access, no auth at the edge. The hostname is a random `*.trycloudflare.com`. Anyone with the URL reaches the login page. |
| **Cookie `Secure` flag** | **Off**, because `NODE_ENV` is not `production` (§A.1). Auth cookies traverse the public tunnel without `Secure`. |
| Tally port | `0.0.0.0:9000` — reachable from **any host on the office LAN**, no authentication in TallyPrime's HTTP interface |

## A.10 Testing & tooling

| Suite | Count | Command |
|---|---|---|
| Python | **215 test files** | `python -m pytest tests/ -q` |
| Next.js | **105 test files** (vitest + jsdom + Testing Library) | `cd next-app && npx vitest run` |
| Express | **85 test files** (vitest + supertest) | `cd server && npx vitest run` |
| Golden eval | **110 questions** in `reference/eval/questions.yaml` (73 en / 10 hi / 27 hinglish) | `python -m agent_core.analytics_store.eval_runner` — must be **110/110** |
| E2E | `@playwright/test` installed | **UNVERIFIED** whether any specs exist/run |
| Lint | `eslint` ^9 + `eslint-config-next` (frontend only; **no Python linter configured**) | `cd next-app && npm run lint` |
| Type check | `npx tsc --noEmit` in both `next-app/` and `server/` | clean as of 2026-12-07 |

**Known failing Python tests: 43** (baseline was 49 before today's work; zero new failures were
introduced, and six previously-failing tests now pass). Plus **1 pre-existing frontend failure**
(`voice-transcript-suggestions.test.tsx`), and a handful of frontend tests that fail only under
full-suite parallelism and pass in isolation.

CLAUDE.md mandates: run the golden eval after **every** change, and follow a strict service restart
order (health check off → FastAPI → Express → health check on).

## A.11 Environment variables — NAMES ONLY

**There is one shared root `.env`.** `server/.env` and `next-app/.env*` do not exist; Express and
FastAPI both read the root file. Backups `.env.bak-2026-11-26` and `.env.bak-2026-11-27` exist
alongside it, plus `.env.example`.

### Used by FastAPI / `agent_core` / Python

| Name | Kind |
|---|---|
| `ANTHROPIC_API_KEY` | **secret** |
| `SARVAM_API_KEY` | **secret** |
| `MASKING_TOKEN_SECRET` | **secret** |
| `FASTAPI_SHARED_SECRET` | **secret** |
| `GMAIL_APP_PASSWORD` | **secret** |
| `GMAIL_USER` | config |
| `EMAIL_INGEST_APP_PASSWORD` | **secret** |
| `EMAIL_INGEST_USER` | config |
| `EMAIL_INGEST_ENABLED`, `EMAIL_INGEST_LABEL` | config |
| `TALLY_COMPANIES`, `TALLY_HOST`, `TALLY_PORT` | config |
| `DATA_SOURCE` | config |
| `FASTAPI_PORT`, `FASTAPI_URL` | config |
| `REPORT_EMAIL_TO`, `ALERT_TO_EMAIL` | config |

### Used by Express

| Name | Kind |
|---|---|
| `JWT_SECRET` | **secret** |
| `JWT_REFRESH_SECRET` | **secret** |
| `WHATSAPP_APP_SECRET` | **secret** |
| `SERVER_PORT`, `BIND_HOST`, `NODE_ENV` | config |
| `CORS_ALLOWED_ORIGINS`, `WEB_ORIGIN` | config |
| `FASTAPI_URL` | config |
| `LIVE_SEND_ENABLED`, `LIVE_SEND_ALLOWED_RECIPIENTS` | config |
| `LOGIN_EMAIL_CODE_MODE`, `LOGIN_EMAIL_CODE_ENFORCED_EMAILS`, `LOGIN_CODE_ALLOWED_RECIPIENTS` | config |
| `LOGIN_TRUSTED_DEVICE_EXPIRY` | config |
| `DATA_INGESTION_REFRESH_CRON` | config |
| `GEM_EXTENSION_ID` | config |
| `REPORT_EMAIL_TO`, `ALERT_TO_EMAIL` | config |

### Messaging providers (activity UNVERIFIED)

| Name | Kind |
|---|---|
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | **secret** |
| `TWILIO_WHATSAPP_FROM` | config |
| `GREENAPI_ID`, `GREENAPI_TOKEN` | **secret** |
| `WHATSAPP_APIKEY` | **secret** |
| `WHATSAPP_PHONE`, `WHATSAPP_TO` | config |

### Next.js

No `NEXT_PUBLIC_*` variables are used anywhere in `next-app/`. The only build-time knob is
`EXPRESS_ORIGIN` in `next.config.ts` (default `http://localhost:4000`).

### Non-env secret files (must be migrated securely, never into git)

`credentials.json`, `token.json`, `tokens/token_{role}.json`, `users.json`,
`login_bypass_codes.json`, `recovery_codes.json`, `otp_codes.json`.

## A.12 Resource usage, measured now

Idle, with all services up:

| Process | PID | Current RSS | **Peak working set** | Idle CPU |
|---|---|---:|---:|---:|
| FastAPI (uvicorn worker) | 25468 | 28 MB | **642 MB** | 0% |
| FastAPI (parent stub) | 23316 | 0 MB | 4 MB | — |
| Express (`dist/index.js`) | 10900 | 26 MB | 73 MB | 0% |
| Next.js (`next start`) | 10444 | 32 MB | 102 MB | 0% |
| npm wrapper | 25248 | 4 MB | 53 MB | — |
| cloudflared | 7764 | 25 MB | 42 MB | 0% |
| **Total (idle)** | | **~121 MB** | **~916 MB peak** | **0%** |

Machine: 8 cores, 7.7 GB RAM, running all of this plus TallyPrime, Chrome and a dev toolchain.

**Disk:** repo 9,342 MB today, but 7,155 MB of that is rebuildable (`.next` 5,640 + `.venv` 867 +
`node_modules` 648). True payload ≈ **1.3 GB** (`data/` 811 MB − ~444 MB stale snapshots, plus code,
tests and docs).

---

# PART B — HOSTINGER KVM 2 HOSTING

Target: **Hostinger KVM 2 — 2 vCPU, 8 GB RAM, 100 GB NVMe, Ubuntu.**
TallyPrime stays on the office Windows PC (it is Windows-only).

## B.1 Will it fit?

**Yes, with comfortable headroom.** The evidence is §A.12: the entire stack already runs on a
**7.7 GB / 8-core** laptop *alongside* TallyPrime, Chrome and a dev toolchain — and the VPS does not
have to carry any of those.

| Component | Steady RAM | Peak RAM | Notes |
|---|---:|---:|---|
| FastAPI + `agent_core` | 150–300 MB | **~650 MB** | peak observed during a DuckDB rebuild / pandas load |
| Express gateway | 80–150 MB | ~150 MB | 14 cron jobs, mostly idle |
| Next.js `next start` | 100–200 MB | ~250 MB | serves prebuilt output |
| Nginx | 20–50 MB | 50 MB | new on VPS |
| cloudflared *or* certbot renewal | 25–50 MB | 50 MB | |
| OS (Ubuntu minimal) | 300–500 MB | 600 MB | |
| **Total** | **~0.7–1.3 GB** | **~1.8 GB** | |
| **Spare of 8 GB** | | **~6.2 GB** | |

**CPU:** 0% idle on all four processes. Load is bursty and *scheduled*, not concurrent —
the heaviest moments are the 10:30/10:35/10:45 Tally sync window and a DuckDB rebuild, both
single-threaded and minutes long. With ~8 staff users, 2 vCPU is ample.

The one caveat: `npm run build` for Next.js is the single heaviest operation and can exceed 2 GB.
**Build artefacts elsewhere and deploy them**, or add swap (§B.4) — don't run production builds on a
2-vCPU box while staff are using it.

**Disk:** ~1.3 GB payload + ~7 GB build/deps + logs + daily backups. **100 GB NVMe is far more than
enough.** Allow for `.next` at 5.6 GB; consider switching to `output: "standalone"` to cut it.

**Verdict: comfortable fit. RAM is not the constraint; the Next.js build step is.**

## B.2 What runs where, and the Tally connector

### On the VPS

Next.js, Express, FastAPI + all of `agent_core`, DuckDB, Chroma, every `data/` store, all 14
node-cron schedulers, Nginx, certbot.

### Must stay on the office PC

**TallyPrime** (Windows-only) and **a new outbound connector**. Nothing else.

### Connector design — office pushes out, VPS never dials in

The requirement is no inbound ports on the office network. Two viable shapes:

**Option 1 — Push agent (recommended).** A small Python service on the office PC that:

1. Wakes on its own schedule (10:30 / 10:35 / 10:45, plus a 15-min poll)
2. Calls `tally_mcp` locally against `http://localhost:9000` exactly as today
3. `POST`s the parsed records to `https://app.yourdomain.com/api/internal/tally-ingest`
   over HTTPS, authenticated with a **dedicated connector token** (not a staff JWT)
4. Retries with backoff and keeps a local spool so an office-internet outage doesn't lose a run

**Option 2 — Cloudflare named tunnel for Tally only.** `cloudflared` on the office PC exposes *only*
`localhost:9000` to the VPS, locked behind Cloudflare Access with a service token. Less new code;
more Cloudflare dependency; keeps the VPS as the active puller.

I recommend **Option 1** — it keeps the trust boundary one-directional, survives office downtime
gracefully via the spool, and doesn't put Tally's unauthenticated XML port on any tunnel.

### Code changes Option 1 needs

| # | Change | Where | Effort |
|---|---|---|---|
| 1 | Split the Tally readers into a standalone package the office agent can run without the whole app | `tally_mcp.py`, `utils/tally_*.py` — already fairly self-contained | 4–6 h |
| 2 | New authenticated ingest endpoint accepting the same record shapes `append_records()` writes | `fastapi_service/routers/tally_connect.py` (exists — extend it) | 4–6 h |
| 3 | Connector token issuance + verification, separate from staff auth | `server/src/auth/`, new middleware | 3–4 h |
| 4 | Invert the schedulers: `tallyIngestion`/`stockMasterSync`/`masterDataSync` become *receivers*; the agent owns the timing. Keep the catch-up logic, re-pointed at "last received" rather than "last run" | `server/src/services/*Scheduler.ts` | 4–6 h |
| 5 | Local spool + retry/backoff in the agent | new | 3–4 h |
| 6 | Make `is_connected()` / freshness reflect **agent heartbeat**, not a live socket to Tally | `tally_mcp.py`, `routers/freshness.py` | 2–3 h |
| 7 | Windows service wrapper for the agent (NSSM or Task Scheduler) | new | 2 h |
| | | **Subtotal** | **22–31 h** |

**Design constraint to preserve:** the snapshot-manifest contract (§A.7). The agent must send the
full set of stable keys per run, not only changed records — otherwise the append-only dedup store
cannot tell "unchanged" from "gone", which is exactly the bug class that produced the 3× outstanding
error in Task 2.

## B.3 Windows-only things that must change for Linux

| Area | Today | On Ubuntu |
|---|---|---|
| **Process supervision** | 3 Scheduled Tasks at user logon + `.bat` launchers | **systemd units** (`permaweld-fastapi`, `permaweld-express`, `permaweld-next`) with `Restart=always`. systemd is the better fit than pm2 — it supervises the Python service too, and survives reboot without a logged-in user. |
| **Daily backup** | Task `PermaweldDailyBackup` 23:00 | systemd timer or cron |
| **Health monitor** | Task `PermaweldHealthCheck` every 5 min + `health_monitor.py` | systemd timer; or retire in favour of Uptime Kuma (§B.4) |
| **Logon dependency** | everything dies at logoff | systemd services run headless — **this is a reliability upgrade** |
| **Hardcoded paths** | `r"C:\Users\rajpu\Desktop\permaweld_ai\..."` in ~57 Python files (90 files match, of which **33 are just `sys.path.insert`**) | Introduce one `PERMAWELD_ROOT` env var + a `paths.py` helper; replace literals. Mechanical but touches many files. |
| **Path separators** | `os.path.join` mostly used, but literal `\` appears in `backup_system.py`'s `BACKUP_FILES` | normalise to `pathlib` |
| **PowerShell / batch** | `setup_nssm_services.ps1`, `setup_process_supervisor_scheduler.ps1`, `setup_backup_scheduler.bat`, `setup_health_monitor_scheduler.bat`, 3 `task_launch_*.bat` | Replace with systemd unit files + a short install script. **The NSSM script becomes obsolete.** |
| **Fonts** | self-hosted in `next-app/app/fonts/` | **No change** — self-hosting was already done (2026-12-04) and is Linux-clean |
| **DuckDB** | `data/analytics_store/analytics.duckdb` via absolute Windows path | path change only; DuckDB 2.0.0 is fine on Linux |
| **Chroma** | three stores under `rag/` | consolidate to one, path change only |
| **Python version** | **3.14.6** | Ubuntu 24.04 ships 3.12. Either use deadsnakes for 3.14 or **pin to 3.12/3.13** and re-verify `pandas` 2.0.3 + `chromadb` 0.4.22 — `pandas` 2.0.3 is old and may need a bump for 3.12+ wheels. **Budget time for this; it is the most likely migration surprise.** |
| **Node version** | 24.18.0 | install the same major via nodesource |
| **Line endings** | repo has CRLF warnings on commit | set `core.autocrlf=input` / `.gitattributes` |
| **Excel reading** | `openpyxl` — pure Python | **No change** |
| **Tally access** | direct `localhost:9000` | replaced by the connector (§B.2) |

## B.4 Setup checklist

### Buy / register

- [ ] Hostinger **KVM 2** VPS, Ubuntu 24.04 LTS
- [ ] **Domain name** (e.g. `permaweld.app`) — if not already owned
- [ ] *(optional)* Cloudflare free plan for DNS + WAF in front of the VPS

### DNS

- [ ] `A` record `app.<domain>` → VPS IPv4
- [ ] *(optional)* `AAAA` for IPv6
- [ ] Set TTL low (300s) during cutover, raise afterwards

### Server hardening (before anything else)

- [ ] Create a **non-root sudo user**; `PermitRootLogin no`
- [ ] **SSH keys only** — `PasswordAuthentication no`, `KbdInteractiveAuthentication no`
- [ ] Move SSH off 22 *(optional; low value if keys-only)*
- [ ] **ufw**: `allow 22/tcp`, `allow 80/tcp`, `allow 443/tcp`, `default deny incoming`
- [ ] **fail2ban** with the `sshd` jail (and an nginx jail for the login route)
- [ ] `unattended-upgrades` for automatic security patches
- [ ] **2 GB swap file** — insurance for the Next.js build and DuckDB rebuild peaks
- [ ] Set the timezone to `Asia/Kolkata` — **all 14 cron schedules are India-local times**

### Runtime

- [ ] Node **24.x** via nodesource
- [ ] Python **3.12 or 3.13** (or 3.14 via deadsnakes) + venv; re-verify `requirements.txt`
- [ ] Nginx as reverse proxy: `:443` → `127.0.0.1:3000`, with `/api/*` passed through
- [ ] **Let's Encrypt** via certbot + auto-renew timer; HSTS on
- [ ] Bind **Express and FastAPI to `127.0.0.1` only** (already their default — keep it)
- [ ] **Set `NODE_ENV=production`** — this is what turns on `Secure` cookies and the CORS guard
- [ ] Set `CORS_ALLOWED_ORIGINS` to the real `https://app.<domain>`
- [ ] **systemd units** for the three services, `Restart=always`, `After=network-online.target`
- [ ] `logrotate` for `logs/*.log` (`fastapi_task.log` is currently **unrotated**)

### Operations

- [ ] **Daily offsite backup** — the current script writes only to local C:/D:. Add an encrypted
      push to object storage (Hostinger Object Storage, Backblaze B2, or S3) with `restic`/`rclone`.
      Prune the 5 dead `BACKUP_FILES` entries (§A.6).
- [ ] **Monitoring/uptime alert** — Uptime Kuma on the VPS, or a free external monitor
      (UptimeRobot/BetterStack) hitting `/api/health`, alerting by email/WhatsApp
- [ ] Secrets: install `.env` with `chmod 600`, owned by the service user. **Rotate every secret
      during migration** — several have been in a long-lived repo tree with `.bak` copies beside them.
- [ ] Document the restart runbook (the Linux equivalent of CLAUDE.md's ordering rule)

### Decommission

- [ ] **Kill the trycloudflare quick tunnel** (PID 7764) once the VPS is live — it has been exposing
      the app publicly since 2026-12-02

## B.5 Data migration plan

### What to copy

| Copy | Path | Size |
|---|---|---|
| ✅ | `data/` **minus** `_backup_before_*` | ~370 MB |
| ✅ | `users.json`, `login_history.json`, `recovery_codes.json`, `login_bypass_codes.json` | small |
| ✅ | `credentials.json`, `token.json`, `tokens/` | small — **transfer over SSH only, never git** |
| ✅ | `private_docs/` | 1 MB |
| ✅ | one Chroma store from `rag/` (decide which; **UNVERIFIED** today) | 2 MB |
| ✅ | `permaweld.db` if any live code still reads it — **UNVERIFIED** | 1 MB |
| ✅ | `.env` → rewritten with **rotated** secrets | — |
| ❌ | `data/_backup_before_*` (444 MB), `backups/`, `.next`, `.venv`, `node_modules` | archive separately / rebuild |

### Keeping the audit hash-chain intact

The chain is a SHA-256 over `{prev_hash, seq, timestamp, actor, action, details}` per line
(§A.9). It is therefore **safe under a byte-exact file copy and nothing else**.

1. Stop Express and FastAPI (no writers)
2. `sha256sum data/audit_log/audit_log.jsonl` on Windows; copy; verify the same digest on the VPS
3. Run the built-in `verify()` on the VPS — expect `valid: true`, `total_entries: 351`
4. **Never** reformat, re-indent, re-encode, or sort the file. Do not let a text editor touch it.
   Transfer in binary mode (`scp`/`rsync`, not copy-paste)
5. Record the final pre-migration `entry_hash` in the migration log so the join point is provable

Do the same digest check for `data/tally_history/*.json` and the DuckDB file.

### Downtime window

Staff are online during business hours, and CLAUDE.md forbids live-data work while they are
(2026-12-03 incident). Use a **Sunday, or a weekday 20:00–23:00** window:

| Step | Duration |
|---|---|
| Final `rsync` of `data/` (warm copy taken earlier; this is the delta) | 10–15 min |
| Stop services, final delta sync, digest verification | 15 min |
| Start on VPS, smoke-test login + Outstanding + PermaBot + a Tally-sync receive | 30 min |
| DNS cutover (low TTL) | 5–15 min |
| **Total** | **~1.5 h**, with the old machine kept intact as an instant rollback |

**Do not delete anything on the office PC for at least two weeks.**

## B.6 Security & privacy

### What company data would live on the VPS

- Full **Tally financials**: sales, purchases, receipts, payments, outstanding, stock, P&L,
  balance-sheet group totals, across three financial years
- **Customer and supplier master data** with names, and the canonical identity store (13 MB)
- **Quotations** incl. 28 generated PDFs with customer names and pricing
- **Tender data** incl. competitor-sensitive submissions
- **Staff accounts**: usernames, bcrypt hashes, login history, recovery codes
- **Audit log** of every action
- **Google OAuth tokens** for the Gmail mailbox that receives Manju's report
- All API keys in `.env`

That is essentially the whole business's commercial position in one place.

### Risk comparison

| Risk | Office PC today | Hostinger VPS |
|---|---|---|
| Physical theft / fire | **High** — one laptop holds data *and* both backups | Low (DC) — but office PC still runs Tally |
| Internet-facing attack surface | **Already exposed** via an unauthenticated quick tunnel, with non-`Secure` cookies | Lower *if* B.4 is done: Nginx + TLS + ufw + fail2ban + `NODE_ENV=production` |
| Ransomware on the office LAN | **High** — would encrypt `data/`, `backups/`, and `D:\` together | VPS unaffected; office PC only holds Tally |
| Data leaves the premises | Only to Claude/Sarvam/Gmail | **All of it now sits on a third-party host** |
| Provider/insider access | None | Hostinger staff have hypervisor access. **Mitigate with full-disk encryption of the data volume and encrypted offsite backups.** |
| Availability | Dies at logoff, on reboot, on power cut, on ISP outage | 99.9% SLA, systemd restart, headless |
| Jurisdiction / compliance | Data in your office | Pick a **Hostinger India region** if available, to keep Indian business data in India |
| Tally dependency | None (same machine) | **New failure mode** — office internet down = no fresh sync (mitigated by the agent's spool, and the app shows "Not available" rather than stale figures) |

**Net:** the VPS is a clear security *improvement over the current state*, mostly because the current
state is a quick tunnel with insecure cookies. The genuine new risk is custody — your complete
financial data on rented hardware. Full-disk encryption + encrypted offsite backups + rotated
secrets address most of it.

## B.7 Effort estimate

| # | Step | Hours |
|---|---|---:|
| 1 | VPS provisioning, user, SSH keys, ufw, fail2ban, unattended-upgrades, swap, timezone | 3–4 |
| 2 | Domain + DNS + Nginx + Let's Encrypt + HSTS | 2–3 |
| 3 | Node + Python runtimes; **resolve the Python 3.14 → 3.12/3.13 dependency question** | 4–8 |
| 4 | De-Windows the paths (`PERMAWELD_ROOT` + `paths.py`, ~57 files) | 8–12 |
| 5 | systemd units for 3 services + health timer + backup timer; retire the `.ps1`/`.bat` scripts | 4–6 |
| 6 | **Tally connector** (B.2 items 1–7) | 22–31 |
| 7 | `NODE_ENV=production` cutover: verify `Secure` cookies, CORS list, CSRF end-to-end | 3–4 |
| 8 | Offsite encrypted backup (restic/rclone) + prune dead `BACKUP_FILES` entries | 4–5 |
| 9 | Monitoring/uptime + alerting | 2–3 |
| 10 | Log rotation | 1 |
| 11 | Data migration rehearsal **on a staging copy** (incl. hash-chain verification) | 4–6 |
| 12 | Full test pass on Linux: 215 Python + 105 Next + 85 Express files, golden eval 110/110 | 6–10 |
| 13 | Production cutover window + smoke tests | 2 |
| 14 | Two weeks of parallel-run monitoring and fixes | 8–12 |
| 15 | Runbook + documentation | 3–4 |
| | **Total** | **76–114 h** |

Realistically **2.5–3.5 focused weeks**. The two biggest unknowns are item 6 (connector) and item 3
(Python version); item 4 is large but mechanical.

## B.8 Hostinger KVM 2 vs. Office PC + Cloudflare named tunnel + Access

| Dimension | **Hostinger KVM 2** | **Office PC + named tunnel + Cloudflare Access** |
|---|---|---|
| **Cost** | ~₹600–900/mo VPS + ~₹1,000/yr domain + backup storage ~₹200/mo. **≈ ₹10,000–14,000/yr** | Cloudflare Tunnel **free**; Access free ≤50 users; domain ~₹1,000/yr. **≈ ₹1,000/yr** + the office PC's power/replacement |
| **Setup effort** | **76–114 h** | **8–14 h** (named tunnel, Access policies, `NODE_ENV=production`, TLS-less-but-tunnelled, log rotation, offsite backup) |
| **Security** | Strong **after** B.4. Nginx+TLS, ufw, fail2ban, no inbound to office. New custody risk. | **Also strong, and faster to reach:** Access puts SSO/email-OTP *in front of* the app, no inbound ports at all, data never leaves the premises. Weaker on: single-machine, still dies at logoff, LAN-wide ransomware blast radius. |
| **Tally reliability** | **Worse** — needs the new connector; office internet outage delays sync (spool mitigates). New moving part that can break. | **Best — unchanged.** Tally and the app are on the same machine; `localhost:9000` as today. Zero new code. |
| **Availability** | **Much better** — headless, `Restart=always`, 99.9% SLA, survives reboot/power cut | **Poor** — dies at logoff, on reboot, on power cut, on ISP outage. No UPS assumed. |
| **Maintenance** | Ongoing Linux ops: patching, cert renewal (automated), disk, monitoring. ~2–4 h/mo | Windows Update reboots are the main hazard; needs someone to log back in. ~1–2 h/mo but **more interrupt-driven** |
| **Backups** | Easy offsite from a server that's always on | Must be pushed from the office PC; currently **not offsite at all** |
| **Performance** | 2 vCPU dedicated, no contention | 8 cores shared with Tally, Chrome, Windows |
| **Rollback** | Keep the office PC running in parallel | n/a |
| **Biggest weakness** | The Tally connector is new, unproven code on the critical data path | One laptop is a single point of failure for the entire business system |

---

# Recommendation

**Do the Cloudflare named tunnel + Access hardening first (8–14 h), this week.** It removes the
single most serious thing in this report — a 5-day-old unauthenticated public quick tunnel serving
an app whose session cookies lack the `Secure` flag — at near-zero cost and with **no change to the
Tally data path**. Setting `NODE_ENV=production` is a one-line part of it.

**Then plan the Hostinger migration as a deliberate Q1 project**, for availability rather than
security: the office PC dying at logoff/reboot/power-cut is the real long-term weakness, and no
amount of tunnel configuration fixes it. Sequence it as:

1. Harden now (tunnel + Access + `NODE_ENV` + offsite backup) — **the offsite backup gap is
   independent of hosting and should be closed regardless**
2. De-Windows the paths and get the Python version question settled (items 3–4) — useful either way
3. Build and soak-test the Tally connector *against the existing office setup* before any VPS exists
4. Migrate, with the office PC kept running in parallel for two weeks

That order means every step is independently valuable and nothing is a big-bang cutover.

---

## Top findings worth acting on, independent of hosting

1. **Quick tunnel open 5 days** (`cloudflared --url`, PID 7764) with no edge authentication.
2. **`NODE_ENV` is not `production`** → `Secure` flag off on both auth cookies; production CORS
   guard inert.
3. **No offsite backup** — primary (`backups/`) and secondary (`D:\PermaweldBackups`) are in the
   same machine.
4. **5 of 10 `BACKUP_FILES` entries no longer exist** (archived in the Task-2 Excel removal); the
   backup silently reports them as skipped.
5. **TallyPrime listens on `0.0.0.0:9000`** — unauthenticated, reachable from the whole office LAN.
6. **Everything runs at user logon**, so a logoff or reboot takes the whole system down until
   someone logs back in.
7. **`logs/fastapi_task.log` is unrotated.**
8. **~444 MB of stale `data/_backup_before_*` snapshots** sitting inside the live data directory.
9. **Three Chroma stores** under `rag/` — unclear which is live.
