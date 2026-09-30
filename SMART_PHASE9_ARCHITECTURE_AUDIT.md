# Smart Features Phase 9 — Architecture Audit

**No implementation code was written for this document.** This is the required pre-implementation audit. Do not start Phase 9 implementation until the user explicitly says "START PHASE 9."

Findings below are code-verified in this session — either read directly from the current files or authored by this same session during Phase 7/8 (and re-read here to confirm no drift) — not restated from prior `.md` reports without verification.

---

## 1. What existing architecture was found

### 1.1 Alert computation (Phase 7/8, unchanged, re-confirmed)

`next-app/lib/domain/alert-center.ts::buildUnifiedAlerts()` is the **only** place alerts are assembled into the `UnifiedAlert` shape, and it runs **entirely client-side, on every page load, from scratch**. It calls five/six already-authoritative APIs and reshapes their responses:

| Category | Real source (Python) | Alert array already computed server-side? |
|---|---|---|
| `outstanding` | `agent_core/outstanding_intelligence/outstanding_alerts.py::build_intelligence_alerts()` | **Yes** — `OutstandingAlert[]` with real `severity` |
| `stock` | `agent_core/stock_intelligence/stock_alerts.py` (equivalent) | **Yes** — `StockAlert[]` with real `severity` |
| `quotation` | `fastapi_service/routers/quotation.py` (`possible_duplicates.groups`) | No per-alert severity — TS assigns a fixed `MEDIUM` |
| `automation` | `agent_core/operations/automation_status.py` (`recent_failures`, `circuit_breakers`) | Raw records only — TS derives severity from `recoverable`/circuit state |
| `data_quality` | `agent_core/approval/approval_engine.py` (`ApprovalRecord.context.reason`, in-memory only) | No — TS filters via `hasDataSourceDiscrepancy()` string match |
| `sales` | `agent_core/agents/sales_intelligence_agent.py` (`findings[]`, `freshness_warning`) | **Yes** — real `AgentFinding[]` with real `severity` |

**Critical finding**: there is **no server-side process, cron, or endpoint anywhere that computes the unified alert set**. It exists only transiently, inside a browser tab, for the duration of one page render. Nothing observes it, records it, or remembers it after the tab closes or the data is re-fetched.

### 1.2 What IS persisted today (the acknowledgement store)

`agent_core/alerts/alert_acknowledgement_store.py` (`data/agent_reports/alert_acknowledgements.json`) — re-read in full this session, confirmed unchanged from Phase 8. It stores, keyed by `alert_id`:

```json
{ "<alert_id>": { "alert_id", "explanation", "acknowledged_by", "role", "acknowledged_at", "history": [...] } }
```

This is a **snapshot of the most recent acknowledgement**, not a timeline. It answers "has a human acknowledged this exact explanation text?" — it does **not** answer "when did this alert first appear," "is it currently active," "did it disappear," or "did it come back." No `first_seen_at`/`last_seen_at`/`status` field exists anywhere in this store or anywhere else in the codebase.

### 1.3 Other persistence precedents (re-confirmed, unchanged since the Phase 8 audit)

- **Kill Switch** (`kill_switch.py`): disk-persisted JSON, `{changed_by, role, previous_value, new_value, reason, timestamp}` history — the closest structural precedent for "who did what, when."
- **Daily Snapshot Store** (`daily_snapshot_store.py`, `data/agent_reports/daily_snapshots.json`): stores **business metrics** (outstanding total, sales figures, stock counts) per calendar date — **never alert presence/absence**. Cannot be used to reconstruct alert history; it tracks a different thing entirely.
- **Event Deduplication** (`event_deduplication.py`): in-memory only, 5-minute window, dedups internal automation *events* feeding the orchestrator — not user-facing alerts, never persisted, explicitly not a history mechanism (confirmed again this session).
- **Approval Engine** (`approval_engine.py`): **in-memory only**, no disk I/O. This matters directly for the `data_quality` alert category — see §6.

### 1.4 Scheduling precedent (relevant to the observation-mechanism decision, §5)

`server/src/services/snapshotScheduler.ts` — an isolated `node-cron` job (7:00 AM daily), deliberately separate from the main scheduler, calling FastAPI directly with `role: "md"` as an internal-caller convention (not routed through the Approval Engine/Kill Switch/Safe Action Framework, since it only writes to its own isolated JSON file — the same risk class as activity logging). This is a real, reusable precedent if a server-driven observation job is chosen.

Also confirmed: `agent_core/outstanding_intelligence/outstanding_intelligence_service.py::get_current_outstanding_intelligence(role: str = "md")` and the equivalent stock/quotation functions are directly callable in Python with no HTTP round-trip — meaning a Python-side job could compute the real `OutstandingAlert[]`/`StockAlert[]` (already server-side, already real severities) without duplicating agent logic. Only the *unification* step (id formula, quotation/automation severity mapping, `recommendedAction` copy) would need a Python mirror of the existing TypeScript table — a small, bounded duplication, not a full reimplementation.

---

## 2. Does genuine alert history already exist?

**No.** This is the audit's central finding. Nothing in this codebase, before Phase 9, has ever recorded when an alert first appeared, whether it's still present, or whether it previously disappeared and returned. The acknowledgement store is the only persisted alert-adjacent record, and it is a "seen/reviewed" marker, not a timeline.

**Consequence, per the explicit instruction**: any "first detected date" shown before a real observation mechanism exists would be **fabricated**. Phase 9 must show a real, honest "HISTORY STARTS FROM [ACTIVATION DATE]" boundary rather than inventing prior history — and that activation date must be the actual date the new persistence mechanism first runs, not a guessed or backfilled date.

---

## 3. REAL vs. STALE vs. ESTIMATED vs. DATA NOT AVAILABLE — current state

| Data point | Classification | Why |
|---|---|---|
| Current outstanding total (₹17,534,732.53 in this environment) | **REAL** | OutstandingAgent pipeline, live |
| Non-authoritative SQLite outstanding figure (~₹2.45cr) | **STALE / non-authoritative** | Never merged, never displayed — confirmed unchanged |
| Current stock quantity | **REAL** | Live Excel source |
| Stock value (where `stock_value_sqlite_freshness_warning` present) | **STALE** | Explicitly labeled, never merged with live quantity |
| Quotation duplicate detection | **REAL** | `quote_log.json`, live |
| Quotation discount logic | **DATA NOT AVAILABLE** | No such business rule exists anywhere in this codebase — confirmed again this session; none will be invented |
| Sales findings (revenue drop, concentration) | **REAL** | SalesIntelligenceAgent, real thresholds |
| Current alert acknowledgement status | **REAL** | Persisted, disk-backed |
| Alert "first seen" / "last seen" / lifecycle history | **DATA NOT AVAILABLE** | No mechanism has ever recorded this — see §2 |
| "Alerts active for longest time," "repeatedly reappearing alerts," etc. (Part C) | **DATA NOT AVAILABLE today** | Cannot be honestly computed without real persisted lifecycle records first accumulating — see §7 |

---

## 4. Recommended storage architecture

Extending the existing durable-JSON-file convention is architecturally appropriate and sufficient — **no SQLite, no new database engine**. Recommendation: **extend the existing acknowledgement store into a combined per-alert lifecycle record**, rather than adding a third, partially-overlapping JSON file. Same file (`data/agent_reports/alert_acknowledgements.json`, possibly renamed to `alert_lifecycle.json` for clarity — a naming decision, not a structural one) keyed by the same `alert_id`:

```json
{
  "<alert_id>": {
    "category": "outstanding",
    "severity": "CRITICAL",
    "first_seen_at": "2026-09-06T07:00:00Z",
    "last_seen_at": "2026-09-08T07:00:00Z",
    "status": "ACTIVE",
    "acknowledgement": { "acknowledged_by": "...", "role": "...", "acknowledged_at": "...", "explanation": "..." } | null,
    "lifecycle_history": [
      {"event": "first_seen", "timestamp": "..."},
      {"event": "acknowledged", "username": "...", "role": "...", "timestamp": "...", "explanation": "..."},
      {"event": "resolved", "timestamp": "..."},
      {"event": "reactivated", "timestamp": "..."}
    ]
  }
}
```

Contains **only alert lifecycle metadata** — never a copy of the underlying business figures (no customer names, no rupee amounts stored here; `explanation` is kept only because acknowledgement scope already requires it, per Phase 8's existing, tested rule). No business financial record is duplicated.

## 5. The open decision: what observes alerts to build the timeline?

This is the one genuine architectural fork this audit cannot resolve unilaterally — it changes real engineering cost and completeness guarantees, so it is presented for approval, not decided.

**Option 1 — Server-scheduled observation (recommended)**: a new isolated cron job (mirroring `snapshotScheduler.ts` exactly — separate file, own schedule, calls FastAPI directly with `role: "md"`) that periodically calls the existing Python service functions (`get_current_outstanding_intelligence()`, the stock/quotation equivalents, `get_automation_status()`, the Approval Engine's `list()`, and `sales_intelligence_agent` via the existing daily-summary dispatch) and updates the lifecycle store. Requires a small, bounded Python mirror of the TS unification table (id formula + quotation/automation severity mapping) — everything else is already real, server-side, real-severity data.
  - *Pro*: complete, reliable, independent of anyone opening a browser tab.
  - *Con*: real (bounded) engineering cost; a second place the severity-mapping table must be kept in sync (mitigated by keeping it a small, well-tested, explicitly cross-referenced module, the same way `alert_categories.py` already duplicates role arrays deliberately).

**Option 2 — Client-observed reporting**: the frontend, which already correctly computes `buildUnifiedAlerts()` on every Alert Center/Command Center visit, POSTs the current alert-id set to a new "observe" endpoint on each such visit; the backend updates first/last-seen and infers resolution when an alert_id is absent from the latest report.
  - *Pro*: zero logic duplication — the existing, already-tested TS aggregation remains the single source of truth.
  - *Con*: history has real gaps if no authorized user visits these pages for a stretch of time — a genuine, disclosed limitation, not a bug, but a materially weaker completeness guarantee than Option 1.

**Recommendation**: Option 1, because the MD Command Center's own stated purpose is a *daily* briefing and a scheduled job guarantees at least one real observation per day regardless of viewing habits, exactly mirroring how the Daily Snapshot's own 7 AM job already guarantees one metrics capture per day. Cadence (once daily vs. more frequent) is itself a decision for the user — a more frequent job gives tighter "first seen" precision at the cost of more Excel/dataframe reads per day.

---

## 6. Exact lifecycle model — audited per category, NOT forced uniformly

`NEW → ACTIVE → (ACKNOWLEDGED) → RESOLVED → (REACTIVATED → ACTIVE)` is a sound model **for alerts whose underlying source is itself real, live, and independent of any single process's memory** — `outstanding`, `stock`, `quotation`, `sales`. Each of these is recomputed from a durable data source (Excel/JSON files) every time, so "was it observed just now" is a meaningful, honest signal of "is the real condition still true."

**`automation`** fits with a caveat: `recent_failures`/`circuit_breakers` are themselves already transient/in-memory operational state (confirmed: `FailureTracker`, `CircuitBreaker` are in-memory only) — an automation alert "resolving" may just mean the FastAPI process restarted, not that anything was fixed. The lifecycle can still be tracked honestly (it would honestly show short-lived, frequently-reappearing automation alerts), but "resolved" here means "no longer reported by the tracker," which is weaker evidence than "the real outstanding figure changed."

**`data_quality` does NOT fit cleanly** and should **not** be forced into the same lifecycle without a caveat: its source, `ApprovalRecord`, lives in the Approval Engine, which is **in-memory only** (confirmed, no disk I/O). A `data_quality` alert's "presence" is bound to a single FastAPI process's uptime — a routine restart would make every such alert vanish and reappear with a *new* candidate/approval id, which would show up as spurious "resolved" + "new" events with no real-world change having occurred. Recommendation: track `data_quality` lifecycle only as a documented best-effort, or exclude it from Phase 9's lifecycle tracking initially and revisit if/when the Approval Engine itself is persisted (a separate, larger decision outside this phase's scope).

---

## 7. Alert Lifecycle Intelligence (Part C) — status: DATA NOT AVAILABLE until history accumulates

"Alerts active for longest time," "repeatedly reappearing alerts," "frequently acknowledged alerts," "resolved recently" all require real elapsed history to compute honestly. On Day 1 of whichever observation mechanism is approved, every one of these must show `DATA NOT AVAILABLE` or an equivalent honest "not enough history yet" message — never a fabricated ranking from a single observation. No scoring formula is proposed; each of these is a plain, real computation over persisted timestamps (e.g., "longest active" = `now - first_seen_at` for alerts with `status == ACTIVE`, sorted — no weighting, no invented risk score).

---

## 8. Role permissions — confirmed, reused exactly, no changes proposed

Re-confirmed this session (`next-app/lib/domain/roles.ts`, unchanged since Phase 7/8):

| Role array | Values | Already used for |
|---|---|---|
| `ACCOUNTS_ROLES` | md, desk3 | Outstanding alerts |
| `STOCK_ROLES` | md, desk4 | Stock alerts |
| `QUOTATION_ROLES` | md, desk1, desk2 | Quotation alerts |
| `SALES_ROLES` | md, desk1 | (Sales *page*, not sales *alerts* — see below) |
| `TENDER_ROLES` | md, desk2 | Legacy `/alerts` tender group |
| `INVOICES_ROLES` | md, desk1 | Legacy `/alerts` billing group |
| `ADMIN_ROLES` | md | Admin pages |

`agent_core/alerts/alert_categories.py::ALERT_CATEGORY_ROLES` (Phase 8, re-confirmed unchanged): `outstanding`→`{md,desk3}`, `stock`→`{md,desk4}`, `quotation`→`{md,desk1,desk2}`, `automation`/`data_quality`/`sales`→`{md}` only.

**Important nuance for Part E's desk1/desk2 framing**: the spec's Part E suggests "desk1: Sales-related alerts only IF existing role rules support this." The existing alert taxonomy's `sales` category is **md-only** (its data source, `daily-summary`, is md-gated server-side) — `SALES_ROLES` (`md, desk1`) governs the raw `/sales` CRUD page, not sales *alerts*. Desk1's real alert-relevant category today is `quotation` (`QUOTATION_ROLES` includes desk1). Phase 9 must **not** silently grant desk1 access to sales alerts just because `SALES_ROLES` includes desk1 for an unrelated page — doing so would be exactly the "silently change role permissions" this phase is forbidden from doing. If the user wants desk1 to see sales alerts, that is a new access grant requiring explicit approval (flagged, not assumed).

Backend authorization is mandatory and already the enforced pattern (`agent_core/alerts/acknowledgement_service.py` re-checks category access server-side, independent of what the frontend requests) — Phase 9's new lifecycle/history endpoints must follow the identical pattern: reject an unauthorized category server-side even if a client asks for it directly.

---

## 9. Legacy `/alerts` endpoint — final consumer analysis

Re-verified this session (files re-read, not assumed from the Phase 8 report):

- **Express**: `server/src/routes/alerts.routes.ts`, mounted at `/api/alerts` in `server/src/index.ts`. `requireAuth` + (since Phase 8) forwards `role` to FastAPI; Express-side cache now role-scoped (`alerts:all:${role}`).
- **FastAPI**: `fastapi_service/routers/alerts.py`, mounted at `/alerts`. Role-filters via `agent_core/alerts/legacy_alert_access.py` (Phase 8) — unchanged, confirmed present.
- **`web/` dependency — real and unchanged**: `web/src/pages/Alerts.tsx` (`GET /api/alerts`, the notifications sub-routes) and `web/src/components/Sidebar.tsx` (unread badge). `web/src/App.tsx`'s `/alerts` route still carries no `RoleRoute` wrapper — `web/`'s own UI still exposes the page to every authenticated role (the backend now correctly limits what data comes back per role, per Phase 8's fix).
- **`next-app/` dependency**: zero — reconfirmed by grep this session, no match for `/api/alerts` anywhere under `next-app/`.

**Recommendation: Option A — keep permanently, as security-patched in Phase 8.** Reasoning: `web/` remains a real, must-not-break consumer with no stated retirement date; Option B (gradual deprecation) has no defined end-state without a decision on `web/`'s own future, which is outside this session's authority; Option C (replace internally while maintaining the exact response contract, i.e. eventually source the legacy endpoint's four groups from OutstandingAgent/Smart Stock Intelligence/etc. instead of raw dataframes) is a reasonable **future** improvement but is a separate, non-trivial data-authority migration (the legacy endpoint's aging-bucket business rule, e.g. "Critical (>360 days)," is not necessarily identical to `OutstandingAgent`'s own risk classification, so swapping sources could change what `web/` displays) — not something to fold into Phase 9's alert-history work. No change to the endpoint is proposed in this phase; it is out of scope for Phase 9's actual work unless the user directs otherwise.

---

## 10. Exact Phase 9 implementation scope (proposed, pending approval)

If approved as described above:

1. Extend `agent_core/alerts/alert_acknowledgement_store.py` (or a clearly-named successor) to hold `category`, `severity`, `first_seen_at`, `last_seen_at`, `status` alongside the existing acknowledgement fields, keyed by the same `alert_id`. Existing acknowledgement data and its tests are preserved/migrated, not discarded.
2. Add the observation mechanism per the approved option in §5 (recommended: a new isolated cron job mirroring `snapshotScheduler.ts`, plus the small Python unification mirror it needs).
3. New backend endpoint(s) for reading lifecycle records, role-filtered per §8's existing category-role mapping, with `401`/`403`/`200` tests.
4. New frontend `/alert-history` page: Active / Acknowledged / Resolved / Recently Reactivated sections, filters restricted to genuinely stored fields (severity, category, status, and a date range over `first_seen_at`/`last_seen_at` — real fields, not fabricated), an honest "HISTORY STARTS FROM [activation date]" banner, and honest per-category empty/not-available states.
5. Command Center: "Persistent Issues" / "Recently Resolved" / "Repeated Problems" sections, each showing `DATA NOT AVAILABLE` until real elapsed history exists to support them (§7) — never a day-one fabricated trend.
6. Voice: new read-only query intents ("show alert history," "which alerts have been active longest," etc.), reusing the existing deterministic matcher, the existing role-permission check, and the existing safety rules verbatim — no redesign of the Voice Assistant.
7. Full test suite (existing + new lifecycle/idempotency/role/data-authority tests), `tsc`/`eslint` clean, production build, and live 401/403/200 verification, mirroring Phase 8's own testing discipline.

## 11. Risks and limitations

- **Historical completeness depends entirely on the approved observation mechanism** (§5) — Option 1 gives complete daily coverage from activation date forward; Option 2 has real, disclosed gaps tied to page-visit frequency. Neither can ever produce history *before* activation — this must be stated plainly in the UI, not hidden.
- **`data_quality` alerts are a structurally poor fit** for lifecycle tracking as long as the Approval Engine remains in-memory only (§6) — Phase 9 should either exclude this category from lifecycle tracking or clearly label its history as best-effort/restart-sensitive.
- **A small severity/id-unification table would need to exist in two languages** if Option 1 is chosen (TypeScript for the live UI, Python for the scheduled observer) — a real, bounded maintenance cost, mitigated by keeping both tables small, explicitly cross-referenced in comments, and covered by tests in both languages (mirroring how `alert_categories.py` already duplicates the role-array mapping deliberately and safely).
- **The legacy `/alerts` endpoint and the new lifecycle/history system remain unrelated** — no change to the legacy endpoint is in scope this phase (§9).
- **No git-history assumption is made**: `web/` is confirmed untouched by direct filesystem/`git status --porcelain` inspection (untracked directory, zero diff) — not by any claim about commit history depth or repository cleanliness, which this session cannot and does not assert.

---

## STOP

This audit is complete. No Phase 9 code has been written. Awaiting explicit instruction: **"START PHASE 9"** — and, ideally, a decision on the observation-mechanism fork in §5 (Option 1 recommended) and whether `data_quality` lifecycle tracking should be included, excluded, or best-effort (§6), since both materially change what gets built.
