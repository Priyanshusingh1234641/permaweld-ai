# Smart Features Phase 8 — Architecture Audit

Performed BEFORE any Phase 8 code was written, per the explicit instruction not to trust prior completion reports blindly. Findings below are code-verified — either read directly by this session or by three parallel research passes over `agent_core/`, `fastapi_service/`, `server/`, and `web/` — not restated from `.md` reports.

## 1. Phase 7 verified genuinely present

Re-checked from a fresh session: `next-app/app/(dashboard)/{command-center,alert-center}/page.tsx`, `next-app/lib/domain/alert-center.ts`, `next-app/types/alerts.ts`, `next-app/components/alerts/alert-list.tsx`, and the Phase 7 voice intents (`command_center`, `critical_issues`) all exist on disk exactly as `SMART_PHASE7_IMPLEMENTATION_REPORT.md` describes. Re-ran the full pre-Phase-8 baseline: 36 files / 309 tests passing, `tsc`/`eslint` clean, build succeeds (47 routes).

## 2. Legacy `/alerts` endpoint — the critical finding that overturned Phase 7's own report

Phase 7's `PHASE7_KNOWN_LIMITATIONS.md` stated the endpoint was "not used anywhere" — that check only looked at `next-app/`. This audit checked `web/` too (read-only, per the standing rule never to modify it) and found:

- **`web/` actively calls it**: `web/src/pages/Alerts.tsx` (`GET /api/alerts`, `GET/POST /api/alerts/notifications*`) and `web/src/components/Sidebar.tsx` (the unread-notification badge, `GET /api/alerts/notifications/unread-count`).
- **`web/`'s own route for it carries no `RoleRoute` wrapper** (`web/src/App.tsx:73`: `<Route path="/alerts" element={<Alerts />} />`), unlike every other route in that file — meaning `web/`'s own UI already exposes this page to every authenticated role today, regardless of desk.
- **Backend gate**: Express `alerts.routes.ts` had `router.use(requireAuth)` only — no `requireRole`. FastAPI `alerts.py`'s `alerts()` function took no role parameter at all. `_compute_alerts()` reads raw dataframes directly (`utils.outstanding_loader`, `services.data_helpers.load_billing_df`, `utils.stock_loader`, `utils.tender_loader`) — a separate, non-authoritative path from OutstandingAgent/Smart Stock Intelligence, each `try/except Exception: pass`.
- **Data exposed**: real customer names, real overdue amounts (aging >180 days), real pending-invoice amounts, aggregate stock/tender counts — to any authenticated user of any role.
- **FastAPI-level auth**: confirmed covered by the existing `require_shared_secret` middleware (`main.py`) like every other router — `/alerts` is not in `_PUBLIC_PATHS`.

This is a genuine, pre-existing cross-desk data-leakage gap, and `web/` is a real, active, must-not-break consumer of the exact same response shape. See `LEGACY_ALERT_ENDPOINT_SECURITY_REPORT.md` for the decision and fix.

## 3. Sales Intelligence — what's real vs. what would be invented

Confirmed in `agent_core/agents/sales_intelligence_agent.py` and `agent_core/agents/_shared_sales_data.py`:

- `monthly_revenue_drop` (SALES_ANOMALIES): real chronological monthly revenue series, real ≥15% drop threshold (`agent_core/config/monitoring_thresholds.py`), already emits a real `AgentFinding`.
- `customer_concentration` / `product_concentration` (SALES_RISK): real ≥30%/≥60% thresholds in `compute_concentration_risk()`, already real findings.
- `sales.most_recent_day.freshness_warning`: real, already-computed (`sales_freshness_warning()`, >30 days since last recorded sale).
- All of the above are ALREADY included, unmodified, in the existing `["daily-summary"]` response (`POST /agent-core-test/daily-summary`, md-only) — the same response the Command Center already fetches.
- Confirmed NOT to exist: any "unusual sales pattern" detector distinct from the revenue-drop finding above — treating it as a separate category would require inventing a new rule, so it was not built as one (see `SALES_ALERT_RULES.md`).

Conclusion: Sales Intelligence Alerts (Part 2) required zero new backend logic — only a frontend reshape of fields already present in an already-fetched, already-authoritative response.

## 4. Persistence precedents for Alert Acknowledgement

Confirmed real, code-verified precedents in `agent_core/`:

- **Approval Engine**: in-memory only; `ApprovalRecord.history` is a `list[dict]` appended via `record_event()` — the "who/what/when" audit-trail shape.
- **Kill Switch**: the one deliberate disk-persisted exception (`data/agent_reports/automation_kill_switch.json`), history entries `{changed_by, role, previous_value, new_value, reason, timestamp}`, authorization via `APPROVER_ROLES`.
- **Daily Snapshot Store**: a plain JSON dict keyed by date, `upsert()` preserving `created_at` across re-captures.
- **Event deduplication**: confirmed in-memory only, never persists — not reusable as a persistence mechanism, only as a fingerprint-identity *concept* (already reused this way by Phase 7's `ALERT_DEDUPLICATION_RULES.md`).
- **Username/role-from-JWT forwarding**: already an established pattern (`agentCoreApprovals.routes.ts` forwards both `role` and `username` from `req.user!`, never the request body) — directly reusable for "who acknowledged this."

Conclusion: Alert Acknowledgement's persistence mirrors the Kill Switch's disk-persisted, role-gated, audit-trailed JSON-file pattern most closely (a low-risk, directly-authorized state change — not a multi-stage approval lifecycle). See `ALERT_ACKNOWLEDGEMENT_ARCHITECTURE.md`.

## 5. Current authentication and role system — unchanged, reused throughout

- JWT-based: Express `requireAuth` middleware verifies the bearer token and attaches `req.user = {username, role, name}`; `requireRole(...roles)` gates by that role.
- FastAPI has no session of its own — every route in this service takes `role` (and, where a human user is being identified, `username`) as an explicit parameter, forwarded from the verified Express-side JWT, and FastAPI re-checks authorization server-side as defense-in-depth (the established convention across every router in this codebase).
- FastAPI itself is additionally gated by a shared-secret header (`x-internal-secret`) only Express holds — confirmed unmodified.
- `lib/domain/roles.ts`'s existing role arrays (`ACCOUNTS_ROLES`, `STOCK_ROLES`, `QUOTATION_ROLES`, etc.) remain the single source of truth on the frontend; Phase 8 restates the same mappings in Python only where a genuinely new backend boundary needs them (`agent_core/alerts/alert_categories.py`, `agent_core/alerts/legacy_alert_access.py`) — the same cross-language duplication convention `outstanding_intelligence.py`'s `_require_accounts_role` already established. No new role is introduced anywhere.

## 6. Existing Alert Center architecture — confirmed unchanged in its Phase 7 design

`lib/domain/alert-center.ts::buildUnifiedAlerts()` remains the single source of truth for combining alert sources into the common `UnifiedAlert` shape; Phase 8 extends it (new `sales` category, new `status` field, `applyAcknowledgements()`) rather than duplicating it. `AlertList`/`AlertCard` remain the single shared renderer used by both `/alert-center` and the Command Center's Management Attention Panel.
