# Legacy `/alerts` Endpoint — Security Report

## 1. What was found (Part 1's audit)

`GET /api/alerts` (Express `server/src/routes/alerts.routes.ts` → FastAPI `fastapi_service/routers/alerts.py`) predates Phase 3's role-gated intelligence endpoints and had:

- **Authentication**: `requireAuth` only — any valid JWT, any role.
- **Role filtering**: none. `alerts()` took no role parameter.
- **Data exposed**: real customer names + real overdue amounts (Outstanding, aging >180 days), real pending-invoice client names + amounts (Billing), aggregate out-of-stock/low-stock counts (Stock), aggregate pending-PO count (Tender) — computed from raw dataframes, a separate, non-authoritative path from OutstandingAgent/Smart Stock Intelligence.
- **Callers**: `web/src/pages/Alerts.tsx` (full page) and `web/src/components/Sidebar.tsx` (unread-notification badge) — both real, active, and **not wrapped in a `RoleRoute`** in `web/src/App.tsx`, unlike every other page in that app. `next-app/` has zero references to this endpoint.

This is a genuine cross-desk data-leakage gap: a desk1 (Sales) user could see desk3's (Accounts) outstanding customer list, and vice versa, simply by being any authenticated user.

## 2. Decision: Option B — add role-based filtering, response shape unchanged

`web/` is a real, active consumer and **must not be modified or broken** (standing rule). Retiring the endpoint (Option A) would break `web/`'s Alerts page and sidebar badge outright. A hard redirect to the new Alert Center's own taxonomy (Option C) would also break `web/`, since its response shape (`possible_duplicates`-style categories, `UnifiedAlert` fields) is entirely different from this endpoint's `{groups: {outstanding, billing, stock, tender}, critical_count, high_count, total_count}` contract that `web/`'s `Alert`/`AlertsData` interfaces expect verbatim.

**Chosen fix (Option B)**: add real role-based filtering, keeping the exact same response shape. Each of the four groups is now populated only for roles authorized for that domain, mirroring the SAME role array the analogous domain page already uses elsewhere in this codebase — never an invented permission:

| Group | Now visible to | Mirrors |
|---|---|---|
| `outstanding` | md, desk3 | `ACCOUNTS_ROLES` |
| `billing` | md, desk1 | `INVOICES_ROLES` |
| `stock` | md, desk4 | `STOCK_ROLES` |
| `tender` | md, desk2 | `TENDER_ROLES` |

An unrecognized role value (never producible by a real JWT, but checked as defense-in-depth) gets `403`. `critical_count`/`high_count`/`total_count` are recomputed from the actually-visible groups only — never the unfiltered totals (Part 4's "do not fake filter counts" principle, applied here too).

## 3. Compatibility impact (documented before modifying, per instruction)

- **`web/`'s `Alerts.tsx`**: unaffected structurally — it already calls `AlertGroup({title, alerts})` per group and each `AlertGroup` already renders `null` for an empty array (`if (alerts.length === 0) return null`). A desk1 user now simply sees fewer groups (Billing only, instead of all four) — a **behavior change**, but the intended, correct one: this is the fix, not a regression. No `web/` file was modified.
- **`web/`'s `Sidebar.tsx` unread badge**: unaffected — it calls the separate `/notifications/unread-count` endpoint, which was already role-scoped by `to_desks`/`read_by` and is untouched by this fix.
- **md**: sees every group exactly as before — zero behavior change for the one role this application treats as having cross-desk administrative authority throughout.
- **Caching**: the Express-side cache key was changed from a single `alerts:all` to `alerts:all:${role}` — without this, a cached response for one role could otherwise be served to a different role for up to the existing 2-minute TTL, which would silently reopen the exact leak this fix closes. The FastAPI-side cache remains role-independent (`alerts:all`, the raw unfiltered computation, unchanged) with the new per-role filter applied fresh on every request after the cache read — so filtering itself is never stale or cached across roles.

## 4. Implementation

- Real filtering logic: `agent_core/alerts/legacy_alert_access.py::filter_legacy_alerts_for_role()` — framework-agnostic, independently unit-tested (`tests/test_smart_phase8_alerts.py::TestLegacyAlertsRoleFiltering`, 6 tests).
- `fastapi_service/routers/alerts.py::alerts()` — thin wrapper: role validity check (403 for unrecognized), fetch-or-cache the unfiltered computation, call the filter.
- `server/src/routes/alerts.routes.ts` — forwards `role` from the verified JWT to FastAPI, role-scopes its own cache key.

## 5. Verification performed

**Unit tests** (`tests/test_smart_phase8_alerts.py`): md sees all 4 groups; desk1/desk2/desk3/desk4 each see exactly their one authorized group and zero of the others; counts always match the visible groups, never the unfiltered total; the known-roles guard rejects an unrecognized role.

**Live verification** (fresh FastAPI + Express servers, this session):

| Check | Result |
|---|---|
| `GET /api/alerts` (Express, no token) | `401` |
| `GET /alerts?role=md` (FastAPI direct, internal secret, no Express) | `200` — all 4 groups populated (`outstanding:0, billing:20, stock:2, tender:1` against this environment's real data) |
| `GET /alerts?role=desk1` (same) | `200` — `billing:20`, all other groups `0` |
| `GET /alerts?role=hacker` (same) | `403` |

No unauthorized alert category was exposed in any authorized-role response (confirmed by direct inspection of the JSON returned above).

## 6. `web/` confirmation

`web/` was read (to determine the compatibility impact above) but never modified. `git status`/`git diff --stat -- web` before and after this change show `web/` only as untracked, zero diff.
